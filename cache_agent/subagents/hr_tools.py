"""HR Agent tools: knowledge base search for company policies."""
import logging

from langchain.tools import tool

from cache_agent.context import get_clearance_level

logger = logging.getLogger(__name__)
from semantic_cache.embedding import embed
from semantic_cache.config import get_settings, load_config
from semantic_cache.stores import QdrantStore


def _get_kb_namespace() -> str | None:
    """Return default KB namespace from config when using incremental pipeline."""
    try:
        c = load_config()
        if c.ingestion:
            return c.ingestion.default_namespace
    except Exception:
        pass
    return None


@tool("kb_search")
def kb_search(query: str, top_k: int = 5) -> str:
    """Search the knowledge base for relevant passages (HR policies, payroll, benefits)."""
    settings = get_settings()
    qdrant = QdrantStore()
    query_emb = embed(query)
    clearance = get_clearance_level()
    # When clearance is set, filter to chunks with sensitivity_level <= clearance
    # Default to 1 (public only) when not set for safety
    max_level = clearance if clearance is not None else 1
    namespace = _get_kb_namespace()
    results = qdrant.search(
        settings.qdrant_collection_kb,
        query_emb,
        top_k=top_k,
        score_threshold=0.0,
        max_sensitivity_level=max_level,
        namespace=namespace,
    )
    if not results:
        logger.debug("[kb_search] no results")
        return "No results found."
    lines = []
    for _id, score, payload in results:
        text = payload.get("text", "")
        lines.append(f"- score={score:.3f} text={text}")
    return "\n".join(lines)
