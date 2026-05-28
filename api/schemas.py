"""
Pydantic schemas for API request/response validation.
"""
from datetime import datetime

from pydantic import BaseModel, EmailStr, Field


# --- Auth ---
class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


class TokenPayload(BaseModel):
    sub: str
    role: str
    exp: datetime
    iat: datetime


class UserCreate(BaseModel):
    username: str = Field(..., min_length=2, max_length=64)
    email: EmailStr
    password: str = Field(..., min_length=8)


class UserCreateByAdmin(BaseModel):
    username: str = Field(..., min_length=2, max_length=64)
    email: EmailStr
    password: str = Field(..., min_length=8)
    role: str = Field(..., pattern="^(user|admin)$")


class UserResponse(BaseModel):
    id: int
    username: str
    email: str
    role: str
    is_active: bool
    created_at: datetime

    class Config:
        from_attributes = True


class UserLogin(BaseModel):
    username: str
    password: str


# --- Chat ---
class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=10000)


class CacheMetadata(BaseModel):
    """
    Shared cache metadata schema for REST and A2A.
    Used in A2A Message.metadata under extension key for enterprise observability.
    """
    from_cache: bool
    layer: str | None = None  # "l1" when from_cache, None on miss
    entry_id: str | None = None
    latency_seconds: float
    agent_routed: str | None = None
    tools_used: list[str] = []
    l2_tools_hit: list[str] = []


# Extension URI for A2A cache metadata (clients can opt-in and parse)
SEMANTIC_CACHE_EXTENSION_URI = "https://semantic-cache-rag.dev/extensions/cache-metadata"


def build_cache_metadata(
    from_cache: bool,
    layer: str | None,
    entry_id: str | None,
    elapsed: float,
    agent_routed: str | None,
    tools_used: list[str],
    l2_tools_hit: list[str],
) -> CacheMetadata:
    """Build CacheMetadata from ask() result."""
    return CacheMetadata(
        from_cache=from_cache,
        layer=layer or ("l1" if from_cache else None),
        entry_id=entry_id,
        latency_seconds=round(elapsed, 2),
        agent_routed=agent_routed,
        tools_used=tools_used,
        l2_tools_hit=l2_tools_hit,
    )


class ChatMeta(BaseModel):
    latency_seconds: float
    cache_layer: str  # "cache hit (l1)" | "cache miss (L1) | L2 hit: ..." | "cache miss (full RAG)"
    entry_id: str | None = None
    agent_routed: str | None = None  # "hr_agent" | "tech_support_agent" | None (cache hit)
    tools_used: list[str] = []  # e.g. ["kb_search"] or ["web_search"]
    l2_tools_hit: list[str] = []  # tools that served from L2 cache this request


class ChatResponse(BaseModel):
    answer: str
    meta: ChatMeta | None = None


# --- Admin Cache ---
class CacheEntryResponse(BaseModel):
    id: str
    layer: str
    query_text: str | None = None
    response_text: str | None = None
    tool_name: str | None = None
    parameters: dict | None = None
    created_at: str | None = None
    ttl_seconds: int | None = None


class CacheInvalidateRequest(BaseModel):
    layer: str = Field(..., pattern="^(l1|l2)$")
    entry_id: str | None = None
    clear_all: bool = False
