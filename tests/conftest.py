import os

import pytest
from dotenv import load_dotenv

load_dotenv()


@pytest.fixture(autouse=True)
def reset_cache_singleton():
    """Reset cache singleton before each test to avoid cross-test pollution."""
    try:
        from semantic_cache import reset_cache
        reset_cache()
    except ImportError:
        pass
    yield


@pytest.fixture
def query_input():
    from semantic_cache.models.schemas import QueryInput
    return QueryInput(query="How do I reset my password?")


@pytest.fixture
def mock_embedding():
    return [0.1] * 384  # match default embedding_size in settings
