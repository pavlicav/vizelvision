"""The judges (the new detector): Jev reads the last half minute of what was said and
calls the newest piece an ad or the programme; Claude Haiku looks at the picture where the
detector is unsure.

Reading (``llm_judge``). Each chunk Whisper finishes (with words) goes to the reader with
the last CONTEXT seconds of transcript, the newest piece on its own, and what is on (an MLB
or NFL game, or the programme's title). The answer, P(ad), becomes ``llm_judge`` (its logit)
for the chunk's seconds. It is late evidence, like the words: seconds not yet frozen are
scored again when it arrives, and the detector waits for it at most detector.TEXT_HOLD.
Calls run on their own threads.

The reader is Jev, TypeSafe's decision model, since 2026-11-16: it answers a yes/no question
with a probability in about 0.15 s, for $0.042 a million input tokens (Claude Haiku 5.5 at
medium effort, the reader before: 1.3 s typical, 2.8 s at p95, about four times the price).
Lab (lab.jev, the 14 labelled tapes): AUC 0.973 on the 1200 balanced chunks against Haiku's
0.978 (the difference is inside the noise), and the replays come out level. Live, in shadow
beside Haiku on 2026-11-15 (two NFL games and local news, 1022 pieces): level again, 0.810
against 0.811 on the seconds the detector knew for other reasons.

Jev's numbers run lower than Haiku's (a piece Haiku calls 50 it calls about 34), and the
model's weight for llm_judge was fitted on Haiku's. So Jev's answer is put on Haiku's scale
first: JEV_SCALE, the line that gives the detector the term its own fit with Jev as the
reader would (lab, 52,928 labelled seconds). Nothing after the judge knows who read.

Haiku still reads when Jev cannot: no TYPESAFE_API_KEY, ADMUTE_READER=haiku in the
detector's environment, a call that fails (that piece goes to Haiku at once), or JEV_REST
failures in a row (Haiku reads for a while, then Jev is tried again). To put Haiku back
without a restart, take TYPESAFE_API_KEY out of the keys file.

Haiku's prompt (lab.judge, 2026-10-07, 1200 balanced chunks): Haiku 5.5 at medium effort
AUC 0.978, low 0.965, no thinking 0.962; Luna (gpt-6-luna) 0.953-0.958.

Looking (``llm_picture``): where the detector is unsure of the newest second (its
per-second logit within UNSURE) or a black frame went by in the last AFTER_BLACK seconds
(not in a muted break that still looks like one),
Haiku gets the last three of the page's pictures (256x144, 2 s apart) and calls the
newest one an ad or the programme, at most once every PICTURE_EVERY seconds per input. A
new spot has no words for ~10 s after its black frame; its pictures are there at once.
On 32 frames from 2026-10-08 (TBS and NBC, labelled by eye) it got 26 of the 27 clear
ones right at low effort (medium no better): $0.00012 a call, 1.3 s typical, 2.4 s at p90.
The traces put the detector unsure in 5-24% of seconds: ~2-5 cents an hour. Jev was tried
here too and is behind: live on 2026-11-15 (1233 questions) 0.802 against Haiku's 0.860 on
the seconds the detector knew otherwise, missing ads made of the game's own footage. So
Haiku keeps the pictures.

Not every chunk is sent. Once the detector has the chunk's own words, a chunk whose
seconds it is already sure of without the judge (every second's logit at least SURE, one
way) is skipped: its seconds count as no evidence (the weights' mean, so the answer before
is not carried over them). On the 10/18-10/20 traces the judge never turned such a second
(0 of 18,844, 74% of the judged seconds); between 3 and 4 it turned 6 of 3,075.

The judges run only when admute.json's ``judge`` is on, the running model has llm_judge
(the new one), and Haiku's key is found: ANTHROPIC_API_KEY in the environment, else in the
keys file (continuity's). Spending, both judges together, stops for the day at
``judge_budget`` dollars. No key is ever logged.

The log (admute-judge-shadow.jsonl, beside the ledger; lab.shadow reads it). One line for
each piece Jev reads: its answer as Jev gave it, the words, and the input and wall times of
the seconds, so the lines join admute-trace.jsonl. And Jev in shadow on the pictures: every
picture question Haiku has answered is also put to Jev, on Jev's own threads and after
Haiku's answer has gone to the detector. That answer decides nothing: both are written
down, to see whether the gap on pictures holds on other programmes. The shadow has its own
budget (JEV_BUDGET a day) and stops for a while after a run of failures; ADMUTE_JEV_SHADOW=0
in the detector's environment turns it off.
"""
from __future__ import annotations

import base64
import collections
import datetime as dt
import http.client
import json
import logging
import math
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

