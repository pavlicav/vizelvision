"""One timeline of tune failures across VizelVision and TV Thing.

A failed tune leaves its pieces in four journals: VizelVision's web (what Up next and
feed recovery decided), its master (the input that failed and why), TV Thing's control
(the pool's choice of tuner) and TV Thing's feed (the tuner itself: lock or no lock).
This reads all four and prints them in order, folding TV Thing's retry storms (the
always-on keeper retunes a channel that will not lock every 5 s, for hours) into one
line each.

    python -m roku_stream.tune_log                 # the last 2 days
    python -m roku_stream.tune_log --since "-7 days"
    python -m roku_stream.tune_log --since today --all   # recoveries and locks too
    python -m roku_stream.tune_log --json

TV Thing's control buffers its output, so its journal times can be late; its lines are
marked "~".
"""

import argparse
import datetime as dt
import json
import re
import subprocess
import sys

# (unit, --user?, label, journalctl --grep): the grep keeps the read quick (TV Thing's
# control logs every HTTP request).
JOURNALS = (
    ("vizelvision-web", True, "web", None),
    ("vizelvision-master", True, "master", "^Master input failed"),
    ("tv-thing", False, "control", "^(Pool:|Always-on|A/V skew|Signal health)"),
    ("tv-thing-feed", False, "feed",
     r"^(Digital \(|dvb source|DVB source|TV stream safety|Roku capture exited)"),
)

# VizelVision web: what is a failure, and what is a recovery (shown with --all).
WEB_FAILURES = (
    "is blocked:", "could not take over", "was not ready by", "could not be ready in time",
    "Feed failed on air", "Feed failed again", "Passed over blocked entries",
    "The Roku no longer plays", "The Roku could not", "Held take left master",
    "The test card is on, but",
)
WEB_RECOVERIES = ("Feed recovery:", "Back on YouTube TV", "The Roku still plays", "Preparing ")

CONTROL_LINES = ("Pool:", "Always-on", "A/V skew:", "Signal health:")

ATTEMPT = re.compile(r"Digital \((?P<lane>[\w-]+), adapter (?P<adapter>\d+)\): (?P<name>.+?) @ (?P<hz>\d+) Hz")
LOCKED = re.compile(r"dvb source: DVB lock (?P<hz>\d+) ?Hz(?: in (?P<secs>[\d.]+) ?s)?")
SOURCE_FAILED = re.compile(r"dvb source: (?:DVB source failed: )?(?P<why>.+)")
EXITED = re.compile(r"DVB source \((?P<lane>[\w-]+)\) exited with code (?P<code>-?\d+)")

# An attempt with no failure this long after it locked (before TV Thing logged locks).
LOCK_INFERRED_AFTER = 8.0
# Attempts at one channel closer together than this are one storm.
STORM_GAP = 60.0
# A safety trip this soon after a lock: the lock gave no picture.
TRIP_AFTER_LOCK = 30.0


def read_journal(unit, user, since, until, grep=None):
    cmd = ["journalctl", "-q", "--no-pager", "-o", "short-unix", "-u", unit, "--since", since]
    if user:
        cmd.insert(1, "--user")
    if until:
        cmd += ["--until", until]
    if grep:
        cmd += ["--grep", grep]
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, errors="replace",
                             timeout=300).stdout
    except (OSError, subprocess.TimeoutExpired) as exc:
        print(f"tune_log: could not read {unit}: {exc}", file=sys.stderr)
        return
    for line in out.splitlines():
        # "1794591001.218953 viviserv python3[547979]: message"
        stamp, _, rest = line.partition(" ")
        _, sep, message = rest.partition("]: ")
        try:
            at = float(stamp)
        except ValueError:
            continue
        if sep:
            yield at, message


def event(at, where, text, kind="failure", **extra):
    return {"at": at, "where": where, "kind": kind, "text": text, **extra}


def web_events(lines, include_ok):
    for at, msg in lines:
        if any(key in msg for key in WEB_FAILURES):
            if "cleared:" in msg:
                continue
            yield event(at, "web", msg)
        elif include_ok and any(msg.startswith(key) for key in WEB_RECOVERIES):
            yield event(at, "web", msg, kind="ok")


def master_events(lines, include_ok):
    for at, msg in lines:
        if not msg.startswith("Master input failed:"):
            continue
        try:
            body = json.loads(msg.split(":", 1)[1])
        except ValueError:
            yield event(at, "master", msg)
            continue
        target = body.get("target") or {}
        source = f"{target.get('source_id')} {target.get('channel_id')}"
        state = "on air" if body.get("was_on_air") else "not on air"
        if body.get("during_recovery"):
            state += ", during recovery"
        yield event(at, "master", f"{source}: {body.get('error')} ({state})",
                    source=target.get("source_id"), channel=target.get("channel_id"))


def control_events(lines, include_ok):
    for at, msg in lines:
        if msg.startswith("[HTTP]"):
            continue
        if any(msg.startswith(key) for key in CONTROL_LINES):
            failing = "failed" in msg or "error" in msg or "could not" in msg or "skew" in msg
            if failing or include_ok:
                yield event(at, "control", msg, kind="failure" if failing else "ok", late=True)


