"""Bounded, in-memory cache for synthesized audio clips (MP3 or WAV)."""

from collections import OrderedDict
from concurrent.futures import Future
from threading import Lock


class AudioCache:
    def __init__(self, max_clips=500, max_bytes=100_000_000):
        self.max_clips = max_clips
        self.max_bytes = max_bytes
        self._clips = OrderedDict()
        self._pending = {}
        self._bytes = 0
        self._last_played = None
        self._lock = Lock()

    def snapshot(self):
        with self._lock:
            return {"ready": list(self._clips), "pending": list(self._pending)}

    def _remove(self, key):
        self._bytes -= len(self._clips.pop(key))

    def _remember(self, key, audio, prefetch):
        if len(audio) >= self.max_bytes:
            return
        self._clips[key] = audio
        self._bytes += len(audio)
        if not prefetch:
            self._last_played = key
        count, size = len(self._clips), self._bytes
        count_target = self.max_clips // 2 if count >= self.max_clips else count
        size_target = self.max_bytes // 2 if size >= self.max_bytes else size

        if count > count_target or size > size_target:
            for oldest in tuple(self._clips):
                if len(self._clips) <= count_target and self._bytes <= size_target:
                    break
                if oldest != self._last_played and oldest != key:
                    self._remove(oldest)
            # If a large prefetched clip would displace the one just played, drop the prefetch.
            if len(self._clips) > self.max_clips or self._bytes > self.max_bytes:
                self._remove(key)

    def get_or_create(self, key, synthesize, *, prefetch=False):
        with self._lock:
            if key in self._clips:
                if not prefetch:
                    self._clips.move_to_end(key)
                    self._last_played = key
                return self._clips[key]
            pending = self._pending.get(key)
            leader = pending is None
            if leader:
                pending = self._pending[key] = Future()

        if leader:
            try:
                audio = synthesize()
                with self._lock:
                    self._remember(key, audio, prefetch)
                pending.set_result(audio)
            except BaseException as error:
                pending.set_exception(error)
            finally:
                with self._lock:
                    del self._pending[key]

        audio = pending.result()
        if not prefetch:
            with self._lock:
                if key in self._clips:
                    self._clips.move_to_end(key)
                    self._last_played = key
        return audio
