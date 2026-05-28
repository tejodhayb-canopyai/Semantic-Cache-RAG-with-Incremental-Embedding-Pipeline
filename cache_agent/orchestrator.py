"""Orchestrator agent: classifies intent and routes to HR or Tech Support sub-agents."""

from typing import Literal

from langchain_core.messages import HumanMessage

from cache_agent.context import get_clearance_level, set_clearance_level
from langchain_openai import ChatOpenAI
from pydantic import BaseModel, Field

from cache_agent.subagents import build_hr_agent, build_tech_support_agent

INTENT_CLASSIFY_PROMPT = """Classify the user's question into exactly one category:

- "hr": HR policies, payroll, benefits, leave, vacation, compensation, company procedures, employee handbook, workplace policies
- "tech_support": IT help, password reset (any account: Gmail, work email, etc.), API keys, software issues, connectivity, troubleshooting, technical how-to, external service help (Google, Microsoft, etc.)

Examples:
- "How do I reset my Gmail password?" → tech_support
- "What is the vacation policy?" → hr
- "How do I get API keys?" → tech_support
- "What are the payroll dates?" → hr

Reply with ONLY the category name: hr or tech_support"""


class IntentClassification(BaseModel):
    """Intent classification result."""

    intent: Literal["hr", "tech_support"] = Field(
        description="The classified intent: hr or tech_support"
    )


def _classify_intent(question: str) -> Literal["hr", "tech_support"]:
    """Classify user intent for routing."""
    model_name = __import__("os").environ.get("AGENT_MODEL", "gpt-4o-mini")
    llm = ChatOpenAI(model=model_name, temperature=0, request_timeout=60)
    response = llm.with_structured_output(IntentClassification).invoke(
        [HumanMessage(content=f"{INTENT_CLASSIFY_PROMPT}\n\nUser question: {question}")]
    )
    return response.intent


def build_orchestrator(cache=None):
    """
    Build the orchestrator that routes to HR or Tech Support agents.
    Cache is passed to sub-agents for L2 tool caching.
    """
    hr_agent = build_hr_agent(cache=cache)
    tech_support_agent = build_tech_support_agent(cache=cache)

    def route(state: dict) -> str:
        """Route to the appropriate sub-agent based on intent."""
        messages = state.get("messages", [])
        question = messages[0].content if messages else ""
        intent = _classify_intent(question)
        return intent

    def invoke_hr(state: dict) -> dict:
        # Sub-agent expects MessagesState; pass messages only. Pass config so L2 hits are recorded.
        run_config = state.get("_run_config") or {}
        result = hr_agent.invoke(
            {"messages": state.get("messages", [])},
            config=run_config,
        )
        return {**result, "intent": state.get("intent", "hr")}

    def invoke_tech_support(state: dict) -> dict:
        run_config = state.get("_run_config") or {}
        result = tech_support_agent.invoke(
            {"messages": state.get("messages", [])},
            config=run_config,
        )
        return {**result, "intent": state.get("intent", "hr")}

    from langgraph.graph import StateGraph, START, END

    workflow = StateGraph(dict)

    workflow.add_node("classify", lambda s: {**s, "intent": route(s)})
    workflow.add_node("hr_agent", invoke_hr)
    workflow.add_node("tech_support_agent", invoke_tech_support)

    workflow.add_edge(START, "classify")

    def route_after_classify(state: dict) -> Literal["hr_agent", "tech_support_agent"]:
        intent = state.get("intent", "hr")
        return "hr_agent" if intent == "hr" else "tech_support_agent"

    workflow.add_conditional_edges("classify", route_after_classify)
    workflow.add_edge("hr_agent", END)
    workflow.add_edge("tech_support_agent", END)

    graph = workflow.compile()

    def _extract_tools_used(messages: list) -> list[str]:
        """Extract unique tool names from AIMessage tool_calls in the message list."""
        tools = []
        seen = set()
        for msg in messages:
            if hasattr(msg, "tool_calls") and msg.tool_calls:
                for tc in msg.tool_calls:
                    name = tc.get("name") if isinstance(tc, dict) else getattr(tc, "name", None)
                    if name and name not in seen:
                        seen.add(name)
                        tools.append(name)
        return tools

    ACCESS_DENIED_MSG = (
        "You don't have access to this type of question. "
        "Please contact your administrator if you need access to technical support queries."
    )

    # Wrap to use MessagesState interface expected by chat_service
    class OrchestratorWrapper:
        def invoke(
            self,
            inputs: dict,
            config: dict | None = None,
            allowed_agents: list[str] | None = None,
            clearance_level: int | None = None,
        ) -> dict:
            state = {"messages": inputs.get("messages", [])}
            messages_list = state.get("messages", [])
            question = messages_list[0].content if messages_list else ""

            if allowed_agents is not None and allowed_agents == ["hr_agent"]:
                intent = _classify_intent(question)
                if intent == "tech_support":
                    from langchain_core.messages import AIMessage
                    return {
                        "messages": [AIMessage(content=ACCESS_DENIED_MSG)],
                        "agent_routed": None,
                        "tools_used": [],
                        "source_agent": None,
                    }
                state["intent"] = "hr"

            # Set clearance for kb_search filtering (sensitivity_level <= clearance)
            prev = get_clearance_level()
            set_clearance_level(clearance_level)
            cfg = config or {}
            cfg.setdefault("recursion_limit", 25)  # Prevent infinite rewrite loops
            # Put config in state so sub-agents receive it (for L2 hit tracking)
            state["_run_config"] = cfg
            try:
                result = graph.invoke(state, config=cfg)
            finally:
                set_clearance_level(prev)
            messages = result.get("messages", [])
            intent = result.get("intent", "hr")
            tools_used = _extract_tools_used(messages)
            agent_routed = "hr_agent" if intent == "hr" else "tech_support_agent"
            return {
                "messages": messages,
                "agent_routed": agent_routed,
                "tools_used": tools_used,
                "source_agent": agent_routed,
            }

    return OrchestratorWrapper()
