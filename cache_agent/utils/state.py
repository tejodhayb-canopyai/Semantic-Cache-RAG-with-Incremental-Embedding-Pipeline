"""Re-export LangGraph MessagesState for backwards compatibility.

Use `from langgraph.graph import MessagesState` in new code.
"""
from langgraph.graph import MessagesState

__all__ = ["MessagesState"]
