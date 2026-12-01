"""Part of a library file (start and end on a target), seeking the file on air, and stills
for the Sources page (2026-11-30)."""
from datetime import timedelta
from pathlib import Path
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

from roku_stream.config import LibraryConfig, LibraryRoot, MasterConfig, TvThingConfig
from roku_stream.errors import ChannelNotFoundError, ConfigError
from roku_stream.library import FileLease, Frames, MediaLibrary, describe_episode, episode_label, library_target
from roku_stream.master_worker import MasterWorker
from roku_stream import playback

PLAYABLE = {'probe': 'ok', 'playable': True, 'reason': None, 'duration': 1200.0}
TARGET = {'source_id': 'library', 'channel_id': 'rec/a.mp4'}


class PartTargetTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        (root / 'a.mp4').write_bytes(b'x')
        self.config = LibraryConfig(True, (LibraryRoot('rec', 'Recordings', root),))
        self.library = MediaLibrary(self.config, root / 'cache.json', prober=lambda path: PLAYABLE, start_worker=False)
        item = self.library.listing()['items'][0]
        self.library.probes[item['id']] = {**PLAYABLE, 'identity': self.library.items[item['id']]['identity']}

    def test_start_and_end_are_kept_rounded(self):
        self.assertEqual(library_target({**TARGET, 'start': 61.26, 'end': 600}),
                         {**TARGET, 'start': 61.3, 'end': 600.0})
        self.assertEqual(library_target({**TARGET, 'start': 0}), TARGET)   # the top: nothing to say

    def test_bad_parts_are_refused(self):
        for part in ({'start': -1}, {'start': True}, {'start': '5'}, {'end': 5}, {'start': 100, 'end': 105},
                     {'end': 49 * 3600}):
            with self.subTest(part=part), self.assertRaises(ConfigError):
                library_target({**TARGET, **part})

    def test_the_library_checks_a_part_against_the_file(self):
        self.assertEqual(self.library.target({**TARGET, 'start': 30, 'end': 1199.8}), {**TARGET, 'start': 30.0})
        self.assertEqual(self.library.target({**TARGET, 'end': 900})['end'], 900.0)
        with self.assertRaises(ConfigError):
            self.library.target({**TARGET, 'start': 1195})

    def test_projection_counts_only_the_part(self):
        item = SimpleNamespace(target={**TARGET, 'start': 100.0, 'end': 400.0}, id='q1', hold_end=None, game=None)
        fill = playback._fill(item, lambda channel: 1200.0, lambda channel: 'A', lambda game: None)
        self.assertEqual(fill.length, timedelta(seconds=300))
        item.target = {**TARGET, 'start': 1000.0}
        self.assertEqual(playback._fill(item, lambda channel: 1200.0, lambda channel: 'A', lambda game: None).length,
                         timedelta(seconds=200))


class EpisodeNameTests(unittest.TestCase):
    def test_release_names_read_as_episodes(self):
        cases = {
            'Seinfeld/Season 9/Seinfeld.S09E04.The.Blood.DVDRip.x264-DiGG-Obfuscated.mkv': ('Seinfeld', 9, 4, None, 'The Blood'),
            'Seinfeld/Season 7/Seinfeld.S07E21-22.The.Bottle.Deposit.DVDRip.x264-DiGG.mkv': ('Seinfeld', 7, 21, 22, 'The Bottle Deposit'),
            "How It's Made/Season 9/How It's Made S09E11 Tequila, Waterbeds, Flip Flops, Silver.mkv":
                ("How It's Made", 9, 11, None, 'Tequila, Waterbeds, Flip Flops, Silver'),
            "How It's Made/Season 27/How.Its.Made.S27E09.720p.HDTV.x264-DHD-Obfuscated.mkv": ("How It's Made", 27, 9, None, None),
            'Nathan.for.You.S01E02.REPACK.1080p.AMZN.WEB-DL.DDP2.0.H.264-Kitsune.mkv': ('Nathan for You', 1, 2, None, None),
        }
        for path, (series, season, number, last, name) in cases.items():
            with self.subTest(path=path):
                self.assertEqual(describe_episode(path), {'series': series, 'season': season, 'number': number,
                                                          'last': last, 'name': name})
        for path in ('Jeopardy! - 7.1 WJLA - 2026-09-24 1930 (2).mp4', 'Asia/Hong Kong tram, full tour.mp4', 'Show/[Grp]Show_-_01.mkv'):
            self.assertIsNone(describe_episode(path))

    def test_episode_label(self):
        self.assertEqual(episode_label({'episode': describe_episode('Seinfeld/Season 7/Seinfeld.S07E21-22.The.Bottle.Deposit.mkv')}),
                         'Seinfeld · 7×21–22 The Bottle Deposit')
        self.assertIsNone(episode_label({'title': 'Jeopardy!'}))


class SeekTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        for name in ('a.mp4', 'b.mp4'):
            (root / name).write_bytes(b'x')
        self.library = LibraryConfig(True, (LibraryRoot('rec', 'Recordings', root),))
        config = SimpleNamespace(master=MasterConfig(enabled=True), tv_thing=TvThingConfig(enabled=False), library=self.library)
        self.worker = MasterWorker(config, tv=Mock(), status_reader=lambda: {'ready': True, 'source': {'id': 'p'}})
        self.worker.output = Mock()
        self.worker.output.healthy.return_value = True
        self.worker.output.status.return_value = {}
        self.worker.publisher_ready = True
        self.worker.output_started = time.monotonic()
        self.worker._refresh()

    def on_air(self, position=100.0, duration=1200.0, **target):
        decoder = Mock(cued=False, started=True, finished=False, frozen=False, START_TIMEOUT=1)
        decoder.ready.return_value = True
        decoder.status.return_value = {}
        decoder.progress.return_value = {'position_seconds': position, 'duration_seconds': duration}
        decoder.freeze.return_value = True
        lease = FileLease(self.library, {**TARGET, **target})
        self.worker.inputs['a'] = {'lease': lease, 'decoder': decoder, 'slot': 1, 'was_ready': True, 'check_at': 0,
                                   'url': lease.uri}
        self.worker.active = 'a'
        return decoder

    def test_seek_holds_the_picture_then_moves_the_file(self):
        decoder = self.on_air()
        self.assertEqual(self.worker.submit('seek', {'seconds': 500}), {'accepted': True})
        self.worker._tick()
        decoder.freeze.assert_called_once()
        decoder.thaw.assert_called_once_with(500.0)

    def test_seek_by_counts_from_where_the_file_is_and_stays_inside_it(self):
        decoder = self.on_air(position=100.0)
        self.worker.submit('seek', {'by': -300})
        self.worker._tick()
        decoder.thaw.assert_called_once_with(0.0)
        decoder.thaw.reset_mock()
        self.worker.submit('seek', {'by': 5000})
        self.worker._tick()
        decoder.thaw.assert_called_once_with(1200.0 - MasterWorker.SEEK_END_MARGIN)

    def test_the_latest_seek_wins(self):
        decoder = self.on_air()
        self.worker.submit('seek', {'seconds': 200})
        self.worker.submit('seek', {'seconds': 300})
        self.worker._tick()
        decoder.thaw.assert_called_once_with(300.0)

    def test_seek_needs_a_library_file_on_air_out_of_its_breaks(self):
        self.assertFalse(self.worker.submit('seek', {'seconds': 10})['accepted'])
        decoder = self.on_air()
        self.worker.inputs['a']['breaks'] = {'state': 'held', 'points': [{'at': 90, 'resume': 91}], 'index': 0}
        self.assertIn('ad break', self.worker.submit('seek', {'seconds': 10})['reason'])
        for body in ({}, {'seconds': -1}, {'seconds': 1, 'by': 1}, {'by': 'x'}, {'to': 3}):
            with self.subTest(body=body), self.assertRaises(ConfigError):
                self.worker.submit('seek', body)
        decoder.freeze.assert_not_called()

    def test_a_show_plans_its_breaks_again_from_the_new_place(self):
        decoder = self.on_air(ad_breaks=60)
        breaks = Mock()
        self.worker._ad_break = lambda: breaks
        plan = {'state': 'armed', 'points': [{'at': 300, 'resume': 301}, {'at': 700, 'resume': 701}, {'at': 1000, 'resume': 1001}],
                'index': 0, 'seconds': 60, 'aired': 0, 'skipped': 0, 'since': None}
        self.worker.inputs['a']['breaks'] = plan
        self.worker.submit('seek', {'seconds': 800})
        self.worker._seek_step()
        decoder.stop_at.assert_called_with(None)
        breaks.fill_unprime.assert_called_once()
        self.assertEqual((plan['state'], plan['index']), ('play', 2))
        self.worker.submit('seek', {'seconds': 10})
        self.worker._seek_step()
        self.assertEqual(plan['index'], 0)   # rewound before the first: all three to come again

    def test_prepare_passes_the_part_to_the_file_decoder(self):
        made = []

        class Decoder:
            cued = started = finished = False
            START_TIMEOUT = 1

            def __init__(self, output, slot, url, **options):
                made.append(options)

            def ready(self):
                return True

            def poll(self):
                pass

            def cue(self):
                self.cued = True

            def status(self):
                return {}

            def close(self):
                pass

            def progress(self):
                return {}

        self.worker.file_decoder_factory = Decoder
        self.worker._prepare(library_target({**TARGET, 'start': 120, 'end': 600}))
        self.worker._prepare(dict(TARGET))
        self.assertEqual(made, [{'start_seconds': 120.0, 'end_seconds': 600.0}, {}])


class FramesTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name) / 'media'
        root.mkdir()
        (root / 'a.mp4').write_bytes(b'x')
        self.config = LibraryConfig(True, (LibraryRoot('rec', 'Recordings', root),))
        self.calls = []

    def runner(self, command, **_):
        self.calls.append(command)
        Path(command[-1]).write_bytes(b'JPEG' + command[command.index('-ss') + 1].encode())
        return SimpleNamespace(returncode=0)

    def test_a_still_is_made_once_then_kept(self):
        frames = Frames(self.config, Path(self.tmp.name) / 'frames', runner=self.runner)
        self.assertEqual(frames.still('rec/a.mp4', 61.7), b'JPEG61')
        self.assertEqual(frames.still('rec/a.mp4', 61.2), b'JPEG61')
        self.assertEqual(len(self.calls), 1)
        self.assertIn('scale=320:-2', self.calls[0])
        self.assertEqual(self.calls[0][:3], ['nice', '-n', '15'])

    def test_bad_asks_are_refused(self):
        frames = Frames(self.config, Path(self.tmp.name) / 'frames', runner=self.runner)
        for args in (('rec/a.mp4', -1), ('rec/a.mp4', 5, 333), ('rec/../a.mp4', 5)):
            with self.subTest(args=args), self.assertRaises((ConfigError, ChannelNotFoundError)):
                frames.still(*args)
        self.assertEqual(self.calls, [])


if __name__ == '__main__':
    unittest.main()
