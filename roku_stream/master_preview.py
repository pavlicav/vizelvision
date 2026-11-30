"""Bounded same-origin access to the configured MediaMTX HLS path."""
from __future__ import annotations

import http.client
import ipaddress
import queue
import re
import threading
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit
from urllib.request import urlopen

from .errors import ConfigError
from .master import MasterStreamError

# MediaMTX keeps 30 one-second segments (deploy/mediamtx-master.yml) so that a viewer
# across the tailnet, such as TV Thing's viviserv2 in Michigan, whose segments take about a
# second each to arrive, never asks for one that has already gone. A Roku starts back in
# the window, so a long one is a delay for nearby viewers: those on this host or its LAN get
# the newest LOCAL_WINDOW segments, as MediaMTX served everyone before 2026-11-21.
LOCAL_WINDOW = 7
# Others get this much: all 30 of the full path's 1 s segments, 15 of the low path's 2 s ones,
# counted by their own lengths (newest_lasting).
FAR_WINDOW_SECONDS = 30
_TAILNET = (ipaddress.ip_network("100.64.0.0/10"), ipaddress.ip_network("fd7a:115c:a1e0::/48"))
# Tags that belong to the one segment they precede. (MAP and KEY carry on to the segments
# after it, so they stay.)
_SEGMENT_TAGS = (b"#EXTINF:", b"#EXT-X-PROGRAM-DATE-TIME:", b"#EXT-X-BYTERANGE:",
                 b"#EXT-X-GAP", b"#EXT-X-BITRATE:")


def nearby(client):
    """Whether ``client`` (an address) is on this host or its LAN: not the tailnet, not the internet."""
    try:
        address = ipaddress.ip_address(client)
    except (TypeError, ValueError):
        return False
    address = getattr(address, "ipv4_mapped", None) or address
    if any(address in network for network in _TAILNET):
        return False
    return address.is_loopback or address.is_private or address.is_link_local


def live_window(playlist, keep):
    """A media playlist with only its newest ``keep`` segments, its sequence numbers moved
    on to match. A multivariant, finished, low-latency or delta playlist comes back whole."""
    if b"#EXTINF:" not in playlist or re.search(rb"^#EXT-X-(?:PART|SKIP|ENDLIST)", playlist, re.M):
        return playlist
    lines = playlist.split(b"\n")
    uris = [index for index, line in enumerate(lines) if line.strip() and not line.startswith(b"#")]
    drop = len(uris) - keep
    if drop <= 0:
        return playlist
    cut, dropped, discontinuities = uris[drop - 1], set(uris[:drop]), 0
    for index in range(cut + 1):
        line = lines[index].rstrip(b"\r")
        if line.startswith(_SEGMENT_TAGS):
            dropped.add(index)
        elif line == b"#EXT-X-DISCONTINUITY":
            dropped.add(index)
            discontinuities += 1
    lines = [line for index, line in enumerate(lines) if index not in dropped]

    def advance(tag, by, after):
        for index, line in enumerate(lines):
            if line.startswith(tag):
                lines[index] = tag + str(int(line[len(tag):].strip()) + by).encode()
                return
        at = next((i + 1 for i, line in enumerate(lines) if line.startswith(after)), 1)
        lines.insert(at, tag + str(by).encode())

    advance(b"#EXT-X-MEDIA-SEQUENCE:", drop, b"#EXT-X-TARGETDURATION:")
    if discontinuities:
        advance(b"#EXT-X-DISCONTINUITY-SEQUENCE:", discontinuities, b"#EXT-X-MEDIA-SEQUENCE:")
    return b"\n".join(lines)


