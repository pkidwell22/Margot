"""In-memory implementations of research state and event buffer stores."""

from typing import Any, Dict, Generic, List, Optional, TypeVar

from .state_store import ResearchEventBufferStore, ResearchSessionStore

T = TypeVar("T")


class InMemorySessionStore(ResearchSessionStore[T]):
    """Dict-backed session store with the same semantics as the old module-level dicts."""

    def __init__(self) -> None:
        self._data: Dict[str, T] = {}

    async def get(self, session_id: str) -> Optional[T]:
        return self._data.get(session_id)

    async def set(self, session_id: str, data: T) -> None:
        self._data[session_id] = data

    async def delete(self, session_id: str) -> None:
        self._data.pop(session_id, None)

    async def list_ids(self) -> List[str]:
        return list(self._data.keys())

    async def size(self) -> int:
        return len(self._data)

    async def items(self) -> List[tuple[str, T]]:
        return list(self._data.items())


class InMemoryEventBufferStore(ResearchEventBufferStore):
    """Dict-backed event buffer store."""

    def __init__(self) -> None:
        self._buffers: Dict[str, List[dict]] = {}

    async def append(self, session_id: str, event: dict) -> None:
        if session_id not in self._buffers:
            self._buffers[session_id] = []
        self._buffers[session_id].append(event)

    async def drain(self, session_id: str) -> List[dict]:
        return self._buffers.pop(session_id, [])

    async def peek(self, session_id: str, limit: int = 0) -> List[dict]:
        buf = self._buffers.get(session_id, [])
        if limit > 0:
            return buf[:limit]
        return list(buf)

    async def clear(self, session_id: str) -> None:
        self._buffers.pop(session_id, None)

    async def size(self, session_id: str) -> int:
        return len(self._buffers.get(session_id, []))

    async def list_ids(self) -> List[str]:
        return list(self._buffers.keys())
