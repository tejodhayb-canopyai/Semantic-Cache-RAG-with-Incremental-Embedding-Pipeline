#!/usr/bin/env python3
"""
List Qdrant KB points for a single document_id (payload.document_id).

Also shows logical chunk_id (document_id__idx) and per-chunk text fingerprint
(SHA-256 of UTF-8 payload text — same rule as ChangeDetector / manifest chunk_hashes).

Optional --manifest reads data/manifest.db (or MANIFEST_DB_PATH) for authoritative
chunk_ids and chunk_hashes to compare after per-chunk ingest runs.

Usage (from repo root):
  python scripts/inspect_kb_document.py public/uic_regulations.txt
  python scripts/inspect_kb_document.py public/uic_regulations.txt --manifest
"""
from __future__ import annotations

import argparse
import hashlib
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
os.chdir(ROOT)

from dotenv import load_dotenv

load_dotenv()

from qdrant_client import QdrantClient
from qdrant_client.http import models as qm

from cache_agent.manifest.factory import get_manifest_store
from semantic_cache.config import load_config


def text_fingerprint(text: str) -> str:
    """Same as ChangeDetector.fingerprint(chunk text) — manifest chunk_hashes use this."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def scroll_document(client: QdrantClient, collection: str, document_id: str) -> list:
    filt = qm.Filter(
        must=[
            qm.FieldCondition(
                key="document_id",
                match=qm.MatchValue(value=document_id),
            )
        ]
    )
    points = []
    offset = None
    while True:
        batch, offset = client.scroll(
            collection_name=collection,
            scroll_filter=filt,
            limit=256,
            offset=offset,
            with_payload=True,
            with_vectors=False,
        )
        points.extend(batch)
        if offset is None:
            break
    return points


def main() -> None:
    parser = argparse.ArgumentParser(description="Inspect Qdrant KB chunks for one document_id.")
    parser.add_argument("document_id", help="Manifest doc_id, e.g. public/uic_regulations.txt")
    parser.add_argument(
        "--manifest",
        action="store_true",
        help="Print SQLite manifest chunk_ids and chunk_hashes for comparison",
    )
    args = parser.parse_args()

    document_id = args.document_id
    config = load_config()
    collection = config.qdrant_collection_kb
    client = QdrantClient(host=config.qdrant_host, port=config.qdrant_port)

    points = scroll_document(client, collection, document_id)

    print(f"collection:     {collection}")
    print(f"document_id:    {document_id!r}")
    print(f"point count:   {len(points)}")
    if not points:
        print("(no points — expected after deletion or before first ingest)")
        if args.manifest:
            _print_manifest_only(document_id, config)
        return

    # (chunk_index, qdrant_uuid, logical_chunk_id, fp_short, preview, fp_full)
    rows: list[tuple[int, str, str, str, str, str]] = []
    for p in points:
        pl = p.payload or {}
        raw_text = pl.get("text") or ""
        idx = pl.get("chunk_index")
        try:
            ci = int(idx) if idx is not None else -1
        except (TypeError, ValueError):
            ci = -1
        fp = text_fingerprint(raw_text) if raw_text else ""
        fp_short = fp[:16] + "…" if fp else "—"
        logical_chunk_id = f"{document_id}__{ci}" if ci >= 0 else f"{document_id}__?"
        text_flat = raw_text.replace("\n", " ").strip()
        preview = text_flat[:120] + ("…" if len(text_flat) > 120 else "")
        rows.append((ci, str(p.id), logical_chunk_id, fp_short, preview, fp))

    rows.sort(key=lambda r: (r[0], r[1]))
    indices = [r[0] for r in rows]
    print(f"chunk_index:   {indices}")
    print()
    hdr = (
        f"{'idx':>4}  {'qdrant_point_id':<38}  {'logical_chunk_id':<48}  "
        f"{'sha256(text)[:16]':<18}  text_preview"
    )
    print(hdr)
    print("-" * len(hdr))
    for ci, pid, logical_id, fp_s, prev, _fp in rows:
        lid = logical_id if len(logical_id) <= 48 else logical_id[:45] + "…"
        print(f"{ci:>4}  {pid:<38}  {lid:<48}  {fp_s:<18}  {prev!r}")

    if args.manifest:
        print()
        _print_manifest_section(document_id, config, rows)


def _print_manifest_only(document_id: str, config) -> None:
    print()
    _print_manifest_section(document_id, config, rows=[])


def _print_manifest_section(
    document_id: str,
    config,
    rows: list[tuple[int, str, str, str, str, str]],
) -> None:
    ingestion = getattr(config, "ingestion", None)
    ns = ingestion.default_namespace if ingestion else "kb"
    store = get_manifest_store(config=config)
    state = store.get(document_id, ns)
    print(f"manifest (namespace {ns!r}):")
    if state is None:
        print("  (no row for this doc_id)")
        return
    print(f"  content_hash:  {state.content_hash[:16]}…")
    print(f"  total_chunks:   {state.total_chunks}")
    print(f"  embedded_at:    {state.embedded_at}")
    print(f"  chunk_id / chunk_hash[:16] (stored in manifest)")
    print("  " + "-" * 76)
    for i, cid in enumerate(state.chunk_ids):
        ch = state.chunk_hashes[i] if i < len(state.chunk_hashes) else ""
        ch_s = (ch[:16] + "…") if ch else "—"
        print(f"  {i:>3}  {cid:<52}  {ch_s}")

    if rows:
        print()
        print("  cross-check: SHA256(UTF-8 payload text) vs manifest chunk_hash (per idx)")
        print("  " + "-" * 76)
        q_by_idx = {r[0]: r for r in rows}
        for i, _cid in enumerate(state.chunk_ids):
            fp_manifest = state.chunk_hashes[i] if i < len(state.chunk_hashes) else ""
            fp_m_short = fp_manifest[:16] + "…" if fp_manifest else "—"
            row = q_by_idx.get(i)
            if not row:
                print(f"  {i:>3}  no Qdrant point for this idx")
                continue
            fp_q = row[5]
            if fp_manifest and fp_q:
                raw_match = "OK match" if fp_q == fp_manifest else "MISMATCH"
            else:
                raw_match = "—"
            print(
                f"  {i:>3}  manifest {fp_m_short:<20}  qdrant {row[3]:<20}  {raw_match}"
            )


if __name__ == "__main__":
    main()
