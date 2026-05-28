"""Tests for IncrementalIndexer, IncrementalEmbeddingPipeline, process_deletions, CacheInvalidator."""
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from cache_agent.change_detector import ChangeDetector, doc_id_from_source
from cache_agent.incremental_indexer import IncrementalIndexer
from cache_agent.incremental_pipeline import IncrementalEmbeddingPipeline
from cache_agent.manifest.models import DocumentState
from cache_agent.manifest.sqlite_store import SqliteManifestStore
from cache_agent.cache_invalidator import CacheInvalidator
from semantic_cache.config.schemas import IngestionConfig, SemanticCacheConfig


# --- Fixtures ---
@pytest.fixture
def tmp_manifest(tmp_path):
    return SqliteManifestStore(tmp_path / "manifest.db")


@pytest.fixture
def detector(tmp_manifest):
    return ChangeDetector(tmp_manifest)


@pytest.fixture
def mock_store():
    store = MagicMock()
    store.insert = MagicMock(return_value=None)
    store.delete_ids = MagicMock(return_value=None)
    return store


@pytest.fixture
def indexer(detector, mock_store):
    with patch("cache_agent.incremental_indexer.embed") as mock_embed:
        mock_embed.return_value = [0.1] * 1536
        with patch("cache_agent.incremental_indexer.get_settings") as mock_settings:
            mock_settings.return_value = MagicMock(qdrant_collection_kb="knowledge_base_kb")
            yield IncrementalIndexer(
                vector_store=mock_store,
                detector=detector,
                chunk_size=500,
                chunk_overlap=50,
                data_dir="data",
            )


# --- IncrementalIndexer ---
def test_indexer_process_new(indexer, detector, mock_store):
    """New doc: embeds, inserts, commits."""
    result = indexer.process("data/policies/hr.pdf", "Payroll is on the 15th.", "kb", source="/app/data/policies/hr.pdf")
    assert result["action"] == "new"
    assert result["doc_id"] == "data/policies/hr.pdf"
    assert result["chunks_written"] >= 1
    assert mock_store.insert.called
    assert not mock_store.delete_ids.called


def test_indexer_process_modified(indexer, detector, mock_store):
    """Modified doc: deletes stale vectors, then embeds and inserts."""
    detector.commit("doc1", "old content", ["doc1__0"], "kb")
    result = indexer.process("doc1", "new content", "kb")
    assert result["action"] == "modified"
    mock_store.delete_ids.assert_called_once()
    mock_store.insert.assert_called()


def test_indexer_process_skipped(indexer, mock_store):
    """Unchanged doc: skips embedding and insert."""
    indexer.process("doc1", "same content", "kb")
    mock_store.insert.reset_mock()
    result = indexer.process("doc1", "same content", "kb")
    assert result["action"] == "skipped"
    mock_store.insert.assert_not_called()


def test_indexer_process_deletions(indexer, tmp_manifest, mock_store):
    """process_deletions removes manifest entries and vectors for docs not in live set."""
    tmp_manifest.set("gone", "kb", DocumentState("gone", "h", 1.0, ["gone__0", "gone__1"], namespace="kb"))
    tmp_manifest.set("kept", "kb", DocumentState("kept", "h", 1.0, ["kept__0"], namespace="kb"))
    live_ids = {"kept"}
    deleted = indexer.process_deletions("kb", live_ids)
    assert deleted == ["gone"]
    assert tmp_manifest.get("gone", "kb") is None
    assert tmp_manifest.get("kept", "kb") is not None
    mock_store.delete_ids.assert_called()


def test_indexer_process_deletions_empty_live(indexer, tmp_manifest, mock_store):
    """process_deletions with empty live set clears all in namespace."""
    tmp_manifest.set("d1", "kb", DocumentState("d1", "h", 1.0, ["d1__0"], namespace="kb"))
    deleted = indexer.process_deletions("kb", set())
    assert "d1" in deleted


