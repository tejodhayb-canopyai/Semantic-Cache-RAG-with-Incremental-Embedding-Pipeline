"""
Redis CacheRepository — blog-aligned.
Uses Redis Stack (RediSearch) for vector similarity search via redisvl.
Requires: docker run -d -p 6379:6379 redis/redis-stack:latest
"""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import TYPE_CHECKING, Any

import numpy as np

from semantic_cache.repositories.cache_repository import CacheRepository

if TYPE_CHECKING:
    from semantic_cache.config.schemas import SemanticCacheConfig


def _utc_isoformat(dt: datetime) -> str:
    """Return ISO format string with Z suffix."""
    return dt.isoformat() + "Z"


def _parse_utc_iso(s: str | None) -> datetime | None:
    """Parse ISO string to datetime."""
    if not s or not isinstance(s, str):
        return None
    try:
        if s.endswith("Z"):
            s = s[:-1] + "+00:00"
        return datetime.fromisoformat(s)
    except (ValueError, TypeError):
        return None


def _vec_to_bytes(v: list[float]) -> bytes:
    """Convert list[float] to bytes for Redis vector field."""
    return np.array(v, dtype=np.float32).tobytes()


def _is_expired(created_at: str | None, ttl_seconds: int) -> bool:
    if ttl_seconds <= 0 or not created_at:
        return False
    created = _parse_utc_iso(created_at)
    return created and datetime.now(timezone.utc) > (
        created + timedelta(seconds=ttl_seconds)
    )


def _redis_schema(dim: int, prefix: str) -> dict:
    """Build RedisVL index schema for semantic cache."""
    return {
        "index": {
            "name": "semantic_cache_idx",
            "prefix": prefix.rstrip(":"),
        },
        "fields": [
            {"name": "id", "type": "tag"},
            {"name": "response", "type": "text"},
            {"name": "namespace", "type": "tag"},
            {"name": "kb_namespace", "type": "tag"},
            {"name": "created_at", "type": "text"},
            {"name": "ttl_seconds", "type": "numeric"},
            {"name": "source_agent", "type": "tag"},
            {"name": "clearance_level", "type": "numeric"},
            {"name": "query", "type": "text"},
            {
                "name": "embedding",
                "type": "vector",
                "attrs": {
                    "dims": dim,
                    "distance_metric": "cosine",
                    "algorithm": "hnsw",
                    "datatype": "float32",
                },
            },
        ],
    }


