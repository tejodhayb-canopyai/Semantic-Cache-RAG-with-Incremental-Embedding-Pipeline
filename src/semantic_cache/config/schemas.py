"""
SemanticCacheConfig: configuration schema for the semantic cache library.

The agent loads this from JSON/YAML and passes it to SemanticCache(config=...).
"""
from typing import Literal

from pydantic import BaseModel, Field


class IngestionConfig(BaseModel):
    """Incremental embedding pipeline: manifest and namespace."""

    default_namespace: str = Field(
        default="kb",
        description="Default namespace for KB/cache alignment (e.g. hr:v1.0, kb)",
    )
    manifest_db_path: str = Field(
        default="data/manifest.db",
        description="SQLite path; override via MANIFEST_DB_PATH env",
    )
    manifest_backend: Literal["sqlite"] = Field(
        default="sqlite",
        description="Manifest store backend; postgres/redis future",
    )


class SemanticCacheConfig(BaseModel):
    """Configuration for SemanticCache. Load from YAML/JSON and pass to SemanticCache(config=...)."""

    # Backend: faiss (local) | qdrant (production) | redis (Redis Stack)
    backend: Literal["faiss", "qdrant", "redis"] = "faiss"

    # Qdrant (used when backend=qdrant)
    qdrant_host: str = "localhost"
    qdrant_port: int = 6333
    qdrant_embedding_size: int = 1536
    qdrant_semantic_cache_collection: str = "semantic_cache"
    qdrant_collection_l1: str = "semantic_cache_l1"
    qdrant_collection_l2: str = "tool_cache_l2"
    qdrant_collection_kb: str = "knowledge_base_kb"

    # Redis (used when backend=redis) — requires Redis Stack for vector search
    redis_url: str = "redis://localhost:6379"
    redis_embedding_size: int = 1536
    redis_index_prefix: str = "semantic_cache"

    # Embedding
    embedding_model: Literal["openai", "sentence_transformers"] = "openai"
    openai_api_key: str | None = None  # If None, falls back to OPENAI_API_KEY env
    openai_embedding_model: str = "text-embedding-3-small"
    sentence_transformer_model: str = "all-MiniLM-L6-v2"

    # L1 cache
    l1_similarity_threshold: float = 0.9
    l1_min_confidence_to_cache: float = 0.8
    l1_ttl_seconds: int = 86400

    # L2 tool cache
    tool_cache_similarity_threshold: float = 0.9
    tool_default_ttl_seconds: int = 3600
    tool_ttl_web_search_seconds: int = 900
    tool_ttl_db_query_seconds: int = 900
    tool_ttl_calculation_seconds: int = 86400
    tool_ttl_static_api_seconds: int = 21600
    tool_cache_max_entries: int = 10000

    # Incremental embedding pipeline (Phase 1+)
    ingestion: IngestionConfig | None = Field(default=None, description="Ingestion/manifest config")

    def resolve_openai_api_key(self) -> str | None:
        """Return API key from config or OPENAI_API_KEY env."""
        if self.openai_api_key:
            return self.openai_api_key
        import os
        return os.environ.get("OPENAI_API_KEY")