def newest_lasting(playlist, seconds):
    """How many of a media playlist's newest segments last ``seconds`` together (all of them
    when they do not; one at least). By their #EXTINF, not #EXT-X-TARGETDURATION: MediaMTX
    declares 3 over its 1 s segments, and a window counted from that kept 10 s, not 30
    (2026-11-23: viviserv2's Roku, told to start 10 s back, sat at its oldest segment and
    lost the picture at the first hiccup)."""
    durations = [float(found) for found in re.findall(rb"^#EXTINF:([0-9.]+)", playlist, re.M)]
    kept, total = 0, 0.0
    for duration in reversed(durations):
        if total >= seconds:
            break
        kept, total = kept + 1, total + duration
    return max(kept, 1)


def with_quality(playlist, quality):
    """``playlist`` with ``quality=`` on each URI it references, so that a player which
    asked for one rendition keeps getting it: MediaMTX's references are relative and carry
    no hint of the path they came from."""
    tag = b"quality=" + quality.encode()

    def tagged(uri):
        if not uri or b"://" in uri or uri.startswith(b"/"):
            return uri
        return uri + (b"&" if b"?" in uri else b"?") + tag

    lines = []
    for line in playlist.split(b"\n"):
        end = b"\r" if line.endswith(b"\r") else b""
        body = line[:-1] if end else line
        if body.startswith(b"#"):
            body = re.sub(rb'URI="([^"]*)"', lambda m: b'URI="' + tagged(m.group(1)) + b'"', body)
        elif body.strip():
            body = tagged(body)
        lines.append(body + end)
    return b"\n".join(lines)


