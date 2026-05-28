"""Re-export L2 tool utilities from the semantic_cache library."""

from semantic_cache.tools import L2_HITS_CONFIG_KEY, create_cached_tool

__all__ = ["create_cached_tool", "L2_HITS_CONFIG_KEY"]
