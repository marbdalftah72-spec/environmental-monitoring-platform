"""A tiny synchronous publish/subscribe event bus with history.

Subsystems publish domain events (``station.added``, ``reading.ingested``,
``alert.raised`` ...). Subscribers are plain callables taking one dict.
A failing subscriber never breaks publishing; its error is recorded.
"""
from __future__ import annotations

from collections import defaultdict, deque
from typing import Callable, Deque, Dict, List

from .models import utcnow_iso

Handler = Callable[[dict], None]


class EventBus:
    def __init__(self, history_size: int = 500) -> None:
        self._handlers: Dict[str, List[Handler]] = defaultdict(list)
        self._wildcard: List[Handler] = []
        self._history: Deque[dict] = deque(maxlen=history_size)
        self.errors: List[dict] = []

    def subscribe(self, event_type: str, handler: Handler) -> Handler:
        if event_type == "*":
            self._wildcard.append(handler)
        else:
            self._handlers[event_type].append(handler)
        return handler

    def unsubscribe(self, event_type: str, handler: Handler) -> bool:
        bucket = self._wildcard if event_type == "*" else self._handlers.get(event_type, [])
        if handler in bucket:
            bucket.remove(handler)
            return True
        return False

    def publish(self, event_type: str, payload: dict | None = None) -> dict:
        event = {"type": event_type, "at": utcnow_iso(),
                 "payload": dict(payload or {})}
        self._history.append(event)
        for handler in list(self._handlers.get(event_type, [])) + list(self._wildcard):
            try:
                handler(event)
            except Exception as exc:  # subscriber isolation
                self.errors.append({"type": event_type, "error": repr(exc)})
        return event

    def history(self, event_type: str | None = None) -> List[dict]:
        if event_type is None:
            return list(self._history)
        return [e for e in self._history if e["type"] == event_type]

    def clear(self) -> None:
        self._history.clear()
        self.errors.clear()
