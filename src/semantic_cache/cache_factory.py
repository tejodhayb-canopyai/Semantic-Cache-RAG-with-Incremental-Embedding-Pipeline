"""
Cache factory — returns singleton CacheRepository based on CACHE_BACKEND.
Application code never imports QdrantCache or FaissCache directly.
Everything flows through get_cache().
"""
from __future__ import annotations

import os
from typing import TYPE_CHECKING

from semantic_cache.repositories.cache_repository import CacheRepository

if TYPE_CHECKING:
    from semantic_cache.config.schemas import SemanticCacheConfig

_cache: CacheRepository | None = None


def get_cache(config: "SemanticCacheConfig | None" = None) -> CacheRepository:
    """Return singleton backend based on CACHE_BACKEND env or config.backend."""
    global _cache
    if _cache is not None:
        return _cache

    backend = (
        os.environ.get("CACHE_BACKEND")
        or os.environ.get("SEMANTIC_CACHE_BACKEND")
    )
    if backend is None and config is not None:
        backend = config.backend

    backend = backend or "qdrant"

    if backend == "qdrant":
        from semantic_cache.repositories.qdrant_cache import QdrantCacheRepository

        cfg = config or _load_config()
        _cache = QdrantCacheRepository(config=cfg)
    elif backend == "faiss":
        from semantic_cache.repositories.faiss_cache import FaissCacheRepository

        try:
            cfg = config or _load_config()
        except (FileNotFoundError, OSError):
            cfg = None
        _cache = FaissCacheRepository(config=cfg)
    elif backend == "redis":
        from semantic_cache.repositories.redis_cache import RedisCacheRepository

        cfg = config or _load_config()
        _cache = RedisCacheRepository(config=cfg)
    else:
        raise ValueError(f"Unknown CACHE_BACKEND: {backend}")

    return _cache


def _load_config() -> "SemanticCacheConfig":
    from semantic_cache.config import load_config

    return load_config()


def reset_cache() -> None:
    """Reset the singleton (for testing)."""
    global _cache
    _cache = None
