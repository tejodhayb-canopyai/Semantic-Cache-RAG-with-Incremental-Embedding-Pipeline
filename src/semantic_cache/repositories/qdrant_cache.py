"""
Qdrant CacheRepository — blog-aligned.
Single collection "semantic_cache" with namespace in payload.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import TYPE_CHECKING, Any

from qdrant_client import QdrantClient
from qdrant_client.http import models as qdrant_models

from semantic_cache.repositories.cache_repository import CacheRepository

if TYPE_CHECKING:
    from semantic_cache.config.schemas import SemanticCacheConfig

# Default collection name (overridable via config.qdrant_semantic_cache_collection)
DEFAULT_COLLECTION_NAME = "semantic_cache"


def _utc_isoformat(dt: datetime) -> str:
    """Return ISO format string with Z suffix so frontend parses as UTC."""
    return dt.isoformat() + "Z"


def _parse_utc_iso(s: str | None) -> datetime | None:
    """Parse ISO string (with or without Z) to datetime. Handles Z for Python < 3.11."""
    if not s or not isinstance(s, str):
        return None
    try:
        if s.endswith("Z"):
            s = s[:-1] + "+00:00"
        return datetime.fromisoformat(s)
    except (ValueError, TypeError):
        return None


def _is_expired(payload: dict) -> bool:
    ttl_seconds = payload.get("ttl_seconds", 24 * 3600)
    created_at = payload.get("created_at")
    created = _parse_utc_iso(created_at) if isinstance(created_at, str) else created_at
    if not created:
        return False
    return datetime.now(timezone.utc) > (created + timedelta(seconds=int(ttl_seconds)))


class QdrantCacheRepository(CacheRepository):
    """Qdrant implementation. Single collection with namespace filter."""

    def __init__(self, config: "SemanticCacheConfig") -> None:
        self._config = config
        self._collection_name = getattr(
            config, "qdrant_semantic_cache_collection", DEFAULT_COLLECTION_NAME
        )
        self._client = QdrantClient(
            host=config.qdrant_host,
            port=config.qdrant_port,
        )
        self._ensure_collection()

    def _ensure_collection(self) -> None:
        if not self._client.collection_exists(self._collection_name):
            self._client.create_collection(
                collection_name=self._collection_name,
                vectors_config=qdrant_models.VectorParams(
                    size=self._config.qdrant_embedding_size,
                    distance=qdrant_models.Distance.COSINE,
                ),
            )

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
            v_q, threshold, namespace,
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
        filter_conditions = []
        if namespace is not None:
            filter_conditions.append(
                qdrant_models.FieldCondition(
                    key="namespace",
                    match=qdrant_models.MatchValue(value=namespace),
                )
            )
        if allowed_agents is not None and len(allowed_agents) >= 1:
            match = (
                qdrant_models.MatchValue(value=allowed_agents[0])
                if len(allowed_agents) == 1
                else qdrant_models.MatchAny(any=allowed_agents)
            )
            filter_conditions.append(
                qdrant_models.FieldCondition(key="source_agent", match=match)
            )
        if clearance_level is not None:
            filter_conditions.append(
                qdrant_models.FieldCondition(
                    key="clearance_level",
                    match=qdrant_models.MatchValue(value=clearance_level),
                )
            )
        query_filter = qdrant_models.Filter(must=filter_conditions) if filter_conditions else None

        resp = self._client.query_points(
            collection_name=self._collection_name,
            query=v_q,
            limit=1,
            score_threshold=threshold,
            query_filter=query_filter,
            with_payload=True,
        )

        if not resp.points:
            return None, 0.0, None

        point = resp.points[0]
        payload = point.payload or {}
        if _is_expired(payload):
            self._client.delete(
                collection_name=self._collection_name,
                points_selector=[point.id],
            )
            return None, 0.0, None

        payload["last_accessed"] = _utc_isoformat(datetime.utcnow())
        try:
            self._client.set_payload(
                collection_name=self._collection_name,
                payload=payload,
                points=[point.id],
            )
        except Exception:
            pass

        response = payload.get("response", "")
        score = point.score or 0.0
        return response, score, str(point.id)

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
    ) -> None:
        point_id = str(uuid.uuid4())
        if ttl_hours is not None:
            ttl_seconds_val = ttl_hours * 3600
        elif ttl_seconds is not None:
            ttl_seconds_val = ttl_seconds
        else:
            ttl_seconds_val = 24 * 3600
        meta = metadata or {}
        payload = {
            "id": point_id,
            "response": response,
            "query": query,
            "namespace": namespace or "default",
            "created_at": _utc_isoformat(datetime.utcnow()),
            "last_accessed": _utc_isoformat(datetime.utcnow()),
            "ttl_seconds": ttl_seconds_val,
            **meta,
        }
        if meta.get("kb_namespace") is not None:
            payload["kb_namespace"] = meta["kb_namespace"]
        self._client.upsert(
            collection_name=self._collection_name,
            points=[
                qdrant_models.PointStruct(
                    id=point_id,
                    vector=v_q,
                    payload=payload,
                )
            ],
        )
        return point_id

    def invalidate(self) -> int:
        """Sweep: delete points past per-entry TTL (same rule as lookup_with_score)."""
        removed = 0
        offset = None
        while True:
            result, offset = self._client.scroll(
                collection_name=self._collection_name,
                limit=100,
                offset=offset,
                with_payload=True,
                with_vectors=False,
            )
            ids_to_delete = []
            for p in result:
                payload = p.payload or {}
                if _is_expired(payload):
                    ids_to_delete.append(p.id)
            if ids_to_delete:
                self._client.delete(
                    collection_name=self._collection_name,
                    points_selector=ids_to_delete,
                )
                removed += len(ids_to_delete)
            if offset is None:
                break
        return removed

    def invalidate_entry(self, namespace: str, entry_id: str) -> None:
        try:
            payload = self._client.retrieve(
                collection_name=self._collection_name,
                ids=[entry_id],
                with_payload=True,
                with_vectors=False,
            )
            if payload and (payload[0].payload or {}).get("namespace") == namespace:
                self._client.delete(
                    collection_name=self._collection_name,
                    points_selector=[entry_id],
                )
        except Exception:
            pass

    def invalidate_by_id(self, entry_id: str) -> None:
        try:
            self._client.delete(
                collection_name=self._collection_name,
                points_selector=[entry_id],
            )
        except Exception:
            pass

    def invalidate_by_kb_namespace(self, kb_namespace: str) -> int:
        """Remove L1 and L2 entries tied to KB namespace (on KB doc change). Returns count removed."""
        try:
            kb_filter = qdrant_models.Filter(
                must=[
                    qdrant_models.FieldCondition(
                        key="kb_namespace",
                        match=qdrant_models.MatchValue(value=kb_namespace),
                    )
                ]
            )
            removed = 0
            offset = None
            while True:
                result, offset = self._client.scroll(
                    collection_name=self._collection_name,
                    scroll_filter=kb_filter,
                    limit=500,
                    offset=offset,
                    with_payload=False,
                    with_vectors=False,
                )
                ids = [p.id for p in result]
                if ids:
                    self._client.delete(
                        collection_name=self._collection_name,
                        points_selector=ids,
                    )
                    removed += len(ids)
                if offset is None:
                    break
            return removed
        except Exception:
            return 0

    def list_entries(
        self,
        namespace: str | None = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        filter_conditions = []
        if namespace is not None:
            filter_conditions.append(
                qdrant_models.FieldCondition(
                    key="namespace",
                    match=qdrant_models.MatchValue(value=namespace),
                )
            )
        query_filter = qdrant_models.Filter(must=filter_conditions) if filter_conditions else None

        points, _ = self._client.scroll(
            collection_name=self._collection_name,
            limit=limit,
            scroll_filter=query_filter,
            with_payload=True,
            with_vectors=False,
        )

        out = []
        for p in points:
            payload = p.payload or {}
            created_at = payload.get("created_at")
            # Ensure UTC with Z suffix for frontend (handles legacy entries without Z)
            if isinstance(created_at, str) and created_at and not created_at.endswith("Z"):
                created_at = created_at + "Z"
            out.append({
                "id": str(p.id),
                "query_text": payload.get("query"),
                "response_text": payload.get("response"),
                "namespace": payload.get("namespace"),
                "created_at": created_at,
                "ttl_seconds": payload.get("ttl_seconds"),
                **{k: v for k, v in payload.items() if k not in ("response", "v_q")},
            })
        return out
