"""Jev and Haiku as the judges (admute/judge.py): Jev reads the transcript, with its answer
put on Haiku's scale; Haiku reads when Jev cannot; Haiku looks at the pictures, with Jev
asked the same in shadow and only written down.

  /home/vivian/miniconda3/bin/python3 -m unittest tests.test_admute_judge_jev
"""
from __future__ import annotations

import base64
import io
import json
import math
import os
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from admute import judge as J

try:
    from PIL import Image
except ImportError:                      # the pictures tests need it; the detector's Python has it
    Image = None


def words(text, t0):
    return [(t0 + k, t0 + k + 0.5, w) for k, w in enumerate(text.split())]


class Reply:
    def __init__(self, body: dict):
        self.body = json.dumps(body).encode()

    def __enter__(self):
        return io.BytesIO(self.body)

    def __exit__(self, *a):
        return False


def haiku(text="90"):
    return Reply({"content": [{"type": "text", "text": text}], "usage": {"input_tokens": 300, "output_tokens": 40}})


def jev(p=0.2, tokens=600):
    return Reply({"model": J.JEV, "answers": {"ad": {"type": "noul", "noul": p}},
                  "usage": {"input_tokens": tokens, "output_tokens": 20}})


def wait(test, timeout=3.0):
    began = time.time()
    while time.time() - began < timeout:
        if test():
            return True
        time.sleep(0.01)
    return False


def jpegs(n=3):
    out = []
    for shade in (40, 120, 200)[:n]:
        buf = io.BytesIO()
        Image.new("RGB", (256, 144), (shade, shade, shade)).save(buf, "JPEG", quality=70)
        out.append(buf.getvalue())
    return out


CHUNKS = [(0.0, 4.0, words("and he strikes him out", 0.0)), (4.0, 8.0, []),
          (8.0, 12.0, words("call now for fifty percent off", 8.0))]
ONE = [(0.0, 4.0, words("buy now", 0.0))]


class Base(unittest.TestCase):
    def judge(self, d, jev_reply=None, key=True, haiku_reply=None):
        """A judge on its worker: (judge, what Jev was sent, what Haiku was sent, the log)."""
        keys = Path(d) / "keys.env"
        keys.write_text("ANTHROPIC_API_KEY=sk-test\n" + ("TYPESAFE_API_KEY='ts-test'\n" if key else ""))
        to_jev, to_haiku = [], []

        def jev_opener(req, timeout):
            to_jev.append((req, timeout))
            r = jev_reply() if callable(jev_reply) else (jev_reply or jev())
            if isinstance(r, Exception):
                raise r
            return r

        def haiku_opener(req, timeout):
            to_haiku.append(req)
            r = haiku_reply() if callable(haiku_reply) else (haiku_reply or haiku())
            if isinstance(r, Exception):
                raise r
            return r
        j = J.Judge(keys_file=keys, ledger=Path(d) / "admute-judge.json", opener=haiku_opener, shadow_opener=jev_opener)
        stop = threading.Event()
        threading.Thread(target=j.run, args=(stop,), daemon=True).start()
        self.addCleanup(stop.set)
        return j, to_jev, to_haiku, Path(d) / "admute-judge-shadow.jsonl"

    @staticmethod
    def lines(log):
        return [json.loads(l) for l in log.read_text().splitlines()] if log.exists() else []


class ScaleTests(unittest.TestCase):
    def test_jevs_answer_on_haikus_scale(self):
        a, b = J.JEV_SCALE
        self.assertAlmostEqual(J.logit(J.on_haikus_scale(0.2)), a * J.logit(0.2) + b)
        self.assertAlmostEqual(J.on_haikus_scale(0.337), 0.5, places=2, msg="Jev's 34 is Haiku's 50")
        ps = [J.on_haikus_scale(p / 100) for p in range(0, 101)]
        self.assertEqual(ps, sorted(ps), "it keeps the order")
        self.assertTrue(all(0 < p < 1 for p in ps))
        self.assertEqual((J.logit(ps[0]), J.logit(ps[-1])), (J.logit(0.0), J.logit(1.0)), "and stays within Haiku's range")


