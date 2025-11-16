"""Base interface for memory services."""
from abc import ABC, abstractmethod
from typing import List, Dict, Any, Optional
from sqlalchemy.ext.asyncio import AsyncSession


class BaseMemory(ABC):
    """
    Abstract base class for all memory types.

    Defines the common interface that all memory services must implement.
    """

    def __init__(self, user_id: Optional[str] = None):
        """
        Initialize base memory service.

        Args:
            user_id: Optional user identifier for user-specific memories
        """
        self.user_id = user_id

    @abstractmethod
    async def retrieve(
        self,
        query: str,
        db: AsyncSession,
        top_k: int = 5,
        filters: Optional[Dict[str, Any]] = None
    ) -> List[Dict[str, Any]]:
        """
        Retrieve relevant memories based on query.

        Args:
            query: Search query string
            db: Database session
            top_k: Number of results to return
            filters: Optional metadata filters

        Returns:
            List of memory dictionaries with relevance scores
        """
        pass

    @abstractmethod
    async def add(
        self,
        db: AsyncSession,
        **kwargs
    ) -> str:
        """
        Add a new memory.

        Args:
            db: Database session
            **kwargs: Memory-specific fields

        Returns:
            ID of created memory
        """
        pass

    @abstractmethod
    async def update(
        self,
        memory_id: str,
        db: AsyncSession,
        **kwargs
    ) -> bool:
        """
        Update an existing memory.

        Args:
            memory_id: ID of memory to update
            db: Database session
            **kwargs: Fields to update

        Returns:
            True if successful, False otherwise
        """
        pass

    @abstractmethod
    async def delete(
        self,
        memory_id: str,
        db: AsyncSession
    ) -> bool:
        """
        Delete a memory.

        Args:
            memory_id: ID of memory to delete
            db: Database session

        Returns:
            True if successful, False otherwise
        """
        pass
