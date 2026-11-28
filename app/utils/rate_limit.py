"""Límite deslizante por IP para una instancia de la aplicación."""

from collections import deque
from math import ceil
from threading import Lock
from time import monotonic


class LoginRateLimiter:
    def __init__(self, limit=5, window_seconds=60, max_addresses=4096, clock=monotonic):
        self.limit = limit
        self.window_seconds = window_seconds
        self.max_addresses = max_addresses
        self.clock = clock
        self._attempts: dict[str, deque[float]] = {}
        self._lock = Lock()

    def retry_after(self, address: str) -> int | None:
        with self._lock:
            now = self.clock()
            # Eliminar ventanas vencidas y limitar el tamaño de la memoria.
            for key, attempts in list(self._attempts.items()):
                while attempts and attempts[0] <= now - self.window_seconds:
                    attempts.popleft()
                if not attempts:
                    del self._attempts[key]
            attempts = self._attempts.get(address)
            if attempts is None:
                if len(self._attempts) >= self.max_addresses:
                    oldest = min(values[0] for values in self._attempts.values())
                    return max(1, ceil(oldest + self.window_seconds - now))
                attempts = self._attempts[address] = deque()
            if len(attempts) >= self.limit:
                return max(1, ceil(attempts[0] + self.window_seconds - now))
            attempts.append(now)
            return None