class ReaderTests(Base):
    def test_jev_reads_and_haiku_is_not_asked(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {}, clear=True):
            j, to_jev, to_haiku, log = self.judge(d)
            self.assertEqual((j.reader(), j.reader_why()), ("Jev", None))
            got = []

            def done(p):
                got.append(p)
            done.meta = {"input": "abcd1234", "t0": 1008.0, "t1": 1012.0}
            j.submit(done, CHUNKS, 2, "a live NFL football broadcast")
            self.assertTrue(wait(lambda: self.lines(log)))
            self.assertEqual(len(got), 1)
            self.assertAlmostEqual(got[0], J.on_haikus_scale(0.2), msg="the detector has Jev's answer, on Haiku's scale")
            self.assertEqual(to_haiku, [])
            req, timeout = to_jev[0]
            self.assertEqual((req.full_url, timeout), (J.JEV_URL, J.JEV_TIMEOUT))
            self.assertEqual(req.get_header("Authorization"), "Bearer ts-test")
            self.assertNotIn("true", [v for k, v in req.header_items() if "danger" in k.lower()], "no pictures: no header")
            body = json.loads(req.data)
            self.assertEqual(body["model"], J.JEV)
            self.assertEqual(body["state"], {"programme": "a live NFL football broadcast",
                                             "earlier_speech": ["[-12s] and he strikes him out", "[-8s] (no speech)"],
                                             "newest_speech": "call now for fifty percent off"})
            self.assertEqual(body["questions"]["ad"]["type"], "noul")
            row = self.lines(log)[0]
            self.assertEqual({k: row.get(k) for k in ("kind", "decides", "input", "t0", "t1", "jev", "tokens", "text", "haiku")},
                             {"kind": "text", "decides": True, "input": "abcd1234", "t0": 1008.0, "t1": 1012.0, "jev": 0.2,
                              "tokens": 600, "text": "call now for fifty percent off", "haiku": None})
            self.assertNotIn("ts-test", log.read_text())
            st = j.status(1.0)
            usd = 600 * J.JEV_PRICE / 1e6
            self.assertEqual((st["calls_today"], st["pictures_today"], st["failed"]), (1, 0, 0))
            self.assertAlmostEqual(st["usd_today"], usd, places=6)
            self.assertEqual({k: st["reads"][k] for k in ("by", "model", "why_haiku", "calls_today", "jev_calls_today", "jev_failed")},
                             {"by": "jev", "model": J.JEV, "why_haiku": None, "calls_today": 1, "jev_calls_today": 1, "jev_failed": 0})
            self.assertIsNotNone(st["reads"]["ms_p50"])
            self.assertEqual((st["looks"]["model"], st["looks"]["calls_today"], st["looks"]["ms_p50"]), (J.MODEL, 0, None))
            again = J.Judge(keys_file=Path(d) / "keys.env", ledger=Path(d) / "admute-judge.json")
            self.assertEqual((again.calls, again.jev_calls), (1, 1), "the day's count survives a restart")
            self.assertAlmostEqual(again.jev_usd, usd, places=6)

    def test_its_spend_counts_against_the_judges_budget(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {}, clear=True):
            j, to_jev, to_haiku, log = self.judge(d, jev_reply=lambda: jev(0.5, 2_000_000))
            got = []
            j.submit(got.append, ONE, 0, "x")
            self.assertTrue(wait(lambda: got))
            self.assertAlmostEqual(j.usd, 2 * J.JEV_PRICE)
            self.assertIn("budget", j.why_not(0.05))
            self.assertIsNone(j.why_not(1.0))

    def test_without_jevs_key_haiku_reads_as_before(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {}, clear=True):
            j, to_jev, to_haiku, log = self.judge(d, key=False)
            self.assertEqual(j.reader(), "Haiku")
            self.assertIn(J.JEV_KEY, j.reader_why())
            got = []
            j.submit(got.append, CHUNKS, 2, "a US TV channel")
            self.assertTrue(wait(lambda: got))
            time.sleep(0.1)
            self.assertEqual((got, to_jev, log.exists()), ([0.9], [], False))
            self.assertIn(">>> NEWEST: call now", json.loads(to_haiku[0].data)["messages"][0]["content"])
            st = j.status(1.0)
            self.assertEqual((st["reads"]["by"], st["reads"]["model"], st["reads"]["calls_today"], st["reads"]["jev_calls_today"]),
                             ("haiku", J.MODEL, 1, 0))
            self.assertIn(J.JEV_KEY, st["reads"]["why_haiku"])
            self.assertIsNone(st["why_not"], "the judges are still asked")

    def test_haiku_reads_when_the_environment_says_so(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {J.READER: "Haiku"}, clear=True):
            j, to_jev, to_haiku, log = self.judge(d)
            got = []
            j.submit(got.append, ONE, 0, "x")
            self.assertTrue(wait(lambda: got))
            self.assertEqual((got, to_jev, len(to_haiku), j.reader()), ([0.9], [], 1, "Haiku"))

    def test_a_piece_jev_cannot_read_goes_to_haiku_and_after_a_few_haiku_reads_for_a_while(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {}, clear=True):
            j, to_jev, to_haiku, log = self.judge(d, jev_reply=OSError("down"))
            got = []
            for k in range(J.JEV_REST[0]):
                j.submit(got.append, ONE, 0, "x")
                self.assertTrue(wait(lambda: len(got) == k + 1 and len(self.lines(log)) == k + 1))
            self.assertEqual(got, [0.9] * J.JEV_REST[0], "Haiku read each of them: no evidence lost")
            self.assertTrue(all("down" in r["error"] and "jev" not in r and r["haiku"] == 0.9 for r in self.lines(log)))
            self.assertEqual((j.jev_failed, j.failed, j.calls, j.jev_calls), (J.JEV_REST[0], 0, J.JEV_REST[0], 0))
            self.assertEqual(j.reader(), "Haiku")
            self.assertIn("tried again", j.reader_why())
            j.submit(got.append, ONE, 0, "x")
            self.assertTrue(wait(lambda: len(got) == J.JEV_REST[0] + 1))
            self.assertEqual((len(to_jev), len(to_haiku)), (J.JEV_REST[0], J.JEV_REST[0] + 1), "Jev is not asked while it rests")
            st = j.status(1.0)
            self.assertEqual((st["reads"]["by"], st["reads"]["jev_failed"], st["failed"]), ("haiku", J.JEV_REST[0], 0))
            self.assertIn("down", st["reads"]["jev_error"])
            j.jev_until = 0.0                              # the rest is over
            self.assertEqual(j.reader(), "Jev")

    def test_one_failure_is_forgotten_at_the_next_answer(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {}, clear=True):
            replies = [OSError("blip")] + [jev(0.6)] * 6
            j, to_jev, to_haiku, log = self.judge(d, jev_reply=lambda: replies.pop(0))
            got = []
            for k in range(J.JEV_REST[0] + 2):
                j.submit(got.append, ONE, 0, "x")
                self.assertTrue(wait(lambda: len(got) == k + 1))
            self.assertEqual(got[0], 0.9)
            self.assertTrue(all(abs(p - J.on_haikus_scale(0.6)) < 1e-9 for p in got[1:]))
            self.assertEqual((j.jev_streak, j.jev_error, j.reader()), (0, None, "Jev"))

    def test_an_answer_that_is_no_probability_goes_to_haiku(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {}, clear=True):
            bad = [jev(1.7), Reply({"answers": {}}), jev(float("nan"))]
            j, to_jev, to_haiku, log = self.judge(d, jev_reply=lambda: bad.pop(0))
            got = []
            for k in range(2):
                j.submit(got.append, ONE, 0, "x")
                self.assertTrue(wait(lambda: len(got) == k + 1))
            self.assertEqual((got, j.jev_failed), ([0.9, 0.9], 2))

    def test_when_both_fail_the_evidence_is_lost_and_nothing_else(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {}, clear=True):
            j, to_jev, to_haiku, log = self.judge(d, jev_reply=OSError("down"), haiku_reply=OSError("also down"))
            got = []
            j.submit(got.append, ONE, 0, "x")
            self.assertTrue(wait(lambda: got and self.lines(log)))
            self.assertTrue(math.isnan(got[0]))
            self.assertEqual((j.failed, j.jev_failed), (1, 1))
            self.assertNotIn("haiku", self.lines(log)[0])

    def test_a_job_queued_the_old_way_still_runs(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {}, clear=True):
            j, to_jev, to_haiku, log = self.judge(d)
            got = []
            with j.cond:
                j.jobs.append((time.monotonic(), got.append, J.SYSTEM, "Programme: x.", J.EFFORT))
                j.cond.notify()
            self.assertTrue(wait(lambda: got))
            self.assertEqual((got, to_jev), ([0.9], []))


