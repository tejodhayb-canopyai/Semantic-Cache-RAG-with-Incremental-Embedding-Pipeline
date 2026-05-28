"""
KB ingestion CLI: incremental pipeline only (manifest, change detection, cache invalidation).

Usage:
  python -m cache_agent.ingestion              # process KB_DATA_DIR (add / modify / skip / delete)
  python -m cache_agent.ingestion --clear      # clear configured namespace in manifest + vectors, then ingest

After each run, a manifest snapshot table is printed (for demos: Step 1 vs differential embedding).
Optional: KB_MANIFEST_SNAPSHOT_LIMIT=0 disables the table; a positive integer caps rows shown.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

from cache_agent.cache_invalidator import CacheInvalidator
from cache_agent.change_detector import ChangeDetector, doc_id_from_source
from cache_agent.incremental_indexer import IncrementalIndexer
from cache_agent.incremental_pipeline import IncrementalEmbeddingPipeline
from cache_agent.manifest.factory import get_manifest_store
from semantic_cache import SemanticCache
from semantic_cache.config import load_config
from semantic_cache.stores import QdrantStore


@dataclass(frozen=True)
class LoadedDocument:
    text: str
    source: str


def _read_txt(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="ignore")


def _read_pdf(path: Path) -> str:
    try:
        from pypdf import PdfReader
    except ImportError as exc:  # pragma: no cover - import error path
        raise RuntimeError("Missing dependency: pypdf. Install it to ingest PDFs.") from exc
    try:
        reader = PdfReader(str(path))
    except OSError:
        return ""
    pages = []
    for page in reader.pages:
        page_text = page.extract_text() or ""
        if page_text.strip():
            pages.append(page_text)
    return "\n\n".join(pages)


def _read_docx(path: Path) -> str:
    try:
        from docx import Document
    except ImportError as exc:  # pragma: no cover - import error path
        raise RuntimeError("Missing dependency: python-docx. Install it to ingest DOCX.") from exc
    try:
        doc = Document(str(path))
    except OSError:
        return ""
    paragraphs = [p.text for p in doc.paragraphs if p.text.strip()]
    return "\n\n".join(paragraphs)


def _load_documents(data_dir: Path) -> list[LoadedDocument]:
    if not data_dir.exists():
        return []
    documents: list[LoadedDocument] = []
    for path in data_dir.rglob("*"):
        if not path.is_file():
            continue
        suffix = path.suffix.lower()
        try:
            if suffix == ".txt":
                text = _read_txt(path)
            elif suffix == ".pdf":
                text = _read_pdf(path)
            elif suffix == ".docx":
                text = _read_docx(path)
            else:
                continue
        except (OSError, RuntimeError):
            continue
        if text.strip():
            documents.append(LoadedDocument(text=text, source=str(path)))
    return documents


def _print_manifest_snapshot_demo(
    detector: ChangeDetector,
    doc_list: list[dict],
    namespace: str,
    report: dict[str, list[str]],
) -> None:
    """
    Print manifest fields after a run so demos can relate Step 1 buckets to Step 2 behavior.

    Step 1: classification (Added / Modified / Skipped / Deleted).
    Step 2: differential embedding — only Added and Modified pass through embed + Qdrant writes;
    Skipped documents never call commit(), so content_hash, chunk_ids, chunk_hashes, embedded_at
    stay exactly as after the last successful embed.
    """
    action_by_doc: dict[str, str] = {}
    for label in ("added", "modified", "skipped"):
        for doc_id in report[label]:
            action_by_doc[doc_id] = label

    try:
        max_rows = int(os.environ.get("KB_MANIFEST_SNAPSHOT_LIMIT", "60"))
    except ValueError:
        max_rows = 60
    if max_rows < 1:
        return

    print()
    print(f"Manifest snapshot (namespace {namespace!r}) — align with report above:")
    print(
        "  • Step 1: change detection → each doc is Added, Modified, or Skipped (or Deleted, removed from manifest)."
    )
    print(
        "  • Step 2: differential embedding → Added/Modified update manifest + vectors; Skipped leaves the row below unchanged (no new embedded_at)."
    )
    print()

    sorted_docs = sorted(doc_list, key=lambda d: d["id"])
    omitted = 0
    if len(sorted_docs) > max_rows:
        omitted = len(sorted_docs) - max_rows
        sorted_docs = sorted_docs[:max_rows]

    col_doc = 40
    hdr = (
        f"{'doc_id':<{col_doc}} {'run':<9} {'hash[:12]':<14} {'chunks':>6} "
        f"{'ch_hashes':>10} {'embedded_at_utc':<20} first_chunk_id"
    )
    print(hdr)
    print("-" * len(hdr))

    for doc in sorted_docs:
        doc_id = doc["id"]
        action = action_by_doc.get(doc_id, "?")
        st = detector.get_prior_state(doc_id, namespace)
        if st is None:
            print(f"{doc_id:<{col_doc}} {action:<9} (no manifest row)")
            continue
        h12 = st.content_hash[:12] if st.content_hash else "—"
        n_chunks = st.total_chunks
        n_ch = len(st.chunk_hashes)
        ts = datetime.fromtimestamp(st.embedded_at, tz=timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
        c0 = "—"
        if st.chunk_ids:
            c0 = st.chunk_ids[0]
            if len(c0) > 22:
                c0 = c0[:19] + "…"
        doc_disp = doc_id if len(doc_id) <= col_doc else doc_id[: col_doc - 1] + "…"
        print(
            f"{doc_disp:<{col_doc}} {action:<9} {h12:<14} {n_chunks:>6} {n_ch:>10} {ts:<20} {c0}"
        )

    if omitted:
        print(f"... {omitted} more document(s) not shown (KB_MANIFEST_SNAPSHOT_LIMIT={max_rows}).")
    print()

    skipped_mismatch: list[str] = []
    for doc in doc_list:
        did = doc["id"]
        if action_by_doc.get(did) != "skipped":
            continue
        st = detector.get_prior_state(did, namespace)
        if st is not None and detector.fingerprint(doc["content"]) != st.content_hash:
            skipped_mismatch.append(did)

    if skipped_mismatch:
        print("WARNING: Skipped doc(s) where live SHA-256 != manifest content_hash (unexpected):")
        for did in skipped_mismatch[:8]:
            print(f"  - {did}")
    else:
        print(
            "Consistency check: every Skipped doc’s on-disk content SHA-256 matches manifest content_hash "
            "(so the indexer correctly avoided re-embedding those files)."
        )
    print()


def _run_incremental_ingestion(
    data_dir: Path,
    chunk_size: int,
    chunk_overlap: int,
    use_llm: bool,
    namespace: str,
    clear_first: bool,
) -> None:
    """Run incremental pipeline: manifest, stale vector retirement, semantic cache invalidation."""
    config = load_config()
    ingestion_cfg = getattr(config, "ingestion", None)
    ns = namespace or (ingestion_cfg.default_namespace if ingestion_cfg else "kb")

    manifest = get_manifest_store(config=config)
    detector = ChangeDetector(manifest)
    store = QdrantStore()
    _emb_provider = config.embedding_model or "openai"
    _emb_model = (
        config.openai_embedding_model
        if _emb_provider == "openai"
        else getattr(config, "sentence_transformer_model", "")
    )
    embedding_model_name = f"{_emb_provider}/{_emb_model}" if _emb_model else _emb_provider
    indexer = IncrementalIndexer(
        vector_store=store,
        detector=detector,
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
        use_llm_classification=use_llm,
        data_dir=str(data_dir),
        embedding_model_name=embedding_model_name,
    )
    semantic_cache = SemanticCache(config=config)
    invalidator = CacheInvalidator(semantic_cache)
    pipeline = IncrementalEmbeddingPipeline(indexer=indexer, cache_invalidator=invalidator)

    if clear_first:
        deleted = indexer.process_deletions(ns, set())
        print(f"Cleared namespace '{ns}': {len(deleted)} documents removed.")

    documents = _load_documents(data_dir)
    doc_list = [
        {
            "id": doc_id_from_source(doc.source, str(data_dir)),
            "content": doc.text,
            "source": doc.source,
        }
        for doc in documents
    ]

    if not doc_list:
        print("No supported files found for ingestion (.txt, .pdf, .docx).")
        return

    report = pipeline.run(doc_list, ns, data_dir=str(data_dir))

    added = len(report["added"])
    modified = len(report["modified"])
    skipped = len(report["skipped"])
    deleted = len(report["deleted"])

    print("Incremental ingestion report:")
    print(f"  Added: {added}, Modified: {modified}, Skipped: {skipped}, Deleted: {deleted}")
    if report["added"]:
        print(f"  Added doc_ids: {report['added'][:5]}{'...' if len(report['added']) > 5 else ''}")
    if report["modified"]:
        print(f"  Modified doc_ids: {report['modified'][:5]}{'...' if len(report['modified']) > 5 else ''}")
    if report["deleted"]:
        print(f"  Deleted doc_ids: {report['deleted'][:5]}{'...' if len(report['deleted']) > 5 else ''}")
    print(f"Total documents processed: {added + modified + skipped + deleted}")
    _print_manifest_snapshot_demo(detector, doc_list, ns, report)


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(
        description="Incremental KB ingestion: manifest, change detection, Qdrant KB, cache invalidation.",
    )
    parser.add_argument(
        "--clear",
        action="store_true",
        help="Remove all documents in the configured namespace from manifest and Qdrant KB, then re-ingest",
    )
    args = parser.parse_args()

    data_dir = Path(os.environ.get("KB_DATA_DIR", "data"))
    chunk_size = int(os.environ.get("KB_CHUNK_SIZE", "1000"))
    chunk_overlap = int(os.environ.get("KB_CHUNK_OVERLAP", "200"))
    use_llm = os.environ.get("USE_LLM_CLASSIFICATION", "false").lower() in ("true", "1", "yes")

    _run_incremental_ingestion(
        data_dir=data_dir,
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
        use_llm=use_llm,
        namespace="",
        clear_first=args.clear,
    )


if __name__ == "__main__":
    main()
