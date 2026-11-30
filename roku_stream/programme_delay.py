"""One bounded programme delay, shared by ad analysis and live captioning.

Selection and decoding continue on the source timeline. Both output tracks are
released on the same delayed timeline, with their original timestamp and route.
Increasing lookahead fills the gap with a held picture and silence; it never
rewinds a timestamp or blocks decoding. Decreasing it waits for a worker restart.
"""
from collections import deque
import ctypes
import threading

SECOND = 1_000_000_000
_PYG_BOXED_OFFSET = object.__basicsize__     # PyObject_HEAD size (16 on 64-bit CPython)


class _GstMapInfo(ctypes.Structure):
    _fields_ = [
        ('memory', ctypes.c_void_p),
        ('flags', ctypes.c_int),
        ('data', ctypes.c_void_p),
        ('size', ctypes.c_size_t),
        ('maxsize', ctypes.c_size_t),
        ('user_data', ctypes.c_void_p * 4),
        ('_gst_reserved', ctypes.c_void_p * 4),
    ]


_LIBGST = None


def _gst_c_api():
    """Load libgstreamer C map/copy symbols once; returns None if unavailable."""
    global _LIBGST
    if _LIBGST is not None:
        return _LIBGST or None
    try:
        lib = ctypes.CDLL('libgstreamer-1.0.so.0')
        lib.gst_buffer_map.argtypes = [ctypes.c_void_p, ctypes.POINTER(_GstMapInfo), ctypes.c_int]
        lib.gst_buffer_map.restype = ctypes.c_int
        lib.gst_buffer_unmap.argtypes = [ctypes.c_void_p, ctypes.POINTER(_GstMapInfo)]
        lib.gst_buffer_unmap.restype = None
        lib.gst_buffer_copy_into.argtypes = [
            ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int, ctypes.c_size_t, ctypes.c_ssize_t,
        ]
        lib.gst_buffer_copy_into.restype = ctypes.c_int
        _LIBGST = lib
    except OSError:
        _LIBGST = False
    return _LIBGST or None