@unittest.skipIf(Image is None, "needs PIL")
class PictureCascadeTests(Base):
    """Two-stage Jev -> Haiku picture cascade: Jev decides confident frames (~180 ms),
    escalating only the uncertain band to Haiku."""

    def test_confident_jev_picture_decides_without_haiku(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {}, clear=True):
            j, to_jev, to_haiku, log = self.judge(d, jev_reply=lambda: jev(0.04, 1500))
            got = []
            done = got.append
            j.submit_picture(done, jpegs(), "a live NFL football broadcast")
            self.assertTrue(wait(lambda: got and self.lines(log)))
            self.assertAlmostEqual(got[0], J.pic_on_haikus_scale(0.04))
            self.assertEqual(to_haiku, [], "confident Jev picture skips Haiku")
            self.assertEqual(len(to_jev), 1)
            row = self.lines(log)[0]
            self.assertEqual((row["kind"], row["cascade"], row["decides"], row["jev"]),
                             ("picture", True, True, 0.04))
            st = j.status(1.0)
            self.assertEqual((st["looks"]["by"], st["looks"]["calls_today"], st["looks"]["jev_calls_today"]),
                             ("jev+haiku", 1, 1))

    def test_uncertain_jev_picture_escalates_to_haiku(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {}, clear=True):
            j, to_jev, to_haiku, log = self.judge(d, jev_reply=lambda: jev(0.55, 1500), haiku_reply=lambda: haiku("85"))
            got = []
            j.submit_picture(got.append, jpegs(), "the TV programme Jeopardy!")
            self.assertTrue(wait(lambda: got and self.lines(log)))
            self.assertEqual(got, [0.85], "uncertain band escalates to Haiku")
            self.assertEqual((len(to_jev), len(to_haiku)), (1, 1))
            row = self.lines(log)[0]
            self.assertEqual((row["decides"], row["jev"], row["haiku"]), (False, 0.55, 0.85))
            st = j.status(1.0)
            self.assertEqual((st["looks"]["calls_today"], st["looks"]["jev_calls_today"]), (1, 0))

    def test_failed_jev_picture_falls_back_to_haiku(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {}, clear=True):
            j, to_jev, to_haiku, log = self.judge(d, jev_reply=OSError("down"), haiku_reply=lambda: haiku("10"))
            got = []
            j.submit_picture(got.append, jpegs(), "x")
            self.assertTrue(wait(lambda: got and self.lines(log)))
            self.assertEqual((got, len(to_haiku), j.jev_failed), ([0.10], 1, 1))


