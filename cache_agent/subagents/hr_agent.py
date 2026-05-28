"""HR Agent: answers questions about HR policies, payroll, benefits, and company procedures."""

from langgraph.graph import MessagesState, StateGraph, START, END
from langgraph.prebuilt import ToolNode, tools_condition

from cache_agent.subagents.hr_tools import kb_search
from cache_agent.utils.nodes import (
    generate_answer,
    grade_documents,
    grade_documents_node,
    make_generate_query_or_respond,
    rewrite_question,
    route_after_tools,
)
from cache_agent.utils.nodes import HR_SYSTEM_PROMPT
from cache_agent.utils.tools import create_cached_tool


def build_hr_agent(cache=None):
    """Build the HR RAG agent. Uses kb_search only (company policies from knowledge base)."""
    tools = [kb_search]
    if cache:
        tools = [create_cached_tool(kb_search, cache)]

    workflow = StateGraph(MessagesState)

    workflow.add_node(
        "generate_query_or_respond",
        make_generate_query_or_respond(tools, system_prompt=HR_SYSTEM_PROMPT),
    )
    workflow.add_node("retrieve", ToolNode(tools))
    workflow.add_node("grade_documents", grade_documents_node)
    workflow.add_node(rewrite_question)
    workflow.add_node(generate_answer)

    workflow.add_edge(START, "generate_query_or_respond")

    workflow.add_conditional_edges(
        "generate_query_or_respond",
        tools_condition,
        {"tools": "retrieve", END: END},
    )

    workflow.add_conditional_edges(
        "retrieve",
        route_after_tools,
        {"generate_answer": "generate_answer", "grade_documents": "grade_documents"},
    )

    workflow.add_conditional_edges("grade_documents", grade_documents)

    workflow.add_edge("generate_answer", END)
    workflow.add_edge("rewrite_question", "generate_query_or_respond")

    return workflow.compile()
