"""L2: Tool cache. Blog-aligned: uses CacheRepository with namespace='l2' (semantic only)."""
from __future__ import annotations

import json
import logging
from typing import TYPE_CHECKING, Any, Callable

from semantic_cache.cache_factory import get_cache
from semantic_cache.layers.base import CacheLayerBase
from semantic_cache.models.schemas import CacheLookupResult, QueryInput
from semantic_cache.repositories.cache_repository import CacheRepository

if TYPE_CHECKING:
    from semantic_cache.config.schemas import SemanticCacheConfig

logger = logging.getLogger(__name__)

# Cap list scans during eviction (avoid unbounded memory)
_L2_EVICTION_LIST_LIMIT = 50000


def _l2_namespace(tool_name: str) -> str:
    """Per-tool namespace to avoid cross-tool collisions."""
    return f"l2:{tool_name}"


def _params_to_text(params: dict) -> str:
    return json.dumps(params or {}, sort_keys=True, default=str)


def _serialize_result(result: str | dict[str, Any]) -> str:
    if isinstance(result, str):
        return result
    return json.dumps(result, default=str)


def _deserialize_result(response: str) -> str | dict[str, Any]:
    try:
        return json.loads(response)
    except json.JSONDecodeError:
        return response


def _list_l2_entries(cache: CacheRepository) -> list[dict[str, Any]]:
    raw = cache.list_entries(namespace=None, limit=_L2_EVICTION_LIST_LIMIT)
    return [e for e in raw if (e.get("namespace") or "").startswith("l2:")]


class L2ToolCache(CacheLayerBase):
    """L2: Tool cache. Blog-aligned: uses CacheRepository with namespace."""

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
        return "l2"

    def lookup(self, query_input: QueryInput) -> CacheLookupResult | None:
        tool_name, params = self._tool_context(query_input)
        params_text = _params_to_text(params)
        params_emb = self._embed(params_text)
        clearance_level = params.get("_clearance_level") if isinstance(params, dict) else None
        response, score, entry_id = self._cache.lookup_with_score(
            params_emb,
            threshold=self._config.tool_cache_similarity_threshold,
            namespace=_l2_namespace(tool_name),
            clearance_level=clearance_level,
        )
        if not response:
            return None
        tool_result = _deserialize_result(response)
        return CacheLookupResult(
            layer=self.layer_name,
            tool_result=tool_result,
            from_cache=True,
        )

    def put(
        self,
        query_input: QueryInput,
        answer: str | None = None,
        chunks: list | None = None,
        tool_result: str | dict | None = None,
        metadata: dict | None = None,
    ) -> None:
        tool_name, params = self._tool_context(query_input)
        logger.info("L2 put: tool=%s embed_start", tool_name)
        params_text = _params_to_text(params)
        params_emb = self._embed(params_text)
        logger.info("L2 put: tool=%s embed_done", tool_name)
        ttl_seconds = self._resolve_ttl(query_input)
        if ttl_seconds <= 60:
            logger.info("L2 put: tool=%s skip (ttl<=60)", tool_name)
            return

        max_entries = self._config.tool_cache_max_entries
        self._evict_until_under_cap(max_entries)

        clearance_level = params.get("_clearance_level") if isinstance(params, dict) else None
        meta = {
            "tool_name": tool_name,
            "clearance_level": clearance_level,
        }
        if tool_name == "kb_search" and self._config.ingestion:
            meta["kb_namespace"] = self._config.ingestion.default_namespace
        response_str = _serialize_result(tool_result or "")
        logger.info("L2 put: tool=%s insert_start", tool_name)
        self._cache.insert(
            params_emb,
            response_str,
            namespace=_l2_namespace(tool_name),
            ttl_seconds=ttl_seconds,
            query=params_text,
            metadata=meta,
        )
        logger.info("L2 put: tool=%s insert_done", tool_name)

    def invalidate(self, key_or_id: str) -> None:
        self._cache.invalidate_by_id(key_or_id)

    def _evict_until_under_cap(self, max_entries: int) -> None:
        """If L2 entry count is at or over cap, remove oldest by created_at (simple LRU-ish)."""
        for _ in range(200):
            l2 = _list_l2_entries(self._cache)
            if len(l2) < max_entries:
                return
            l2.sort(key=lambda e: str(e.get("created_at") or ""))
            oldest_id = l2[0].get("id")
            if not oldest_id:
                return
            before = len(l2)
            self._cache.invalidate_by_id(str(oldest_id))
            if len(_list_l2_entries(self._cache)) >= before:
                return

    def _tool_context(self, query_input: QueryInput) -> tuple[str, dict]:
        tool_name = (query_input.tool_name or query_input.query).strip()
        params = query_input.tool_params
        if params is None:
            params = query_input.agent_state or {}
        return tool_name, params or {}

    def _resolve_ttl(self, query_input: QueryInput) -> int:
        tool_type = (query_input.tool_type or "").lower()
        if tool_type == "web_search":
            return self._config.tool_ttl_web_search_seconds
        if tool_type == "db_query":
            return self._config.tool_ttl_db_query_seconds
        if tool_type == "calculation":
            return self._config.tool_ttl_calculation_seconds
        if tool_type == "static_api":
            return self._config.tool_ttl_static_api_seconds
        return self._config.tool_default_ttl_seconds
