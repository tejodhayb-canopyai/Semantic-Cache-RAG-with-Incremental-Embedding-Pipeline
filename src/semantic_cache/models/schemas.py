from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


# --- Spec: L1 Query cache entry ---
class QueryCacheEntry(BaseModel):
    """Query cache entry: semantic match on query embedding."""

    id: str
    query_text: str
    query_embedding: list[float]
    response_text: str
    tools_used: list[str] = Field(default_factory=list)
    source_agent: str | None = None  # "hr_agent" | "tech_support_agent" for role-based cache access
    clearance_level: int | None = None  # user clearance when answer was generated; used for cache key
    created_at: datetime = Field(default_factory=datetime.utcnow)
    last_accessed: datetime = Field(default_factory=datetime.utcnow)
    ttl_seconds: int = 86400


class DocChunk(BaseModel):
    id: str
    text: str
    metadata: dict[str, Any] = Field(default_factory=dict)
    score: float = 0.0


# --- Spec: L2 Tool cache entry ---
class ToolCacheEntry(BaseModel):
    """Tool cache entry with exact + semantic matching on parameters."""

    id: str
    tool_name: str
    parameters: dict[str, Any]
    parameters_embedding: list[float]
    result: str | dict[str, Any]
    clearance_level: int | None = None  # from params._clearance_level; used for cache key
    request_type: str = "INFORMATIONAL"
    parameter_category: str = "none"
    suggested_ttl_seconds: int = 3600
    user_id: str | None = None
    access_count: int = 0
    hit_count: int = 0
    latency_ms: float = 0.0
    cost: float = 0.0
    result_size: int = 0
    value_score: float = 0.0
    created_at: datetime = Field(default_factory=datetime.utcnow)
    last_accessed: datetime = Field(default_factory=datetime.utcnow)
    ttl_seconds: int = 3600


# --- Pipeline I/O ---
class QueryInput(BaseModel):
    """Incoming query; optional tool fields for L2 tool cache."""

    query: str
    agent_state: dict[str, Any] | None = None
    user_id: str | None = None
    clearance_level: int | None = None  # for L1: cache key includes clearance (role-dependent answers)
    tool_name: str | None = None
    tool_params: dict[str, Any] | None = None
    tool_type: str | None = None


class CacheLookupResult(BaseModel):
    """Result from any layer hit."""

    layer: str
    answer: str | None = None
    chunks: list[DocChunk] | None = None
    tool_result: str | dict[str, Any] | None = None
    score: float | None = None
    from_cache: bool = True
    entry_id: str | None = None
