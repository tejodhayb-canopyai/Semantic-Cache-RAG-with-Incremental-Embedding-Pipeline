"""Request-scoped context for clearance level (used by kb_search filtering)."""
from contextvars import ContextVar

# Clearance level for current request. Set by orchestrator before invoking agent.
# 1=public, 2=internal/employee, 3=hr_confidential, 4=admin (full access)
_request_clearance_level: ContextVar[int | None] = ContextVar(
    "request_clearance_level", default=None
)


def set_clearance_level(level: int | None) -> None:
    """Set clearance level for the current request."""
    _request_clearance_level.set(level)


def get_clearance_level() -> int | None:
    """Get clearance level for the current request. None if not set."""
    return _request_clearance_level.get(None)
