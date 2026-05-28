"""Sub-agents for the multi-agent orchestrator."""

from cache_agent.subagents.hr_agent import build_hr_agent
from cache_agent.subagents.tech_support_agent import build_tech_support_agent

__all__ = ["build_hr_agent", "build_tech_support_agent"]
