"""
SemanticCache facade — pluggable cache layer for any RAG agent.
Blog-aligned: uses get_cache() → CacheRepository. No direct backend imports.
"""
from __future__ import annotations

import json
from typing import TYPE_CHECKING, Any

from semantic_cache.cache_factory import get_cache
from semantic_cache.layers import L1SemanticCache, L2ToolCache
from semantic_cache.models.schemas import QueryInput

if TYPE_CHECKING:
    from semantic_cache.config.schemas import SemanticCacheConfig


class SemanticCache:
    """
    Facade for L1 (query) and L2 (tool) semantic cache.
    Uses single CacheRepository via get_cache(). Backends swappable via CACHE_BACKEND.
    """

    def __init__(
        self,
        config: "SemanticCacheConfig",
        *,
        use_l1: bool = True,
        use_l2: bool = True,
    ) -> None:
        from semantic_cache.embedding import Embedder

        self._config = config
        embedder = Embedder(config)
        embed_fn = embedder.embed
        cache = get_cache(config)

        self._l1 = L1SemanticCache(config=config, cache=cache, embed_fn=embed_fn) if use_l1 else None
        self._l2 = L2ToolCache(config=config, cache=cache, embed_fn=embed_fn) if use_l2 else None
        self._cache = cache

    def lookup_query(
        self,
        query: str,
        user_id: str | None = None,
        allowed_agents: list[str] | None = None,
        clearance_level: int | None = None,
    ) -> str | None:
        """L1 lookup: return cached answer for query, or None if miss."""
        if not self._l1:
            return None
        qin = QueryInput(query=query, user_id=user_id, clearance_level=clearance_level)
        hit = self._l1.lookup(qin, allowed_agents=allowed_agents)
        return hit.answer if hit and hit.answer else None

    def lookup_query_with_meta(
        self,
        query: str,
        user_id: str | None = None,
        allowed_agents: list[str] | None = None,
        clearance_level: int | None = None,
    ) -> tuple[str | None, str | None, str | None]:
        """L1 lookup with metadata for admin. Returns (answer, entry_id, layer)."""
        if not self._l1:
            return None, None, None
        qin = QueryInput(query=query, user_id=user_id, clearance_level=clearance_level)
        hit = self._l1.lookup(qin, allowed_agents=allowed_agents)
        if not hit or not hit.answer:
            return None, None, None
        return hit.answer, hit.entry_id, hit.layer

    def put_query(
        self,
        query: str,
        answer: str,
        metadata: dict | None = None,
        user_id: str | None = None,
        clearance_level: int | None = None,
    ) -> None:
        """L1 put: store answer for query."""
        if not self._l1 or not answer:
            return
        qin = QueryInput(query=query, user_id=user_id, clearance_level=clearance_level)
        self._l1.put(qin, answer=answer, metadata=metadata or {})

    def lookup_tool(
        self,
        tool_name: str,
        params: dict,
        tool_type: str | None = None,
        user_id: str | None = None,
    ) -> Any | None:
        """L2 lookup: return cached tool result, or None if miss."""
        if not self._l2:
            return None
        qin = QueryInput(
            query=tool_name,
            tool_name=tool_name,
            tool_params=params,
            tool_type=tool_type,
            user_id=user_id,
        )
        hit = self._l2.lookup(qin)
        return hit.tool_result if hit and hit.tool_result is not None else None

    def put_tool(
        self,
        tool_name: str,
        params: dict,
        result: Any,
        metadata: dict | None = None,
        tool_type: str | None = None,
        user_id: str | None = None,
    ) -> None:
        """L2 put: store tool result."""
        if not self._l2:
            return
        qin = QueryInput(
            query=tool_name,
            tool_name=tool_name,
            tool_params=params,
            tool_type=tool_type,
            user_id=user_id,
        )
        self._l2.put(qin, tool_result=result, metadata=metadata or {})

    def invalidate(self, layer: str, entry_id: str) -> None:
        """Remove a cache entry. layer: 'l1' or 'l2'."""
        if layer == "l1" and self._l1:
            self._l1.invalidate(entry_id)
        elif layer == "l2" and self._l2:
            self._l2.invalidate(entry_id)

    def invalidate_by_kb_namespace(self, kb_namespace: str) -> int:
        """Remove L1 and L2 entries tied to KB namespace (on KB doc change). Returns count removed."""
        return self._cache.invalidate_by_kb_namespace(kb_namespace)

    def invalidate_ttl(self) -> int:
        """Sweep expired cache entries using each point's ttl_seconds (same rule as lookup). Returns count removed."""
        return self._cache.invalidate()

    def list_cache_entries(
        self,
        layer: str | None = None,
        limit: int = 100,
        search: str | None = None,
    ) -> list[dict[str, Any]]:
        """List cache entries for admin. layer: 'l1', 'l2', or None for both."""
        results: list[dict[str, Any]] = []
        search_lower = search.lower() if search else None

        if layer in (None, "l1"):
            entries = self._cache.list_entries(namespace="l1", limit=limit)
            for d in entries:
                d["layer"] = "l1"
                if search_lower and search_lower not in (d.get("query_text") or "").lower():
                    continue
                results.append(d)

        if layer in (None, "l2"):
            all_entries = self._cache.list_entries(namespace=None, limit=limit * 2)
            l2_entries = [e for e in all_entries if (e.get("namespace") or "").startswith("l2:")]
            for d in l2_entries[:limit]:
                d["layer"] = "l2"
                tool_name = d.get("tool_name", "")
                if search_lower and search_lower not in tool_name.lower():
                    continue
                # Map query_text/response_text to parameters/result for frontend CacheEntry
                try:
                    d["parameters"] = json.loads(d.get("query_text") or "{}")
                except json.JSONDecodeError:
                    d["parameters"] = {}
                d["result"] = d.get("response_text", "")
                results.append(d)

        return results
