"""
Single CacheRepository interface — blog-aligned.
Application code depends only on CacheRepository, never on Qdrant/FAISS directly.
Backends are swappable via CACHE_BACKEND env or config.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

# Use list[float] for embeddings (matches OpenAI/sentence_transformers output)


class CacheRepository(ABC):
    """Abstract base class for semantic cache backends.
    Single interface for both L1 (query) and L2 (tool) cache via namespace.
    """

    @abstractmethod
    def lookup(
        self,
        v_q: list[float],
        threshold: float = 0.92,
        namespace: str | None = None,
        *,
        allowed_agents: list[str] | None = None,
        clearance_level: int | None = None,
    ) -> str | None:
        """Return cached response if similarity >= threshold, else None."""
        ...

    @abstractmethod
    def lookup_with_score(
        self,
        v_q: list[float],
        threshold: float = 0.92,
        namespace: str | None = None,
        *,
        allowed_agents: list[str] | None = None,
        clearance_level: int | None = None,
    ) -> tuple[str | None, float, str | None]:
        """Same as lookup but also returns (response, score, entry_id)."""
        ...

    @abstractmethod
    def insert(
        self,
        v_q: list[float],
        response: str,
        *,
        namespace: str | None = None,
        ttl_hours: int | None = None,
        ttl_seconds: int | None = None,
        query: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> str:
        """Store query embedding and response in the cache.
        ttl_hours takes precedence over ttl_seconds if both provided.
        Returns the entry_id."""
        ...

    @abstractmethod
    def invalidate(self) -> int:
        """Remove cache entries whose per-entry TTL has elapsed (created_at + ttl_seconds < now)."""
        ...

    def invalidate_entry(self, namespace: str, entry_id: str) -> None:
        """Remove a single entry by ID (for admin). Default: no-op."""
        raise NotImplementedError("invalidate_entry not supported by this backend")

    def invalidate_by_id(self, entry_id: str) -> None:
        """Remove entry by ID regardless of namespace (for eviction/admin). Default: no-op."""
        raise NotImplementedError("invalidate_by_id not supported by this backend")

    def invalidate_by_kb_namespace(self, kb_namespace: str) -> int:
        """Remove L1 and L2 entries tied to KB namespace (on KB doc change). Returns count removed."""
        return 0

    def list_entries(
        self,
        namespace: str | None = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        """List cache entries for admin. Default: empty list."""
        return []
