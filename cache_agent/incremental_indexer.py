"""
IncrementalIndexer: embed only changed documents, retire stale chunk vectors before insert.
Uses per-chunk hashing (§4.3) for sub-document change detection when prior state has chunk_hashes.
"""
from __future__ import annotations

from pathlib import Path

from langchain_text_splitters import RecursiveCharacterTextSplitter

from cache_agent.change_detector import ChangeDetector, doc_id_from_source
from cache_agent.classification import classify_chunk
from cache_agent.manifest.models import DocumentState
from cache_agent.manifest.repository import ManifestRepository
from semantic_cache.config import get_settings
from semantic_cache.embedding import embed
from semantic_cache.stores import QdrantStore


def _chunk_hash(detector: ChangeDetector, text: str) -> str:
    """SHA-256 hash of chunk text for sub-document change detection."""
    return detector.fingerprint(text)


def _chunk_id(doc_id: str, chunk_index: int) -> str:
    """Deterministic chunk ID for stale vector retirement."""
    return f"{doc_id}__{chunk_index}"


class IncrementalIndexer:
    """
    Process documents incrementally: classify, retire stale vectors, embed and insert.
    Uses ChangeDetector for classification; QdrantStore for vectors.
    """

    def __init__(
        self,
        vector_store: QdrantStore,
        detector: ChangeDetector,
        *,
        chunk_size: int = 1000,
        chunk_overlap: int = 200,
        use_llm_classification: bool = False,
        data_dir: str | Path | None = None,
        embedding_model_name: str | None = None,
    ) -> None:
        self._store = vector_store
        self._detector = detector
        self._chunk_size = chunk_size
        self._chunk_overlap = chunk_overlap
        self._use_llm = use_llm_classification
        self._data_dir = Path(data_dir) if data_dir else Path("data")
        self._embedding_model = embedding_model_name

    def process(
        self,
        doc_id: str,
        content: str,
        namespace: str,
        *,
        source: str | None = None,
    ) -> dict:
        """
        Process one document. Returns {'action': 'new'|'modified'|'skipped', 'doc_id': str, ...}.

        - unchanged: skip (0 API calls, 0 writes)
        - modified: delete prior chunk_ids, embed, insert, commit
        - new: embed, insert, commit
        """
        status = self._detector.classify(doc_id, content, namespace)

        if status == "unchanged":
            return {"action": "skipped", "doc_id": doc_id}

        chunks = self._chunk(content)
        if not chunks:
            return {"action": status, "doc_id": doc_id, "chunks_written": 0}

        # Classify sensitivity (RBAC)
        chunk_dicts = self._classify_chunks(chunks, source)

        prior = self._detector.get_prior_state(doc_id, namespace) if status == "modified" else None
        current_hashes = [_chunk_hash(self._detector, ch["text"]) for ch in chunk_dicts]

        # Per-chunk diff for modified docs (§4.3): embed only changed chunks
        if status == "modified" and prior and prior.chunk_hashes:
            chunk_ids, chunk_hashes = self._process_modified_per_chunk(
                doc_id, namespace, source, chunk_dicts, prior, current_hashes
            )
        else:
            # New doc, or modified without prior chunk_hashes: full re-embed
            if prior and prior.chunk_ids:
                settings = get_settings()
                self._store.delete_ids(settings.qdrant_collection_kb, prior.chunk_ids)
            chunk_ids, chunk_hashes = self._embed_and_insert_all(
                doc_id, namespace, source, chunk_dicts
            )

        self._detector.commit(
            doc_id,
            content,
            chunk_ids,
            namespace,
            source=source,
            embedding_model=self._embedding_model,
            chunk_hashes=chunk_hashes,
        )
        return {
            "action": status,
            "doc_id": doc_id,
            "chunks_written": len(chunk_ids),
        }

    def process_deletions(
        self,
        namespace: str,
        live_doc_ids: set[str],
    ) -> list[str]:
        """Delete vectors and manifest entries for docs not in live_doc_ids. Returns deleted doc_ids."""
        manifest = self._detector.manifest
        manifest_ids = manifest.all_doc_ids(namespace)
        deleted: list[str] = []
        settings = get_settings()
        collection = settings.qdrant_collection_kb
        for doc_id in manifest_ids - live_doc_ids:
            prior = self._detector.get_prior_state(doc_id, namespace)
            if prior and prior.chunk_ids:
                self._store.delete_ids(collection, prior.chunk_ids)
            manifest.delete(doc_id, namespace)
            deleted.append(doc_id)
        return deleted

    def _embed_and_insert_all(
        self,
        doc_id: str,
        namespace: str,
        source: str | None,
        chunk_dicts: list[dict],
    ) -> tuple[list[str], list[str]]:
        """Embed and insert all chunks. Returns (chunk_ids, chunk_hashes)."""
        chunk_ids: list[str] = []
        chunk_hashes: list[str] = []
        settings = get_settings()
        collection = settings.qdrant_collection_kb
        for i, ch in enumerate(chunk_dicts):
            text = ch["text"]
            if not text.strip():
                continue
            cid = _chunk_id(doc_id, i)
            vector = embed(text)
            payload = {
                "text": text,
                "source": source,
                "chunk_index": i,
                "total_chunks": len(chunk_dicts),
                "document_id": doc_id,
                "sensitivity_level": ch.get("sensitivity_level", 2),
            }
            self._store.insert(collection, cid, vector, payload, namespace=namespace)
            chunk_ids.append(cid)
            chunk_hashes.append(_chunk_hash(self._detector, text))
        return chunk_ids, chunk_hashes

    def _process_modified_per_chunk(
        self,
        doc_id: str,
        namespace: str,
        source: str | None,
        chunk_dicts: list[dict],
        prior: DocumentState,
        current_hashes: list[str],
    ) -> tuple[list[str], list[str]]:
        """Per-chunk diff: delete only stale vectors, embed only changed chunks."""
        settings = get_settings()
        collection = settings.qdrant_collection_kb
        to_delete: list[str] = []
        for i in range(len(prior.chunk_ids)):
            if i >= len(current_hashes):
                to_delete.append(prior.chunk_ids[i])
            elif i >= len(prior.chunk_hashes):
                to_delete.append(prior.chunk_ids[i])
            elif prior.chunk_hashes[i] != current_hashes[i]:
                to_delete.append(prior.chunk_ids[i])
        if to_delete:
            self._store.delete_ids(collection, to_delete)

        chunk_ids: list[str] = []
        chunk_hashes: list[str] = []
        for i, ch in enumerate(chunk_dicts):
            if i < len(prior.chunk_hashes) and prior.chunk_hashes[i] == current_hashes[i]:
                chunk_ids.append(prior.chunk_ids[i])
                chunk_hashes.append(prior.chunk_hashes[i])
            else:
                text = ch["text"]
                if not text.strip():
                    continue
                cid = _chunk_id(doc_id, i)
                vector = embed(text)
                payload = {
                    "text": text,
                    "source": source,
                    "chunk_index": i,
                    "total_chunks": len(chunk_dicts),
                    "document_id": doc_id,
                    "sensitivity_level": ch.get("sensitivity_level", 2),
                }
                self._store.insert(collection, cid, vector, payload, namespace=namespace)
                chunk_ids.append(cid)
                chunk_hashes.append(current_hashes[i])
        return chunk_ids, chunk_hashes

    def _chunk(self, text: str) -> list[dict]:
        splitter = RecursiveCharacterTextSplitter(
            chunk_size=self._chunk_size,
            chunk_overlap=self._chunk_overlap,
            separators=["\n\n", "\n", " ", ""],
        )
        pieces = splitter.split_text(text)
        return [{"text": p} for p in pieces if p.strip()]

    def _classify_chunks(self, chunks: list[dict], source: str | None) -> list[dict]:
        for ch in chunks:
            level = classify_chunk(ch["text"], source or "", use_llm=self._use_llm)
            ch["sensitivity_level"] = level
        return chunks
