"""
Admin cache routes: list entries, invalidate by ID/layer/clear all.
"""
from typing import Annotated

from fastapi import APIRouter, Depends, Query

from api.dependencies import require_admin
from api.models import User
from semantic_cache import SemanticCache
from semantic_cache.config import load_config

router = APIRouter(prefix="/admin/cache", tags=["admin-cache"])

_cache = SemanticCache(config=load_config())


@router.get("")
async def list_cache_entries(
    current_user: Annotated[User, Depends(require_admin)],
    layer: str | None = Query(None, pattern="^(l1|l2)$"),
    limit: int = Query(100, ge=1, le=500),
    search: str | None = Query(None, max_length=200),
) -> list[dict]:
    """List cache entries with optional layer filter and search."""
    return _cache.list_cache_entries(layer=layer, limit=limit, search=search)


@router.delete("/{layer}/{entry_id}")
async def invalidate_entry(
    layer: str,
    entry_id: str,
    current_user: Annotated[User, Depends(require_admin)],
) -> dict:
    """Invalidate a single cache entry by layer and ID."""
    if layer not in ("l1", "l2"):
        return {"detail": "Layer must be l1 or l2"}
    _cache.invalidate(layer, entry_id)
    return {"status": "invalidated", "layer": layer, "entry_id": entry_id}


@router.delete("")
async def invalidate_bulk(
    current_user: Annotated[User, Depends(require_admin)],
    layer: str | None = Query(None, pattern="^(l1|l2)$"),
    clear_all: bool = Query(False),
) -> dict:
    """
    Invalidate by layer or clear all.
    - clear_all=true: clear entire cache (both layers)
    - layer=l1 or l2: clear that layer only (requires list + delete each, or add clear_layer to facade)
    """
    if clear_all:
        entries = _cache.list_cache_entries(layer=None, limit=10000)
        for e in entries:
            _cache.invalidate(e["layer"], e["id"])
        return {"status": "cleared", "count": len(entries)}
    if layer:
        entries = _cache.list_cache_entries(layer=layer, limit=10000)
        for e in entries:
            _cache.invalidate(e["layer"], e["id"])
        return {"status": "cleared", "layer": layer, "count": len(entries)}
    return {"detail": "Specify layer or clear_all=true"}