class RedisCacheRepository(CacheRepository):
    """Redis Stack implementation via redisvl. Vector similarity search with HNSW."""

    def __init__(self, config: "SemanticCacheConfig") -> None:
        self._config = config
        self._redis_url = getattr(config, "redis_url", "redis://localhost:6379")
        self._dim = getattr(config, "redis_embedding_size", 1536)
        p = getattr(config, "redis_index_prefix", "semantic_cache")
        self._prefix = p if p.endswith(":") else p + ":"
        self._index = None
        self._ensure_index()

    def _ensure_index(self) -> None:
        """Create RedisVL index if it doesn't exist."""
        try:
            from redisvl.index import SearchIndex
        except ImportError as e:
            raise ImportError(
                "redisvl is required for Redis backend. Install with: pip install redisvl"
            ) from e

        schema = _redis_schema(self._dim, self._prefix)
        self._index = SearchIndex.from_dict(
            schema,
            redis_url=self._redis_url,
            validate_on_load=False,
        )
        try:
            self._index.create(overwrite=False)
        except Exception:
            # Index may already exist
            pass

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
        try:
            from redisvl.query import VectorQuery
            from redisvl.query.filter import Tag, Num
        except ImportError as e:
            raise ImportError("redisvl is required for Redis backend") from e

        # Build filter using RedisVL FilterExpression
        filter_expr = None
        if namespace is not None:
            filter_expr = Tag("namespace") == namespace
        if allowed_agents is not None and len(allowed_agents) == 1 and allowed_agents[0]:
            f = Tag("source_agent") == allowed_agents[0]
            filter_expr = f if filter_expr is None else (filter_expr & f)
        if clearance_level is not None:
            f = Num("clearance_level") == clearance_level
            filter_expr = f if filter_expr is None else (filter_expr & f)

        query = VectorQuery(
            vector=v_q,
            vector_field_name="embedding",
            return_fields=["id", "response", "created_at", "ttl_seconds", "vector_distance"],
            num_results=10,
            filter_expression=filter_expr,
        )

        results = self._index.query(query)

        best_response: str | None = None
        best_score = threshold
        best_id: str | None = None

        for doc in (results or []):
            if not hasattr(doc, "id") and not isinstance(doc, dict):
                continue
            d = doc if isinstance(doc, dict) else doc.__dict__
            entry_id = d.get("id")
            response = d.get("response", "")
            created_at = d.get("created_at")
            ttl = int(d.get("ttl_seconds", 86400))
            if _is_expired(created_at, ttl):
                if entry_id:
                    self.invalidate_by_id(entry_id)
                continue
            # Redis cosine distance: 0 = identical, 2 = opposite. similarity = 1 - distance
            dist = float(d.get("vector_distance", 2.0))
            score = 1.0 - dist
            if score >= best_score:
                best_id = entry_id
                best_score = score
                best_response = response
                break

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
        entry_id = str(uuid.uuid4())
        if ttl_hours is not None:
            ttl_val = ttl_hours * 3600
        elif ttl_seconds is not None:
            ttl_val = ttl_seconds
        else:
            ttl_val = 24 * 3600

        meta = metadata or {}
        kb_ns = meta.get("kb_namespace") or "_"
        # Redis tags cannot be empty; use placeholder
        doc = {
            "id": entry_id,
            "response": response or "",
            "namespace": namespace or "default",
            "kb_namespace": kb_ns,
            "created_at": _utc_isoformat(datetime.now(timezone.utc)),
            "ttl_seconds": ttl_val,
            "source_agent": meta.get("source_agent") or "_",
            "clearance_level": meta.get("clearance_level") or 0,
            "query": query or "",
            "embedding": _vec_to_bytes(v_q),
        }
        self._index.load([doc], id_field="id")
        return entry_id

    def invalidate(self) -> int:
        """Remove entries past per-entry TTL (matches lookup_with_score expiry)."""
        removed = 0
        entries = self.list_entries(limit=10000)
        for e in entries:
            created = e.get("created_at")
            created_str = created if isinstance(created, str) else None
            ttl_raw = e.get("ttl_seconds")
            ttl = int(ttl_raw) if ttl_raw is not None else 86400
            if _is_expired(created_str, ttl):
                eid = e.get("id")
                if eid:
                    self.invalidate_by_id(eid)
                    removed += 1
        return removed

    def invalidate_entry(self, namespace: str, entry_id: str) -> None:
        entries = self.list_entries(namespace=namespace, limit=1000)
        for e in entries:
            if e.get("id") == entry_id:
                self.invalidate_by_id(entry_id)
                return

    def invalidate_by_id(self, entry_id: str) -> None:
        try:
            prefix = self._prefix.rstrip(":")
            key = f"{prefix}:{entry_id}"
            self._index.client.delete(key)
        except Exception:
            pass

    def invalidate_by_kb_namespace(self, kb_namespace: str) -> int:
        """Remove L1 and L2 entries with matching kb_namespace."""
        try:
            from redisvl.query import VectorQuery
            from redisvl.query.filter import Tag
        except ImportError:
            return 0
        removed = 0
        filter_expr = Tag("kb_namespace") == kb_namespace
        query = VectorQuery(
            vector=[0.0] * self._dim,
            vector_field_name="embedding",
            return_fields=["id"],
            num_results=10000,
            filter_expression=filter_expr,
        )
        try:
            results = self._index.query(query)
        except Exception:
            return 0
        for doc in (results or []):
            d = doc if isinstance(doc, dict) else getattr(doc, "__dict__", doc)
            eid = d.get("id") if isinstance(d, dict) else None
            if eid:
                self.invalidate_by_id(eid)
                removed += 1
        return removed

    def list_entries(
        self,
        namespace: str | None = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        try:
            from redisvl.query import VectorQuery
            from redisvl.query.filter import Tag
        except ImportError:
            return []

        filter_expr = Tag("namespace") == namespace if (namespace is not None and namespace) else None
        query = VectorQuery(
            vector=[0.0] * self._dim,
            vector_field_name="embedding",
            return_fields=["id", "response", "namespace", "created_at", "ttl_seconds", "query"],
            num_results=limit,
            filter_expression=filter_expr,
        )
        try:
            results = self._index.query(query)
        except Exception:
            return []

        out = []
        for doc in (results or []):
            d = doc if isinstance(doc, dict) else getattr(doc, "__dict__", doc)
            if isinstance(d, dict):
                created_at = d.get("created_at")
                if isinstance(created_at, str) and created_at and not created_at.endswith("Z"):
                    created_at = created_at + "Z"
                out.append({
                    "id": d.get("id"),
                    "query_text": d.get("query"),
                    "response_text": d.get("response"),
                    "namespace": d.get("namespace"),
                    "created_at": created_at,
                    "ttl_seconds": d.get("ttl_seconds"),
                })
        return out
