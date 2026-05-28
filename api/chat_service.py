"""
Chat service: invokes agent with L1 cache, returns answer + optional admin meta.
"""
import time
from typing import TYPE_CHECKING

from dotenv import load_dotenv

load_dotenv()

from langchain_core.messages import HumanMessage

from cache_agent.orchestrator import build_orchestrator
from cache_agent.utils.tools import L2_HITS_CONFIG_KEY
from semantic_cache import SemanticCache
from semantic_cache.config import load_config

if TYPE_CHECKING:
    from api.models import User

_cache = SemanticCache(config=load_config())
_orchestrator = build_orchestrator(cache=_cache)

ALL_AGENTS = ["hr_agent", "tech_support_agent"]
HR_ONLY_AGENTS = ["hr_agent"]

# Clearance levels: 1=public, 2=internal/employee, 3=hr_confidential, 4=admin
def _clearance_for_role(role: str) -> int:
    """Return max sensitivity_level the user can access (chunk.sensitivity_level <= clearance)."""
    if role == "admin":
        return 4
    if role == "hr_user":
        return 3
    return 2  # user (general employee)


# Default user for A2A/system flows (no auth): full access
_SYSTEM_USER = type("SystemUser", (), {"role": "user"})()


def _allowed_agents_for_role(role: str) -> list[str]:
    """Return allowed agents for the given role."""
    if role == "hr_user":
        return HR_ONLY_AGENTS
    return ALL_AGENTS


def ask(
    question: str,
    user: "User",
    config: dict | None = None,
) -> tuple[str, bool, str | None, str | None, float, str | None, list[str], list[str]]:
    """
    Process question through L1 cache + agent.
    Returns (answer, from_cache, layer, entry_id, elapsed_seconds, agent_routed, tools_used, l2_tools_hit).
    user: current user for RBAC (allowed_agents derived from role).
    config: optional RunnableConfig (e.g. {"callbacks": [callback]}) for token/cost tracking.
    """
    allowed_agents = _allowed_agents_for_role(user.role)
    clearance_level = _clearance_for_role(user.role)
    start = time.perf_counter()
    answer, entry_id, layer = _cache.lookup_query_with_meta(
        question, allowed_agents=allowed_agents, clearance_level=clearance_level
    )
    if answer is not None:
        elapsed = time.perf_counter() - start
        return answer, True, layer or "l1", entry_id, elapsed, None, [], []
    l2_hits: list[str] = []
    run_config = dict(config or {})
    run_config.setdefault("configurable", {})[L2_HITS_CONFIG_KEY] = l2_hits
    result = _orchestrator.invoke(
        {"messages": [HumanMessage(content=question)]},
        config=run_config,
        allowed_agents=allowed_agents,
        clearance_level=clearance_level,
    )
    messages = result.get("messages", [])
    answer = messages[-1].content if messages and hasattr(messages[-1], "content") else ""
    source_agent = result.get("source_agent")
    if answer and source_agent:
        _cache.put_query(
            question,
            answer,
            metadata={"source_agent": source_agent},
            clearance_level=clearance_level,
        )
    elapsed = time.perf_counter() - start
    agent_routed = result.get("agent_routed")
    tools_used = result.get("tools_used", [])
    return answer, False, None, None, elapsed, agent_routed, tools_used, l2_hits
