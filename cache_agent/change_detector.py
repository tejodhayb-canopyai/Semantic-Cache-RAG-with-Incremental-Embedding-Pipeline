"""
ChangeDetector: SHA-256 fingerprinting and document classification for incremental pipeline.
Classifies each document as new, modified, or unchanged; commits state to manifest.
"""
from __future__ import annotations

import hashlib
import time
from pathlib import Path
from typing import Literal

from cache_agent.manifest.models import DocumentState
from cache_agent.manifest.repository import ManifestRepository


def doc_id_from_source(source: str, data_dir: str | Path | None = None) -> str:
    """
    Derive stable doc_id from document source.

    Recommendation: Use path relative to KB_DATA_DIR for portability across
    deployments. Falls back to full path if source is outside data_dir.

    For future S3/API: use logical URI (s3://bucket/key, api://resource/id).
    """
    source_path = Path(source)
    data_dir = Path(data_dir) if data_dir else Path("data")
    try:
        resolved_source = source_path.resolve()
        resolved_data = data_dir.resolve()
        if resolved_source.is_relative_to(resolved_data):
            return str(resolved_source.relative_to(resolved_data)).replace("\\", "/")
    except (ValueError, OSError):
        pass
    return source.replace("\\", "/")


class ChangeDetector:
    """
    Fingerprint documents and classify as new, modified, or unchanged.
    Uses ManifestRepository for persistence (backend-agnostic).
    """

    def __init__(self, manifest: ManifestRepository) -> None:
        self._manifest = manifest

    @property
    def manifest(self) -> ManifestRepository:
        """Expose manifest for pipeline deletion handling."""
        return self._manifest

    def fingerprint(self, content: str) -> str:
        """SHA-256 hash of document content (UTF-8)."""
        return hashlib.sha256(content.encode("utf-8")).hexdigest()

    def get_prior_state(self, doc_id: str, namespace: str) -> DocumentState | None:
        """Return stored state for doc_id in namespace, or None. For stale vector retirement."""
        return self._manifest.get(doc_id, namespace)

    def classify(
        self,
        doc_id: str,
        content: str,
        namespace: str,
    ) -> Literal["new", "modified", "unchanged"]:
        """
        Classify document against manifest. No embedding calls.
        """
        stored = self._manifest.get(doc_id, namespace)
        if stored is None:
            return "new"
        if stored.content_hash != self.fingerprint(content):
            return "modified"
        return "unchanged"

    def commit(
        self,
        doc_id: str,
        content: str,
        chunk_ids: list[str],
        namespace: str,
        *,
        source: str | None = None,
        embedding_model: str | None = None,
        chunk_hashes: list[str] | None = None,
    ) -> None:
        """Persist document state after embedding."""
        state = DocumentState(
            doc_id=doc_id,
            content_hash=self.fingerprint(content),
            embedded_at=time.time(),
            chunk_ids=chunk_ids,
            chunk_hashes=chunk_hashes or [],
            source=source,
            namespace=namespace,
            embedding_model=embedding_model,
            total_chunks=len(chunk_ids),
        )
        self._manifest.set(doc_id, namespace, state)
