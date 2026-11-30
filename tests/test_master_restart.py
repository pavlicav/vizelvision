"""The station goes back on air by itself after the master worker starts over.

On 2026-11-26 at 21:04 `systemctl --user restart vizelvision-master` came back in seconds,
on fallback. Chiefs at Bills (NBC on YouTube TV) stayed `succeeded` / `taken` in Up next and
nothing took it again: the station showed the test card for 4m47s, until someone moved the
game to the head of Up next by hand. Take-current had put it behind an OFF AIR backup
waiting on the game's final.

A worker publishes `output_id`, new with every output it builds (at start, and when a
failure rebuilds it). Master control reads a changed one with an input on air as that input
lost (`SourceCoordinator._observe`), and the queue's feed recovery puts its programme back.
"""
from datetime import timedelta
from pathlib import Path
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

from roku_stream.api import handler_factory
from roku_stream.config import MasterConfig, TvThingConfig
from roku_stream.master import MasterStreamError
from roku_stream.master_worker import MasterWorker
from roku_stream.programming import Programming
from roku_stream.scheduler import utc_now
from roku_stream.source_coordinator import STARTED_OVER, SourceCoordinator
from roku_stream.source_queue import SourceQueue

from tests import test_programming as programming_tests
from tests.test_programming import NBC, NOON, ZONE, cell
from tests.test_source_coordinator import VERIFIED, FakeMaster, FakeTvRoku

GAME = {'league': 'nfl', 'game_pk': 401873082, 'game_date': '2026-11-26',
        'title': 'Kansas City Chiefs at Buffalo Bills'}
OFF_AIR = {'source_id': 'off-air', 'channel_id': 'off-air'}


def soon(seconds):
    return (utc_now() + timedelta(seconds=seconds)).isoformat()


class RestartingMaster(FakeMaster):
    """FakeMaster as a worker that has an output_id, gives each input its own id, and can
    be restarted (or rebuild its output), losing everything it had."""

    def __init__(self):
        super().__init__()
        self.state['output_id'] = 'output-1'
        self.inputs = 0
        self.lock = threading.Lock()

    def request(self, action='status', body=None):
        with self.lock:
            result = super().request(action, body)
            if action == 'prepare':
                self.inputs += 1
                self.state['prepared']['id'] = f'input-{self.inputs}'
            return result

    def set(self, **state):
        with self.lock:
            self.state = {'state': 'fallback', 'publisher_ready': True, 'roku_enabled': True,
                          'can_prepare': True, 'can_take': False, 'on_air': None, 'prepared': None,
                          'operation': None, 'last_input_failure': None, **state}

    def restart(self, output_id='output-2'):
        """The old worker stops (its last word: stopped, nothing on air), the socket is gone a
        moment, and a new worker starts on fallback with a new output."""
        self.set(state='stopped', output_id=self.state.get('output_id'))
        return lambda: self.set(output_id=output_id)


