"""
Chat route: POST message, get answer. Admins receive cache meta.
"""
from typing import Annotated

from fastapi import APIRouter, Depends

from api.dependencies import get_current_user
from api.models import User
from api.schemas import ChatMeta, ChatRequest, ChatResponse
from api.chat_service import ask

router = APIRouter(prefix="/chat", tags=["chat"])


@router.post("", response_model=ChatResponse)
async def chat(
    body: ChatRequest,
    current_user: Annotated[User, Depends(get_current_user)],
) -> ChatResponse:
    """Send a question, receive answer. Admins also get latency, cache status, agent, and tools."""
    answer, from_cache, layer, entry_id, elapsed, agent_routed, tools_used, l2_tools_hit = ask(
        body.message, user=current_user
    )
    meta = None
    if current_user.role == "admin":
        if from_cache:
            cache_layer = f"cache hit ({layer})"
        elif l2_tools_hit:
            cache_layer = f"cache miss (L1) | L2 hit: {', '.join(l2_tools_hit)}"
        else:
            cache_layer = "cache miss (full RAG)"
        meta = ChatMeta(
            latency_seconds=round(elapsed, 2),
            cache_layer=cache_layer,
            entry_id=entry_id,
            agent_routed=agent_routed,
            tools_used=tools_used,
            l2_tools_hit=l2_tools_hit,
        )
    return ChatResponse(answer=answer, meta=meta)
