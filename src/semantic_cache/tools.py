"""
L2 tool cache wrapper for LangChain tools.

Use create_cached_tool() to wrap any StructuredTool with semantic caching.
L2 hits are recorded via config['configurable']['l2_hits'] for observability.
"""

import logging
from typing import TYPE_CHECKING, Any

from langchain_core.runnables import RunnableConfig
from langchain_core.tools import StructuredTool

if TYPE_CHECKING:
    from semantic_cache import SemanticCache

logger = logging.getLogger(__name__)

# Key in RunnableConfig.configurable for the list to append L2 hit tool names
L2_HITS_CONFIG_KEY = "l2_hits"


def _append_l2_hit(config: RunnableConfig | None, tool_name: str) -> None:
    """Append tool_name to l2_hits list in config if present. Thread-safe (mutates shared list)."""
    if not config:
        return
    configurable = config.get("configurable") if isinstance(config, dict) else getattr(config, "configurable", None)
    if not configurable:
        return
    configurable = configurable if isinstance(configurable, dict) else {}
    l2_hits = configurable.get(L2_HITS_CONFIG_KEY)
    if l2_hits is not None and isinstance(l2_hits, list) and tool_name not in l2_hits:
        l2_hits.append(tool_name)


def create_cached_tool(
    original_tool: StructuredTool,
    cache: "SemanticCache",
    tool_type: str | None = None,
) -> StructuredTool:
    """
    Wrap a tool with L2 semantic cache.

    Records L2 hits via config['configurable']['l2_hits'] for observability.
    If cache_agent.context is available (e.g. in this app), clearance_level
    is injected into tool params for RBAC-aware caching.
    """
    class CachedTool(StructuredTool):
        """Tool with L2 cache that records hits via RunnableConfig."""

        def _run(
            self,
            *args: Any,
            config: RunnableConfig = None,
            run_manager: Any = None,
            **kwargs: Any,
        ) -> str:
            params = dict(kwargs)
            try:
                from cache_agent.context import get_clearance_level
                clearance = get_clearance_level()
                if clearance is not None:
                    params = {**params, "_clearance_level": clearance}
            except ImportError:
                pass
            cached = cache.lookup_tool(original_tool.name, params, tool_type=tool_type)
            if cached is not None:
                logger.info("L2 cache HIT: tool=%s params=%s", original_tool.name, params)
                _append_l2_hit(config, original_tool.name)
                return cached if isinstance(cached, str) else str(cached)
            logger.info("L2 cache MISS: tool=%s params=%s", original_tool.name, params)
            result = original_tool.invoke(kwargs)
            logger.info("L2 put_tool start: tool=%s", original_tool.name)
            cache.put_tool(original_tool.name, params, result, tool_type=tool_type)
            logger.info("L2 put_tool done: tool=%s", original_tool.name)
            return result

    return CachedTool(
        name=original_tool.name,
        description=original_tool.description,
        args_schema=original_tool.args_schema,
    )
