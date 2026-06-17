"""CircuitBreaker — 三态熔断机"""
from __future__ import annotations
import time, threading
from dataclasses import dataclass, field
from enum import Enum
from typing import Callable, Any

class CBState(str, Enum):
    CLOSED = "closed"; OPEN = "open"; HALF_OPEN = "half_open"

@dataclass
class CircuitBreaker:
    fail_threshold: int = 3
    cooldown_seconds: float = 60.0
    half_open_max: int = 1
    name: str = "default"
    _state: CBState = CBState.CLOSED
    _fail_count: int = 0
    _opened_at: float = 0.0
    _half_open_in_flight: int = 0
    _lock: threading.Lock = field(default_factory=threading.Lock)

    def allow(self) -> bool:
        with self._lock:
            if self._state == CBState.CLOSED: return True
            if self._state == CBState.OPEN:
                if time.time() - self._opened_at >= self.cooldown_seconds:
                    self._state = CBState.HALF_OPEN
                    self._half_open_in_flight = 0
                    self._half_open_in_flight += 1
                    return True
                return False
            if self._half_open_in_flight < self.half_open_max:
                self._half_open_in_flight += 1
                return True
            return False

    def record_success(self):
        with self._lock:
            self._state = CBState.CLOSED; self._fail_count = 0; self._half_open_in_flight = 0

    def record_failure(self):
        with self._lock:
            self._fail_count += 1
            if self._state == CBState.HALF_OPEN:
                self._state = CBState.OPEN; self._opened_at = time.time()
            elif self._fail_count >= self.fail_threshold:
                self._state = CBState.OPEN; self._opened_at = time.time()

    def state(self) -> dict:
        with self._lock:
            return {"name": self.name, "state": self._state.value,
                    "fail_count": self._fail_count, "opened_at": self._opened_at,
                    "cooldown_remaining": max(0,
                        self.cooldown_seconds - (time.time() - self._opened_at)
                    ) if self._state == CBState.OPEN else 0}

_breakers: dict[str, CircuitBreaker] = {}
_breakers_lock = threading.Lock()

def get_breaker(name, **kw):
    with _breakers_lock:
        if name not in _breakers: _breakers[name] = CircuitBreaker(name=name, **kw)
        return _breakers[name]

def all_breakers():
    return [b.state() for b in _breakers.values()]