# --- IncrementalEmbeddingPipeline ---
def test_pipeline_run_report(detector, mock_store):
    """Pipeline returns correct change report."""
    with patch("cache_agent.incremental_indexer.embed") as mock_embed:
        mock_embed.return_value = [0.1] * 1536
        with patch("cache_agent.incremental_indexer.get_settings") as mock_settings:
            mock_settings.return_value = MagicMock(qdrant_collection_kb="knowledge_base_kb")
            indexer = IncrementalIndexer(vector_store=mock_store, detector=detector, data_dir="data")
            pipeline = IncrementalEmbeddingPipeline(indexer=indexer, cache_invalidator=None)
            docs = [
                {"id": "doc1", "content": "First document.", "source": "data/doc1.txt"},
                {"id": "doc2", "content": "Second document.", "source": "data/doc2.txt"},
            ]
            report = pipeline.run(docs, "kb", data_dir="data")
            assert "added" in report
            assert "modified" in report
            assert "skipped" in report
            assert "deleted" in report
            assert "doc1" in report["added"]
            assert "doc2" in report["added"]


def test_pipeline_calls_invalidator_on_modify(detector, mock_store):
    """Pipeline calls CacheInvalidator when modified/deleted."""
    detector.commit("doc1", "old", ["doc1__0"], "kb")
    with patch("cache_agent.incremental_indexer.embed") as mock_embed:
        mock_embed.return_value = [0.1] * 1536
        with patch("cache_agent.incremental_indexer.get_settings") as mock_settings:
            mock_settings.return_value = MagicMock(qdrant_collection_kb="knowledge_base_kb")
            indexer = IncrementalIndexer(vector_store=mock_store, detector=detector, data_dir="data")
            invalidator = MagicMock()
            pipeline = IncrementalEmbeddingPipeline(indexer=indexer, cache_invalidator=invalidator)
            docs = [{"id": "doc1", "content": "new content", "source": "data/doc1.txt"}]
            pipeline.run(docs, "kb", data_dir="data")
            invalidator.on_pipeline_complete.assert_called_once()
            call_kw = invalidator.on_pipeline_complete.call_args
            assert call_kw[0][0] == "kb"
            assert "doc1" in call_kw[0][1]["modified"]


def test_pipeline_doc_id_from_source(detector, mock_store):
    """Pipeline derives doc_id from source when id not provided."""
    with patch("cache_agent.incremental_indexer.embed") as mock_embed:
        mock_embed.return_value = [0.1] * 1536
        with patch("cache_agent.incremental_indexer.get_settings") as mock_settings:
            mock_settings.return_value = MagicMock(qdrant_collection_kb="knowledge_base_kb")
            indexer = IncrementalIndexer(vector_store=mock_store, detector=detector, data_dir="data")
            pipeline = IncrementalEmbeddingPipeline(indexer=indexer, cache_invalidator=None)
            docs = [{"content": "Content.", "source": "data/policies/hr.txt"}]
            report = pipeline.run(docs, "kb", data_dir="data")
            expected_id = doc_id_from_source("data/policies/hr.txt", "data")
            assert expected_id in report["added"]


# --- CacheInvalidator ---
@patch.dict("os.environ", {"CACHE_BACKEND": "faiss", "SEMANTIC_CACHE_BACKEND": ""}, clear=False)
@patch("semantic_cache.embedding.Embedder._build_embed_fn")
def test_cache_invalidator_invalidates(mock_build):
    """CacheInvalidator removes entries with matching kb_namespace."""
    from semantic_cache import SemanticCache, reset_cache

    reset_cache()
    mock_build.return_value = lambda text: [0.1] * 1536
    config = SemanticCacheConfig(
        backend="faiss",
        embedding_model="openai",
        openai_api_key="test",
        qdrant_embedding_size=1536,
        ingestion=IngestionConfig(default_namespace="kb"),
    )
    cache = SemanticCache(config=config, use_l1=True, use_l2=False)
    cache.put_query("What is payroll?", "Payroll is on the 15th.", metadata={"source_agent": "hr_agent"})
    assert cache.lookup_query("What is payroll?") is not None
    removed = cache.invalidate_by_kb_namespace("kb")
    assert removed >= 1
    assert cache.lookup_query("What is payroll?") is None


def test_cache_invalidator_periodic_ttl_sweep():
    """CacheInvalidator.periodic_ttl_sweep delegates to cache TTL invalidation."""
    from semantic_cache import SemanticCache, reset_cache

    reset_cache()
    config = SemanticCacheConfig(
        backend="faiss",
        embedding_model="openai",
        openai_api_key="test",
        qdrant_embedding_size=1536,
    )
    cache = SemanticCache(config=config, use_l1=True, use_l2=False)
    invalidator = CacheInvalidator(cache)
    removed = invalidator.periodic_ttl_sweep()
    assert isinstance(removed, int)
    assert removed >= 0