@unittest.skipIf(Image is None, "needs PIL")
class PictureTests(Base):
    """Legacy Haiku-only pictures (ADMUTE_PICTURE_CASCADE=0) with opt-in Jev shadow (ADMUTE_JEV_SHADOW=1)."""

    SHADOW_ENV = {"ADMUTE_PICTURE_CASCADE": "0", "ADMUTE_JEV_SHADOW": "1"}

    def test_haiku_looks_and_jev_is_asked_in_shadow(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, self.SHADOW_ENV, clear=True):
            j, to_jev, to_haiku, log = self.judge(d, jev_reply=lambda: jev(0.7, 1500))
            got = []

            def done(p):
                got.append(p)
            done.meta = {"input": "abcd1234", "t": 2000.0}
            j.submit_picture(done, jpegs(), "the TV programme Jeopardy!")
            self.assertTrue(wait(lambda: self.lines(log)))
            self.assertEqual(got, [0.9], "the detector has Haiku's answer, as Haiku gave it")
            self.assertEqual(json.loads(to_haiku[0].data)["system"], J.PICTURE_SYSTEM)
            req, timeout = to_jev[0]
            self.assertEqual(timeout, J.JEV_SHADOW_TIMEOUT)
            self.assertEqual(dict((k.lower(), v) for k, v in req.header_items())["typesafe-danger-zone-images"], "true")
            body = json.loads(req.data)
            self.assertEqual(body["state"], {"programme": "the TV programme Jeopardy!",
                                             "earlier_frames": ["<<frame 0>>", "<<frame 1>>"], "newest_frame": "<<frame 2>>"})
            self.assertEqual(sorted(body["assets"]), ["<<frame 0>>", "<<frame 1>>", "<<frame 2>>"])
            for a in body["assets"].values():
                self.assertEqual((a["type"], a["format"]), ("image", "jpeg"))
                self.assertEqual(Image.open(io.BytesIO(base64.b64decode(a["data_base64"]))).size, J.JEV_SIZE)
            row = self.lines(log)[0]
            self.assertEqual((row["kind"], row["t"], row["at"] > 1e9, row["n"], row["haiku"], row["jev"], row.get("decides")),
                             ("picture", 2000.0, True, 3, 0.9, 0.7, None))
            st = j.status(1.0)
            self.assertEqual((st["calls_today"], st["pictures_today"], st["looks"]["calls_today"], st["reads"]["calls_today"]),
                             (1, 1, 1, 0))
            self.assertAlmostEqual(st["usd_today"], (300 * J.PRICE[0] + 40 * J.PRICE[1]) / 1e6, places=6,
                                   msg="the shadow's spend is its own")
            self.assertAlmostEqual(j.shadow_usd, 1500 * J.JEV_PRICE / 1e6)
            self.assertIsNotNone(st["looks"]["ms_p50"])

    def test_one_picture_is_asked_about_on_its_own(self):
        body = J.jev_pictures(jpegs(1), "x")
        self.assertEqual(body["state"], {"programme": "x", "frame": "<<frame 0>>"})

    def test_a_failing_shadow_costs_haiku_nothing_and_then_rests(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, self.SHADOW_ENV, clear=True):
            j, to_jev, to_haiku, log = self.judge(d, jev_reply=OSError("down"))
            got, pics = [], jpegs()
            for k in range(J.JEV_PAUSE[0]):
                j.submit_picture(got.append, pics, "x")
                self.assertTrue(wait(lambda: len(got) == k + 1 and len(self.lines(log)) == k + 1))
            self.assertEqual(got, [0.9] * J.JEV_PAUSE[0], "every one of Haiku's answers reached the detector")
            self.assertTrue(all("down" in r["error"] and "jev" not in r for r in self.lines(log)))
            self.assertEqual((j.shadow_failed, j.failed, j.jev_failed), (J.JEV_PAUSE[0], 0, 0))
            self.assertGreater(j.shadow_until, time.monotonic(), "resting")
            self.assertEqual(j.reader(), "Jev", "the shadow's rest is not the reader's")
            j.submit_picture(got.append, pics, "x")
            self.assertTrue(wait(lambda: len(got) == J.JEV_PAUSE[0] + 1))
            time.sleep(0.1)
            self.assertEqual(len(to_jev), J.JEV_PAUSE[0], "not asked while resting")

    def test_a_slow_shadow_does_not_hold_haikus_answers_back(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, self.SHADOW_ENV, clear=True):
            gate = threading.Event()

            def slow():
                gate.wait(5)
                return jev()
            j, to_jev, to_haiku, log = self.judge(d, jev_reply=slow)
            got, pics = [], jpegs()
            for _ in range(6):                       # more than the shadow's threads
                j.submit_picture(got.append, pics, "x")
            self.assertTrue(wait(lambda: len(got) == 6), "Haiku's answers went through while Jev hung")
            self.assertEqual(self.lines(log), [])
            gate.set()
            self.assertTrue(wait(lambda: len(self.lines(log)) == 6))

    def test_the_shadows_budget_is_its_own_and_its_backlog_drops_the_oldest(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, self.SHADOW_ENV, clear=True):
            j, to_jev, to_haiku, log = self.judge(d)
            j.shadow_usd = J.JEV_BUDGET
            got, pics = [], jpegs()
            j.submit_picture(got.append, pics, "x")
            self.assertTrue(wait(lambda: got))
            time.sleep(0.1)
            self.assertEqual((to_jev, self.lines(log)), ([], []), "over its budget: not asked")
            self.assertIsNone(j.why_not(1.0), "the judges' budget is untouched")
            j.shadow_day = "2000-01-01"
            j.shadow_started = True                  # no threads: the queue only fills
            for _ in range(J.JEV_BACKLOG + 3):
                j._shadow(("picture", pics, "x"), None, 0.5, 1.0)
            self.assertEqual((len(j.shadow_jobs), j.shadow_dropped, j.shadow_usd), (J.JEV_BACKLOG, 3, 0.0))

    def test_the_shadow_off_by_default_and_jev_still_reads(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {"ADMUTE_PICTURE_CASCADE": "0"}, clear=True):
            j, to_jev, to_haiku, log = self.judge(d)
            got = []
            j.submit_picture(got.append, jpegs(), "x")
            self.assertTrue(wait(lambda: got))
            time.sleep(0.1)
            self.assertEqual((got, to_jev, log.exists()), ([0.9], [], False))
            j.submit(got.append, ONE, 0, "x")
            self.assertTrue(wait(lambda: len(got) == 2 and self.lines(log)))
            self.assertEqual((len(to_jev), len(to_haiku), self.lines(log)[0]["kind"]), (1, 1, "text"))

    def test_without_jevs_key_there_is_no_shadow(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, self.SHADOW_ENV, clear=True):
            j, to_jev, to_haiku, log = self.judge(d, key=False)
            got = []
            j.submit_picture(got.append, jpegs(), "x")
            self.assertTrue(wait(lambda: got))
            time.sleep(0.1)
            self.assertEqual((got, to_jev, log.exists(), j.shadow_started), ([0.9], [], False, False))


if __name__ == "__main__":
    unittest.main()