log = logging.getLogger("admute.judge")

FEATURE = "llm_judge"
MODEL = "claude-haiku-5-5"
EFFORT = "medium"
PRICE = (0.10, 0.50)        # $ per million tokens (input, output), Anthropic's list price
URL = "https://api.anthropic.com/v1/messages"
CONTEXT = 32.0              # seconds of transcript the judge sees
MAX_TOKENS = 2000           # thinking and the answer
TIMEOUT = 20.0
STALE = 15.0                # a chunk queued this long ago is skipped: its seconds have frozen
BACKLOG = 12                # chunks waiting at most (older ones are dropped)
THREADS = 3
SYSTEM = ("You watch a live US TV channel through its speech transcript (automatic, so expect errors). "
          "Decide whether the newest piece of speech belongs to an advertisement - a commercial, a promo for "
          "another show or the network, a station or news promo, a political ad - or to the programme itself "
          "(including its hosts, commentators, players and in-show segments). A sponsor mention or promo read "
          "by the programme's own commentators or host while the programme carries on (\"this drive brought to "
          "you by...\", \"presented by...\", \"stick around for...\") counts as the programme. "
          "Reply with only an integer from 0 to 100, where 0 means the newest piece is certainly the programme "
          "and 100 means it is certainly an advertisement.")
SURE = 4.0                  # a chunk the detector is this sure of without the judge is not sent
WAIT_WORDS = 3.0            # ... judged once the detector has its words, or after this long anyway
PICTURE = "llm_picture"
PICTURE_EFFORT = "low"
PICTURE_EVERY = 2           # seconds between asks, per input
UNSURE = 2.2                # |per-second logit| below this: unsure (P(ad) 0.1-0.9)
AFTER_BLACK = 10.0          # ... or this soon after a black frame (a new spot, not yet heard)
PICTURE_SYSTEM = ("You watch a live US TV channel through a few low-resolution frames, oldest first. Decide "
                  "whether the newest frame belongs to an advertisement - a commercial, a promo for another show "
                  "or the network, a station or news promo, a political ad - or to the programme itself (its live "
                  "action, studio, hosts, replays, in-show graphics and segments). A split screen that still shows "
                  "the programme, a sponsor's logo or \"presented by\" graphic over the programme's own pictures, and "
                  "a news tease from the programme's own anchors count as the programme. Reply with only an integer "
                  "from 0 to 100, where 0 means the newest frame is certainly the programme and 100 means it is "
                  "certainly an advertisement.")
JEV = "jev-1.14.0"
JEV_URL = "https://api.typesafe.ai/v1/systemone"
JEV_KEY = "TYPESAFE_API_KEY"
JEV_PRICE = 0.042           # $ per million input tokens (output is free), TypeSafe's list price
JEV_TIMEOUT = 3.0           # reading: past this the piece goes to Haiku (Jev's slowest live answer: 0.44 s)
JEV_SCALE = (1.36, 0.92)    # Jev's logit on Haiku's scale: 1.36 x + 0.92 (the module's notes)
JEV_PIC_SCALE = (1.10, -0.09)   # Jev picture logit on Haiku's scale (33,460 live pairs, corr 0.868)
JEV_PIC_BAND = (0.10, 0.90)     # Jev picture answers outside this band decide; inside escalates to Haiku
PICTURE_CASCADE = "ADMUTE_PICTURE_CASCADE"  # "0": Haiku-only pictures (legacy)
JEV_REST = (3, 300.0)       # this many failed reads in a row: Haiku reads for this many seconds
READER = "ADMUTE_READER"    # in the environment, "haiku": Haiku reads, as before 2026-11-16
JEV_SHADOW_TIMEOUT = 6.0    # the shadow on pictures:
JEV_BUDGET = 0.50           # dollars a day, its own (never the judges')
JEV_THREADS = 2
JEV_BACKLOG = 24            # questions waiting at most (older ones are dropped: it only compares)
JEV_PAUSE = (10, 900.0)     # this many failures in a row: no calls for this many seconds
JEV_LOG_BYTES = 20_000_000  # admute-judge-shadow.jsonl rolls over to .1 past this
JEV_SIZE = (498, 280)       # Jev takes no picture side under 280 px: the page's 256x144, scaled up
JEV_AD = ("It belongs to an advertisement: a commercial, a promo for another show or the network, a station or "
          "news promo, or a political ad.")
JEV_SHOW = ("It belongs to the programme itself, including its hosts, commentators, players and in-show segments. "
            "A sponsor mention or promo read by the programme's own commentators or host while the programme "
            "carries on (\"this drive brought to you by...\", \"presented by...\", \"stick around for...\") counts "
            "as the programme.")
