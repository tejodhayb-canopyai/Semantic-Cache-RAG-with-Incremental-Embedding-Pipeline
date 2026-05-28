"""Manifest models for incremental embedding pipeline."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class DocumentState:
    """
    Persisted state for a document in the manifest store.
    Used for change detection and stale vector retirement.
    """

    doc_id: str
    content_hash: str
    embedded_at: float
    chunk_ids: list[str] = field(default_factory=list)
    # Per-chunk hashes for sub-document change detection (§4.3)
    chunk_hashes: list[str] = field(default_factory=list)
    # Extended fields for debugging and governance
    source: str | None = None  # File path or URI for debugging
    namespace: str | None = None  # Knowledge domain / version (e.g. hr:v2.0)
    embedding_model: str | None = None  # Model name/version for governance
    total_chunks: int = 0  # Redundant with len(chunk_ids) but useful for validation

    def to_dict(self) -> dict[str, Any]:
        """Serialize for storage."""
        return {
            "doc_id": self.doc_id,
            "content_hash": self.content_hash,
            "embedded_at": self.embedded_at,
            "chunk_ids": self.chunk_ids,
            "chunk_hashes": self.chunk_hashes,
            "source": self.source,
            "namespace": self.namespace,
            "embedding_model": self.embedding_model,
            "total_chunks": self.total_chunks,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> DocumentState:
        """Deserialize from storage."""
        return cls(
            doc_id=str(data.get("doc_id", "")),
            content_hash=str(data.get("content_hash", "")),
            embedded_at=float(data.get("embedded_at", 0.0)),
            chunk_ids=list(data.get("chunk_ids", [])),
            chunk_hashes=list(data.get("chunk_hashes", [])),
            source=data.get("source"),
            namespace=data.get("namespace"),
            embedding_model=data.get("embedding_model"),
            total_chunks=int(data.get("total_chunks", 0)),
        )
