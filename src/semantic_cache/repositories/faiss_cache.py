"""
FAISS CacheRepository — blog-aligned, for local dev (zero Docker).
Uses FAISS IndexFlatIP for fast in-memory vector similarity search.
Swap to Qdrant for production.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta
from typing import TYPE_CHECKING, Any

import numpy as np

from semantic_cache.repositories.cache_repository import CacheRepository

if TYPE_CHECKING:
    from semantic_cache.config.schemas import SemanticCacheConfig


def _utc_isoformat(dt: datetime) -> str:
    """Return ISO format string with Z suffix so frontend parses as UTC."""
    return dt.isoformat() + "Z"


def _is_expired(created_at: datetime | None, ttl_seconds: int) -> bool:
    if ttl_seconds <= 0 or created_at is None:
        return False
    return datetime.utcnow() > (created_at + timedelta(seconds=ttl_seconds))


def _entry_matches_filters(
    entry: dict[str, Any],
    namespace: str | None,
    allowed_agents: list[str] | None,
    clearance_level: int | None,
) -> bool:
    if namespace is not None and entry.get("namespace") != namespace:
        return False
    meta = entry.get("metadata") or {}
    if allowed_agents and meta.get("source_agent") and meta["source_agent"] not in allowed_agents:
        return False
    if clearance_level is not None and meta.get("clearance_level") != clearance_level:
        return False
    return True


class FaissCacheRepository(CacheRepository):
    """FAISS backend — uses IndexFlatIP for cosine similarity (normalized vectors).
    Zero Docker for local dev. Swap to Qdrant for production."""

    def __init__(self, config: "SemanticCacheConfig | None" = None) -> None:
        self._config = config
        # entry_id -> {v_q, response, created_at, ttl_seconds, query, namespace, metadata}
        self._entries: dict[str, dict[str, Any]] = {}
        # Parallel to FAISS vectors: index position -> entry_id
        self._id_to_entry: list[str] = []
        self._index = None  # faiss.IndexFlatIP, created on first insert
        self._dim: int | None = None

    def _ensure_index(self, dim: int) -> None:
        import faiss

        if self._index is None or self._dim != dim:
            self._dim = dim
            self._index = faiss.IndexFlatIP(dim)

    def _rebuild_index(self) -> None:
        """Rebuild FAISS index from _entries (e.g. after delete)."""
        import faiss

        self._id_to_entry = []
        if not self._entries:
            self._index = None
            self._dim = None
            return

        vectors = []
        for entry_id, entry in self._entries.items():
            v = entry.get("v_q")
            if v is not None:
                vectors.append(v)
                self._id_to_entry.append(entry_id)

        if not vectors:
            self._index = None
            self._dim = None
            return

        arr = np.array(vectors, dtype=np.float32)
        faiss.normalize_L2(arr)
        self._ensure_index(arr.shape[1])
        self._index.reset()
        self._index.add(arr)

    def lookup(
        self,
        v_q: list[float],
        threshold: float = 0.92,
        namespace: str | None = None,
        *,
        allowed_agents: list[str] | None = None,
        clearance_level: int | None = None,
    ) -> str | None:
        response, _, _ = self.lookup_with_score(
            v_q,
            threshold,
            namespace,
            allowed_agents=allowed_agents,
            clearance_level=clearance_level,
        )
        return response

    def lookup_with_score(
        self,
        v_q: list[float],
        threshold: float = 0.92,
        namespace: str | None = None,
        *,
        allowed_agents: list[str] | None = None,
        clearance_level: int | None = None,
    ) -> tuple[str | None, float, str | None]:
        if not self._entries or self._index is None:
            return None, 0.0, None

        import faiss

        # Search top-k (filter post-search for RBAC/namespace)
        k = min(100, len(self._entries))
        query = np.array([v_q], dtype=np.float32)
        faiss.normalize_L2(query)
        scores, indices = self._index.search(query, k)

        best_response: str | None = None
        best_score = threshold
        best_id: str | None = None

        for idx, score in zip(indices[0], scores[0]):
            if idx < 0 or idx >= len(self._id_to_entry):
                continue
            entry_id = self._id_to_entry[idx]
            entry = self._entries.get(entry_id)
            if entry is None:
                continue
            # TTL check
            ttl = entry.get("ttl_seconds", 24 * 3600)
            created = entry.get("created_at")
            if created and _is_expired(created, ttl):
                self._entries.pop(entry_id, None)
                continue
            # RBAC / namespace filter
            if not _entry_matches_filters(
                entry, namespace, allowed_agents, clearance_level
            ):
                continue
            if score >= best_score:
                best_id = entry_id
                best_score = float(score)
                best_response = entry.get("response", "")
                break  # FAISS returns sorted by score desc

        if best_id is not None:
            self._entries[best_id]["last_accessed"] = datetime.utcnow()

        return best_response, best_score, best_id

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
        import faiss

        entry_id = str(uuid.uuid4())
        if ttl_hours is not None:
            ttl_seconds_val = ttl_hours * 3600
        elif ttl_seconds is not None:
            ttl_seconds_val = ttl_seconds
        else:
            ttl_seconds_val = 24 * 3600

        self._entries[entry_id] = {
            "id": entry_id,
            "v_q": v_q,
            "response": response,
            "created_at": datetime.utcnow(),
            "last_accessed": datetime.utcnow(),
            "ttl_seconds": ttl_seconds_val,
            "query": query,
            "namespace": namespace or "default",
            "metadata": metadata or {},
        }

        # Add to FAISS
        arr = np.array([v_q], dtype=np.float32)
        faiss.normalize_L2(arr)
        dim = arr.shape[1]
        self._ensure_index(dim)
        self._index.add(arr)
        self._id_to_entry.append(entry_id)

        return entry_id

    def invalidate(self) -> int:
        """Remove entries past per-entry TTL (created_at + ttl_seconds), same as lookup path."""
        removed = 0
        for entry_id, entry in list(self._entries.items()):
            ttl = entry.get("ttl_seconds", 24 * 3600)
            created = entry.get("created_at")
            if created and _is_expired(created, int(ttl)):
                self._entries.pop(entry_id, None)
                removed += 1
        if removed > 0:
            self._rebuild_index()
        return removed

    def invalidate_entry(self, namespace: str, entry_id: str) -> None:
        entry = self._entries.get(entry_id)
        if entry and entry.get("namespace") == namespace:
            self._entries.pop(entry_id, None)
            self._rebuild_index()

    def invalidate_by_id(self, entry_id: str) -> None:
        if entry_id in self._entries:
            self._entries.pop(entry_id, None)
            self._rebuild_index()

    def invalidate_by_kb_namespace(self, kb_namespace: str) -> int:
        removed = 0
        for entry_id, entry in list(self._entries.items()):
            if (entry.get("metadata") or {}).get("kb_namespace") == kb_namespace:
                self._entries.pop(entry_id, None)
                removed += 1
        if removed > 0:
            self._rebuild_index()
        return removed

    def list_entries(
        self,
        namespace: str | None = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        out = []
        for entry_id, entry in self._entries.items():
            if namespace is not None and entry.get("namespace") != namespace:
                continue
            created_at = entry.get("created_at")
            if isinstance(created_at, datetime):
                created_at = _utc_isoformat(created_at)
            out.append({
                "id": entry_id,
                "query_text": entry.get("query"),
                "response_text": entry.get("response"),
                "namespace": entry.get("namespace"),
                "created_at": created_at,
                "ttl_seconds": entry.get("ttl_seconds"),
                **(entry.get("metadata") or {}),
            })
            if len(out) >= limit:
                break
        return out
