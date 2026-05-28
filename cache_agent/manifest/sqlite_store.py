"""
SQLite implementation of ManifestRepository.
Enterprise default: file-based, zero external deps, ACID, easy backup.
"""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from cache_agent.manifest.models import DocumentState
from cache_agent.manifest.repository import ManifestRepository


class SqliteManifestStore(ManifestRepository):
    """SQLite-backed manifest store. Production-ready with connection handling."""

    def __init__(self, db_path: str | Path) -> None:
        self._path = Path(db_path)
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._conn: sqlite3.Connection | None = None
        self._ensure_schema()

    def _get_conn(self) -> sqlite3.Connection:
        if self._conn is None:
            self._conn = sqlite3.connect(str(self._path), check_same_thread=False)
            self._conn.row_factory = sqlite3.Row
        return self._conn

    def _ensure_schema(self) -> None:
        conn = self._get_conn()
        conn.execute("""
            CREATE TABLE IF NOT EXISTS manifest_entries (
                namespace TEXT NOT NULL,
                doc_id TEXT NOT NULL,
                content_hash TEXT NOT NULL,
                embedded_at REAL NOT NULL,
                chunk_ids TEXT NOT NULL,
                chunk_hashes TEXT,
                source TEXT,
                embedding_model TEXT,
                total_chunks INTEGER DEFAULT 0,
                PRIMARY KEY (namespace, doc_id)
            )
        """)
        try:
            conn.execute("ALTER TABLE manifest_entries ADD COLUMN chunk_hashes TEXT")
        except sqlite3.OperationalError:
            pass
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_manifest_namespace
            ON manifest_entries(namespace)
        """)
        conn.commit()

    def get(self, doc_id: str, namespace: str) -> DocumentState | None:
        conn = self._get_conn()
        row = conn.execute(
            "SELECT * FROM manifest_entries WHERE namespace = ? AND doc_id = ?",
            (namespace, doc_id),
        ).fetchone()
        if row is None:
            return None
        return self._row_to_state(row)

    def set(self, doc_id: str, namespace: str, state: DocumentState) -> None:
        conn = self._get_conn()
        conn.execute(
            """
            INSERT OR REPLACE INTO manifest_entries
            (namespace, doc_id, content_hash, embedded_at, chunk_ids, chunk_hashes, source, embedding_model, total_chunks)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                namespace,
                doc_id,
                state.content_hash,
                state.embedded_at,
                json.dumps(state.chunk_ids),
                json.dumps(state.chunk_hashes) if state.chunk_hashes else "[]",
                state.source,
                state.embedding_model,
                state.total_chunks or len(state.chunk_ids),
            ),
        )
        conn.commit()

    def delete(self, doc_id: str, namespace: str) -> None:
        conn = self._get_conn()
        conn.execute(
            "DELETE FROM manifest_entries WHERE namespace = ? AND doc_id = ?",
            (namespace, doc_id),
        )
        conn.commit()

    def all_doc_ids(self, namespace: str) -> set[str]:
        conn = self._get_conn()
        rows = conn.execute(
            "SELECT doc_id FROM manifest_entries WHERE namespace = ?",
            (namespace,),
        ).fetchall()
        return {str(r["doc_id"]) for r in rows}

    def _row_to_state(self, row: sqlite3.Row) -> DocumentState:
        chunk_ids = json.loads(row["chunk_ids"]) if row["chunk_ids"] else []
        chunk_hashes_raw = row["chunk_hashes"] if "chunk_hashes" in row.keys() and row["chunk_hashes"] else None
        chunk_hashes = json.loads(chunk_hashes_raw) if chunk_hashes_raw else []
        return DocumentState(
            doc_id=str(row["doc_id"]),
            content_hash=str(row["content_hash"]),
            embedded_at=float(row["embedded_at"]),
            chunk_ids=chunk_ids,
            chunk_hashes=chunk_hashes,
            source=row["source"],
            namespace=row["namespace"],
            embedding_model=row["embedding_model"],
            total_chunks=int(row["total_chunks"] or 0),
        )

    def close(self) -> None:
        if self._conn is not None:
            self._conn.close()
            self._conn = None
