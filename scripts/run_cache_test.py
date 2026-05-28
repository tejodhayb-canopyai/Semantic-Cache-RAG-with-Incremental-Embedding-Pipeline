#!/usr/bin/env python3
"""
Cache hit/miss test script. Runs questions through the RAG agent (direct call, no HTTP).
Tests both L1 (query) and L2 (tool) semantic cache layers.
Pass 1: All questions (mix of cache miss for new, possible hits for semantically similar).
Pass 2: Same questions again (expect high L1 hit rate; L2 hits for repeated tool calls).

Outputs: plain text summary + CSV report.

Usage: python scripts/run_cache_test.py
       python scripts/run_cache_test.py --clear-cache   # Clear L1+L2 before test
       (Ensure API server is NOT required - runs agent directly. Run from project root.)
"""
import csv
import os
import sys
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from dotenv import load_dotenv

load_dotenv()

from langchain_core.callbacks import UsageMetadataCallbackHandler

from api.chat_service import ask
from scripts.test_questions import QUESTIONS

# System user for cache test (full access, no auth)
_TEST_USER = type("TestUser", (), {"role": "user"})()

# OpenAI gpt-4o-mini pricing (USD per 1M tokens) - for cost when not in usage_metadata
OPENAI_INPUT_PRICE_PER_1M = 0.15
OPENAI_OUTPUT_PRICE_PER_1M = 0.60

MAX_RETRIES = 3
RETRY_DELAY_SECONDS = 2


def _is_retryable_error(exc: Exception) -> bool:
    """True if error is transient (500, 503, rate limit, etc.)."""
    msg = str(exc).lower()
    return any(
        x in msg
        for x in ("500", "503", "502", "rate limit", "server_error", "overloaded")
    )


def _compute_cost_from_usage(usage_metadata: dict) -> tuple[int, int, int, float]:
    """Extract input_tokens, output_tokens, total_tokens, cost_usd from UsageMetadataCallbackHandler.usage_metadata."""
    input_tok = output_tok = total_tok = 0
    cost = 0.0
    for model_usage in usage_metadata.values():
        if isinstance(model_usage, dict):
            it = model_usage.get("input_tokens", 0) or 0
            ot = model_usage.get("output_tokens", 0) or 0
            tt = model_usage.get("total_tokens", 0) or (it + ot)
            input_tok += it
            output_tok += ot
            total_tok += tt
            if "total_cost" in model_usage and model_usage["total_cost"] is not None:
                cost += float(model_usage["total_cost"])
    if cost == 0.0 and (input_tok > 0 or output_tok > 0):
        cost = (input_tok / 1_000_000 * OPENAI_INPUT_PRICE_PER_1M) + (
            output_tok / 1_000_000 * OPENAI_OUTPUT_PRICE_PER_1M
        )
    return input_tok, output_tok, total_tok or (input_tok + output_tok), cost


def ask_with_retry(question: str):
    """Call ask() with retries on transient errors. Returns (ask_result, usage_callback) for token/cost tracking."""
    last_exc = None
    for attempt in range(MAX_RETRIES):
        try:
            callback = UsageMetadataCallbackHandler()
            config = {"callbacks": [callback]}
            result = ask(question, _TEST_USER, config=config)
            return result, callback
        except Exception as e:
            last_exc = e
            if attempt < MAX_RETRIES - 1 and _is_retryable_error(e):
                delay = RETRY_DELAY_SECONDS * (2**attempt)
                print(f"      Retry in {delay}s (attempt {attempt + 2}/{MAX_RETRIES})...")
                time.sleep(delay)
            else:
                raise
    raise last_exc


