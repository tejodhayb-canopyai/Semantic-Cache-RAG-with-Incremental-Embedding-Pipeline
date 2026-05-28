"""
Embedding: config-based embedder for semantic cache.
"""
from typing import TYPE_CHECKING, List

if TYPE_CHECKING:
    from semantic_cache.config.schemas import SemanticCacheConfig


def _normalize(text: str) -> str:
    return " ".join(text.lower().split())


class Embedder:
    """Config-based embedder. Use the same model as your RAG retriever."""

    def __init__(self, config: "SemanticCacheConfig") -> None:
        self._config = config
        self._embed_fn = self._build_embed_fn()

    def _build_embed_fn(self):
        if self._config.embedding_model == "openai":
            from openai import OpenAI
            api_key = self._config.resolve_openai_api_key()
            if not api_key:
                raise ValueError("openai_api_key not in config and OPENAI_API_KEY env not set")
            # 60s timeout to avoid indefinite hangs (OpenAI default is 10 min)
            client = OpenAI(api_key=api_key, timeout=60.0)
            model = self._config.openai_embedding_model

            def _embed(text: str) -> List[float]:
                r = client.embeddings.create(input=[text], model=model)
                return r.data[0].embedding
            return _embed
        elif self._config.embedding_model == "sentence_transformers":
            from sentence_transformers import SentenceTransformer
            st = SentenceTransformer(self._config.sentence_transformer_model)
            return st.encode
        raise ValueError(f"Unknown embedding_model: {self._config.embedding_model}")

    def embed(self, text: str) -> List[float]:
        """Return embedding for text."""
        return self._embed_fn(text)


# Legacy: for kb_search and other non-cache code that still uses get_settings
def embed(text: str) -> List[float]:
    """Return embedding for text. Uses get_settings() for backward compatibility."""
    from semantic_cache.config import get_settings
    s = get_settings()
    if s.embedding_model == "openai":
        from openai import OpenAI
        client = OpenAI(api_key=s.openai_api_key)
        r = client.embeddings.create(input=[text], model=s.openai_embedding_model)
        return r.data[0].embedding
    elif s.embedding_model == "sentence_transformers":
        from sentence_transformers import SentenceTransformer
        st = SentenceTransformer(s.sentence_transformer_model)
        return st.encode(text).tolist()
    raise ValueError(f"Unknown embedding_model: {s.embedding_model}")