class MasterPreview:
    """Serves MediaMTX's HLS for the master output: the full rendition, or with
    ``quality=low`` the low one (master_low.py), for a phone on a cell network."""
    MAX_BYTES = 16 * 1024 * 1024
    QUALITIES = ("full", "low")

    def __init__(self, config, *, opener=urlopen):
        self.config, self.opener = config, opener
        self.readers = threading.BoundedSemaphore(6)
        self._pools: dict[tuple, queue.LifoQueue] = {}
        self._pool_lock = threading.Lock()

    def _pool_for(self, key):
        with self._pool_lock:
            pool = self._pools.get(key)
            if pool is None:
                pool = self._pools[key] = queue.LifoQueue(maxsize=8)
            return pool

    def close(self):
        with self._pool_lock:
            pools = list(self._pools.values())
            self._pools.clear()
        for pool in pools:
            while True:
                try:
                    pool.get_nowait().close()
                except queue.Empty:
                    break

    def read(self, name, query="", client=None):
        """``(body, content type)`` of one master media file. ``client``: the asker's address;
        one nearby gets a short live window (LOCAL_WINDOW). ``quality=full|low`` in the query
        picks a rendition (default full); a playlist answering one names it in each URI."""
        if not self.config.enabled:
            raise MasterStreamError("Master preview is disabled")
        # MediaMTX's playlists reference sibling files. Never accept paths,
        # absolute URLs, traversal, or encoded slashes from the request.
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,160}\.(?:m3u8|mp4|m4s|ts)", name):
            raise ConfigError("Unknown master media file")
        if len(query) > 512:
            raise ConfigError("Master media query is too long")
        try:
            params = parse_qsl(query, keep_blank_values=True, max_num_fields=8)
        except ValueError as exc:
            raise ConfigError("Too many master media query fields") from exc
        if any(k not in ("_HLS_msn", "_HLS_part", "_HLS_skip", "session", "mtx_session", "quality") or
               not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", v) for k, v in params):
            raise ConfigError("Unsupported master media query")
        asked = [v for k, v in params if k == "quality"]
        if len(asked) > 1 or (asked and asked[0] not in self.QUALITIES):
            raise ConfigError("quality must be full or low")
        params = [(k, v) for k, v in params if k != "quality"]
        quality = asked[0] if asked else "full"
        low = getattr(self.config, "low", None)
        if low is None or low.encoder == "off":
            quality = "full"
        playlist = name.endswith(".m3u8")
        if not self.readers.acquire(blocking=False):
            raise MasterStreamError("Master preview is busy; retry shortly")
        try:
            suffix = name + ("?" + urlencode(params) if params else "")
            try:
                try:
                    raw = self._fetch((low.hls_url if quality == "low" else self.config.hls_url) + suffix)
                except HTTPError as exc:
                    # No low rendition on air (404: NVENC unusable, its publisher restarting;
                    # 500: a MediaMTX without the path): a playlist comes from the full one
                    # instead, naming it, so that the player's next requests follow.
                    if not (quality == "low" and playlist):
                        raise
                    exc.close()
                    quality = "full"
                    raw = self._fetch(self.config.hls_url + suffix)
                if playlist:
                    if not raw.startswith(b"#EXTM3U"):
                        raise MasterStreamError("Master did not return an HLS playlist")
                    # MediaMTX declares version 10, which Roku rejects ("HLS playlist
                    # unsupported version"). Its non-low-latency playlists need only v7.
                    raw = re.sub(rb"^#EXT-X-VERSION:(?:[89]|\d{2,})$", b"#EXT-X-VERSION:7", raw, flags=re.M)
                    if nearby(client):
                        raw = live_window(raw, LOCAL_WINDOW)
                    else:
                        raw = live_window(raw, newest_lasting(raw, FAR_WINDOW_SECONDS))
                    if asked:
                        raw = with_quality(raw, quality)
                    content_type = "application/vnd.apple.mpegurl"
                else:
                    content_type = "video/mp2t" if name.endswith(".ts") else "video/mp4"
                return raw, content_type
            except HTTPError as exc:
                exc.close()
                raise MasterStreamError("Master media is not ready", details={"http_status": exc.code}) from exc
            except (URLError, OSError) as exc:
                raise MasterStreamError("Master media is unavailable") from exc
        finally:
            self.readers.release()

    def _fetch(self, url):
        if self.opener is not urlopen:
            with self.opener(url, timeout=5) as response:
                raw = response.read(self.MAX_BYTES + 1)
            if len(raw) > self.MAX_BYTES:
                raise MasterStreamError("Master media exceeded the response limit")
            return raw
        current = url
        for _ in range(5):
            parsed = urlsplit(current)
            key = (parsed.scheme, parsed.hostname, parsed.port)
            path = parsed.path + (f"?{parsed.query}" if parsed.query else "")
            pool = self._pool_for(key)
            redirect = None
            for attempt in range(2):
                try:
                    conn = pool.get_nowait()
                    reused = True
                except queue.Empty:
                    cls = http.client.HTTPSConnection if parsed.scheme == "https" else http.client.HTTPConnection
                    conn = cls(parsed.hostname, parsed.port, timeout=5)
                    reused = False
                try:
                    conn.request("GET", path, headers={"Connection": "keep-alive"})
                    resp = conn.getresponse()
                    status = resp.status
                    if status in (301, 302, 303, 307, 308) and resp.getheader("Location"):
                        loc = urljoin(current, resp.getheader("Location"))
                        resp.read()
                        if resp.will_close:
                            conn.close()
                        else:
                            try:
                                pool.put_nowait(conn)
                            except queue.Full:
                                conn.close()
                        redirect = loc
                        break
                    if status >= 400:
                        resp.read()
                        hdrs = resp.headers
                        if resp.will_close:
                            conn.close()
                        else:
                            try:
                                pool.put_nowait(conn)
                            except queue.Full:
                                conn.close()
                        raise HTTPError(current, status, resp.reason, hdrs, None)
                    raw = resp.read(self.MAX_BYTES + 1)
                    if len(raw) > self.MAX_BYTES:
                        conn.close()
                        raise MasterStreamError("Master media exceeded the response limit")
                    if resp.will_close:
                        conn.close()
                    else:
                        try:
                            pool.put_nowait(conn)
                        except queue.Full:
                            conn.close()
                    return raw
                except (http.client.HTTPException, OSError):
                    try:
                        conn.close()
                    except Exception:
                        pass
                    if not reused or attempt == 1:
                        raise
            if redirect is None:
                break
            current = redirect
        raise MasterStreamError("Master media is unavailable")