class BufferPoolCopier:
    """Copies fixed-size GstBuffers into a reusable Gst.BufferPool (avoids ~20k/s mmap page faults).

    Self-tests PyGBoxed pointer extraction once on an 8-byte buffer and falls back cleanly to
    ``buffer.copy_deep()`` for unit test stand-in buffers, variable sizes, or any runtime mismatch.
    """

    def __init__(self, gst):
        self.gst = gst
        self._lock = threading.Lock()
        self._pool = None
        self._size = 0
        self._lib = None
        self._ok = None      # None = untested, True = verified, False = fallback to copy_deep()

    def _verify(self):
        if self._ok is not None:
            return self._ok
        lib = _gst_c_api()
        if lib is None or not hasattr(self.gst, 'BufferPool') or not hasattr(self.gst, 'Buffer'):
            self._ok = False
            return False
        try:
            src = self.gst.Buffer.new_allocate(None, 8, None)
            dst = self.gst.Buffer.new_allocate(None, 8, None)
            src.fill(0, b'VVPOOLOK')
            s_ptr = ctypes.c_void_p.from_address(id(src) + _PYG_BOXED_OFFSET).value
            d_ptr = ctypes.c_void_p.from_address(id(dst) + _PYG_BOXED_OFFSET).value
            sm, dm = _GstMapInfo(), _GstMapInfo()
            if lib.gst_buffer_map(s_ptr, ctypes.byref(sm), 1):
                try:
                    if lib.gst_buffer_map(d_ptr, ctypes.byref(dm), 2):
                        try:
                            ctypes.memmove(dm.data, sm.data, 8)
                        finally:
                            lib.gst_buffer_unmap(d_ptr, ctypes.byref(dm))
                finally:
                    lib.gst_buffer_unmap(s_ptr, ctypes.byref(sm))
            self._ok = dst.extract_dup(0, 8) == b'VVPOOLOK'
            if self._ok:
                self._lib = lib
        except Exception:
            self._ok = False
        return self._ok

    def _pool_for(self, size):
        if self._pool is not None and self._size == size:
            return self._pool
        if self._pool is not None:
            self._pool.set_active(False)
            self._pool = None
        pool = self.gst.BufferPool.new()
        cfg = pool.get_config()
        self.gst.BufferPool.config_set_params(cfg, None, size, 0, 0)
        if not pool.set_config(cfg) or not pool.set_active(True):
            return None
        self._pool, self._size = pool, size
        return pool

    def copy(self, buffer):
        size = buffer.get_size()
        if size <= 0 or not self._verify():
            return buffer.copy_deep()
        with self._lock:
            pool = self._pool_for(size)
        if pool is None:
            return buffer.copy_deep()
        ok, dst = pool.acquire_buffer(None)
        if ok != self.gst.FlowReturn.OK or dst is None:
            return buffer.copy_deep()
        lib = self._lib
        s_ptr = ctypes.c_void_p.from_address(id(buffer) + _PYG_BOXED_OFFSET).value
        d_ptr = ctypes.c_void_p.from_address(id(dst) + _PYG_BOXED_OFFSET).value
        # Copy FLAGS (1) | TIMESTAMPS (2) | META (4) = 7 without replacing pooled memory.
        lib.gst_buffer_copy_into(d_ptr, s_ptr, 7, 0, -1)
        sm, dm = _GstMapInfo(), _GstMapInfo()
        copied = False
        if lib.gst_buffer_map(s_ptr, ctypes.byref(sm), 1):
            try:
                if lib.gst_buffer_map(d_ptr, ctypes.byref(dm), 2):
                    try:
                        if sm.size == dm.size == size:
                            ctypes.memmove(dm.data, sm.data, size)
                            copied = True
                    finally:
                        lib.gst_buffer_unmap(d_ptr, ctypes.byref(dm))
            finally:
                lib.gst_buffer_unmap(s_ptr, ctypes.byref(sm))
        return dst if copied else buffer.copy_deep()

    def close(self):
        with self._lock:
            if self._pool is not None:
                self._pool.set_active(False)
                self._pool = None
                self._size = 0


def retimable(gst, buffer):
    """A buffer of our own to re-timestamp, sharing the media (no data copied).

    In PyGObject, Gst.Buffer.copy() is g_boxed_copy, which for a GstBuffer only adds a
    reference: setting pts on the "copy" rewrites the original, which other branches
    (a tee's ad-mute tap) or an earlier push may still hold.
    """
    flags = getattr(gst, 'BufferCopyFlags', None)
    if flags is None or not hasattr(buffer, 'copy_region'):
        return buffer.copy()  # the unit tests' stand-in buffers
    return buffer.copy_region(flags.FLAGS | flags.TIMESTAMPS | flags.META | flags.MEMORY, 0, buffer.get_size())