def test_invalidate_sweep_uses_per_entry_ttl_faiss():
    """invalidate() removes entries past created_at + ttl_seconds, not a flat age cutoff."""
    from datetime import datetime, timedelta

    from semantic_cache.config.schemas import SemanticCacheConfig
    from semantic_cache.repositories.faiss_cache import FaissCacheRepository

    config = SemanticCacheConfig(
        backend="faiss",
        embedding_model="openai",
        openai_api_key="test",
        qdrant_embedding_size=1536,
    )
    repo = FaissCacheRepository(config)
    v = [0.1] * 1536
    expired_id = repo.insert(v, "old", namespace="l1", ttl_seconds=3600, query="q1")
    repo._entries[expired_id]["created_at"] = datetime.utcnow() - timedelta(hours=3)

    fresh_id = repo.insert(v, "new", namespace="l1", ttl_seconds=86400, query="q2")

    removed = repo.invalidate()  # only the backdated entry is past created_at + ttl_seconds
    assert removed == 1
    assert expired_id not in repo._entries
    assert fresh_id in repo._entries


def test_indexer_per_chunk_hashing_stores_hashes(detector, mock_store, tmp_manifest):
    """Per-chunk hashing: chunk_hashes stored in manifest after commit."""
    with patch("cache_agent.incremental_indexer.embed") as mock_embed:
        mock_embed.return_value = [0.1] * 1536
        with patch("cache_agent.incremental_indexer.get_settings") as mock_settings:
            mock_settings.return_value = MagicMock(qdrant_collection_kb="knowledge_base_kb")
            indexer = IncrementalIndexer(
                vector_store=mock_store,
                detector=detector,
                data_dir="data",
                chunk_size=100,
                chunk_overlap=20,
            )
            doc_content = "First paragraph here.\n\nSecond paragraph there."
            indexer.process("doc1", doc_content, "kb", source="data/doc1.txt")
            prior = tmp_manifest.get("doc1", "kb")
            assert prior is not None
            assert len(prior.chunk_hashes) >= 1
            assert len(prior.chunk_hashes) == len(prior.chunk_ids)


def test_invalidate_by_kb_namespace_faiss_empty():
    """invalidate_by_kb_namespace returns 0 when no matching entries."""
    from semantic_cache import SemanticCache, reset_cache

    reset_cache()
    config = SemanticCacheConfig(
        backend="faiss",
        embedding_model="openai",
        openai_api_key="test",
        qdrant_embedding_size=1536,
    )
    cache = SemanticCache(config=config, use_l1=True, use_l2=False)
    removed = cache.invalidate_by_kb_namespace("nonexistent_ns")
    assert removed == 0


# --- Integration test (requires Qdrant) ---
@pytest.mark.skipif(
    not __import__("os").environ.get("QDRANT_HOST"),
    reason="Qdrant not configured (set QDRANT_HOST)",
)
def test_incremental_ingestion_integration(tmp_path):
    """Integration: run incremental ingest with real Qdrant, then verify chunks and search."""
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "test.txt").write_text("Payroll is processed on the 15th of each month.")
    import os
    from cache_agent.ingestion import _run_incremental_ingestion

    orig = os.environ.get("KB_DATA_DIR")
    try:
        os.environ["KB_DATA_DIR"] = str(tmp_path / "data")
        _run_incremental_ingestion(
            data_dir=tmp_path / "data",
            chunk_size=500,
            chunk_overlap=50,
            use_llm=False,
            namespace="",
            clear_first=False,
        )
        from semantic_cache.stores import QdrantStore
        from semantic_cache.config import get_settings
        from semantic_cache.embedding import embed

        store = QdrantStore()
        settings = get_settings()
        results = store.search(
            settings.qdrant_collection_kb,
            embed("payroll date"),
            top_k=3,
            namespace="kb",
        )
        assert len(results) >= 1
        assert any("payroll" in (r[2].get("text") or "").lower() for r in results)
    finally:
        if orig is not None:
            os.environ["KB_DATA_DIR"] = orig
        elif "KB_DATA_DIR" in os.environ:
            os.environ.pop("KB_DATA_DIR")