class ObserveTests(unittest.TestCase):
    """What master control reads into a changed output: the coordinator alone."""

    def setUp(self):
        config = SimpleNamespace(master=MasterConfig(enabled=True), tv_thing=TvThingConfig(enabled=True))
        self.master = RestartingMaster()
        self.coordinator = SourceCoordinator(config, None, Mock(), master=self.master)
        self.addCleanup(self.coordinator.close)

    def on_air(self, input_id='input-1', **extra):
        self.master.set(state='live', output_id=self.master.state.get('output_id'),
                        on_air={'id': input_id, **NBC}, **extra)
        self.coordinator.on_air()

    def test_a_restart_with_a_game_on_air_reports_that_input_lost(self):
        self.on_air()
        started = self.master.restart()
        self.coordinator.on_air()           # stopped: says nothing about what was on air
        self.master.set(state='unavailable')
        self.coordinator.on_air()
        started()
        failure = self.coordinator.input_failure()
        self.assertEqual((failure['target']['id'], failure['target']['channel_id']), ('input-1', 'NBC'))
        self.assertEqual((failure['error'], failure['was_on_air'], failure['recovering']), (STARTED_OVER, True, False))

    def test_a_restart_on_the_test_card_reports_nothing(self):
        self.on_air()
        self.master.set(output_id='output-1')  # An operator's fallback: same output, nothing on air.
        self.coordinator.on_air()
        self.master.restart()()
        self.assertIsNone(self.coordinator.input_failure())

    def test_a_fallback_without_a_restart_reports_nothing(self):
        self.on_air()
        self.master.set(output_id='output-1')
        self.assertIsNone(self.coordinator.input_failure())

    def test_an_output_rebuilt_in_the_same_worker_counts_too(self):
        self.on_air()
        self.master.set(state='reconnecting', output_id='output-1')
        self.coordinator.on_air()
        self.master.set(output_id='output-2')
        self.assertEqual(self.coordinator.input_failure()['target']['id'], 'input-1')

    def test_an_input_in_masters_own_stall_recovery_is_lost_with_it(self):
        self.master.set(output_id='output-1', recovery={'target': {'id': 'input-1', **NBC}})
        self.coordinator.on_air()
        self.master.restart()()
        self.assertEqual(self.coordinator.input_failure()['target']['id'], 'input-1')

    def test_a_worker_without_output_id_is_never_read_as_restarted(self):
        self.master.state.pop('output_id')
        self.on_air()
        self.master.set()
        self.assertIsNone(self.coordinator.input_failure())

    def test_the_first_restart_onto_a_worker_with_output_id_counts(self):
        """Deploying: the web runs this code while the old worker (no output_id) is on air."""
        self.master.state.pop('output_id')
        self.on_air()
        self.master.set(output_id='output-1')
        self.assertEqual(self.coordinator.input_failure()['target']['id'], 'input-1')

    def test_a_newer_failure_of_masters_own_wins(self):
        self.on_air()
        self.master.restart()()
        self.coordinator.on_air()
        failure = {'target': {'id': 'input-9', **NBC}, 'error': 'TV-Thing input failed',
                   'at': time.time() + 1, 'was_on_air': True}
        self.master.set(output_id='output-2', last_input_failure=failure)
        self.assertEqual(self.coordinator.input_failure()['target']['id'], 'input-9')

    def test_status_reads_watch_too(self):
        self.on_air()
        self.master.restart()()
        self.coordinator.status()
        self.assertEqual(self.coordinator._lost['target']['id'], 'input-1')