def run_test() -> tuple[list[dict], str, Path]:
    """Run 2 passes over all questions. Return results and report path."""
    results: list[dict] = []
    total = len(QUESTIONS)

    for pass_num in (1, 2):
        print(f"\n--- Pass {pass_num} ---")
        for i, (q, cluster) in enumerate(QUESTIONS, 1):
            try:
                result, callback = ask_with_retry(q)
                answer, from_cache, layer, entry_id, elapsed, agent_routed, tools_used, l2_hits = result[:8]
                hit = "hit" if from_cache else "miss"
                layer_str = layer or "full_rag"
                l2_tools_hit = ",".join(l2_hits) if l2_hits else ""
                usage = getattr(callback, "usage_metadata", None) or {}
                input_tok, output_tok, total_tok, cost = _compute_cost_from_usage(usage)
                results.append({
                    "pass": pass_num,
                    "question_num": i,
                    "question": q[:80] + "..." if len(q) > 80 else q,
                    "cluster": cluster,
                    "cache_status": hit,
                    "layer": layer_str,
                    "l2_tools_hit": l2_tools_hit,
                    "elapsed_seconds": round(elapsed, 2),
                    "entry_id": entry_id or "",
                    "input_tokens": input_tok,
                    "output_tokens": output_tok,
                    "total_tokens": total_tok,
                    "cost_usd": round(cost, 6),
                })
                l2_suffix = f" L2:{l2_tools_hit}" if l2_tools_hit else ""
                print(f"  [{i:2}/{total}] {hit:4} ({elapsed:.2f}s){l2_suffix} | tok={total_tok} cost=${cost:.4f} | {q[:40]}...")
            except Exception as e:
                results.append({
                    "pass": pass_num,
                    "question_num": i,
                    "question": q[:80] + "..." if len(q) > 80 else q,
                    "cluster": cluster,
                    "cache_status": "error",
                    "layer": "error",
                    "l2_tools_hit": "",
                    "elapsed_seconds": 0,
                    "entry_id": "",
                    "input_tokens": 0,
                    "output_tokens": 0,
                    "total_tokens": 0,
                    "cost_usd": 0.0,
                })
                print(f"  [{i:2}/{total}] ERROR: {e}")

    # Build report
    report_dir = Path("reports")
    report_dir.mkdir(exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    csv_path = report_dir / f"cache_test_{timestamp}.csv"

    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=[
            "pass", "question_num", "question", "cluster",
            "cache_status", "layer", "l2_tools_hit", "elapsed_seconds", "entry_id",
            "input_tokens", "output_tokens", "total_tokens", "cost_usd",
        ])
        writer.writeheader()
        writer.writerows(results)

    # Plain text summary
    p1_results = [r for r in results if r["pass"] == 1]
    p2_results = [r for r in results if r["pass"] == 2]

    p1_hits = sum(1 for r in p1_results if r["cache_status"] == "hit")
    p1_misses = sum(1 for r in p1_results if r["cache_status"] == "miss")
    p1_errors = sum(1 for r in p1_results if r["cache_status"] == "error")

    p2_hits = sum(1 for r in p2_results if r["cache_status"] == "hit")
    p2_misses = sum(1 for r in p2_results if r["cache_status"] == "miss")
    p2_errors = sum(1 for r in p2_results if r["cache_status"] == "error")

    p1_time = sum(r["elapsed_seconds"] for r in p1_results)
    p2_time = sum(r["elapsed_seconds"] for r in p2_results)
    p1_tokens = sum(r.get("total_tokens", 0) for r in p1_results)
    p2_tokens = sum(r.get("total_tokens", 0) for r in p2_results)
    p1_cost = sum(r.get("cost_usd", 0) for r in p1_results)
    p2_cost = sum(r.get("cost_usd", 0) for r in p2_results)
    speedup = p1_time / p2_time if p2_time > 0 else 0
    tokens_saved = p1_tokens - p2_tokens
    cost_saved = p1_cost - p2_cost

    def _l2_stats(results: list[dict]) -> tuple[int, int]:
        """Return (questions_with_l2_hit, total_l2_tool_hits)."""
        questions_with_hit = sum(1 for r in results if r.get("l2_tools_hit", "").strip())
        total_hits = sum(
            len([t for t in (r.get("l2_tools_hit") or "").split(",") if t.strip()])
            for r in results
        )
        return questions_with_hit, total_hits

    p1_l2_questions, p1_l2_hits = _l2_stats(p1_results)
    p2_l2_questions, p2_l2_hits = _l2_stats(p2_results)

    summary_lines = [
        "",
        "=" * 80,
        "CACHE HIT/MISS TEST REPORT",
        f"Generated: {datetime.now().isoformat()}",
        f"Total questions: {total}",
        "=" * 80,
        "",
        "PASS 1 (first run - cold cache):",
        f"  L1 Cache HIT:   {p1_hits:3} ({100*p1_hits/total:.1f}%)",
        f"  L1 Cache MISS:  {p1_misses:3} ({100*p1_misses/total:.1f}%)",
        f"  L2 tool hits:   {p1_l2_hits:3} (in {p1_l2_questions} questions)",
        f"  Errors:        {p1_errors:3}",
        f"  Total time:    {p1_time:.2f}s",
        f"  Total tokens:  {p1_tokens:,}",
        f"  Total cost:    ${p1_cost:.4f}",
        "",
        "PASS 2 (second run - warm cache):",
        f"  L1 Cache HIT:   {p2_hits:3} ({100*p2_hits/total:.1f}%)",
        f"  L1 Cache MISS:  {p2_misses:3} ({100*p2_misses/total:.1f}%)",
        f"  L2 tool hits:   {p2_l2_hits:3} (in {p2_l2_questions} questions)",
        f"  Errors:        {p2_errors:3}",
        f"  Total time:    {p2_time:.2f}s",
        f"  Total tokens:  {p2_tokens:,}",
        f"  Total cost:    ${p2_cost:.4f}",
        "",
        "ANALYSIS:",
        "  - L1: Query cache. Pass 1 may have hits for semantically similar questions.",
        "  - L2: Tool cache (kb_search, web_search). Hits when similar tool calls recur.",
        "  - Pass 2: L1 hits expected for most questions; L2 hits for repeated tool calls.",
        f"  - Speedup: Pass 2 was {speedup:.1f}x faster.",
        f"  - Tokens saved by cache (Pass 2): {tokens_saved:,}",
        f"  - Cost saved by cache (Pass 2): ${cost_saved:.4f}",
        "",
        f"CSV report: {csv_path}",
        "=" * 80,
    ]
    summary = "\n".join(summary_lines)
    return results, summary, csv_path


