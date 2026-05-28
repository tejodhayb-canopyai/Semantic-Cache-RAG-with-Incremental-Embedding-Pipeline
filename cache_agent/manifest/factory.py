"""
Manifest store factory. Enables backend swap via config.
"""
from __future__ import annotations

import os
from pathlib import Path

from cache_agent.manifest.repository import ManifestRepository
from cache_agent.manifest.sqlite_store import SqliteManifestStore


def get_manifest_store(
    db_path: str | Path | None = None,
    backend: str = "sqlite",
    config: object | None = None,
) -> ManifestRepository:
    """
    Return ManifestRepository instance. Backend chosen by config or args.

    Args:
        db_path: Path to SQLite DB. Overridden by config or MANIFEST_DB_PATH env.
        backend: "sqlite" | "postgres" | "redis" (future).
        config: Object with ingestion.manifest_db_path, ingestion.manifest_backend.
    """
    path: str | Path
    if config is not None:
        ingestion = getattr(config, "ingestion", None)
        if ingestion is not None:
            path = getattr(ingestion, "manifest_db_path", "data/manifest.db")
            backend = getattr(ingestion, "manifest_backend", "sqlite")
        else:
            path = "data/manifest.db"
    else:
        path = db_path or "data/manifest.db"

    # Env override (enterprise: different paths per environment)
    path = os.environ.get("MANIFEST_DB_PATH", str(path))
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)

    if backend == "sqlite":
        return SqliteManifestStore(path)
    raise ValueError(f"Unknown manifest backend: {backend}")