JEV_PICTURE_SHOW = ("It belongs to the programme itself: its live action, studio, hosts, replays, in-show graphics "
                    "and segments. A split screen that still shows the programme, a sponsor's logo or \"presented "
                    "by\" graphic over the programme's own pictures, and a news tease from the programme's own "
                    "anchors count as the programme.")
SHOWS = {"mlb": "a live Major League Baseball game broadcast", "nfl": "a live NFL football broadcast",
         "nba": "a live NBA basketball broadcast", "wnba": "a live WNBA basketball broadcast",
         "nhl": "a live NHL hockey broadcast", "nwsl": "a live NWSL soccer broadcast",
         "ncaaf": "a live college football broadcast"}


def show(game: dict | None, title: str | None) -> str:
    """What is on, as the prompt says it (the lab's wording for its sports)."""
    league = (game or {}).get("league")
    if league in SHOWS:
        return SHOWS[league]
    return f"the TV programme {title}" if title else "a US TV channel"


def prompt(chunks: list, i: int, what: str) -> str:
    """The user message for chunk i of [(t0, t1, words)]: the chunks of the last CONTEXT
    seconds, oldest first, times relative to the newest's end (lab.judge.prompt)."""
    t_end = chunks[i][1]
    lines = []
    for t0, t1, words in chunks:
        if t1 <= t_end - CONTEXT or t0 > chunks[i][0]:
            continue
        text = " ".join(w[2] for w in words).strip() or "(no speech)"
        mark = ">>> NEWEST: " if t0 == chunks[i][0] else ""
        lines.append(f"[{t0 - t_end:+.0f}s] {mark}{text}")
    return f"Programme: {what}.\nTranscript, oldest first:\n" + "\n".join(lines)


