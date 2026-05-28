"""
Chunk-level and document-level classification for sensitivity/access control.

Pipeline:
  1. Document-level: folder path → base level (confidential=3, policies=2, public=1)
  2. Rule-based override: filename keywords → escalate level
  3. Heuristic chunk-level: keywords in chunk text → escalate level
  4. LLM chunk-level (optional): per-chunk classification
  5. Final level = max of all layers (most restrictive wins)

Sensitivity levels: 1=public, 2=internal/employee, 3=hr_confidential
"""
from __future__ import annotations

import fnmatch
import os
from pathlib import Path
from typing import Any

# Heuristic keywords for chunk-level classification (case-insensitive)
# If any keyword appears in chunk, suggest this level
CHUNK_KEYWORDS_LEVEL_3 = [
    "salary", "compensation", "rate of pay", "hourly rate", "pay rate",
    "overpayment", "underpayment", "severance", "bonus", "lump sum",
    "taxable benefit", "w-2", "form w-2", "employment-related agreement",
    "pay equity", "base salary increase", "salary adjustment",
    "employee recognition award", "payroll adjustment", "service fee",
]
CHUNK_KEYWORDS_LEVEL_2 = [
    "policy", "procedure", "submit", "report", "timesheet",
    "direct deposit", "bank account", "tip income", "irs", "withholding",
]
CHUNK_KEYWORDS_LEVEL_1 = [
    "policy statement", "general", "overview", "introduction",
]


def _load_rules() -> dict[str, Any]:
    """Load classification rules from config YAML."""
    config_paths = [
        Path("config/classification_rules.yaml"),
        Path(__file__).resolve().parent.parent / "config" / "classification_rules.yaml",
    ]
    for p in config_paths:
        if p.exists():
            try:
                import yaml
                with open(p, encoding="utf-8") as f:
                    return yaml.safe_load(f) or {}
            except Exception:
                pass
    return {}


def sensitivity_from_path(path: str | Path) -> int:
    """
    Derive base sensitivity level from document path.
    confidential=3, policies=2, public=1. Default: 2 (internal).
    """
    path_str = str(path).replace("\\", "/").lower()
    if "confidential" in path_str:
        return 3
    if "policies" in path_str:
        return 2
    if "public" in path_str:
        return 1
    return 2


def apply_rule_overrides(path: str | Path, base_level: int) -> int:
    """
    Apply rule-based overrides from config/classification_rules.yaml.
    Filename keywords can escalate level (never downgrade).
    """
    rules = _load_rules()
    keywords = rules.get("filename_keywords") or {}
    if not keywords:
        return base_level

    path_obj = Path(path)
    filename = path_obj.name.lower()

    max_level = base_level
    for keyword, level in keywords.items():
        if keyword.lower() in filename:
            max_level = max(max_level, int(level))

    # Also check fnmatch patterns if present
    for pattern in rules.get("filename_patterns", []):
        pat = pattern.get("pattern", "")
        lvl = pattern.get("sensitivity_level", 2)
        if pat and fnmatch.fnmatch(filename, pat.lower()):
            max_level = max(max_level, int(lvl))

    return max_level


def heuristic_chunk_level(chunk_text: str) -> int:
    """
    Heuristic-based chunk classification from keywords.
    Returns suggested level (1, 2, or 3). Higher = more restrictive.
    """
    text_lower = chunk_text.lower()
    if any(kw in text_lower for kw in CHUNK_KEYWORDS_LEVEL_3):
        return 3
    if any(kw in text_lower for kw in CHUNK_KEYWORDS_LEVEL_2):
        return 2
    if any(kw in text_lower for kw in CHUNK_KEYWORDS_LEVEL_1):
        return 1
    return 2  # default internal


def llm_classify_chunk(chunk_text: str, model: str | None = None) -> int:
    """
    LLM-based per-chunk sensitivity classification.
    Returns 1 (public), 2 (internal), or 3 (hr_confidential).
    """
    try:
        from langchain_openai import ChatOpenAI
        from langchain_core.messages import HumanMessage
        from langchain_core.output_parsers import StrOutputParser
    except ImportError as exc:
        raise RuntimeError(
            "LLM classification requires langchain-openai. "
            "Install with: pip install langchain-openai"
        ) from exc

    model_name = model or os.environ.get("AGENT_MODEL", "gpt-4o-mini")
    llm = ChatOpenAI(model=model_name, temperature=0, request_timeout=60)

    prompt = """Classify the sensitivity of this text chunk for HR policy documents.

Sensitivity levels:
1 = PUBLIC: General info, no compensation/personal details. Safe for all employees.
2 = INTERNAL: Employee policies, procedures, how-to. Internal use.
3 = HR_CONFIDENTIAL: Salary, compensation, rates, pay adjustments, severance, bonuses, taxable benefits, W-2 reporting. HR only.

Text chunk:
---
{text}
---

Respond with ONLY a single digit: 1, 2, or 3."""

    from langchain_core.prompts import ChatPromptTemplate
    prompt_template = ChatPromptTemplate.from_messages([
        ("human", prompt),
    ])
    chain = prompt_template | llm | StrOutputParser()
    result = chain.invoke({"text": chunk_text[:2000]})  # truncate for token limit
    stripped = (result or "2").strip()
    if stripped and stripped[0] in "123":
        return int(stripped[0])
    return 2


def classify_chunk(
    chunk_text: str,
    doc_path: str | Path,
    use_llm: bool = False,
    llm_model: str | None = None,
) -> int:
    """
    Full classification pipeline for a chunk.
    Returns final sensitivity_level = max(document, rules, heuristic, llm).
    """
    base = sensitivity_from_path(doc_path)
    doc_level = apply_rule_overrides(doc_path, base)
    heuristic_level = heuristic_chunk_level(chunk_text)

    levels = [doc_level, heuristic_level]

    if use_llm:
        try:
            llm_level = llm_classify_chunk(chunk_text, model=llm_model)
            levels.append(llm_level)
        except Exception:
            pass  # fall back to non-LLM levels

    return max(levels)
