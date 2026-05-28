import uuid
from typing import TYPE_CHECKING, Any

from qdrant_client import QdrantClient
from qdrant_client.http import models as qdrant_models

from semantic_cache.config import get_settings

# Deterministic UUID namespace for KB chunk IDs (Qdrant requires UUID or int)
_KB_CHUNK_NAMESPACE = uuid.UUID("a1b2c3d4-e5f6-4789-a012-3456789abcde")


def _to_qdrant_id(chunk_id: str):
    """Convert chunk_id to Qdrant-compatible UUID (deterministic)."""
    try:
        uuid.UUID(chunk_id)
        return chunk_id
    except (ValueError, TypeError):
        return str(uuid.uuid5(_KB_CHUNK_NAMESPACE, chunk_id))

if TYPE_CHECKING:
    from semantic_cache.config.schemas import SemanticCacheConfig


class QdrantStore:
    """Qdrant client for knowledge base (KB) vector collection.
    Used by ingestion and kb_search. L1/L2 cache uses QdrantCacheRepository (semantic_cache)."""

    def __init__(
        self,
        config: "SemanticCacheConfig | None" = None,
        *,
        host: str | None = None,
        port: int | None = None,
        collection_kb: str | None = None,
        embedding_size: int | None = None,
    ) -> None:
        if config is not None:
            self._client = QdrantClient(host=host or config.qdrant_host, port=port or config.qdrant_port)
            self._collection_kb = collection_kb or config.qdrant_collection_kb
            self._embedding_size = embedding_size or config.qdrant_embedding_size
        else:
            s = get_settings()
            self._client = QdrantClient(host=host or s.qdrant_host, port=port or s.qdrant_port)
            self._collection_kb = collection_kb or s.qdrant_collection_kb
            self._embedding_size = embedding_size or s.qdrant_embedding_size
        self._ensure_kb_collection()

    def _ensure_kb_collection(self) -> None:
        """Create KB collection only. L1/L2 cache uses QdrantCacheRepository (semantic_cache)."""
        if not self._client.collection_exists(self._collection_kb):
            self._client.create_collection(
                collection_name=self._collection_kb,
                vectors_config=qdrant_models.VectorParams(
                    size=self._embedding_size,
                    distance=qdrant_models.Distance.COSINE,
                ),
            )

    @property
    def client(self) -> QdrantClient:
        return self._client

    def search(
        self,
        collection: str,
        embedding: list[float],
        top_k: int = 1,
        score_threshold: float | None = None,
        filter_payload: dict[str, Any] | None = None,
        max_sensitivity_level: int | None = None,
        namespace: str | None = None,
    ) -> list[tuple[str, float, dict]]:
        """Nearest-neighbor search by vector. Returns list of (id, score, payload).

        max_sensitivity_level: if set, only return points where payload.sensitivity_level <= value.
        namespace: if set, filter to points with payload.namespace == value (for incremental pipeline).
        Uses POST /collections/:name/points/query (query_points) per
        https://api.qdrant.tech/api-reference/search/query-points
        """
        must_conditions = []
        if filter_payload:
            for key, value in filter_payload.items():
                must_conditions.append(
                    qdrant_models.FieldCondition(
                        key=key,
                        match=qdrant_models.MatchValue(value=value),
                    )
                )
        if namespace is not None:
            must_conditions.append(
                qdrant_models.FieldCondition(
                    key="namespace",
                    match=qdrant_models.MatchValue(value=namespace),
                )
            )
        if max_sensitivity_level is not None:
            must_conditions.append(
                qdrant_models.FieldCondition(
                    key="sensitivity_level",
                    range=qdrant_models.Range(lte=max_sensitivity_level),
                )
            )
        scroll_filter = qdrant_models.Filter(must=must_conditions) if must_conditions else None
        resp = self._client.query_points(
            collection_name=collection,
            query=embedding,
            limit=top_k,
            score_threshold=score_threshold,
            query_filter=scroll_filter,
            with_payload=True,
        )
        return [(str(r.id), r.score or 0.0, r.payload or {}) for r in resp.points]

    def insert(
        self,
        collection: str,
        id: str,
        embedding: list[float],
        payload: dict,
        namespace: str | None = None,
    ) -> None:
        """Insert point. namespace added to payload when provided (incremental pipeline)."""
        p = {**payload}
        if namespace is not None:
            p["namespace"] = namespace
        qdrant_id = _to_qdrant_id(id)
        self._client.upsert(
            collection_name=collection,
            points=[
                qdrant_models.PointStruct(
                    id=qdrant_id,
                    vector=embedding,
                    payload=p,
                )
            ],
        )

    def get(self, collection: str, id: str) -> dict | None:
        points = self._client.retrieve(
            collection_name=collection,
            ids=[id],
            with_payload=True,
            with_vectors=False,
        )
        if not points:
            return None
        return points[0].payload or None

    def set_payload(self, collection: str, id: str, payload: dict) -> None:
        self._client.set_payload(
            collection_name=collection,
            payload=payload,
            points=[id],
        )

    def delete(self, collection: str, id: str) -> None:
        self._client.delete(collection_name=collection, points_selector=[id])

    def delete_ids(self, collection: str, ids: list[str]) -> None:
        """Delete multiple points by ID. Used for stale vector retirement."""
        if not ids:
            return
        qdrant_ids = [_to_qdrant_id(i) for i in ids]
        self._client.delete(collection_name=collection, points_selector=qdrant_ids)

    def scroll(self, collection: str, limit: int = 100) -> list[dict]:
        points, _next = self._client.scroll(
            collection_name=collection,
            limit=limit,
            with_payload=True,
            with_vectors=False,
        )
        out = []
        for p in points:
            payload = p.payload or {}
            payload["id"] = str(p.id)
            out.append(payload)
        return out
