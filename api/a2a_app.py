"""
A2A application setup: Agent Card, skills, and route registration.

Adds A2A routes directly to FastAPI at /a2a prefix.
Agent card: /a2a/.well-known/agent-card.json
"""

import os

from a2a.server.apps import A2AFastAPIApplication
from a2a.server.request_handlers import DefaultRequestHandler
from a2a.server.tasks import InMemoryTaskStore
from a2a.types import AgentCapabilities, AgentCard, AgentExtension, AgentSkill

from api.adapters.a2a_executor import RAGAgentExecutor
from api.schemas import SEMANTIC_CACHE_EXTENSION_URI

A2A_PREFIX = "/a2a"


def get_a2a_base_url() -> str:
    """Base URL for the A2A agent (e.g. http://localhost:8000/a2a)."""
    base = os.environ.get("A2A_BASE_URL", "http://localhost:8000")
    return base.rstrip("/") + A2A_PREFIX


def build_agent_card() -> AgentCard:
    """Build the Agent Card describing the multi-agent orchestrator's capabilities."""
    rag_skill = AgentSkill(
        id="rag_chat",
        name="Multi-Agent Chat",
        description=(
            "Orchestrator routes to HR Agent (policies, payroll, benefits) or Tech Support Agent (IT help, troubleshooting). "
            "Uses L1 query cache and L2 tool cache for speed and cost savings."
        ),
        tags=["rag", "chat", "hr", "tech-support", "semantic-cache", "qa"],
        examples=[
            "What is the UIC's payroll policy?",
            "How do I reset my password?",
            "Where is the API key stored?",
        ],
    )

    return AgentCard(
        name="Semantic Cache RAG Agent",
        description=(
            "Multi-agent Q&A with HR and Tech Support agents. "
            "Orchestrator classifies intent and routes accordingly. "
            "L1/L2 semantic caching for repeated or similar queries."
        ),
        url=get_a2a_base_url() + "/",
        version="0.1.0",
        default_input_modes=["text"],
        default_output_modes=["text"],
        capabilities=AgentCapabilities(
            streaming=True,
            extensions=[
                AgentExtension(
                    uri=SEMANTIC_CACHE_EXTENSION_URI,
                    description="Cache metadata (L1/L2 hits, latency, tools) in Message.metadata for observability.",
                    required=False,
                ),
            ],
        ),
        skills=[rag_skill],
    )


def setup_a2a_routes(app):
    """Add A2A routes directly to the FastAPI app at /a2a prefix."""
    agent_card = build_agent_card()
    request_handler = DefaultRequestHandler(
        agent_executor=RAGAgentExecutor(),
        task_store=InMemoryTaskStore(),
    )
    a2a_app = A2AFastAPIApplication(
        agent_card=agent_card,
        http_handler=request_handler,
    )
    a2a_app.add_routes_to_app(
        app,
        agent_card_url=f"{A2A_PREFIX}/.well-known/agent-card.json",
        rpc_url=f"{A2A_PREFIX}/",
    )
