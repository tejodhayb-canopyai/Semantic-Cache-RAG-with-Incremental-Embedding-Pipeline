"""History route: stub for future backend support."""
from fastapi import APIRouter

router = APIRouter(tags=["history"])


@router.get("/history")
async def history() -> list[dict]:
    """Chat history. Returns empty list (stub for future backend support).
    No auth required - frontend may call before auth is ready."""
    return []
