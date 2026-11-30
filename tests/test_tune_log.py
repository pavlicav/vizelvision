"""The tune log folds TV Thing's retry storms and keeps every journal's failures in order."""
import unittest

from roku_stream import tune_log

T = 1_794_591_000.0


def attempt(at, name="NHK-WLD", hz=515000000):
    return (T + at, f"Digital (digital, adapter 0): {name} @ {hz} Hz")


def no_lock(at):
    return (T + at, "dvb source: DVB source failed: Could not retrieve signal: the antenna got no lock in 3 s")


class FeedTests(unittest.TestCase):
    def fold(self, lines, include_ok=False):
        return list(tune_log.feed_events(lines, include_ok))

    def test_a_storm_is_one_line_and_ends_when_it_plays(self):
        lines = []
        for i in range(10):
            lines += [attempt(i * 5), no_lock(i * 5 + 3)]
        lines += [attempt(50), (T + 50.8, "dvb source: DVB lock 515000000Hz in 0.80s status=0x1f")]
        events = self.fold(lines)
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]["tries"], 11)
        self.assertEqual(events[0]["failures"], 10)
        self.assertTrue(events[0]["played"])
        self.assertIn("Could not retrieve signal: the antenna got no lock in 3 s ×10", events[0]["text"])

    def test_a_lock_without_a_picture_is_one_more_failure(self):
        lines = [attempt(0), no_lock(3), attempt(5),
                 (T + 17, "TV stream safety trip: no HLS segment within 12s"),
                 attempt(20), no_lock(23)]
        events = self.fold(lines)
        self.assertEqual(len(events), 1)
        self.assertIn("locked, but no picture (no HLS segment within 12s)", events[0]["text"])
        self.assertFalse(events[0]["played"])

    def test_a_clean_tune_shows_only_with_all(self):
        lines = [attempt(0, "WRC-HD", 593000000), (T + 100, "digital ffmpeg: noise")]
        self.assertEqual(self.fold(list(lines)), [])
        events = self.fold(list(lines), include_ok=True)
        self.assertEqual([e["kind"] for e in events], ["ok"])

    def test_another_channel_starts_a_new_storm(self):
        lines = [attempt(0), no_lock(3), attempt(5, "WJLA", 177000000), no_lock(8)]
        self.assertEqual([e["channel"] for e in self.fold(lines)], ["NHK-WLD", "WJLA"])


class MasterAndWebTests(unittest.TestCase):
    def test_master_failure_names_its_target(self):
        line = ('Master input failed: {"target": {"source_id": "tv-thing-digital", "channel_id": "nhk_wld_22_4"},'
                ' "error": "TV-Thing returned invalid lane metadata", "was_on_air": false}')
        [e] = tune_log.master_events([(T, line)], False)
        self.assertEqual(e["text"], "tv-thing-digital nhk_wld_22_4: TV-Thing returned invalid lane metadata (not on air)")

    def test_web_keeps_failures_and_skips_cleared(self):
        lines = [(T, "Station watch: NHK is blocked: TV-Thing returned invalid lane metadata"),
                 (T + 1, "Station watch: cleared: NHK is blocked: TV-Thing returned invalid lane metadata"),
                 (T + 2, "Feed recovery: putting it back on (1 of 3 in 15 minutes from that source): {}")]
        self.assertEqual(len(list(tune_log.web_events(lines, False))), 1)
        self.assertEqual(len(list(tune_log.web_events(lines, True))), 2)


if __name__ == "__main__":
    unittest.main()
