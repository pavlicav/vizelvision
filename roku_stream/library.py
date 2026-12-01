"""Local media library: browse files under configured roots and resolve them for playout.

An item ID is "<root id>/<relative path>". It survives restarts, so queue entries
keep working, and it can never name a path outside a configured root. Only
finished files are listed: TV-Thing writes a recording as *.part and renames it
into the library when complete.

In a root with ad_breaks (a show's own folder, such as Jellyfin's), a file can be scanned
for its act breaks (library_breaks.py), only when the operator asks (Scan on the Media
Library page). What is found is kept in the same cache, for as long as the file is
unchanged. A tape cut by the ad stripper (a "(no ads)" Jeopardy! filed into Jellyfin, with its
.json beside it) is the exception: where its ads were is written down, so it is read at once. A target may then ask for them: {'ad_breaks': seconds}, about that long of My
ads at each break while the file waits (master_worker.py).

A target may also play part of a file: {'start': seconds} cues it there instead of at its top,
and {'end': seconds} ends it there as if the file stopped (the Part picker on the Sources page,
2026-11-30). Both are seconds into the file; an end at (or past) the file's own end is dropped.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import subprocess
import threading
import time
from datetime import datetime
from pathlib import Path, PurePosixPath

from . import library_breaks
from .errors import ChannelNotFoundError, ConfigError

LIBRARY_SOURCE_ID = 'library'
VIDEO_EXTENSIONS = ('.mp4', '.m4v', '.mkv', '.ts', '.mov', '.webm', '.avi', '.mpg', '.mpeg')
MAX_ITEMS = 20000
MAX_DEPTH = 8
PART_LEAST = 10        # a part of a file plays at least this long (seconds)
PART_MOST = 48 * 3600  # no file is longer than this
SCAN_SECONDS = 15
PROBE_TIMEOUT = 20
BREAK_SECONDS = (15, 180, 15)   # how long each ad break may be asked to run: least, most, step

# "Jeopardy! - 7.1 WJLA - 2026-09-24 1930 (2)": TV-Thing's recording name.
_RECORDING = re.compile(r'^(?P<title>.+?) - (?P<channel>\d+\.\d+(?: [^-]+?)?) - '
                        r'(?P<date>\d{4}-\d{2}-\d{2}) (?P<time>\d{4})(?: \((?P<variant>[^)]{1,20})\))?$')


def library_target(data):
    source, channel = data.get('source_id'), data.get('channel_id')
    if source != LIBRARY_SOURCE_ID:
        raise ConfigError('Library target requires source_id "library"')
    if not isinstance(channel, str) or not 3 <= len(channel) <= 1024 or '\0' in channel:
        raise ConfigError('Library channel_id must be a library item ID')
    parts = PurePosixPath(channel).parts
    if (len(parts) < 2 or channel.startswith('/') or channel != '/'.join(parts)
            or any(p in ('.', '..') or p.startswith('.') for p in parts)
            or PurePosixPath(channel).suffix.lower() not in VIDEO_EXTENSIONS):
        raise ConfigError('Library channel_id must be a library item ID')
    target = {'source_id': LIBRARY_SOURCE_ID, 'channel_id': channel}
    seconds = data.get('ad_breaks')
    if seconds is not None:
        least, most, step = BREAK_SECONDS
        if isinstance(seconds, bool) or not isinstance(seconds, int) or not least <= seconds <= most or seconds % step:
            raise ConfigError(f'ad_breaks must be {least}-{most} seconds, in steps of {step}')
        target['ad_breaks'] = seconds
    start, end = data.get('start'), data.get('end')
    for name, value in (('start', start), ('end', end)):
        if value is not None and (isinstance(value, bool) or not isinstance(value, (int, float))
                                  or not 0 <= value <= PART_MOST):
            raise ConfigError(f'{name} must be seconds into the file')
    if end is not None and end - (start or 0) < PART_LEAST:
        raise ConfigError(f'A part of a file plays at least {PART_LEAST} seconds')
    if start:
        target['start'] = round(float(start), 1)
    if end is not None:
        target['end'] = round(float(end), 1)
    return target


def resolve(config, channel_id):
    """The real file for an item ID, refusing anything outside its root."""
    channel_id = library_target({'source_id': LIBRARY_SOURCE_ID, 'channel_id': channel_id})['channel_id']
    root_id, relative = channel_id.split('/', 1)
    root = next((r for r in config.roots if r.id == root_id), None)
    if root is None or not config.enabled:
        raise ChannelNotFoundError('Unknown library collection')
    try:
        base = root.path.resolve(strict=True)
        path = (base / relative).resolve(strict=True)
    except OSError as exc:
        raise ChannelNotFoundError('Library file is no longer available') from exc
    if not path.is_relative_to(base) or not path.is_file():
        raise ChannelNotFoundError('Library file is no longer available')
    return path


def cache_path(app_config):
    """The probe (and ad break) cache: the web app writes it, the master worker reads breaks from it."""
    return Path(app_config.state_file).with_name('library-cache.json')


def cached_breaks(cache_file, item_id, identity):
    """The ad breaks found for this version of a file ([] when none), or None while not looked at."""
    try:
        entry = json.loads(Path(cache_file).read_text()).get(item_id)
    except (OSError, ValueError, AttributeError):
        return None
    found = entry.get('breaks') if isinstance(entry, dict) and entry.get('identity') == identity else None
    if not isinstance(found, dict) or found.get('version') != library_breaks.VERSION:
        return None
    return [b for b in found.get('breaks') or [] if isinstance(b, dict)
            and isinstance(b.get('at'), (int, float)) and isinstance(b.get('resume'), (int, float))]


# A show's episode in a file name: "Seinfeld.S07E21-22.The.Bottle.Deposit.DVDRip.x264-DiGG",
# "How It's Made S09E11 Tequila, Waterbeds". What follows the episode, up to the release's tags,
# is its name.
_EPISODE = re.compile(r'(?:^|[ ._\-\[(])S(?P<season>\d{1,2})[ ._-]?E(?P<number>\d{1,3})(?:-?E?(?P<last>\d{1,3}))?(?=$|[ ._\-\])])',
                      re.IGNORECASE)
_RELEASE = re.compile(r'(?:^|[ ._\-\[(]+)(?:\d{3,4}p|4k|dvdrip|dvd|hdtv|web[ ._-]?dl|webrip|web|bluray|blu-ray|bdrip|brrip'
                      r'|x26[45]|h[ ._]?26[45]|hevc|xvid|divx|aac|ddp?\d|dd\d|ac3|amzn|nf|hulu|repack|proper|internal'
                      r'|obfuscated|dscp)\b.*$', re.IGNORECASE)
_SEASON_FOLDER = re.compile(r'^(?:season|series|s)[ ._-]?\d{1,2}$', re.IGNORECASE)


def describe_episode(relative):
    """{'series', 'season', 'number', 'last' (a double episode's second), 'name'} for a file
    named as a show's episode, else None. The series is the show's folder when there is one."""
    path = PurePosixPath(relative)
    match = _EPISODE.search(path.stem)
    if not match:
        return None
    folders = path.parts[:-1]
    if len(folders) >= 2 and _SEASON_FOLDER.match(folders[-1]):
        series = folders[-2]
    elif folders and not _SEASON_FOLDER.match(folders[-1]):
        series = folders[-1]
    else:
        series = re.sub(r'[._]+', ' ', path.stem[:match.start()]).strip(' -') or None
    name = _RELEASE.sub('', path.stem[match.end():])
    name = re.sub(r'\s+', ' ', re.sub(r'(?<!\.)\.(?!\.)|_', ' ', name)).strip(' -.[]()') or None
    return {'series': series, 'season': int(match['season']), 'number': int(match['number']),
            'last': int(match['last']) if match['last'] else None, 'name': name}


def describe_name(relative, root_name):
    """Display metadata from a file name; TV-Thing recordings carry title, channel and air time."""
    path = PurePosixPath(relative)
    folder = str(path.parent) if str(path.parent) != '.' else None
    match = _RECORDING.match(path.stem)
    if match:
        try:
            aired = datetime.strptime(match['date'] + ' ' + match['time'], '%Y-%m-%d %H%M').timestamp()
        except ValueError:
            aired = None
        return {'title': match['title'], 'channel': match['channel'], 'aired': aired,
                'variant': match['variant'], 'collection': folder or root_name}
    title = path.stem if ' ' in path.stem else path.stem.replace('_', ' ')
    result = {'title': title.strip() or path.name, 'channel': None, 'aired': None, 'variant': None,
              'collection': folder or root_name}
    episode = describe_episode(relative)
    if episode:
        result['episode'] = episode
    return result


def episode_label(item):
    """"Seinfeld · 9×04 The Blood" for a show's episode; None for anything else."""
    episode = item.get('episode') if item else None
    if not episode:
        return None
    number = f"{episode['season']}×{episode['number']:02d}" + (f"–{episode['last']:02d}" if episode.get('last') else '')
    return ' · '.join(filter(None, (episode.get('series'), ' '.join(filter(None, (number, episode.get('name')))))))


def probe(path, *, runner=subprocess.run):
    """Duration and tracks via ffprobe. The master needs both video and audio."""
    try:
        result = runner(['ffprobe', '-v', 'error', '-show_entries',
                         'format=duration:stream=codec_type,codec_name,width,height',
                         '-of', 'json', str(path)], capture_output=True, timeout=PROBE_TIMEOUT, check=False)
        data = json.loads(result.stdout or b'{}')
    except (OSError, subprocess.TimeoutExpired, ValueError):
        return {'probe': 'failed', 'playable': False, 'reason': 'Could not read this file'}
    streams = [s for s in data.get('streams', []) if isinstance(s, dict)]
    video = next((s for s in streams if s.get('codec_type') == 'video'), None)
    audio = next((s for s in streams if s.get('codec_type') == 'audio'), None)
    try:
        duration = float((data.get('format') or {}).get('duration'))
    except (TypeError, ValueError):
        duration = None
    reason = ('No video track' if video is None else 'No audio track' if audio is None
              else 'Could not read this file' if result.returncode else None)
    return {'probe': 'ok' if not result.returncode else 'failed', 'playable': reason is None, 'reason': reason,
            'duration': duration if duration and duration > 0 else None,
            'video': {'codec': video.get('codec_name'), 'width': video.get('width'),
                      'height': video.get('height')} if video else None,
            'audio': {'codec': audio.get('codec_name')} if audio else None}


class MediaLibrary:
    """Cached scans plus a background ffprobe of new or changed files."""

    def __init__(self, config, cache_file=None, *, clock=time.monotonic, prober=probe,
                 detector=library_breaks.detect, start_worker=True):
        self.config = config
        self.cache_file = Path(cache_file) if cache_file else None
        self.clock, self.prober, self.detector = clock, prober, detector
        self.lock = threading.Condition()
        self.items, self.roots, self.scanned_at, self.next_scan = {}, [], None, 0.
        self.probes = self._load_cache()
        self.thread = self.break_thread = None
        self.wanted = []     # item IDs to scan for ad breaks, in the order asked
        self.closed = False
        if config.enabled and start_worker:
            self.thread = threading.Thread(target=self._probe_loop, name='library-probe', daemon=True)
            self.thread.start()
            if any(r.ad_breaks for r in config.roots):
                self.break_thread = threading.Thread(target=self._break_loop, name='library-breaks', daemon=True)
                self.break_thread.start()

    def _load_cache(self):
        try:
            data = json.loads(self.cache_file.read_text()) if self.cache_file else {}
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}

    def _save_cache_locked(self):
        if not self.cache_file:
            return
        try:
            self.cache_file.parent.mkdir(parents=True, exist_ok=True)
            temporary = self.cache_file.with_suffix('.tmp')
            temporary.write_text(json.dumps(self.probes))
            temporary.replace(self.cache_file)
        except OSError as exc:
            logging.getLogger(__name__).warning('Cannot save library probe cache: %s', exc)

    def _scan(self):
        items, roots = {}, []
        for root in self.config.roots:
            summary = {'id': root.id, 'name': root.name, 'available': False, 'count': 0, 'error': None}
            roots.append(summary)
            try:
                base = root.path.resolve(strict=True)
                if not base.is_dir():
                    raise NotADirectoryError(str(base))
            except OSError:
                summary['error'] = 'Folder is unavailable'
                continue
            summary['available'] = True
            for directory, folders, files in os.walk(base):
                depth = len(Path(directory).relative_to(base).parts)
                folders[:] = [] if depth >= MAX_DEPTH else sorted(f for f in folders if not f.startswith('.'))
                for name in files:
                    if name.startswith('.') or Path(name).suffix.lower() not in VIDEO_EXTENSIONS:
                        continue
                    if len(items) >= MAX_ITEMS:
                        summary['error'] = f'Only the first {MAX_ITEMS} files are listed'
                        break
                    path = Path(directory) / name
                    try:
                        stat = path.stat()
                    except OSError:
                        continue
                    relative = path.relative_to(base).as_posix()
                    item_id = root.id + '/' + relative
                    try:
                        library_target({'source_id': LIBRARY_SOURCE_ID, 'channel_id': item_id})
                    except ConfigError:
                        continue
                    items[item_id] = {'id': item_id, 'root': root.id, 'path': relative, 'bytes': stat.st_size,
                                      'modified': int(stat.st_mtime), 'identity': f'{stat.st_size}:{stat.st_mtime_ns}',
                                      **describe_name(relative, root.name)}
                    if root.ad_breaks and Path(name).stem + '.json' in files:
                        items[item_id]['cuts'] = True   # the ad stripper's account: breaks known
                    summary['count'] += 1
        return items, roots

    def _refresh_locked(self, force=False):
        if force or self.clock() >= self.next_scan:
            self.items, self.roots = self._scan()
            self.scanned_at, self.next_scan = time.time(), self.clock() + SCAN_SECONDS
            self.lock.notify_all()

    def _public(self, item):
        cached = self.probes.get(item['id'])
        info = cached if cached and cached.get('identity') == item['identity'] else {'probe': 'pending'}
        result = {k: v for k, v in item.items() if k not in ('identity', 'cuts')}
        result.update({k: v for k, v in info.items() if k not in ('identity', 'breaks')})
        result.setdefault('playable', None)
        if self._breaks_root(item['root']):
            found = self._found(item['id'], info)
            state = ('scanning' if self.wanted[:1] == [item['id']] else 'waiting' if item['id'] in self.wanted
                     else found['state'] if found else 'not_scanned')
            result['ad_breaks'] = {'state': state, 'at': [b['at'] for b in found['breaks']] if found else [],
                                   'slugs': bool(found) and any(b.get('kind') == 'slug' for b in found['breaks']),
                                   'reason': found.get('reason') if found else None,
                                   'scanned': found.get('scanned') if found else None}
        return result

    @staticmethod
    def _found(item_id, info):
        found = info.get('breaks')
        return found if isinstance(found, dict) and found.get('version') == library_breaks.VERSION else None

    def _breaks_root(self, root_id):
        return any(r.id == root_id and r.ad_breaks for r in self.config.roots)

    def listing(self, force=False):
        with self.lock:
            self._refresh_locked(force)
            return {'source_id': LIBRARY_SOURCE_ID, 'guide': {'available': True, 'kind': 'library'},
                    'channels': [], 'stale': False, 'scanned_at': self.scanned_at, 'roots': list(self.roots),
                    'items': [self._public(i) for i in self.items.values()]}

    def item(self, channel_id):
        with self.lock:
            self._refresh_locked()
            item = self.items.get(channel_id)
            return self._public(item) if item else None

    def target(self, body):
        """Validate a playout target: listed, and not known to be unplayable."""
        target = library_target(body)
        resolve(self.config, target['channel_id'])
        item = self.item(target['channel_id'])
        if item is None:
            raise ChannelNotFoundError('Library file is no longer listed')
        if item.get('playable') is False:
            raise ConfigError(f"This file cannot play on master: {item.get('reason') or 'unsupported'}")
        length = item.get('duration')
        if isinstance(length, (int, float)) and length > 0:
            if target.get('start', 0) > length - PART_LEAST:
                raise ConfigError(f'The start is past the end of the file ({int(length // 60)}:{int(length % 60):02d})')
            if target.get('end') is not None and target['end'] >= length - .5:
                del target['end']   # to its end: the file's own end
        if 'ad_breaks' in target:
            if not self._breaks_root(item['root']):
                raise ConfigError('Ad breaks are only for shows from a folder set up for them, not recordings')
            if (item.get('ad_breaks') or {}).get('state') != 'ok':
                raise ConfigError('Scan this file for ad breaks first: none are known yet')
        return target

    def scan_breaks(self, channel_id):
        """Scan this file for ad breaks (again, if it was): the operator asked. Returns its item."""
        target = library_target({'source_id': LIBRARY_SOURCE_ID, 'channel_id': channel_id})
        item = self.item(target['channel_id'])
        if item is None:
            raise ChannelNotFoundError('Library file is no longer listed')
        if not self._breaks_root(item['root']):
            raise ConfigError('Ad breaks are only for shows from a folder set up for them, not recordings')
        if item.get('playable') is False:
            raise ConfigError(f"This file cannot play on master: {item.get('reason') or 'unsupported'}")
        with self.lock:
            if item['id'] not in self.wanted:
                self.wanted.append(item['id'])
                self.lock.notify_all()
        return self.item(item['id'])

    def label(self, channel_id):
        item = self.item(channel_id) if self.config.enabled else None
        return (episode_label(item) or item['title']) if item else PurePosixPath(str(channel_id)).stem

    def _probe_loop(self):
        while True:
            with self.lock:
                if self.closed:
                    return
                self._refresh_locked()
                pending = next((i for i in self.items.values()
                                if (self.probes.get(i['id']) or {}).get('identity') != i['identity']), None)
                if pending is None:
                    self.lock.wait(timeout=SCAN_SECONDS)
                    continue
                root = next(r for r in self.config.roots if r.id == pending['root'])
                path = root.path / pending['path']
            info = self.prober(path)  # Never hold the lock during ffprobe.
            with self.lock:
                self.probes[pending['id']] = {**info, 'identity': pending['identity']}
                # Forget files that left the library so the cache stays bounded.
                self.probes = {k: v for k, v in self.probes.items() if k in self.items}
                self._save_cache_locked()

    def _break_pending_locked(self):
        """The next file asked to be scanned for ad breaks, once its probe says it plays;
        one gone or unplayable is let go."""
        keep, ready = [], None
        for item_id in self.wanted:
            item, info = self.items.get(item_id), self.probes.get(item_id) or {}
            probed = item is not None and info.get('identity') == item['identity']
            if item is None or (probed and not info.get('playable')):
                continue
            keep.append(item_id)
            if ready is None and probed:
                ready = item
        self.wanted = keep
        if ready is None:   # a cut tape's breaks are written down: read them unasked
            ready = next((i for i in self.items.values() if i.get('cuts') and self._breaks_root(i['root'])
                          and (info := self.probes.get(i['id']) or {}).get('identity') == i['identity']
                          and info.get('playable') and 'breaks' not in info), None)
        return ready

    def _break_loop(self):
        while True:
            with self.lock:
                if self.closed:
                    return
                self._refresh_locked()
                pending = self._break_pending_locked()
                if pending is None:
                    self.lock.wait(timeout=SCAN_SECONDS)
                    continue
                root = next(r for r in self.config.roots if r.id == pending['root'])
                path, duration = root.path / pending['path'], self.probes[pending['id']].get('duration')
            started = time.monotonic()
            found = self.detector(path, duration)  # Minutes of ffmpeg at worst: never under the lock.
            logging.getLogger(__name__).info('Ad breaks in %s: %s %s (%.0f s)', pending['id'], found['state'],
                                             [round(b['at'], 1) for b in found['breaks']], time.monotonic() - started)
            with self.lock:
                info = self.probes.get(pending['id'])
                if info is not None and info.get('identity') == pending['identity']:
                    info['breaks'] = {**found, 'scanned': round(time.time())}
                    self._save_cache_locked()
                if pending['id'] in self.wanted:
                    self.wanted.remove(pending['id'])

    def close(self):
        with self.lock:
            self.closed = True
            self.lock.notify_all()
        if self.thread:
            self.thread.join(timeout=PROBE_TIMEOUT + 2)
        if self.break_thread:
            self.break_thread.join(timeout=2)


class Frames:
    """Stills from library files, for the Sources page: a thumbnail for each file, the frames
    under the scrub bar and the Part picker's from and to. One ffmpeg seek per still, two at a
    time at low priority, each kept on disk (state/library-frames) while its file is unchanged."""
    WIDTHS = (160, 320, 480, 640)
    RUNNING = 2
    KEEP = 30000          # stills on disk; the oldest go past this
    TIMEOUT = 20

    def __init__(self, config, folder, *, runner=subprocess.run):
        self.config, self.folder, self.runner = config, Path(folder), runner
        self.slots = threading.BoundedSemaphore(self.RUNNING)
        self.written = 0

    def still(self, channel_id, seconds, width=320):
        """JPEG bytes: the frame at whole second seconds of the file (or its last, if past the end)."""
        if isinstance(seconds, bool) or not isinstance(seconds, (int, float)) or not 0 <= seconds <= PART_MOST:
            raise ConfigError('t must be seconds into the file')
        if width not in self.WIDTHS:
            raise ConfigError('w must be one of ' + ', '.join(map(str, self.WIDTHS)))
        path = resolve(self.config, channel_id)
        stat = path.stat()
        key = hashlib.sha1(f'{channel_id}\0{stat.st_size}:{stat.st_mtime_ns}'.encode()).hexdigest()[:24]
        second = int(seconds)
        out = self.folder / key[:2] / f'{key}-{second}-{width}.jpg'
        try:
            return out.read_bytes()
        except OSError:
            pass
        if not self.slots.acquire(timeout=self.TIMEOUT):
            raise ConfigError('Busy making stills: try again')
        try:
            out.parent.mkdir(parents=True, exist_ok=True)
            part = out.with_suffix('.part')
            # At the second asked; just past the last picture, a few seconds back; past the end, near it.
            for seek in (['-ss', str(second)], ['-ss', str(max(0, second - 3))], ['-sseof', '-5']):
                command = ['nice', '-n', '15', 'ffmpeg', '-nostdin', '-hide_banner', '-loglevel', 'error',
                           *seek, '-i', str(path), '-map', '0:v:0', '-frames:v', '1',
                           '-vf', f'scale={width}:-2', '-q:v', '5', '-f', 'image2', '-c:v', 'mjpeg', '-y', str(part)]
                result = self.runner(command, capture_output=True, timeout=self.TIMEOUT)
                if result.returncode == 0 and part.exists() and part.stat().st_size > 0:
                    break
            else:
                part.unlink(missing_ok=True)
                raise ChannelNotFoundError('No picture at that time')
            os.replace(part, out)
        except subprocess.TimeoutExpired as exc:
            raise ChannelNotFoundError('The still took too long') from exc
        finally:
            self.slots.release()
        self.written += 1
        if self.written % 500 == 0:
            threading.Thread(target=self._prune, name='library-frames-prune', daemon=True).start()
        return out.read_bytes()

    def _prune(self):
        try:
            stills = sorted(self.folder.glob('*/*.jpg'), key=lambda p: p.stat().st_mtime)
            for old in stills[:max(0, len(stills) - self.KEEP)]:
                old.unlink(missing_ok=True)
        except OSError:
            logging.getLogger(__name__).warning('Could not prune library stills', exc_info=True)


class FileLease:
    """A library file for the master worker. Files are independent: many can be open."""
    lane = 'library'

    def __init__(self, config, target):
        self.target = library_target(target)
        path = resolve(config, self.target['channel_id'])
        stat = path.stat()
        self.generation = f'{stat.st_size}:{stat.st_mtime_ns}'
        self.uri = path.as_uri()
        self.path = path
        # A show's file (a root with ad breaks: Jellyfin's) can carry a dozen dubbed tracks,
        # Bulgarian first: with more than one, the decoder picks the English (FileInput).
        # TV-Thing's recordings play as they always have.
        root_id = self.target['channel_id'].split('/', 1)[0]
        self.audio_tracks = 1
        if any(r.id == root_id and r.ad_breaks for r in config.roots):
            try:
                self.audio_tracks = library_breaks.tracks(path)[2]
            except (OSError, ValueError, subprocess.TimeoutExpired):
                pass

    def tune(self):
        pass

    def check(self):
        # An open file keeps playing even if it is erased; nothing to re-verify.
        return self.uri

    def renew(self, *, force=False):
        pass

    def release(self):
        return True
