"""
Semantic cache for RAG agents.
Blog-aligned: single CacheRepository via get_cache(). Backends swappable via CACHE_BACKEND.
"""

from semantic_cache.cache_factory import get_cache, reset_cache
from semantic_cache.config import load_config
from semantic_cache.facade import SemanticCache
from semantic_cache.tools import L2_HITS_CONFIG_KEY, create_cached_tool

__all__ = [
    "SemanticCache",
    "get_cache",
    "reset_cache",
    "create_cached_tool",
    "L2_HITS_CONFIG_KEY",
    "load_config",
]
__version__ = "0.1.0"
