import logging
import os
from typing import Literal

from langchain_core.messages import HumanMessage, SystemMessage

logger = logging.getLogger(__name__)
from langchain_openai import ChatOpenAI
from langgraph.graph import MessagesState
from pydantic import BaseModel, Field

# Prompts from https://docs.langchain.com/oss/python/langgraph/agentic-rag
GRADE_PROMPT = (
    "You are a grader assessing relevance of a retrieved document to a user question. \n "
    "Here is the retrieved document: \n\n {context} \n\n"
    "Here is the user question: {question} \n"
    "If the document contains keyword(s) or semantic meaning related to the user question, grade it as relevant. \n"
    "Give a binary score 'yes' or 'no' score to indicate whether the document is relevant to the question."
)

GENERATE_PROMPT = (
    "You are an assistant for question-answering tasks. "
    "Use ONLY the following retrieved context to answer the question. "
    "Do NOT infer, speculate, or add general knowledge. "
    "If the context does not contain the answer, respond ONLY that the information is not available "
    "in the retrieved documents and suggest contacting HR or the administrator. "
    "When the context does contain the answer, provide a thorough, descriptive response with "
    "specific procedures, requirements, and important nuances from the context.\n"
    "Question: {question} \n"
    "Context: {context}"
)

REWRITE_PROMPT = (
    "Look at the input and try to reason about the underlying semantic intent / meaning.\n"
    "Here is the initial question:"
    "\n ------- \n"
    "{question}"
    "\n ------- \n"
    "Formulate an improved question:"
)

KB_SEARCH_TOOL_NAME = "kb_search"


class GradeDocuments(BaseModel):
    """Grade documents using a binary score for relevance check."""

    binary_score: str = Field(
        description="Relevance score: 'yes' if relevant, or 'no' if not relevant"
    )


def _get_response_model():
    model_name = os.environ.get("AGENT_MODEL", "gpt-4o-mini")
    # stream_usage=True can trigger 500s with some request patterns; omit for stability
    return ChatOpenAI(model=model_name, temperature=0, request_timeout=60)


def _get_grader_model():
    model_name = os.environ.get("AGENT_MODEL", "gpt-4o-mini")
    return ChatOpenAI(model=model_name, temperature=0, request_timeout=60)


SYSTEM_PROMPT = "You are a helpful assistant. Use the available tools (kb_search, web_search) when you need to retrieve context to answer questions."

HR_SYSTEM_PROMPT = (
    "You are an HR assistant. Use kb_search to retrieve context from the knowledge base. "
    "Answer questions about HR policies, payroll, benefits, leave, compensation, and company procedures. "
    "The knowledge base contains company policies—search it for internal information."
)

TECH_SUPPORT_SYSTEM_PROMPT = (
    "You are a technical support assistant. Help users with IT issues: password resets, software problems, "
    "API keys, connectivity, troubleshooting. "
    "For password resets, software how-tos, and technical procedures, ALWAYS use web_search to retrieve "
    "current documentation—do not rely on your training data alone. Use web_search first, then answer from the results. "
    "Be concise and provide step-by-step guidance when appropriate."
)


def make_generate_query_or_respond(tools, system_prompt: str | None = None):
    """Create generate_query_or_respond node that uses the given tools."""
    prompt = system_prompt or SYSTEM_PROMPT

    def generate_query_or_respond(state: MessagesState):
        """Call the model to generate a response based on the current state. Given
        the question, it will decide to retrieve using the retriever tool, or simply respond to the user.
        """
        response = (
            _get_response_model()
            .bind_tools(tools)
            .invoke([SystemMessage(content=prompt)] + state["messages"])
        )
        return {"messages": [response]}

    return generate_query_or_respond


def _get_last_tool_name(state: MessagesState) -> str | None:
    """Get the name of the tool that was last called."""
    messages = state.get("messages", [])
    for msg in reversed(messages):
        if hasattr(msg, "tool_calls") and msg.tool_calls:
            tc = msg.tool_calls[0]
            return tc.get("name") if isinstance(tc, dict) else getattr(tc, "name", None)
    return None


def _is_no_results(state: MessagesState) -> bool:
    """Check if the last tool result indicates no results (e.g. from kb_search with clearance filter)."""
    messages = state.get("messages", [])
    if not messages:
        logger.debug("[_is_no_results] no messages")
        return False
    last = messages[-1]
    content = getattr(last, "content", None)
    logger.debug("[_is_no_results] last msg type=%s", type(last).__name__)
    if content is None:
        return False
    if isinstance(content, list):
        content = " ".join(str(c) for c in content) if content else ""
    text = str(content or "").strip().lower()
    result = "no results found" in text or (len(text) < 30 and "no results" in text)
    logger.debug("[_is_no_results] result=%s", result)
    return result


def route_after_tools(state: MessagesState) -> Literal["generate_answer", "grade_documents"]:
    """Route after tools: if kb_search, grade; if web_search, go straight to generate_answer."""
    tool_name = _get_last_tool_name(state)
    no_res = _is_no_results(state)
    logger.debug("[route_after_tools] tool=%s is_no_results=%s", tool_name, no_res)
    if tool_name == KB_SEARCH_TOOL_NAME:
        # No results: skip grading, go straight to generate_answer (avoids rewrite loop)
        if no_res:
            return "generate_answer"
        return "grade_documents"
    return "generate_answer"


def grade_documents_node(state: MessagesState):
    """Pass-through node; routing is done by grade_documents conditional edge."""
    return {}


def _rewrite_count(state: MessagesState) -> int:
    """Count HumanMessages after the first (rewrites)."""
    messages = state.get("messages", [])
    count = 0
    for msg in messages[1:]:  # skip first (original question)
        if isinstance(msg, HumanMessage):
            count += 1
    return count


def grade_documents(state: MessagesState) -> Literal["generate_answer", "rewrite_question"]:
    """Determine whether the retrieved documents are relevant to the question."""
    messages = state.get("messages", [])
    if not messages:
        return "rewrite_question"
    # No results from kb_search: go to generate_answer so we return a polite response
    if _is_no_results(state):
        return "generate_answer"
    # Max 1 rewrite to avoid long loops when context lacks the answer (e.g. clearance filter)
    if _rewrite_count(state) >= 1:
        logger.info("[grade_documents] rewrite limit reached, forcing generate_answer")
        return "generate_answer"
    question = state["messages"][0].content
    context = state["messages"][-1].content
    prompt = GRADE_PROMPT.format(question=question, context=context)
    response = (
        _get_grader_model()
        .with_structured_output(GradeDocuments)
        .invoke([{"role": "user", "content": prompt}])
    )
    score = response.binary_score
    if score == "yes":
        return "generate_answer"
    else:
        return "rewrite_question"


def rewrite_question(state: MessagesState):
    """Rewrite the original user question."""
    messages = state["messages"]
    question = messages[0].content
    prompt = REWRITE_PROMPT.format(question=question)
    response = _get_response_model().invoke([{"role": "user", "content": prompt}])
    return {"messages": [HumanMessage(content=response.content)]}


def generate_answer(state: MessagesState):
    """Generate an answer."""
    question = state["messages"][0].content
    context = state["messages"][-1].content
    prompt = GENERATE_PROMPT.format(question=question, context=context)
    response = _get_response_model().invoke([{"role": "user", "content": prompt}])
    return {"messages": [response]}
