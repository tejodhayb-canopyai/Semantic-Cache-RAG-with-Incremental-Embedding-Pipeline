#!/usr/bin/env python3
"""List L1 and/or L2 cache entries. Run from project root.
Usage: python scripts/list_cache.py [--l1] [--l2] [--ids]
       Default: show both L1 and L2.
       --ids: include entry IDs (use with invalidate_cache.py)"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from dotenv import load_dotenv

load_dotenv()

from semantic_cache import SemanticCache
from semantic_cache.config import load_config


def main():
    config = load_config()
    cache = SemanticCache(config=config)

    args = sys.argv[1:]
    show_l1 = "--l2" not in args or "--l1" in args
    show_l2 = "--l1" not in args or "--l2" in args
    show_ids = "--ids" in args
    if not show_l1 and not show_l2:
        show_l1 = show_l2 = True

    layer = None
    if show_l1 and not show_l2:
        layer = "l1"
    elif show_l2 and not show_l1:
        layer = "l2"

    entries = cache.list_cache_entries(layer=layer, limit=100)

    l1_entries = [e for e in entries if e.get("layer") == "l1"]
    l2_entries = [e for e in entries if e.get("layer") == "l2"]

    if show_l1 and l1_entries:
        print(f"L1 cache: {len(l1_entries)} entries\n")
        for i, p in enumerate(l1_entries, 1):
            eid = p.get("id", "?")
            q = (p.get("query_text") or "?")[:60]
            r = (p.get("response_text") or "?")[:80]
            created = p.get("created_at", "?")
            ttl = p.get("ttl_seconds", "?")
            print(f"{i}. query: {q}...")
            print(f"   response: {r}...")
            if show_ids:
                print(f"   id: {eid}  (invalidate: python scripts/invalidate_cache.py l1 {eid})")
            print(f"   created: {created}  ttl: {ttl}s")
            print()

    if show_l2 and l2_entries:
        print(f"L2 cache: {len(l2_entries)} entries\n")
        for i, p in enumerate(l2_entries, 1):
            eid = p.get("id", "?")
            tool = p.get("tool_name", "?")
            result = p.get("response_text") or p.get("result", "?")
            if isinstance(result, str) and len(result) > 80:
                result = result[:80] + "..."
            print(f"{i}. tool: {tool}")
            print(f"   result: {result}...")
            if show_ids:
                print(f"   id: {eid}  (invalidate: python scripts/invalidate_cache.py l2 {eid})")
            print()


if __name__ == "__main__":
    main()
