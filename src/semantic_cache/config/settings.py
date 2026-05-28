from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # Backend: faiss (local) | qdrant (API/production)
    semantic_cache_backend: str = "faiss"

    # Qdrant
    qdrant_host: str = "localhost"
    qdrant_port: int = 6333
    qdrant_collection_l1: str = "semantic_cache_l1"
    qdrant_collection_l2: str = "tool_cache_l2"
    qdrant_collection_kb: str = "knowledge_base_kb"
    qdrant_embedding_size: int = 384  # match your embedding model

    # Embedding (must match RAG retriever model)
    embedding_model: str = "openai"
    openai_api_key: str | None = None
    openai_embedding_model: str = "text-embedding-3-small"
    openai_chat_model: str = "gpt-4o-mini"
    sentence_transformer_model: str = "all-MiniLM-L6-v2"

    # Cache thresholds
    l1_similarity_threshold: float = 0.9
    l1_min_confidence_to_cache: float = 0.8
    tool_cache_similarity_threshold: float = 0.9

    # TTL seconds
    l1_ttl_seconds: int = 86400
    tool_default_ttl_seconds: int = 3600
    tool_ttl_web_search_seconds: int = 900
    tool_ttl_db_query_seconds: int = 900
    tool_ttl_calculation_seconds: int = 86400
    tool_ttl_static_api_seconds: int = 21600

    tool_cache_max_entries: int = 10000

    # API / Auth
    jwt_secret_key: str = "change-me-in-production-use-env"
    jwt_algorithm: str = "HS256"
    jwt_access_token_expire_minutes: int = 60
    database_url: str = "sqlite+aiosqlite:///./data/users.db"


@lru_cache
def get_settings() -> Settings:
    return Settings()