def feed_events(lines, include_ok):
    """The tuner's own story: attempts, locks and failures, a storm folded into one line.

    A storm is a run of attempts at one channel with less than STORM_GAP between them. A
    lock that is followed within TRIP_AFTER_LOCK by a safety trip (locked, but too little
    of the signal to make a picture) counts as one more failure of the storm."""
    storm = None        # the run of attempts at one channel now being folded
    pending = None      # the newest attempt, until its outcome is known

    def start(attempt):
        return {"key": attempt["key"], "name": attempt["name"], "hz": attempt["hz"],
                "lane": attempt["lane"], "first": attempt["at"], "last": attempt["at"],
                "tries": 0, "whys": {}, "locked_at": None, "lock_secs": None}

    def fail(why):
        storm["whys"][why] = storm["whys"].get(why, 0) + 1

    def flush():
        nonlocal storm
        if storm is None:
            return
        s, storm = storm, None
        label = f"{s['name']} ({int(s['hz']) / 1e6:g} MHz, {s['lane']})"
        failures = sum(s["whys"].values())
        if failures == 0:
            if include_ok:
                secs = f" in {s['lock_secs']} s" if s["lock_secs"] else ""
                yield event(s["first"], "feed", f"{label}: locked{secs}", kind="ok",
                            channel=s["name"], frequency=int(s["hz"]))
            return
        why = ", ".join(f"{w} ×{n}" if n > 1 else w for w, n in s["whys"].items())
        span = s["last"] - s["first"]
        tries = f"{s['tries']} tries over {_duration(span)}" if s["tries"] > 1 else "1 try"
        if s["locked_at"]:
            outcome = f"; playing from {_clock(s['locked_at'])}"
        else:
            outcome = "; never played (given up, or tuned away)"
        yield event(s["first"], "feed", f"{label}: {why} — {tries}{outcome}",
                    channel=s["name"], frequency=int(s["hz"]), tries=s["tries"],
                    failures=failures, until=s["locked_at"] or s["last"],
                    played=bool(s["locked_at"]))

    def settle(attempt, at=None, secs=None):
        """The pending attempt locked (seen, or inferred from no failure)."""
        storm["locked_at"] = at or attempt["at"]
        storm["lock_secs"] = secs

    for at, msg in lines:
        if storm and at - storm["last"] > STORM_GAP and pending is None:
            yield from flush()
        m = ATTEMPT.search(msg)
        if m:
            attempt = {"at": at, "lane": m["lane"], "name": m["name"], "hz": m["hz"],
                       "key": (m["lane"], m["hz"])}
            if pending:   # the previous attempt was never seen to fail: it locked
                settle(pending)
                pending = None
            if storm and (storm["key"] != attempt["key"] or at - storm["last"] > STORM_GAP):
                yield from flush()
            if storm is None:
                storm = start(attempt)
            storm["tries"] += 1
            storm["last"] = at
            storm["locked_at"] = None
            pending = attempt
            continue
        m = LOCKED.search(msg)
        if m and pending:
            settle(pending, at, m["secs"])
            pending = None
            continue
        if msg.startswith("dvb source:"):
            m = SOURCE_FAILED.search(msg)
            if pending and m:
                fail(m["why"].strip())
                storm["last"] = at
                pending = None
            continue
        if pending and at - pending["at"] > LOCK_INFERRED_AFTER:
            settle(pending, pending["at"] + 3)
            pending = None
        if msg.startswith("TV stream safety trip"):
            why = msg.split(":", 1)[1].strip()
            if storm and storm["locked_at"] and at - storm["locked_at"] <= TRIP_AFTER_LOCK:
                fail(f"locked, but no picture ({why})")
                storm["locked_at"] = None
                storm["last"] = at
            else:
                yield event(at, "feed", msg)
        elif msg.startswith("Roku capture exited"):
            yield event(at, "feed", msg)
    if pending:
        settle(pending)
    yield from flush()


READERS = {"web": web_events, "master": master_events, "control": control_events, "feed": feed_events}


def _clock(at):
    return dt.datetime.fromtimestamp(at).strftime("%H:%M:%S")


def _duration(seconds):
    seconds = int(seconds)
    if seconds < 90:
        return f"{seconds} s"
    if seconds < 5400:
        return f"{round(seconds / 60)} min"
    return f"{seconds / 3600:.1f} h"


def collect(since, until=None, include_ok=False):
    events = []
    for unit, user, label, grep in JOURNALS:
        events.extend(READERS[label](read_journal(unit, user, since, until, grep), include_ok))
    events.sort(key=lambda e: e["at"])
    return events


def render(events):
    day = None
    for e in events:
        when = dt.datetime.fromtimestamp(e["at"])
        if when.date() != day:
            day = when.date()
            print(f"\n{day:%a %Y-%m-%d}")
        mark = "~" if e.get("late") else " "
        flag = "  " if e["kind"] == "ok" else "✗ "
        print(f"  {when:%H:%M:%S}{mark} {flag}{e['where']:<7} {e['text']}")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--since", default="-2 days", help='journalctl --since (default "-2 days")')
    parser.add_argument("--until", default=None)
    parser.add_argument("--all", action="store_true", help="recoveries and good locks too")
    parser.add_argument("--json", action="store_true", help="one JSON object per line")
    args = parser.parse_args(argv)
    events = collect(args.since, args.until, args.all)
    if args.json:
        for e in events:
            print(json.dumps(e))
    else:
        render(events)
        failures = sum(e["kind"] != "ok" for e in events)
        print(f"\n{failures} failure line(s) since {args.since}")


if __name__ == "__main__":
    main()
