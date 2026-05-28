"""
ManifestRepository: abstract interface for document state persistence.
Repository pattern enables swapping backends (SQLite, Postgres, Redis, DynamoDB)
without changing callers.
"""
from __future__ import annotations

from abc import ABC, abstractmethod

from cache_agent.manifest.models import DocumentState


class ManifestRepository(ABC):
    """Abstract manifest store. Implementations: SQLite, Postgres, Redis, etc."""

    @abstractmethod
    def get(self, doc_id: str, namespace: str) -> DocumentState | None:
        """Return stored state for doc_id in namespace, or None if absent."""
        ...

    @abstractmethod
    def set(self, doc_id: str, namespace: str, state: DocumentState) -> None:
        """Persist document state."""
        ...

    @abstractmethod
    def delete(self, doc_id: str, namespace: str) -> None:
        """Remove document from manifest."""
        ...

    @abstractmethod
    def all_doc_ids(self, namespace: str) -> set[str]:
        """Return all doc_ids currently in manifest for namespace."""
        ...

    def close(self) -> None:
        """Release resources. Override if needed."""
        pass

    def __enter__(self) -> ManifestRepository:
        return self

    def __exit__(self, exc_type: object, exc_val: object, exc_tb: object) -> None:
        self.close()
