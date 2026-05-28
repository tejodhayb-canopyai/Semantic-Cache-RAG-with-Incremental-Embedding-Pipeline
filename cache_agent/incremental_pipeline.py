"""
IncrementalEmbeddingPipeline: orchestrates change detection, embedding, index surgery, change report.
"""
from __future__ import annotations

from typing import Any

from cache_agent.change_detector import doc_id_from_source
from cache_agent.incremental_indexer import IncrementalIndexer
from cache_agent.manifest.repository import ManifestRepository
from semantic_cache.config import get_settings


class IncrementalEmbeddingPipeline:
    """
    Orchestrate incremental ingestion. Emits change report for downstream (e.g. CacheInvalidator).
    """

    def __init__(
        self,
        indexer: IncrementalIndexer,
        cache_invalidator: Any | None = None,
    ) -> None:
        self._indexer = indexer
        self._invalidator = cache_invalidator

    def run(
        self,
        documents: list[dict],
        namespace: str,
        *,
        data_dir: str | None = None,
    ) -> dict[str, list[str]]:
        """
        Process documents incrementally. Returns change report.

        documents: [{'id': str, 'content': str, 'source': str?}, ...]
        namespace: e.g. 'kb', 'hr:v1.0'
        data_dir: for doc_id_from_source when id not provided

        Returns: {'added': [...], 'modified': [...], 'skipped': [...], 'deleted': [...]}
        """
        report: dict[str, list[str]] = {
            "added": [],
            "modified": [],
            "skipped": [],
            "deleted": [],
        }
        data_dir = data_dir or "data"

        for doc in documents:
            doc_id = doc.get("id")
            if not doc_id and doc.get("source"):
                doc_id = doc_id_from_source(doc["source"], data_dir)
            if not doc_id:
                continue
            content = doc.get("content", "")
            source = doc.get("source")
            result = self._indexer.process(
                doc_id,
                content,
                namespace,
                source=source,
            )
            action = result["action"]
            key = "added" if action == "new" else action
            report[key].append(doc_id)

        # Detect deletions: in manifest but not in current batch
        live_ids = set()
        for d in documents:
            doc_id = d.get("id")
            if not doc_id and d.get("source"):
                doc_id = doc_id_from_source(d["source"], data_dir)
            if doc_id:
                live_ids.add(doc_id)
        report["deleted"] = self._indexer.process_deletions(namespace, live_ids)

        if self._invalidator and (report["modified"] or report["deleted"]):
            self._invalidator.on_pipeline_complete(namespace, report)

        return report
