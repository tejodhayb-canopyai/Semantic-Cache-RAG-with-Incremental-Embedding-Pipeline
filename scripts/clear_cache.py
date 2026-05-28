#!/usr/bin/env python3
"""Clear semantic cache collection (L1+L2). Run from project root."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dotenv import load_dotenv
load_dotenv()

from qdrant_client import QdrantClient

from semantic_cache.config import load_config


def main():
    config = load_config()
    if config.backend != "qdrant":
        print("Only works with backend=qdrant")
        return
    collection = getattr(config, "qdrant_semantic_cache_collection", "semantic_cache")
    client = QdrantClient(host=config.qdrant_host, port=config.qdrant_port)
    if client.collection_exists(collection):
        client.delete_collection(collection)
        print(f"Cleared cache collection '{collection}'.")
    else:
        print(f"Cache collection '{collection}' does not exist.")


if __name__ == "__main__":
    main()
