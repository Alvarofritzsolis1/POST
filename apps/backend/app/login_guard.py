"""Bounded, thread-safe process-local login admission control."""
from collections import deque
from threading import Lock
from time import monotonic
from hashlib import sha256


class LoginGuard:
    def __init__(self, limit=8, window=600, max_keys=16384, clock=monotonic):
        if limit < 1 or window <= 0 or max_keys < 1:
            raise ValueError("Invalid login guard limits")
        self.limit = limit
        self.window = window
        self.max_keys = max_keys
        self.clock = clock
        self._entries = {}
        self._lock = Lock()
        self._next_sweep = 0

    @staticmethod
    def _key(identifier):
        return sha256(identifier.encode("utf-8")).digest()

    def _expire(self, queue, now):
        while queue and now - queue[0][0] >= self.window:
            queue.popleft()

    def reserve(self, identifier):
        """Reserve a slot before costly password verification; None means deny."""
        key = self._key(identifier)
        with self._lock:
            now = self.clock()
            if now >= self._next_sweep:
                for existing, queue in list(self._entries.items()):
                    self._expire(queue, now)
                    if not queue:
                        del self._entries[existing]
                self._next_sweep = now + min(60, self.window)
            queue = self._entries.get(key)
            if queue is None:
                if len(self._entries) >= self.max_keys:
                    return None
                queue = self._entries[key] = deque()
            self._expire(queue, now)
            if len(queue) >= self.limit:
                return None
            token = object()
            queue.append((now, token))
            return token

    def release_success(self, identifier, token):
        """Release only this successful request, never concurrent failures."""
        key = self._key(identifier)
        with self._lock:
            queue = self._entries.get(key)
            if queue is None:
                return
            for entry in queue:
                if entry[1] is token:
                    queue.remove(entry)
                    break
            if not queue:
                del self._entries[key]

    def clear(self):
        with self._lock:
            self._entries.clear()
            self._next_sweep = 0
