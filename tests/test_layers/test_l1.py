import os

import pytest

from semantic_cache.config.schemas import SemanticCacheConfig
from semantic_cache.layers.l1_semantic import L1SemanticCache
from semantic_cache.models.schemas import QueryInput
from semantic_cache.repositories import FaissCacheRepository, QdrantCacheRepository


def _test_config(backend: str = "faiss") -> SemanticCacheConfig:
    return SemanticCacheConfig(
        backend=backend,
        embedding_model="openai",
        openai_api_key="test-key",
        qdrant_embedding_size=1536,
    )


def test_l1_faiss_put_and_lookup(query_input):
    """L1 with FAISS backend: zero Docker, real vector index."""
    config = _test_config(backend="faiss")
    embed_fn = lambda x: [0.1] * 1536
    cache = FaissCacheRepository(config=config)
    layer = L1SemanticCache(config=config, cache=cache, embed_fn=embed_fn)
    layer.put(
        query_input,
        answer="To reset: Settings > Security > Reset password.",
        metadata={"confidence": 0.9},
    )
    hit = layer.lookup(query_input)
    assert hit is not None
    assert hit.layer == "l1"
    assert hit.answer and "reset" in hit.answer.lower()


@pytest.mark.skipif(
    not os.environ.get("QDRANT_HOST"),
    reason="Qdrant not configured",
)
def test_l1_qdrant_put_and_lookup(query_input):
    """L1 with Qdrant backend (integration test). Uses test-only collection."""
    from semantic_cache.config import load_config

    config = load_config()
    if config.backend != "qdrant":
        pytest.skip("Config backend is not qdrant")
    # Use test collection so we don't pollute production semantic_cache
    config = config.model_copy(update={"qdrant_semantic_cache_collection": "semantic_cache_test"})
    cache = QdrantCacheRepository(config=config)
    embed_fn = lambda x: [0.1] * config.qdrant_embedding_size
    layer = L1SemanticCache(config=config, cache=cache, embed_fn=embed_fn)
    layer.put(
        query_input,
        answer="To reset: Settings > Security > Reset password.",
        metadata={"confidence": 0.9},
    )
    hit = layer.lookup(query_input)
    assert hit is not None
    assert hit.layer == "l1"
    assert hit.answer and "reset" in hit.answer.lower()
