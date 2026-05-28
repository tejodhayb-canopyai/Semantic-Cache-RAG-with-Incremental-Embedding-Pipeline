"""
A2A Protocol adapter: translates between A2A and the RAG Agent Core (chat_service.ask).

This module contains ONLY translation logic. No business rules, no RAG logic.
The Agent Core (chat_service.ask) handles all intelligence.

Enterprise: Exposes cache metadata (L1/L2, latency, tools) via Message.metadata
for observability parity with REST. Uses A2A extension pattern.
"""

import asyncio
import uuid
from concurrent.futures import ThreadPoolExecutor

from a2a.server.agent_execution import AgentExecutor
from a2a.server.agent_execution.context import RequestContext
from a2a.server.events.event_queue import EventQueue
from a2a.types import Message, Part, Role, TextPart
from a2a.utils.message import new_agent_text_message

# Import domain interface - chat_service has NO A2A imports
from api.chat_service import ask, _SYSTEM_USER
from api.schemas import SEMANTIC_CACHE_EXTENSION_URI, build_cache_metadata

# Use thread pool to run sync ask() from async executor
_executor = ThreadPoolExecutor(max_workers=4)


def _run_ask(question: str) -> tuple[str, bool, str | None, str | None, float, str | None, list[str], list[str]]:
    """Run ask() in a thread (it's synchronous). Returns full tuple from ask().
    Uses system user (full access) since A2A has no auth context."""
    return ask(question, user=_SYSTEM_USER)


def _agent_message_with_metadata(
    text: str,
    context_id: str | None,
    task_id: str | None,
    cache_metadata: dict,
) -> Message:
    """Create agent Message with cache metadata for A2A extension."""
    return Message(
        role=Role.agent,
        parts=[Part(root=TextPart(text=text))],
        message_id=str(uuid.uuid4()),
        task_id=task_id,
        context_id=context_id,
        metadata={SEMANTIC_CACHE_EXTENSION_URI: cache_metadata},
        extensions=[SEMANTIC_CACHE_EXTENSION_URI],
    )


class RAGAgentExecutor(AgentExecutor):
    """
    Protocol adapter: translates A2A requests to chat_service.ask() and back.

    Flow:
    1. A2A context → extract user input (context.get_user_input())
    2. Call domain: ask(question)
    3. Domain result → A2A: enqueue_event(Message with answer + cache metadata)

    Enterprise: Cache metadata (L1/L2, latency, tools) is included in Message.metadata
    under the semantic-cache extension URI for observability parity with REST.
    """

    async def execute(
        self, context: RequestContext, event_queue: EventQueue
    ) -> None:
        # Step 1: A2A → Domain (extract user input)
        user_input = context.get_user_input()

        if not user_input or not user_input.strip():
            await event_queue.enqueue_event(
                new_agent_text_message(
                    "Please send a non-empty message.",
                    context_id=context.context_id,
                    task_id=context.task_id,
                )
            )
            return

        # Step 2: Call domain logic (ask is sync; run in executor)
        loop = asyncio.get_event_loop()
        result = await loop.run_in_executor(_executor, _run_ask, user_input.strip())
        answer, from_cache, layer, entry_id, elapsed, agent_routed, tools_used, l2_tools_hit = result

        # Step 3: Domain → A2A (enqueue response with cache metadata)
        cache_meta = build_cache_metadata(
            from_cache=from_cache,
            layer=layer,
            entry_id=entry_id,
            elapsed=elapsed,
            agent_routed=agent_routed,
            tools_used=tools_used,
            l2_tools_hit=l2_tools_hit,
        )
        msg = _agent_message_with_metadata(
            text=answer or "",
            context_id=context.context_id,
            task_id=context.task_id,
            cache_metadata=cache_meta.model_dump(),
        )
        await event_queue.enqueue_event(msg)

    async def cancel(
        self, context: RequestContext, event_queue: EventQueue
    ) -> None:
        # RAG agent doesn't support cancellation of in-flight requests
        raise NotImplementedError("cancel not supported")
