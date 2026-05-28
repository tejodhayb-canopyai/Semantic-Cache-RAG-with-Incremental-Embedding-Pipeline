"""
CLI chat: L1 cache + orchestrator with RBAC. Aligned with web chat_service.
"""
import argparse
import time

from dotenv import load_dotenv
from langchain_core.messages import HumanMessage

load_dotenv()

from semantic_cache import SemanticCache
from semantic_cache.config import load_config

from cache_agent.orchestrator import build_orchestrator

_cache = SemanticCache(config=load_config())
_orchestrator = build_orchestrator(cache=_cache)

ALL_AGENTS = ["hr_agent", "tech_support_agent"]
HR_ONLY_AGENTS = ["hr_agent"]


def _allowed_agents_for_role(role: str) -> list[str]:
    if role == "hr_user":
        return HR_ONLY_AGENTS
    return ALL_AGENTS


def _clearance_for_role(role: str) -> int:
    if role == "admin":
        return 4
    if role == "hr_user":
        return 3
    return 2


def ask(
    question: str,
    role: str = "user",
) -> tuple[str, bool, str | None, float]:
    """Returns (answer, from_cache, layer, elapsed_seconds). Uses RBAC for L1."""
    allowed_agents = _allowed_agents_for_role(role)
    clearance_level = _clearance_for_role(role)
    start = time.perf_counter()
    answer, entry_id, layer = _cache.lookup_query_with_meta(
        question, allowed_agents=allowed_agents, clearance_level=clearance_level
    )
    if answer is not None:
        elapsed = time.perf_counter() - start
        return answer, True, layer or "l1", elapsed
    run_config = {"recursion_limit": 25}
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
    return answer, False, None, elapsed


def _format_meta(from_cache: bool, layer: str | None, elapsed: float) -> str:
    if from_cache:
        src = f"cache hit ({layer or 'cache'})"
    else:
        src = "cache miss (full RAG)"
    return f"[{elapsed:.2f}s | {src}]"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="CLI chat with semantic cache (RBAC-aligned)")
    parser.add_argument("--role", default="user", choices=["user", "hr_user", "admin"], help="User role for RBAC")
    parser.add_argument("--question", "-q", type=str, help="Question (or prompt interactively)")
    args = parser.parse_args()
    q = args.question or input("Question: ").strip()
    if not q:
        raise SystemExit(0)
    answer, from_cache, layer, elapsed = ask(q, role=args.role)
    print(_format_meta(from_cache, layer, elapsed))
    print()
    print(answer)