def picture_content(jpegs: list, what: str) -> list:
    """The user message for pictures (JPEG bytes, oldest first, PICTURE_EVERY s apart)."""
    blocks = [{"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                           "data": base64.b64encode(j).decode()}} for j in jpegs]
    return blocks + [{"type": "text", "text": f"Programme: {what}.\nFrames {PICTURE_EVERY} s apart, oldest first; "
                                              "the last is now."}]


def jev_text(chunks: list, i: int, what: str) -> dict:
    """Jev's request for chunk i: the CONTEXT seconds prompt() gives Haiku, as a state with
    the newest piece on its own (the lab's wording: lab.jev, 'struct')."""
    t_end = chunks[i][1]
    earlier = [f"[{t0 - t_end:+.0f}s] " + (" ".join(w[2] for w in words).strip() or "(no speech)")
               for t0, t1, words in chunks if t1 > t_end - CONTEXT and t0 < chunks[i][0]]
    return {"model": JEV,
            "state": {"programme": what, "earlier_speech": earlier,
                      "newest_speech": " ".join(w[2] for w in chunks[i][2]).strip()},
            "questions": {"ad": {"type": "noul", "criteria": {"true": JEV_AD, "false": JEV_SHOW},
                                 "instructions": "This is the automatic speech transcript of a live US TV channel. "
                                                 "Does `newest_speech` belong to an advertisement?"}}}


def jev_pictures(jpegs: list, what: str) -> dict:
    """Jev's request for pictures (JPEG bytes, oldest first; the last is the one judged),
    each scaled up to JEV_SIZE."""
    import io
    from PIL import Image
    refs, assets = [], {}
    for k, jpeg in enumerate(jpegs):
        buf = io.BytesIO()
        Image.open(io.BytesIO(jpeg)).convert("RGB").resize(JEV_SIZE, Image.BICUBIC).save(buf, "JPEG", quality=85)
        refs.append(f"<<frame {k}>>")
        assets[refs[-1]] = {"type": "image", "format": "jpeg", "data_base64": base64.b64encode(buf.getvalue()).decode()}
    if len(refs) == 1:
        state = {"programme": what, "frame": refs[0]}
        ask = "This is one low-resolution frame from a live US TV channel. Does the frame belong to an advertisement?"
    else:
        state = {"programme": what, "earlier_frames": refs[:-1], "newest_frame": refs[-1]}
        ask = (f"These are low-resolution frames from a live US TV channel, {PICTURE_EVERY} seconds apart, oldest "
               "first. Does `newest_frame` belong to an advertisement?")
    return {"model": JEV, "state": state, "assets": assets,
            "questions": {"ad": {"type": "noul", "instructions": ask,
                                 "criteria": {"true": JEV_AD, "false": JEV_PICTURE_SHOW}}}}


def parse(text: str) -> float:
    """P(ad) from the answer: its last number (a model that explains first ends with it)."""
    found = re.findall(r"\d+(?:\.\d+)?", text or "")
    return min(100.0, max(0.0, float(found[-1]))) / 100 if found else math.nan


def logit(p: float) -> float:
    p = min(0.99, max(0.01, p))
    return math.log(p / (1 - p))


def on_haikus_scale(p: float) -> float:
    """Jev's P(ad) as the P(ad) Haiku would have given (JEV_SCALE), for the model's weight."""
    return 1 / (1 + math.exp(-(JEV_SCALE[0] * logit(p) + JEV_SCALE[1])))


def pic_on_haikus_scale(p: float) -> float:
    """Jev's picture P(ad) calibrated onto Haiku's picture logit scale (JEV_PIC_SCALE)."""
    return 1 / (1 + math.exp(-(JEV_PIC_SCALE[0] * logit(p) + JEV_PIC_SCALE[1])))


class _HttpsPool:
    """Thread-local persistent HTTPS keep-alive connections (avoids TLS handshake per call)."""

    def __init__(self):
        self._local = threading.local()

    def post_json(self, url: str, data: bytes, headers: dict, timeout: float) -> dict:
        parsed = urllib.parse.urlsplit(url)
        host, port = parsed.hostname, parsed.port
        path = parsed.path + (f"?{parsed.query}" if parsed.query else "")
        key = (parsed.scheme, host, port)
        conns = getattr(self._local, "conns", None)
        if conns is None:
            conns = self._local.conns = {}
        hdrs = {"Connection": "keep-alive", **headers}
        for attempt in range(2):
            conn = conns.get(key)
            reused = conn is not None
            if conn is None:
                cls = http.client.HTTPSConnection if parsed.scheme == "https" else http.client.HTTPConnection
                conn = cls(host, port, timeout=timeout)
                conns[key] = conn
            else:
                conn.timeout = timeout
                if conn.sock is not None:
                    conn.sock.settimeout(timeout)
            try:
                conn.request("POST", path, body=data, headers=hdrs)
                resp = conn.getresponse()
                raw = resp.read()
                if resp.status >= 400:
                    if resp.will_close:
                        conn.close()
                        conns.pop(key, None)
                    raise RuntimeError(f"HTTP {resp.status}: {raw[:200]!r}")
                if resp.will_close:
                    conn.close()
                    conns.pop(key, None)
                return json.loads(raw)
            except (http.client.HTTPException, OSError):
                try:
                    conn.close()
                except Exception:
                    pass
                conns.pop(key, None)
                if not reused or attempt == 1:
                    raise
        raise RuntimeError("unreachable")


_POOL = _HttpsPool()


def read_key(keys_file=None, name: str = "ANTHROPIC_API_KEY") -> str | None:
    key = os.environ.get(name)
    if not key and keys_file:
        try:
            for line in Path(keys_file).read_text().splitlines():
                k, _, value = line.strip().removeprefix("export ").partition("=")
                if k.strip() == name:
                    key = value.strip().strip("\"'")
        except OSError:
            key = None
    return key or None


class Judge:
    """The calls, for every input: a queue, THREADS workers, the day's spend (kept in
    ``ledger`` across restarts) and the page's numbers. Jev reads (``shadow_opener`` is its
    connection), Haiku looks and reads when Jev cannot (``opener``)."""

    def __init__(self, keys_file=None, ledger=None, opener=urllib.request.urlopen,
                 shadow_opener=urllib.request.urlopen):
        self.keys_file, self.ledger, self.opener = keys_file, Path(ledger) if ledger else None, opener
        # Jev the reader (and stage-1 picture cascade): today's calls and spend, and its health
        self.jev_calls, self.jev_pic_calls, self.jev_usd = 0, 0, 0.0
        self.jev_failed = self.jev_streak = 0
        self.jev_until = 0.0                 # Haiku reads until this (time.monotonic), after a run of failures
        self.jev_error = None
        # Jev in shadow on the pictures: its own queue, threads, budget and log (the module's notes)
        self.shadow_opener = shadow_opener
        self.shadow_log = self.ledger.with_name("admute-judge-shadow.jsonl") if self.ledger else None
        self.shadow_cond = threading.Condition()
        self.shadow_file = threading.Lock()
        self.shadow_jobs: collections.deque = collections.deque()
        self.shadow_started = False
        self.shadow_day, self.shadow_usd = self._today(), 0.0
        self.shadow_calls = self.shadow_failed = self.shadow_dropped = self.shadow_streak = 0
        self.shadow_until = 0.0              # no calls before this (time.monotonic), after a run of failures
        self.shadow_error = None
        self.stopping = None
        self.cond = threading.Condition()
        self.jobs: collections.deque = collections.deque()
        self.took_read = collections.deque(maxlen=200)      # seconds a piece of transcript took (whoever read)
        self.took_look = collections.deque(maxlen=200)      # ... and a picture
        self.error = None
        self.dropped = self.failed = 0
        self.budget: float | None = None
        self.day, self.usd, self.calls, self.pictures, self.skipped = self._today(), 0.0, 0, 0, 0
        if self.ledger and self.ledger.exists():
            try:
                d = json.loads(self.ledger.read_text())
                if d.get("day") == self.day:
                    self.usd, self.calls = float(d.get("usd", 0.0)), int(d.get("calls", 0))
                    self.pictures = int(d.get("pictures", 0))
                    self.skipped = int(d.get("skipped", 0))
                    self.jev_calls, self.jev_usd = int(d.get("jev_calls", 0)), float(d.get("jev_usd", 0.0))
                    self.jev_pic_calls = int(d.get("jev_pic_calls", 0))
            except (OSError, ValueError):
                pass

    @staticmethod
    def _today() -> str:
        return dt.date.today().isoformat()

    def _roll(self):
        if self._today() != self.day:
            self.day, self.usd, self.calls, self.pictures, self.skipped = self._today(), 0.0, 0, 0, 0
            self.jev_calls, self.jev_pic_calls, self.jev_usd = 0, 0, 0.0

    def _keep(self):
        """The day's spend to the ledger (it survives a restart)."""
        if not self.ledger:
            return
        with self.cond:
            d = {"day": self.day, "usd": round(self.usd, 6), "calls": self.calls, "pictures": self.pictures,
                 "skipped": self.skipped, "jev_calls": self.jev_calls, "jev_pic_calls": self.jev_pic_calls,
                 "jev_usd": round(self.jev_usd, 6)}
        try:
            tmp = self.ledger.with_name("." + self.ledger.name + ".tmp")
            tmp.write_text(json.dumps(d))
            os.replace(tmp, self.ledger)
        except OSError as exc:
            log.warning("cannot keep the judge's spend: %s", exc)

    def set_budget(self, budget: float | None):
        """Daily spend cap enforced inside the judge itself (defense in depth beside housekeeping)."""
        with self.cond:
            self.budget = None if budget is None else float(budget)

    def _over_budget(self) -> bool:
        with self.cond:
            self._roll()
            return self.budget is not None and self.usd >= self.budget

    def why_not(self, budget: float) -> str | None:
        """Why no call can be made now (None: they can)."""
        with self.cond:
            self._roll()
            if self.usd >= budget:
                return f"today's budget (${budget:.2f}) is spent"
        if read_key(self.keys_file) is None:
            return "no ANTHROPIC_API_KEY (environment or keys file)"
        return None

    def reader_why(self) -> str | None:
        """Why Haiku reads the transcript now and not Jev (None: Jev reads)."""
        if os.environ.get(READER, "").strip().lower() == "haiku":
            return f"{READER}=haiku in the detector's environment"
        if read_key(self.keys_file, JEV_KEY) is None:
            return f"no {JEV_KEY} (environment or keys file)"
        with self.cond:
            left, error = self.jev_until - time.monotonic(), self.jev_error
        if left > 0:
            return f"Jev failed {JEV_REST[0]} times in a row ({error}); it is tried again in {math.ceil(left / 60)} min"
        return None

    def reader(self) -> str:
        """Who reads now, for the badge."""
        return "Haiku" if self.reader_why() else "Jev"

    def picture_cascade_why(self) -> str | None:
        """Why pictures go straight to Haiku without trying Jev first (None: Jev->Haiku cascade)."""
        if os.environ.get(PICTURE_CASCADE, "").strip().lower() in ("0", "false", "off", "haiku"):
            return f"{PICTURE_CASCADE}=0 in the detector's environment"
        return self.reader_why()

    def submit(self, done, chunks: list, i: int, what: str):
        """Judge chunk i of ``chunks`` (a copy); ``done(p)`` gets P(ad), or NaN on failure.
        Jev reads it if it can (run), else Haiku, with the prompt made here."""
        self._queue(done, SYSTEM, prompt(chunks, i, what), EFFORT, ("text", chunks, i, what))

    def skip(self):
        """A chunk not sent: the detector was sure without it (SURE)."""
        with self.cond:
            self._roll()
            self.skipped += 1

    def submit_picture(self, done, jpegs: list, what: str):
        """Judge the newest of these pictures (JPEG bytes, oldest first)."""
        self._queue(done, PICTURE_SYSTEM, picture_content(jpegs, what), PICTURE_EFFORT, ("picture", jpegs, what))

    def _queue(self, done, system, content, effort, asked=None):
        """``asked``: the question as it came, ("text", chunks, i, what) or ("picture", jpegs,
        what), for Jev (who takes it in its own form)."""
        with self.cond:
            self._roll()
            if self.budget is not None and self.usd >= self.budget:
                over = True
            else:
                over = False
                self.jobs.append((time.monotonic(), done, system, content, effort, asked))
                while len(self.jobs) > BACKLOG:
                    self.jobs.popleft()[1](math.nan)
                    self.dropped += 1
                self.cond.notify()
        if over:
            done(math.nan)

    def run(self, stopping: threading.Event):
        self.stopping = stopping
        while not stopping.is_set():
            with self.cond:
                if not self.jobs:
                    self.cond.wait(1)
                    continue
                queued, done, system, content, effort, *asked = self.jobs.popleft()
            asked = asked[0] if asked else None
            kind, meta = asked[0] if asked else None, getattr(done, "meta", None)
            p, took, row, haiku = math.nan, math.nan, None, False
            try:
                if time.monotonic() - queued > STALE:
                    with self.cond:
                        self.dropped += 1
                elif self._over_budget():
                    pass
                else:
                    began = time.monotonic()
                    if kind == "text" and self.reader_why() is None:
                        p, row = self._read(asked, meta)
                    elif kind == "picture" and self.picture_cascade_why() is None:
                        p, row = self._look_jev(asked, meta)
                    if math.isnan(p):                 # uncertain picture cascade, or Jev cannot answer
                        haiku = True
                        p = self.ask(content, system, effort)
                    took = time.monotonic() - began
            except Exception as exc:          # a failed call costs the evidence, nothing else
                with self.cond:
                    self.failed += 1
                    self.error = f"{type(exc).__name__}: {exc}"[:300]
                log.warning("judge call failed: %s", self.error)
            finally:
                done(p)
            # after the answer has gone: the log, and (if explicitly enabled) shadow on pictures
            if row is not None:
                if haiku and not math.isnan(p):
                    row.update(haiku=round(p, 4), haiku_ms=round(1000 * took))
                self._shadow_write(row)
            if haiku and kind == "picture" and row is None and not math.isnan(p):
                self._shadow(asked, meta, p, took)

    # Jev the reader -----------------------------------------------------------------
    def _read(self, asked, meta) -> tuple:
        """(Jev's P(ad) for a piece of transcript, on Haiku's scale; its line for the log).
        NaN when the call failed: the caller asks Haiku. Never raises."""
        _, chunks, i, what = asked
        row = {"at": round(time.time(), 1), "kind": "text", **(meta or {}), "what": what, "decides": True}
        try:
            row["text"] = " ".join(w[2] for w in chunks[i][2]).strip()[:300]
            raw, tokens, took = self.ask_jev(jev_text(chunks, i, what), timeout=JEV_TIMEOUT)
            if not 0.0 <= raw <= 1.0:
                raise ValueError(f"not a probability: {raw!r}")
        except Exception as exc:
            row["error"] = f"{type(exc).__name__}: {exc}"[:300]
            with self.cond:
                self.jev_failed += 1
                self.jev_streak += 1
                self.jev_error = row["error"]
                rest = self.jev_streak >= JEV_REST[0]
                if rest:
                    self.jev_until, self.jev_streak = time.monotonic() + JEV_REST[1], 0
            log.warning("Jev could not read a piece (Haiku reads it%s): %s",
                        f", and the next {JEV_REST[1]:.0f} s" if rest else "", row["error"])
            return math.nan, row
        usd = tokens * JEV_PRICE / 1e6
        with self.cond:
            self._roll()
            self.usd += usd
            self.calls += 1
            self.jev_calls += 1
            self.jev_usd += usd
            self.took_read.append(took)
            self.jev_streak, self.jev_error = 0, None
        self._keep()
        row.update(jev=round(raw, 4), jev_ms=round(1000 * took), tokens=tokens)
        return on_haikus_scale(raw), row

    def _look_jev(self, asked, meta) -> tuple:
        """Stage 1 of the picture cascade: ask Jev first (~180 ms). Accept calibrated P(ad)
        outside JEV_PIC_BAND (54% of calls, 98.4% agreement with Haiku); return NaN inside
        the band or on failure so the caller escalates to Haiku. Never raises."""
        _, jpegs, what = asked
        row = {"at": round(time.time(), 1), "kind": "picture", **(meta or {}), "what": what,
               "n": len(jpegs), "cascade": True}
        try:
            raw, tokens, took = self.ask_jev(jev_pictures(jpegs, what), images=True, timeout=JEV_TIMEOUT)
            if not 0.0 <= raw <= 1.0:
                raise ValueError(f"not a probability: {raw!r}")
        except Exception as exc:
            row["error"] = f"{type(exc).__name__}: {exc}"[:300]
            with self.cond:
                self.jev_failed += 1
                self.jev_streak += 1
                self.jev_error = row["error"]
                rest = self.jev_streak >= JEV_REST[0]
                if rest:
                    self.jev_until, self.jev_streak = time.monotonic() + JEV_REST[1], 0
            log.warning("Jev could not look at a picture (Haiku looks%s): %s",
                        f", and the next {JEV_REST[1]:.0f} s" if rest else "", row["error"])
            return math.nan, row
        usd = tokens * JEV_PRICE / 1e6
        decided = raw <= JEV_PIC_BAND[0] or raw >= JEV_PIC_BAND[1]
        with self.cond:
            self._roll()
            self.usd += usd
            self.jev_usd += usd
            self.jev_streak, self.jev_error = 0, None
            if decided:
                self.calls += 1
                self.pictures += 1
                self.jev_pic_calls += 1
                self.took_look.append(took)
        self._keep()
        row.update(jev=round(raw, 4), jev_ms=round(1000 * took), tokens=tokens, decides=decided)
        return (pic_on_haikus_scale(raw) if decided else math.nan), row

    # Jev in shadow on the pictures -----------------------------------------------------
    def _shadow(self, job, meta, haiku: float, took: float):
        """Queue for Jev a picture question Haiku has just answered (opt-in via
        ADMUTE_JEV_SHADOW=1 when the cascade is disabled). Nothing here may cost the
        judges anything: it never raises, never waits, and Jev's answer is only written down."""
        try:
            if self.shadow_log is None or os.environ.get("ADMUTE_JEV_SHADOW") != "1" \
                    or read_key(self.keys_file, JEV_KEY) is None:
                return
            with self.shadow_cond:
                if self._today() != self.shadow_day:
                    self.shadow_day, self.shadow_usd = self._today(), 0.0
                if self.shadow_usd >= JEV_BUDGET or time.monotonic() < self.shadow_until:
                    return
                self.shadow_jobs.append((time.time(), job, meta, haiku, took))
                while len(self.shadow_jobs) > JEV_BACKLOG:
                    self.shadow_jobs.popleft()
                    self.shadow_dropped += 1
                if not self.shadow_started:
                    self.shadow_started = True
                    for _ in range(JEV_THREADS):
                        threading.Thread(target=self._shadow_run, daemon=True, name="jev-shadow").start()
                self.shadow_cond.notify()
        except Exception as exc:
            log.warning("cannot queue the shadow judge: %s", exc)

    def _shadow_run(self):
        while not (self.stopping is not None and self.stopping.is_set()):
            with self.shadow_cond:
                if not self.shadow_jobs:
                    self.shadow_cond.wait(1)
                    continue
                at, job, meta, haiku, haiku_took = self.shadow_jobs.popleft()
            row = {"at": round(at, 1), "kind": job[0]}      # at: when Haiku answered; meta has the seconds asked about
            try:
                row.update({**(meta or {}), "what": job[-1], "haiku": round(haiku, 4),
                            "haiku_ms": round(1000 * haiku_took)})
                if job[0] == "text":
                    _, chunks, i, what = job
                    row["text"] = " ".join(w[2] for w in chunks[i][2]).strip()[:300]
                    body, images = jev_text(chunks, i, what), False
                else:
                    _, jpegs, what = job
                    row["n"] = len(jpegs)
                    body, images = jev_pictures(jpegs, what), True
                p, tokens, took = self.ask_jev(body, images, JEV_SHADOW_TIMEOUT)
                row.update(jev=round(p, 4), jev_ms=round(1000 * took), tokens=tokens)
                with self.shadow_cond:
                    self.shadow_calls += 1
                    self.shadow_streak, self.shadow_error = 0, None
                    self.shadow_usd += tokens * JEV_PRICE / 1e6
            except Exception as exc:              # a failed call costs a line of the comparison, nothing else
                row["error"] = f"{type(exc).__name__}: {exc}"[:300]
                with self.shadow_cond:
                    self.shadow_failed += 1
                    self.shadow_streak += 1
                    self.shadow_error = row["error"]
                    if self.shadow_streak >= JEV_PAUSE[0]:
                        self.shadow_until, self.shadow_streak = time.monotonic() + JEV_PAUSE[1], 0
                        log.warning("the shadow judge rests for %d s: %s", JEV_PAUSE[1], row["error"])
            self._shadow_write(row)

    def ask_jev(self, body: dict, images: bool = False, timeout: float = JEV_TIMEOUT) -> tuple:
        """(P(ad), input tokens, seconds) from Jev, as Jev gives it. Pictures are experimental
        there and need their header on every call that sends one."""
        key = read_key(self.keys_file, JEV_KEY)
        if key is None:
            raise RuntimeError("no key")
        headers = {"Content-Type": "application/json", "Authorization": "Bearer " + key}
        if images:
            headers["TypeSafe-Danger-Zone-Images"] = "true"
        data = json.dumps(body).encode()
        began = time.monotonic()
        if self.shadow_opener is urllib.request.urlopen:
            out = _POOL.post_json(JEV_URL, data, headers, timeout)
        else:
            req = urllib.request.Request(JEV_URL, data, headers)
            try:
                with self.shadow_opener(req, timeout=timeout) as r:
                    out = json.loads(r.read())
            except urllib.error.HTTPError as e:
                raise RuntimeError(f"HTTP {e.code}: {e.read()[:200]!r}") from None
        took = time.monotonic() - began
        return float(out["answers"]["ad"]["noul"]), int((out.get("usage") or {}).get("input_tokens", 0)), took

    def _shadow_write(self, row: dict):
        if self.shadow_log is None:
            return
        try:
            with self.shadow_file:
                if self.shadow_log.exists() and self.shadow_log.stat().st_size > JEV_LOG_BYTES:
                    os.replace(self.shadow_log, self.shadow_log.with_name(self.shadow_log.name[:-6] + ".1.jsonl"))
                with open(self.shadow_log, "a") as f:
                    f.write(json.dumps(row) + "\n")
        except Exception as exc:
            log.warning("cannot write the shadow judge's log: %s", exc)

    def ask(self, user, system: str = SYSTEM, effort: str = EFFORT) -> float:
        key = read_key(self.keys_file)
        if key is None:
            raise RuntimeError("no key")
        body = {"model": MODEL, "max_tokens": MAX_TOKENS, "system": system,
                "messages": [{"role": "user", "content": user}],
                "thinking": {"type": "adaptive"}, "output_config": {"effort": effort}}
        headers = {"Content-Type": "application/json", "x-api-key": key, "anthropic-version": "2023-06-01"}
        data = json.dumps(body).encode()
        began = time.monotonic()
        if self.opener is urllib.request.urlopen:
            out = _POOL.post_json(URL, data, headers, TIMEOUT)
        else:
            req = urllib.request.Request(URL, data, headers)
            try:
                with self.opener(req, timeout=TIMEOUT) as r:
                    out = json.loads(r.read())
            except urllib.error.HTTPError as e:
                raise RuntimeError(f"HTTP {e.code}: {e.read()[:200]!r}") from None
        took = time.monotonic() - began
        u = out.get("usage") or {}
        usd = (u.get("input_tokens", 0) * PRICE[0] + u.get("output_tokens", 0) * PRICE[1]) / 1e6
        text = "".join(b.get("text", "") for b in out.get("content") or [] if b.get("type") == "text")
        with self.cond:
            self._roll()
            self.usd += usd
            self.calls += 1
            self.pictures += system == PICTURE_SYSTEM
            (self.took_look if system == PICTURE_SYSTEM else self.took_read).append(took)
            self.error = None
        self._keep()
        return parse(text)

    def status(self, budget: float) -> dict:
        """The page's numbers. The first block is the day, both judges together (as before
        Jev); ``reads`` and ``looks`` are each job's own."""
        def ms(took, q):
            return round(1000 * took[int(q * (len(took) - 1))]) if took else None
        with self.cond:
            self._roll()
            read, look = sorted(self.took_read), sorted(self.took_look)
            both = sorted(read + look)
            out = {"model": MODEL, "effort": EFFORT, "calls_today": self.calls, "pictures_today": self.pictures,
                   "skipped_today": self.skipped, "usd_today": round(self.usd, 6),
                   "budget": budget, "queued": len(self.jobs), "dropped": self.dropped, "failed": self.failed,
                   "error": self.error, "ms_p50": ms(both, 0.5), "ms_p95": ms(both, 0.95),
                   "reads": {"calls_today": self.calls - self.pictures, "jev_calls_today": self.jev_calls,
                             "jev_usd_today": round(self.jev_usd, 6), "ms_p50": ms(read, 0.5), "ms_p95": ms(read, 0.95),
                             "jev_failed": self.jev_failed, "jev_error": self.jev_error},
                   "looks": {"by": "haiku" if self.picture_cascade_why() else "jev+haiku", "model": MODEL,
                             "effort": PICTURE_EFFORT, "calls_today": self.pictures,
                             "jev_calls_today": self.jev_pic_calls,
                             "ms_p50": ms(look, 0.5), "ms_p95": ms(look, 0.95)}}
        why = self.reader_why()
        out["reads"].update(by="haiku" if why else "jev", model=MODEL if why else JEV, why_haiku=why)
        out["why_not"] = self.why_not(budget)
        return out