class RestartRecoveryTests(unittest.TestCase):
    """The queue and master control together, wired as api.serve wires them."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        folder = Path(self.tmp.name)
        config = SimpleNamespace(
            master=MasterConfig(enabled=True, socket_path=folder / 'master.sock'),
            tv_thing=TvThingConfig(enabled=True),
            resolve_channel=lambda name: (0, SimpleNamespace(name=name)))
        self.master = RestartingMaster()
        self.controller = Mock()
        self.controller.play.return_value = VERIFIED
        self.roku = FakeTvRoku(self.controller)
        self.coordinator = SourceCoordinator(config, self.roku, Mock(), master=self.master)
        self.addCleanup(self.coordinator.close)
        self.queue = SourceQueue(folder / 'queue.json', self.coordinator.execute_queue,
                                 lambda *_: {'finished': False, 'status': 'Q4 2:00'},
                                 poll_seconds=.01, hold_poll_seconds=.01, retry_seconds=.05, start_worker=False,
                                 on_air=self.coordinator.on_air, input_failure=self.coordinator.input_failure,
                                 alternates=self.coordinator.alternates, roku_playing=self.coordinator.roku_playing,
                                 hold_lost_seconds=60)
        self.coordinator.queue = self.queue
        self.addCleanup(self.queue.close)
        self.queue.start()

    def wait(self, check, message=None, seconds=5):
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            if check():
                return
            time.sleep(.01)
        self.fail(message or repr([(i.title, i.status, i.gate_status, i.gate_detail) for i in self.queue.list()]))

    def on_air_id(self):
        return (self.master.request().get('on_air') or {}).get('id')

    def takes(self):
        return [body['prepared_id'] for action, body in self.master.calls if action == 'take']

    def the_game_on_air(self):
        """The schedule's game, and its OFF AIR backup waiting on the final, as on 2026-11-26."""
        game = self.queue.add_scheduled({'target': NBC, 'title': GAME['title'], 'kind': 'game', 'game': GAME,
                                         'run_at': soon(.05), 'skip_after': None, 'key': 'k|game'})
        self.queue.add_scheduled({'target': OFF_AIR, 'title': 'OFF AIR', 'kind': 'backup', 'after_game': GAME,
                                  'run_at': soon(.05), 'skip_after': soon(3600), 'key': 'k|backup'})
        self.queue.resume()
        self.wait(lambda: self.on_air_id() == 'input-1')
        self.wait(lambda: self.queue.get(game.id).status == 'succeeded')
        return game

    def restart(self):
        started = self.master.restart()
        time.sleep(.1)  # The queue reads the stopped worker meanwhile.
        started()

    def test_a_restart_mid_game_puts_the_game_back_on_without_navigating(self):
        self.the_game_on_air()
        navigations = list(self.roku.navigations)
        self.restart()
        self.wait(lambda: self.on_air_id() == 'input-2', 'the game went back on')
        self.assertEqual(self.master.state['on_air']['channel_id'], 'NBC')
        self.assertEqual(self.roku.navigations, navigations, 'the Roku still plays NBC: no navigation')
        again = next(i for i in self.queue.list() if i.recovery)
        self.assertEqual((again.title, again.kind, again.schedule_key, again.status),
                         (GAME['title'], 'game', 'k|game', 'succeeded'))
        self.assertIn(STARTED_OVER, again.gate_detail)
        backup = next(i for i in self.queue.list() if i.title == 'OFF AIR')
        self.assertEqual(backup.status, 'queued', 'the backup still waits for the final')
        self.assertFalse(self.queue.status()['paused'])

    def test_a_paused_queue_leaves_the_test_card_to_the_operator(self):
        self.the_game_on_air()
        self.queue.pause()
        self.restart()
        time.sleep(.3)
        self.assertIsNone(self.on_air_id())
        self.assertEqual(self.takes(), ['input-1'])

    def test_a_manual_fallback_before_the_restart_stays_on_the_test_card(self):
        self.the_game_on_air()
        self.coordinator.request('fallback')
        self.coordinator.thread.join(3)
        self.queue.resume()
        time.sleep(.1)
        self.restart()
        time.sleep(.3)
        self.assertIsNone(self.on_air_id())
        self.assertEqual(self.takes(), ['input-1'])

    def test_a_held_take_goes_back_on_at_once_not_after_the_test_card_timer(self):
        held = self.queue.add_target(NBC, 'now', hold_end={'until': soon(3600)})
        self.queue.resume()
        self.wait(lambda: self.on_air_id() == 'input-1')
        self.wait(lambda: (self.queue.status()['hold'] or {}).get('input_id') == 'input-1')
        self.restart()
        # hold_lost_seconds is 60 here: only the restart's report puts it back this soon.
        self.wait(lambda: self.on_air_id() == 'input-2', 'the held take went back on')
        self.wait(lambda: (self.queue.status()['hold'] or {}).get('input_id') == 'input-2')
        again = [i for i in self.queue.list() if i.status == 'succeeded' and i.id != held.id]
        self.assertEqual([i.target['channel_id'] for i in again], ['NBC'])
        self.assertEqual(self.takes(), ['input-1', 'input-2'])


