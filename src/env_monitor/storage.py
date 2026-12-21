"""Persistence: an in-memory store and an atomic JSON-file store.

Both expose the same dict-shaped state::

    {"stations": [...], "sensors": [...], "readings": [...], "alerts": [...]}

so the API layer does not care which backend is in use.
"""
from __future__ import annotations

import copy
import json
import os
import tempfile
from typing import Any, Dict

EMPTY_STATE: Dict[str, Any] = {
    "stations": [], "sensors": [], "readings": [], "alerts": [],
}


def empty_state() -> Dict[str, Any]:
    return copy.deepcopy(EMPTY_STATE)


def _normalise(state: Any) -> Dict[str, Any]:
    if not isinstance(state, dict):
        raise ValueError("stored state must be a JSON object")
    result = empty_state()
    for key in result:
        value = state.get(key, [])
        if not isinstance(value, list):
            raise ValueError(f"stored state field {key!r} must be a list")
        result[key] = value
    return result


class MemoryStore:
    """Volatile store; useful for tests, demos and embedding."""

    def __init__(self, initial: Dict[str, Any] | None = None) -> None:
        self._state = _normalise(initial) if initial else empty_state()

    def load(self) -> Dict[str, Any]:
        return copy.deepcopy(self._state)

    def save(self, state: Dict[str, Any]) -> None:
        self._state = _normalise(copy.deepcopy(state))


class JsonFileStore:
    """JSON file store with atomic replace (write temp file, then rename)."""

    def __init__(self, path: str) -> None:
        self.path = path

    def exists(self) -> bool:
        return os.path.exists(self.path)

    def load(self) -> Dict[str, Any]:
        if not self.exists():
            return empty_state()
        with open(self.path, "r", encoding="utf-8") as handle:
            return _normalise(json.load(handle))

    def save(self, state: Dict[str, Any]) -> None:
        state = _normalise(state)
        directory = os.path.dirname(os.path.abspath(self.path))
        os.makedirs(directory, exist_ok=True)
        fd, tmp_path = tempfile.mkstemp(dir=directory, suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(state, handle, ensure_ascii=False, indent=2,
                          sort_keys=True)
                handle.write("\n")
            os.replace(tmp_path, self.path)
        except BaseException:
            if os.path.exists(tmp_path):
                os.unlink(tmp_path)
            raise
