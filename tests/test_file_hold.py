"""A library file played until its end (2026-11-30): Play now or Add to queue with "until it
ends" holds master while the file plays, so a scheduled game waits for it, and lets go when the
file leaves master by itself: nothing is put back on."""
from datetime import timedelta
from pathlib import Path
import tempfile
import time
import unittest

from roku_stream import playback
from roku_stream.errors import ConfigError
from roku_stream.scheduler import utc_now
from roku_stream.source_coordinator import hold_end
from roku_stream.source_queue import SourceQueue

FILE = {'source_id': 'library', 'channel_id': 'tv-recordings/Jeopardy - 5.1 WNEM-HD - 2026-11-30 1900.mp4'}
GAME = {'source_id': 'nhl', 'channel_id': '401892828', 'date': '2026-11-30'}


def soon(seconds):
    return (utc_now() + timedelta(seconds=seconds)).isoformat()


class FileHoldTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.ended, self.aired = [], []
        self.master = {'id': 'in1', **FILE}
        self.queue = SourceQueue(Path(self.tmp.name) / 'queue.json',
                                 lambda item: self.aired.append(item.target) or {'on_air': dict(self.master)}, lambda *_: {},
                                 poll_seconds=.01, hold_poll_seconds=.01, on_hold_end=self.ended.append)
        self.queue.on_air = lambda: self.master
        self.queue.hold_lost_seconds = .05
        self.addCleanup(self.queue.close)

    def wait(self, check):
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            if check():
                return
            time.sleep(.01)
        self.fail(repr(self.queue.status()))

    def test_the_end_kind_is_for_files(self):
        from types import SimpleNamespace
        from roku_stream.source_coordinator import SourceCoordinator
        self.assertEqual(hold_end({'kind': 'end'}), {'end': True})
        with self.assertRaises(ConfigError):
            hold_end({'kind': 'later'})
        coordinator = SimpleNamespace(_hold=lambda end: end, _program_end=None)
        self.assertEqual(SourceCoordinator.queue_end(coordinator, {'kind': 'end'}, FILE), {'end': True})
        with self.assertRaises(ConfigError):
            SourceCoordinator.queue_end(coordinator, {'kind': 'end'}, GAME)

    def test_a_game_due_waits_for_the_file_then_the_hold_lets_go(self):
        game = self.queue.add_target(GAME, 'at_time', run_at=soon(.05))
        self.queue.hold_for(self.master, {'end': True})
        hold = self.queue.status()['hold']
        self.assertTrue(hold['end'] and hold['limit'] and not hold['until'])
        self.wait(lambda: (self.queue.status()['hold'] or {}).get('seen'))
        time.sleep(.15)
        self.assertEqual(self.aired, [], 'the game waits while the file plays')
        self.master = {'id': 'ident1', 'source_id': 'ident', 'channel_id': 'station-id'}   # it ended: the station ID
        self.wait(lambda: self.ended and not self.queue.status()['paused'])
        self.assertFalse(self.ended[0].get('lost'), 'a file that ended is not a lost take')
        self.wait(lambda: self.queue.get(game.id).status == 'succeeded')
        self.assertEqual(self.aired, [GAME], 'the file is not put back on')

    def test_the_test_card_after_its_end_is_not_a_lost_take(self):
        self.queue.hold_for(self.master, {'end': True})
        self.wait(lambda: (self.queue.status()['hold'] or {}).get('seen'))
        self.master = None
        self.wait(lambda: self.ended and not self.queue.status()['paused'])
        time.sleep(.1)
        self.assertEqual((self.ended[0].get('lost'), self.aired), (None, []))

    def test_a_file_held_to_a_time_that_ends_sooner_lets_go_too(self):
        self.queue.hold_for(self.master, {'until': soon(3600)})
        self.wait(lambda: (self.queue.status()['hold'] or {}).get('seen'))
        self.master = None
        self.wait(lambda: self.ended and not self.queue.status()['paused'])
        time.sleep(.1)
        self.assertEqual((self.ended[0].get('lost'), self.aired), (None, []))

    def test_a_reading_from_before_the_take_does_not_end_it(self):
        self.master = {'id': 'old', **GAME}       # master's answer from before the cut
        self.queue.hold_for({'id': 'in1', **FILE}, {'end': True})
        time.sleep(.2)
        self.assertIsNotNone(self.queue.status()['hold'])
        self.assertEqual(self.ended, [])

    def test_a_queued_file_holds_once_it_is_on(self):
        self.queue.add_target(FILE, 'after_current', hold_end={'end': True})
        self.queue.resume()
        self.wait(lambda: self.queue.status()['hold'])
        self.assertEqual((self.aired, self.queue.status()['hold']['end']), ([FILE], True))


class FileHoldProjectionTests(unittest.TestCase):
    def test_a_held_file_on_air_keeps_the_game_waiting(self):
        now = utc_now()
        status = {'hold': {'end': True, 'target': FILE, 'until': None, 'game': None}}
        on_air = {'id': 'in1', **FILE, 'media': {'position_seconds': 600, 'duration_seconds': 1800}}
        current = playback._current(now, status, [], on_air, lambda game, since=None: None, lambda channel: 1800,
                                    lambda channel: 'Jeopardy', {}, None)
        self.assertTrue(current.holds)
        self.assertEqual((current.kind, current.rank, current.until), ('recording', playback.HELD, now + timedelta(seconds=1200)))

    def test_a_queued_file_held_to_its_end_holds_in_the_projection(self):
        from types import SimpleNamespace
        item = SimpleNamespace(target=dict(FILE), id='q1', hold_end={'end': True}, game=None)
        fill = playback._fill(item, lambda channel: 1800.0, lambda channel: 'Jeopardy', lambda game: None)
        self.assertTrue(fill.holds)
        item.hold_end = None
        self.assertFalse(playback._fill(item, lambda channel: 1800.0, lambda channel: 'Jeopardy', lambda game: None).holds)


if __name__ == '__main__':
    unittest.main()
