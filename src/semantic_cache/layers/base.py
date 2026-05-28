from abc import ABC, abstractmethod
from typing import Any

from semantic_cache.models.schemas import CacheLookupResult, QueryInput


class CacheLayerBase(ABC):
    """Abstract base for L1–L2 cache layers."""

    @property
    @abstractmethod
    def layer_name(self) -> str:
        pass

    @abstractmethod
    def lookup(self, query_input: QueryInput) -> CacheLookupResult | None:
        """Return cached result if hit, else None."""
        pass

    @abstractmethod
    def put(
        self,
        query_input: QueryInput,
        answer: str | None = None,
        chunks: list[Any] | None = None,
        tool_result: str | dict[str, Any] | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        """Store result in this layer. Metadata is layer-specific."""
        pass

    def invalidate(self, key_or_id: str) -> None:
        """Optional: delete by key/id."""
        pass
