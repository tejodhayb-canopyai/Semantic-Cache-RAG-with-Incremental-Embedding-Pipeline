"""
Load SemanticCacheConfig from JSON or YAML file.
"""
import json
import os
from pathlib import Path

from semantic_cache.config.schemas import SemanticCacheConfig

DEFAULT_CONFIG_PATH = "config/cache_config.yaml"


def get_default_config_path() -> Path:
    """Return config path from CACHE_CONFIG_PATH env or default."""
    path = os.environ.get("CACHE_CONFIG_PATH", DEFAULT_CONFIG_PATH)
    return Path(path)


def load_config_from_json(path: str | Path) -> SemanticCacheConfig:
    """Load SemanticCacheConfig from a JSON file."""
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(f"Config file not found: {path}")
    text = p.read_text(encoding="utf-8")
    data = json.loads(text)
    return SemanticCacheConfig.model_validate(data)


def load_config_from_yaml(path: str | Path) -> SemanticCacheConfig:
    """Load SemanticCacheConfig from a YAML file."""
    try:
        import yaml
    except ImportError:
        raise ImportError("PyYAML is required for YAML config. Install with: pip install pyyaml")
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(f"Config file not found: {path}")
    text = p.read_text(encoding="utf-8")
    data = yaml.safe_load(text)
    if not data:
        data = {}
    return SemanticCacheConfig.model_validate(data)


def load_config(path: str | Path | None = None) -> SemanticCacheConfig:
    """Load config from path. If path is None, uses CACHE_CONFIG_PATH env or default."""
    p = path or get_default_config_path()
    if p.suffix.lower() in (".json",):
        return load_config_from_json(p)
    return load_config_from_yaml(p)
