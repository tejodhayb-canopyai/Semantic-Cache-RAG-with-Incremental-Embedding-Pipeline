"""Tests for RBAC: clearance_level and allowed_agents in L1 cache."""
from unittest.mock import patch

from semantic_cache import SemanticCache, reset_cache
from semantic_cache.config.schemas import SemanticCacheConfig


@patch.dict("os.environ", {"CACHE_BACKEND": "faiss", "SEMANTIC_CACHE_BACKEND": ""}, clear=False)
@patch("semantic_cache.embedding.Embedder._build_embed_fn")
def test_l1_clearance_level_isolation(mock_build):
    """Entries with different clearance_level should not be returned to wrong roles."""
    reset_cache()
    mock_build.return_value = lambda text: [0.1] * 1536  # Same embedding for same query
    config = SemanticCacheConfig(
        backend="faiss",
        embedding_model="openai",
        openai_api_key="test-key",
        qdrant_embedding_size=1536,
    )
    cache = SemanticCache(config=config, use_l1=True, use_l2=False)

    # Store answer for clearance_level=2 (internal employee)
    cache.put_query(
        "What is the vacation policy?",
        "20 days PTO per year.",
        metadata={"source_agent": "hr_agent"},
        clearance_level=2,
    )

    # User with clearance_level=2 should get it
    hit = cache.lookup_query(
        "What is the vacation policy?",
        clearance_level=2,
        allowed_agents=["hr_agent"],
    )
    assert hit == "20 days PTO per year."

    # User with clearance_level=3 (different role) should NOT get it - different cache key
    hit_3 = cache.lookup_query(
        "What is the vacation policy?",
        clearance_level=3,
        allowed_agents=["hr_agent"],
    )
    assert hit_3 is None  # No entry stored with clearance_level=3


@patch.dict("os.environ", {"CACHE_BACKEND": "faiss", "SEMANTIC_CACHE_BACKEND": ""}, clear=False)
@patch("semantic_cache.embedding.Embedder._build_embed_fn")
def test_l1_allowed_agents_filter(mock_build):
    """hr_user should only get entries from hr_agent, not tech_support_agent."""
    reset_cache()
    mock_build.return_value = lambda text: [0.1] * 1536
    config = SemanticCacheConfig(
        backend="faiss",
        embedding_model="openai",
        openai_api_key="test-key",
        qdrant_embedding_size=1536,
    )
    cache = SemanticCache(config=config, use_l1=True, use_l2=False)

    # Store answer from tech_support_agent
    cache.put_query(
        "How do I reset my password?",
        "Go to Settings > Security > Reset.",
        metadata={"source_agent": "tech_support_agent"},
        clearance_level=2,
    )

    # hr_user (allowed_agents=["hr_agent"] only) should NOT get tech_support entry
    hit = cache.lookup_query(
        "How do I reset my password?",
        clearance_level=2,
        allowed_agents=["hr_agent"],
    )
    assert hit is None

    # Regular user (allowed_agents=["hr_agent", "tech_support_agent"]) should get it
    hit_all = cache.lookup_query(
        "How do I reset my password?",
        clearance_level=2,
        allowed_agents=["hr_agent", "tech_support_agent"],
    )
    assert hit_all == "Go to Settings > Security > Reset."