class ProgrammeDelay:
    LEAD = 80_000_000
    # Ad mute's longest lookahead (12 s) plus its 1 s margin. The queue holds raw frames:
    # 720p60 I420 is ~83 MB a second, so 13 s is ~1.1 GB (1 GiB dropped frames past ~12.5 s).
    MAX_SECONDS = 13
    MAX_BYTES = 1536 * 1024 * 1024

    def __init__(self, output):
        self.output, self.gst = output, output.gst
        self.lock = threading.Lock()
        self.stopping = threading.Event()
        self.delay_ns = 0
        self.queues = {k: deque() for k in ('video', 'audio')}
        self.ends = {k: None for k in self.queues}
        self.last_due = {k: None for k in self.queues}
        self.filler = None
        self.bytes = 0
        self.dropped = 0
        self.drop_reasons = {'late': 0, 'overlap': 0, 'backwards': 0, 'capacity': 0}
        self.error = None
        self._video_pool = BufferPoolCopier(self.gst)
        self.thread = threading.Thread(target=self._run, name='programme-delay', daemon=True)

    def require(self, seconds):
        with self.lock:
            self.delay_ns = max(self.delay_ns, int(min(self.MAX_SECONDS, max(0, seconds)) * SECOND))

    def start(self):
        self.thread.start()

    def put(self, kind, buffer, pts, route):
        duration = buffer.duration
        if duration == self.gst.CLOCK_TIME_NONE or duration <= 0:
            duration = SECOND // self.output.fps if kind == 'video' else buffer.get_size() * SECOND // (48000 * 8)
        with self.lock:
            due = pts + self.delay_ns
            if self.last_due[kind] is not None and due < self.last_due[kind]:
                self.dropped += 1
                self.drop_reasons['backwards'] += 1
                return
            self.last_due[kind] = due
            copy = self._video_pool.copy(buffer) if kind == 'video' else buffer.copy_deep()
            if kind == 'video' and self.filler is None:
                self.filler = copy.copy_deep()
            self.queues[kind].append((due, duration, pts, route, copy))
            self.bytes += copy.get_size()
            # Hard bounds even if a source goes wild or downstream stops consuming.
            while self.bytes > self.MAX_BYTES or (self.queues[kind] and due - self.queues[kind][0][0] > (self.MAX_SECONDS + 1) * SECOND):
                oldest = min((k for k in self.queues if self.queues[k]), key=lambda k: self.queues[k][0][0])
                self.bytes -= self.queues[oldest].popleft()[-1].get_size()
                self.dropped += 1
                self.drop_reasons['capacity'] += 1

    def _next(self, kind, now):
        with self.lock:
            queue = self.queues[kind]
            while queue and queue[0][0] < now - SECOND:
                self.bytes -= queue.popleft()[-1].get_size()
                self.dropped += 1
                self.drop_reasons['late'] += 1
            if queue and queue[0][0] <= now + self.LEAD:
                due, duration, pts, route, buffer = queue.popleft()
                self.bytes -= buffer.get_size()
                end = self.ends[kind]
                if end is not None and due < end - 2_000_000:
                    self.dropped += 1
                    self.drop_reasons['overlap'] += 1
                    return None
                self.ends[kind] = due + duration
                if kind == 'video' and not queue:
                    # Only snapshot a filler when the queue drains empty; holding a second
                    # reference on every released frame leaves refcount=2 downstream, forcing
                    # overlaycomposition (crawl/clock/adbadge) to deep-copy every 720p60 frame.
                    self.filler = buffer.copy_deep()
                return buffer, due, duration, pts, route
            end = self.ends[kind]
            filler = self.queues['video'][0][-1] if (kind == 'video' and self.queues['video']) else self.filler
            if (filler if kind == 'video' else self.filler) is None or (end is not None and end > now + self.LEAD):
                return None
            if not queue and end is not None and now - end < SECOND:
                return None  # Normal inter-buffer jitter must not insert fake audio/video.
            # Keep publisher and viewers clocked while a new processing window fills.
            due = max(end or 0, now)
            duration = SECOND // self.output.fps if kind == 'video' else 20_000_000
            if queue:
                duration = min(duration, max(0, queue[0][0] - due))
            if duration <= 0:
                return None
            buffer = retimable(self.gst, filler) if kind == 'video' else self.gst.Buffer.new_wrapped(
                bytes(max(1, duration * 48000 // SECOND) * 8))
            self.ends[kind] = due + duration
            return buffer, due, duration, None, None

    def _run(self):
        while not self.stopping.wait(.005):
            try:
                now = self.output.running_time()
                for kind in self.queues:
                    item = self._next(kind, now)
                    if item:
                        self.output.release_programme(kind, *item)
                        item = None
            except Exception as exc:
                self.error = str(exc)

    def status(self):
        with self.lock:
            return {'seconds': self.delay_ns / SECOND, 'buffered_bytes': self.bytes,
                    'dropped_buffers': self.dropped, 'drop_reasons': dict(self.drop_reasons), 'error': self.error}

    def close(self):
        self.stopping.set()
        if self.thread.is_alive():
            self.thread.join(timeout=1)
        with self.lock:
            for queue in self.queues.values():
                queue.clear()
            self.filler = None
            self.bytes = 0
        self._video_pool.close()
