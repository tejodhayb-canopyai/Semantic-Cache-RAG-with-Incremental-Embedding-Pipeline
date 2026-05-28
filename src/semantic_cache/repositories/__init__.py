"""Repository layer — blog-aligned single CacheRepository pattern."""
from semantic_cache.repositories.cache_repository import CacheRepository
from semantic_cache.repositories.faiss_cache import FaissCacheRepository
from semantic_cache.repositories.qdrant_cache import QdrantCacheRepository

__all__ = [
    "CacheRepository",
    "FaissCacheRepository",
    "QdrantCacheRepository",
]