class TakeCurrentFirstTests(unittest.TestCase):
    """Queue what's on now (take-current) goes to the head of Up next."""

    setUp = programming_tests.ProgrammingTests.setUp
    load = programming_tests.ProgrammingTests.load
    grid = programming_tests.ProgrammingTests.grid

    def waiting_backup(self):
        """An OFF AIR backup gated on a game's final, at the head of Up next since noon."""
        return self.queue.add_scheduled({'key': 'backup', 'run_at': (NOON - timedelta(hours=1)).isoformat(),
                                         'target': OFF_AIR, 'title': 'OFF AIR', 'kind': 'backup',
                                         'skip_after': (NOON + timedelta(hours=3)).isoformat(), 'after_game': GAME})

    def test_first_puts_what_is_on_now_ahead_of_an_entry_waiting_on_a_game(self):
        self.load(self.grid(wed=[(cell(11), cell(14), 'news')]))
        backup = self.waiting_backup()
        added = self.programming.take_current(NOON, first=True)
        self.assertEqual([i.id for i in self.queue.list() if i.status == 'queued'], [added[0].id, backup.id])

    def test_without_first_it_waited_behind_the_backup(self):
        """What the endpoint did on 2026-11-26: the game queued behind its own backup."""
        self.load(self.grid(wed=[(cell(11), cell(14), 'news')]))
        backup = self.waiting_backup()
        added = self.programming.take_current(NOON)
        self.assertEqual([i.id for i in self.queue.list() if i.status == 'queued'], [backup.id, added[0].id])

    def test_the_endpoint_asks_for_the_head(self):
        programming = Mock()
        programming.take_current.return_value = []
        config = SimpleNamespace(server=SimpleNamespace(api_key=None), channels=(),
                                 master=MasterConfig(socket_path=Path(self.tmp.name) / 'master.sock'))
        handler = object.__new__(handler_factory(config, SimpleNamespace(feedback=None), SimpleNamespace(),
                                                 playout=self.queue, programming=programming))
        handler.path, handler._authorize = '/v1/programming/take-current', lambda: True
        handler._body, handler._json = Mock(return_value={}), Mock()
        handler.do_POST()
        self.assertEqual(int(handler._json.call_args[0][0]), 202)
        programming.take_current.assert_called_once_with(first=True)


class WorkerOutputIdTests(unittest.TestCase):
    def worker(self):
        config = SimpleNamespace(master=MasterConfig(enabled=True), tv_thing=TvThingConfig(enabled=True))
        worker = MasterWorker(config, tv=Mock(), status_reader=lambda: {"ready": True, "source": {"id": "publisher"}})
        output = Mock()
        output.healthy.return_value = True
        output.status.return_value = {}
        output.poll.side_effect = lambda: worker.stopping.set()
        worker.media_factory = Mock(return_value=output)
        return worker

    def test_each_worker_and_each_rebuilt_output_has_its_own_id(self):
        first, second = self.worker(), self.worker()
        self.assertIsNone(first.status()['output_id'], 'no output yet')
        first.run()
        second.run()
        self.assertRegex(first.status()['output_id'], '^[0-9a-f]{32}$')
        self.assertNotEqual(first.status()['output_id'], second.status()['output_id'])

    def test_a_rebuilt_output_has_a_new_id(self):
        worker, ids = self.worker(), []
        broken, rebuilt = Mock(), worker.media_factory.return_value
        broken.healthy.return_value = True
        broken.status.return_value = {}

        def fail():
            ids.append(worker.status()['output_id'])
            raise MasterStreamError('publisher disconnected')
        broken.poll.side_effect = fail
        rebuilt.poll.side_effect = lambda: (ids.append(worker.status()['output_id']), worker.stopping.set())
        worker.media_factory = Mock(side_effect=[broken, rebuilt])
        worker.stopping.wait = lambda timeout=None: False  # No back-off in a test.
        worker.run()
        self.assertEqual(len(ids), 2)
        self.assertTrue(all(ids))
        self.assertNotEqual(*ids)


if __name__ == '__main__':
    unittest.main()
