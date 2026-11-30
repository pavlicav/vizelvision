import unittest
from types import SimpleNamespace

from roku_stream.programme_delay import ProgrammeDelay, SECOND


class Buffer:
    duration = 100_000_000

    def copy_deep(self):
        return Buffer()

    copy = copy_deep

    def get_size(self):
        return 100


class ProgrammeDelayTests(unittest.TestCase):
    def delay(self):
        return ProgrammeDelay(SimpleNamespace(fps=10, gst=SimpleNamespace(CLOCK_TIME_NONE=-1)))

    def test_lookahead_is_maximum_not_sum_and_never_rewinds(self):
        delay = self.delay()
        delay.require(4)  # Ad lookahead plus its existing margin.
        delay.require(6)  # Whisper.
        self.assertEqual(delay.delay_ns, 6 * SECOND)
        delay.require(9)
        delay.require(0)
        self.assertEqual(delay.delay_ns, 9 * SECOND)

    def test_both_tracks_keep_original_time_and_share_the_same_delay(self):
        delay = self.delay()
        delay.require(6)
        for kind in ('audio', 'video'):
            delay.put(kind, Buffer(), SECOND, 'source')
            packet = delay._next(kind, 7 * SECOND)
            self.assertEqual(packet[1:], (7 * SECOND, 100_000_000, SECOND, 'source'))

    def test_normal_decoder_latency_does_not_generate_fill_or_drop_real_frames(self):
        delay = self.delay()
        delay.put('video', Buffer(), 0, 'source')
        self.assertEqual(delay._next('video', 200_000_000)[1], 0)
        self.assertIsNone(delay._next('video', 205_000_000))
        delay.put('video', Buffer(), 100_000_000, 'source')
        self.assertEqual(delay._next('video', 300_000_000)[1], 100_000_000)
        self.assertEqual(delay.dropped, 0)

    def test_fill_stops_at_the_first_delayed_frame_without_overlap(self):
        delay = self.delay()
        delay.require(6)
        delay.put('video', Buffer(), 0, 'source')
        for tick in range(61):
            packet = delay._next('video', tick * 100_000_000)
            if packet and packet[3] is not None:
                self.assertEqual(packet[1], 6 * SECOND)
                break
        else:
            self.fail('Real media was never released')
        self.assertEqual(delay.dropped, 0)

    def test_room_for_ad_mutes_longest_lookahead(self):
        # Ad mute's 12 s lookahead plus its 1 s margin; never more.
        delay = self.delay()
        delay.require(13)
        self.assertEqual(delay.delay_ns, 13 * SECOND)
        delay.require(30)
        self.assertEqual(delay.delay_ns, 13 * SECOND)
        for index in range(140):                   # 14 s of frames queued before any airs
            delay.put('video', Buffer(), index * 100_000_000, 'source')
        self.assertEqual(delay.dropped, 0)

    def test_the_byte_bound_holds_thirteen_seconds_of_720p60(self):
        frame = 1280 * 720 * 3 // 2                # I420
        self.assertGreater(ProgrammeDelay.MAX_BYTES, 13 * 60 * frame + 13 * 48000 * 8)

    def test_hard_memory_bound_keeps_recent_media(self):
        delay = self.delay()
        delay.MAX_BYTES = 250
        delay.require(6)
        for index in range(10):
            delay.put('video', Buffer(), index * 100_000_000, 'source')
        self.assertLessEqual(delay.bytes, 250)
        self.assertEqual(delay.dropped, 8)

    def test_buffer_pool_copier_preserves_data_and_timestamps_with_real_gst(self):
        try:
            from roku_stream.master import _gst
            gst = _gst()
        except Exception:
            self.skipTest('needs GStreamer (system python)')
        from roku_stream.programme_delay import BufferPoolCopier
        copier = BufferPoolCopier(gst)
        try:
            payload = bytes(range(256)) * 16
            src = gst.Buffer.new_allocate(None, len(payload), None)
            src.fill(0, payload)
            src.pts, src.duration = 42_000_000, 16_666_667
            copied = copier.copy(src)
            self.assertIsNot(copied, src)
            self.assertEqual(copied.extract_dup(0, len(payload)), payload)
            self.assertEqual((copied.pts, copied.duration), (42_000_000, 16_666_667))
            # Mutating src must not affect the pooled copy
            src.fill(0, b'\x00' * 16)
            self.assertEqual(copied.extract_dup(0, 16), payload[:16])
        finally:
            copier.close()

    def test_released_video_buffer_is_not_aliased_by_filler(self):
        delay = self.delay()
        delay.put('video', Buffer(), 0, 'source')
        delay.put('video', Buffer(), 100_000_000, 'source')
        first = delay._next('video', 200_000_000)[0]
        self.assertIsNot(first, delay.filler)
        second = delay._next('video', 300_000_000)[0]
        # Queue drained empty: filler updated as an independent copy, never aliasing released buffer.
        self.assertIsNotNone(delay.filler)
        self.assertIsNot(second, delay.filler)


if __name__ == '__main__':
    unittest.main()