def _clear_cache() -> None:
    """Clear both L1 and L2 cache for true cold-cache Pass 1."""
    from semantic_cache import SemanticCache
    from semantic_cache.config import load_config

    cache = SemanticCache(config=load_config())
    l1_entries = cache.list_cache_entries(layer="l1", limit=10000)
    l2_entries = cache.list_cache_entries(layer="l2", limit=10000)
    for e in l1_entries:
        cache.invalidate("l1", e["id"])
    for e in l2_entries:
        cache.invalidate("l2", e["id"])
    print(f"Cleared {len(l1_entries)} L1 and {len(l2_entries)} L2 cache entries.")


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Cache hit/miss test (2 passes)")
    parser.add_argument(
        "--clear-cache",
        action="store_true",
        help="Clear both L1 and L2 cache before running for true cold-cache Pass 1",
    )
    args = parser.parse_args()

    if args.clear_cache:
        print("Clearing L1 and L2 cache before test...")
        _clear_cache()
        print()

    print(f"Running cache hit/miss test (2 passes, {len(QUESTIONS)} questions)...")
    print("This may take several minutes (full RAG on cache misses).")
    results, summary, csv_path = run_test()
    print(summary)
    with open(csv_path.with_suffix(".txt"), "w", encoding="utf-8") as f:
        f.write(summary)
    print(f"Summary also saved to: {csv_path.with_suffix('.txt')}")
