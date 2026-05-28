"""
CacheInvalidator: invalidates L1 and L2 cache when KB documents change.
Called by IncrementalEmbeddingPipeline after modified/deleted docs.
"""
from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from semantic_cache import SemanticCache


class CacheInvalidator:
    """
    Invalidate L1 and L2 cache entries tied to a KB namespace when docs change.
    Uses kb_namespace in payload for targeted invalidation.
    """

    def __init__(self, cache: "SemanticCache") -> None:
        self._cache = cache

    def on_pipeline_complete(
        self,
        namespace: str,
        report: dict[str, list[str]],
    ) -> None:
        """
        Called by IncrementalEmbeddingPipeline when modified or deleted docs exist.
        Invalidates all L1 and L2 entries with matching kb_namespace.
        Per proposal §3.2: also invalidates 'default' for cross-namespace query safety.
        """
        if not report.get("modified") and not report.get("deleted"):
            return
        removed = self._cache.invalidate_by_kb_namespace(namespace)
        if namespace != "default":
            removed += self._cache.invalidate_by_kb_namespace("default")
        if removed > 0:
            import logging
            logging.getLogger(__name__).info(
                "Cache invalidated: namespace=%s removed=%d (modified=%d deleted=%d)",
                namespace, removed,
                len(report.get("modified", [])),
                len(report.get("deleted", [])),
            )

    def periodic_ttl_sweep(self) -> int:
        """
        Remove cache entries whose per-entry TTL has elapsed (created_at + ttl_seconds).
        Same policy as read-time expiry.
        """
        return self._cache.invalidate_ttl()
