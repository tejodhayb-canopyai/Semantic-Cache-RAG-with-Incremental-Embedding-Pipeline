"""L1: Semantic query cache. Uses CacheRepository with namespace='l1'."""
from __future__ import annotations

from typing import TYPE_CHECKING, Callable

from semantic_cache.cache_factory import get_cache
from semantic_cache.layers.base import CacheLayerBase
from semantic_cache.models.schemas import CacheLookupResult, QueryInput
from semantic_cache.repositories.cache_repository import CacheRepository

if TYPE_CHECKING:
    from semantic_cache.config.schemas import SemanticCacheConfig

NAMESPACE_L1 = "l1"


class L1SemanticCache(CacheLayerBase):
    """L1: Semantic cache. Blog-aligned: uses CacheRepository with namespace."""

    def __init__(
        self,
        config: "SemanticCacheConfig",
        cache: CacheRepository | None = None,
        embed_fn: Callable[[str], list[float]] | None = None,
    ) -> None:
        self._config = config
        self._cache = cache or get_cache(config)
        if embed_fn is not None:
            self._embed = embed_fn
        else:
            from semantic_cache.embedding import Embedder
            self._embed = Embedder(config).embed

    @property
    def layer_name(self) -> str:
        return "l1"

    def lookup(
        self,
        query_input: QueryInput,
        allowed_agents: list[str] | None = None,
    ) -> CacheLookupResult | None:
        query_emb = self._embed(query_input.query)
        response, score, entry_id = self._cache.lookup_with_score(
            query_emb,
            threshold=self._config.l1_similarity_threshold,
            namespace=NAMESPACE_L1,
            allowed_agents=allowed_agents,
            clearance_level=query_input.clearance_level,
        )
        if not response:
            return None
        return CacheLookupResult(
            layer=self.layer_name,
            answer=response,
            from_cache=True,
            entry_id=entry_id,
        )

    def put(
        self,
        query_input: QueryInput,
        answer: str | None = None,
        chunks: list | None = None,
        tool_result: str | dict | None = None,
        metadata: dict | None = None,
    ) -> None:
        if not answer:
            return
        confidence = (metadata or {}).get("confidence", 1.0)
        if confidence < self._config.l1_min_confidence_to_cache:
            return
        query_emb = self._embed(query_input.query)
        meta = metadata or {}
        meta.setdefault("source_agent", meta.get("source_agent"))
        meta.setdefault("clearance_level", query_input.clearance_level)
        if meta.get("source_agent") in ("hr_agent",) and self._config.ingestion:
            meta.setdefault("kb_namespace", self._config.ingestion.default_namespace)
        self._cache.insert(
            query_emb,
            answer,
            namespace=NAMESPACE_L1,
            ttl_seconds=self._config.l1_ttl_seconds,
            query=query_input.query,
            metadata=meta,
        )

    def invalidate(self, key_or_id: str) -> None:
        self._cache.invalidate_entry(NAMESPACE_L1, key_or_id)
