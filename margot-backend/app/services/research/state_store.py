"""Abstract interfaces for research session and event buffer storage.

These interfaces decouple research routers/orchestrators from their
storage backend. The default implementation is in-memory (memory_store.py);
a future Redis adapter can be swapped in via config.
"""

from abc import ABC, abstractmethod
from typing import Any, Dict, Generic, List, Optional, TypeVar

T = TypeVar("T")


class ResearchSessionStore(ABC, Generic[T]):
    """Stores research session state keyed by session ID."""

    @abstractmethod
    async def get(self, session_id: str) -> Optional[T]:
        ...

    @abstractmethod
    async def set(self, session_id: str, data: T) -> None:
        ...

    @abstractmethod
    async def delete(self, session_id: str) -> None:
        ...

    @abstractmethod
    async def list_ids(self) -> List[str]:
        ...

    @abstractmethod
    async def size(self) -> int:
        ...

    @abstractmethod
    async def items(self) -> List[tuple[str, T]]:
        ...


class ResearchEventBufferStore(ABC):
    """Buffers SSE events for research sessions before the client connects."""

    @abstractmethod
    async def append(self, session_id: str, event: dict) -> None:
        ...

    @abstractmethod
    async def drain(self, session_id: str) -> List[dict]:
        ...

    @abstractmethod
    async def peek(self, session_id: str, limit: int = 0) -> List[dict]:
        ...

    @abstractmethod
    async def clear(self, session_id: str) -> None:
        ...

    @abstractmethod
    async def size(self, session_id: str) -> int:
        ...
