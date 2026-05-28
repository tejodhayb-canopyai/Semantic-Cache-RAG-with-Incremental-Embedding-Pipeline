from unittest.mock import patch

import pytest

from semantic_cache import SemanticCache, reset_cache
from semantic_cache.config.schemas import SemanticCacheConfig


def _test_config() -> SemanticCacheConfig:
    """Minimal config for tests (faiss, no Docker)."""
    return SemanticCacheConfig(
        backend="faiss",
        embedding_model="openai",
        openai_api_key="test-key",
        qdrant_embedding_size=1536,
    )


@patch.dict("os.environ", {"CACHE_BACKEND": "faiss", "SEMANTIC_CACHE_BACKEND": ""}, clear=False)
@patch("semantic_cache.embedding.Embedder._build_embed_fn")
def test_facade_l1_put_and_lookup(mock_build):
    """Facade: put stores answer, lookup returns it."""
    reset_cache()
    mock_build.return_value = lambda text: [0.1] * 1536
    config = _test_config()
    cache = SemanticCache(config=config, use_l1=True, use_l2=False)

    assert cache.lookup_query("hello") is None
    cache.put_query("hello", "Hi there!")
    assert cache.lookup_query("hello") == "Hi there!"


@patch.dict("os.environ", {"CACHE_BACKEND": "faiss", "SEMANTIC_CACHE_BACKEND": ""}, clear=False)
@patch("semantic_cache.embedding.Embedder._build_embed_fn")
def test_facade_faiss_l1_cache_hit(mock_build):
    """FAISS backend: first lookup misses, put, second lookup hits."""
    reset_cache()
    mock_build.return_value = lambda text: [0.1] * 1536
    config = _test_config()
    cache = SemanticCache(config=config, use_l1=True, use_l2=False)

    assert cache.lookup_query("What is the reset process?") is None
    cache.put_query("What is the reset process?", "Cached answer.")
    answer = cache.lookup_query("What is the reset process?")
    assert answer is not None
    assert "Cached" in answer
