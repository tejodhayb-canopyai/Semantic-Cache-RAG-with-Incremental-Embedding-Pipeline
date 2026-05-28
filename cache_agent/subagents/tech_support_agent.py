"""Tech Support Agent: helps with IT issues, password resets, API keys, troubleshooting."""

import os
from typing import TYPE_CHECKING

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI
from langgraph.graph import MessagesState, StateGraph, START, END
from langgraph.prebuilt import ToolNode, tools_condition

from cache_agent.subagents.tech_support_tools import web_search
from cache_agent.utils.nodes import TECH_SUPPORT_SYSTEM_PROMPT
from cache_agent.utils.tools import create_cached_tool

if TYPE_CHECKING:
    from semantic_cache import SemanticCache


def build_tech_support_agent(cache: "SemanticCache | None" = None):
    """
    Build the Tech Support agent. Uses web_search for technical documentation.
    No kb_search - tech support relies on web search and LLM knowledge.
    """
    if cache:
        tools = [create_cached_tool(web_search, cache, tool_type="web_search")]
    else:
        tools = [web_search]

    def generate_or_respond(state: MessagesState):
        model_name = os.environ.get("AGENT_MODEL", "gpt-4o-mini")
        llm = ChatOpenAI(model=model_name, temperature=0, request_timeout=60)
        response = llm.bind_tools(tools).invoke(
            [SystemMessage(content=TECH_SUPPORT_SYSTEM_PROMPT)] + state["messages"]
        )
        return {"messages": [response]}

    def generate_answer(state: MessagesState):
        """Generate answer from tool results."""
        import logging
        logging.getLogger(__name__).info("generate_answer: start")
        model_name = os.environ.get("AGENT_MODEL", "gpt-4o-mini")
        llm = ChatOpenAI(model=model_name, temperature=0, request_timeout=60)
        question = state["messages"][0].content
        context = state["messages"][-1].content
        logging.getLogger(__name__).info("generate_answer: invoking LLM (context_len=%d)", len(str(context)))
        prompt = (
            "You are a technical support assistant. Use the following context to answer the user's question. "
            "Be concise and provide step-by-step guidance when appropriate.\n\n"
            f"Question: {question}\n\nContext: {context}"
        )
        response = llm.invoke([HumanMessage(content=prompt)])
        logging.getLogger(__name__).info("generate_answer: LLM done")
        return {"messages": [response]}

    workflow = StateGraph(MessagesState)
    workflow.add_node("generate_or_respond", generate_or_respond)
    workflow.add_node("retrieve", ToolNode(tools))
    workflow.add_node("generate_answer", generate_answer)

    workflow.add_edge(START, "generate_or_respond")
    workflow.add_conditional_edges(
        "generate_or_respond",
        tools_condition,
        {"tools": "retrieve", END: END},
    )
    workflow.add_edge("retrieve", "generate_answer")
    workflow.add_edge("generate_answer", END)

    return workflow.compile()
