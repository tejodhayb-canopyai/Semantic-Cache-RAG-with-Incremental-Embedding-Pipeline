"""Tests for ManifestStore and ChangeDetector (Phase 1)."""
import tempfile
from pathlib import Path

import pytest

from cache_agent.change_detector import ChangeDetector, doc_id_from_source
from cache_agent.manifest import DocumentState, get_manifest_store, SqliteManifestStore


# --- DocumentState ---
def test_document_state_roundtrip():
    state = DocumentState(
        doc_id="data/policies/hr.pdf",
        content_hash="abc123",
        embedded_at=1000.0,
        chunk_ids=["c1", "c2"],
        chunk_hashes=["h1", "h2"],
        source="/app/data/policies/hr.pdf",
        namespace="kb",
        embedding_model="text-embedding-3-small",
        total_chunks=2,
    )
    d = state.to_dict()
    restored = DocumentState.from_dict(d)
    assert restored.doc_id == state.doc_id
    assert restored.content_hash == state.content_hash
    assert restored.chunk_ids == state.chunk_ids
    assert restored.chunk_hashes == state.chunk_hashes
    assert restored.namespace == state.namespace
    assert restored.embedding_model == state.embedding_model


# --- doc_id_from_source ---
def test_doc_id_relative_path():
    """Relative path when source under data_dir."""
    doc_id = doc_id_from_source("data/policies/hr.pdf", "data")
    assert doc_id == "policies/hr.pdf"


def test_doc_id_absolute_under_data(tmp_path):
    """Absolute path resolved relative to data_dir."""
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    source = data_dir / "policies" / "hr.pdf"
    source.parent.mkdir(parents=True)
    source.touch()
    doc_id = doc_id_from_source(str(source), str(data_dir))
    assert "policies" in doc_id and "hr.pdf" in doc_id


def test_doc_id_fallback_full_path():
    """Fallback to normalized path when outside data_dir."""
    doc_id = doc_id_from_source("/absolute/outside/path.pdf", "data")
    assert "path.pdf" in doc_id


# --- SqliteManifestStore ---
@pytest.fixture
def sqlite_store(tmp_path):
    db = tmp_path / "manifest.db"
    return SqliteManifestStore(db)


def test_manifest_get_set(sqlite_store):
    state = DocumentState(
        doc_id="doc1",
        content_hash="hash1",
        embedded_at=1.0,
        chunk_ids=["chunk1"],
        namespace="kb",
    )
    sqlite_store.set("doc1", "kb", state)
    got = sqlite_store.get("doc1", "kb")
    assert got is not None
    assert got.content_hash == "hash1"
    assert got.chunk_ids == ["chunk1"]


def test_manifest_get_missing(sqlite_store):
    assert sqlite_store.get("nonexistent", "kb") is None


def test_manifest_delete(sqlite_store):
    state = DocumentState(doc_id="d", content_hash="h", embedded_at=1.0, chunk_ids=[], namespace="kb")
    sqlite_store.set("d", "kb", state)
    sqlite_store.delete("d", "kb")
    assert sqlite_store.get("d", "kb") is None


def test_manifest_all_doc_ids(sqlite_store):
    for i in range(3):
        state = DocumentState(doc_id=f"doc{i}", content_hash="h", embedded_at=1.0, chunk_ids=[], namespace="ns1")
        sqlite_store.set(f"doc{i}", "ns1", state)
    sqlite_store.set("other", "ns2", DocumentState("other", "h", 1.0, [], namespace="ns2"))
    ids = sqlite_store.all_doc_ids("ns1")
    assert ids == {"doc0", "doc1", "doc2"}


# --- ChangeDetector ---
@pytest.fixture
def detector(sqlite_store):
    return ChangeDetector(sqlite_store)


def test_fingerprint_stable(detector):
    h1 = detector.fingerprint("Hello world")
    h2 = detector.fingerprint("Hello world")
    assert h1 == h2
    assert len(h1) == 64  # SHA-256 hex


def test_classify_new(detector):
    assert detector.classify("newdoc", "content", "kb") == "new"


def test_classify_unchanged(detector):
    detector.commit("doc1", "same content", ["c1"], "kb")
    assert detector.classify("doc1", "same content", "kb") == "unchanged"


def test_classify_modified(detector):
    detector.commit("doc1", "old content", ["c1"], "kb")
    assert detector.classify("doc1", "new content", "kb") == "modified"


def test_commit_persists(detector, sqlite_store):
    detector.commit("doc1", "content", ["c1", "c2"], "kb", source="/path/to/file.pdf")
    state = sqlite_store.get("doc1", "kb")
    assert state is not None
    assert state.chunk_ids == ["c1", "c2"]
    assert state.source == "/path/to/file.pdf"


def test_get_manifest_store_from_config(tmp_path):
    """Factory uses config.ingestion when provided."""
    from semantic_cache.config.schemas import IngestionConfig, SemanticCacheConfig

    config = SemanticCacheConfig(
        ingestion=IngestionConfig(
            default_namespace="hr:v1",
            manifest_db_path=str(tmp_path / "custom.db"),
            manifest_backend="sqlite",
        )
    )
    store = get_manifest_store(config=config)
    assert isinstance(store, SqliteManifestStore)
    store.set("d", "hr:v1", DocumentState("d", "h", 1.0, [], namespace="hr:v1"))
    assert store.get("d", "hr:v1") is not None
