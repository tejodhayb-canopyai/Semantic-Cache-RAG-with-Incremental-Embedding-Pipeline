#!/usr/bin/env python3
"""Invalidate a cache entry (e.g. after user feedback 'wrong').
Usage: python scripts/invalidate_cache.py l1 <entry_id>
       python scripts/invalidate_cache.py l2 <entry_id>

Get entry IDs from: python scripts/list_cache.py --ids
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from dotenv import load_dotenv

load_dotenv()

from semantic_cache import SemanticCache
from semantic_cache.config import load_config


def main():
    if len(sys.argv) != 3:
        print("Usage: invalidate_cache.py <l1|l2> <entry_id>")
        print("  Get entry IDs from: python scripts/list_cache.py --ids")
        sys.exit(1)
    layer = sys.argv[1].lower()
    entry_id = sys.argv[2]
    if layer not in ("l1", "l2"):
        print("Layer must be l1 or l2")
        sys.exit(1)
    cache = SemanticCache(config=load_config())
    cache.invalidate(layer, entry_id)
    print(f"Invalidated {layer} entry: {entry_id}")


if __name__ == "__main__":
    main()
