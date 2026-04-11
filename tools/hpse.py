"""Hierarchical Policy Structure Extraction (HPSE) — cue phrase detection.

Per masterplan §4, HPSE converts payer policy prose into a queryable
conditional rule graph.  This module implements **Pass 1: Cue Phrase
Detection** — scanning criterion sentences for a predefined taxonomy of
conditional cue phrases and classifying each as an edge type.

Edge types (per masterplan):
  AND        — both criteria required
  OR         — either satisfies
  SEQUENCE   — B only after A
  EXCLUSION  — B disqualified if A (negation pattern)
"""

from __future__ import annotations

import hashlib
import re
from enum import Enum
from pathlib import Path
from typing import Any


class EdgeType(str, Enum):
    AND = "AND"
    OR = "OR"
    SEQUENCE = "SEQUENCE"
    EXCLUSION = "EXCLUSION"


# ──────────────────────────────────────────────────────────────────────────────
# Cue phrase taxonomy (ordered longest-first per category for greedy matching)
# ──────────────────────────────────────────────────────────────────────────────

# Negation patterns produce EXCLUSION edges with negated=True.
# These are checked FIRST so they aren't shadowed by the affirmative patterns.
_NEGATION_PATTERNS: list[tuple[str, EdgeType]] = [
    ("does not require authorization if", EdgeType.EXCLUSION),
    ("authorization is not required when", EdgeType.EXCLUSION),
    ("no prior authorization needed for", EdgeType.EXCLUSION),
    ("exempt from pa requirements when", EdgeType.EXCLUSION),
    ("waived if", EdgeType.EXCLUSION),
]

# Affirmative conditional cue phrases.
_AFFIRMATIVE_PATTERNS: list[tuple[str, EdgeType]] = [
    # AND-conjunction
    ("requires prior authorization when", EdgeType.AND),
    ("when accompanied by", EdgeType.AND),
    ("in addition to", EdgeType.AND),
    ("only if", EdgeType.AND),
    # OR-disjunction
    ("except when", EdgeType.OR),
    ("unless", EdgeType.OR),
    # SEQUENCE (B only after A)
    ("following failure of", EdgeType.SEQUENCE),
    ("prior to", EdgeType.SEQUENCE),
    ("after", EdgeType.SEQUENCE),
]


def _compile_pattern(phrase: str) -> re.Pattern[str]:
    """Compile a case-insensitive word-boundary pattern for *phrase*."""
    escaped = re.escape(phrase)
    return re.compile(rf"\b{escaped}\b", re.IGNORECASE)


# Pre-compile all patterns once at import time.
_NEGATION_COMPILED = [
    (_compile_pattern(phrase), phrase, edge_type)
    for phrase, edge_type in _NEGATION_PATTERNS
]
_AFFIRMATIVE_COMPILED = [
    (_compile_pattern(phrase), phrase, edge_type)
    for phrase, edge_type in _AFFIRMATIVE_PATTERNS
]

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
POLICY_FIXTURES_DIR = _PROJECT_ROOT / "data" / "fixtures" / "policies"


# ──────────────────────────────────────────────────────────────────────────────
# Public API
# ──────────────────────────────────────────────────────────────────────────────


def detect_cue_phrases(sentence: str) -> list[dict[str, Any]]:
    """Detect conditional cue phrases in a policy sentence.

    Returns a list of edge dicts, each containing:
      - ``edge_type``: :class:`EdgeType` enum value
      - ``cue_phrase_evidence``: the matched phrase text
      - ``negated``: ``True`` if the phrase is a negation pattern
      - ``source_text``: the original sentence

    Returns an empty list if no cue phrases are detected.
    """
    if not sentence or not sentence.strip():
        return []

    edges: list[dict[str, Any]] = []
    # Track character spans already matched to avoid overlapping detections.
    matched_spans: list[tuple[int, int]] = []

    def _overlaps(start: int, end: int) -> bool:
        return any(s <= start < e or s < end <= e for s, e in matched_spans)

    # Negation patterns first (higher priority).
    for pattern, phrase, edge_type in _NEGATION_COMPILED:
        for match in pattern.finditer(sentence):
            if not _overlaps(match.start(), match.end()):
                matched_spans.append((match.start(), match.end()))
                edges.append(
                    {
                        "edge_type": edge_type,
                        "cue_phrase_evidence": phrase,
                        "negated": True,
                        "source_text": sentence,
                    }
                )

    # Affirmative patterns second.
    for pattern, phrase, edge_type in _AFFIRMATIVE_COMPILED:
        for match in pattern.finditer(sentence):
            if not _overlaps(match.start(), match.end()):
                matched_spans.append((match.start(), match.end()))
                edges.append(
                    {
                        "edge_type": edge_type,
                        "cue_phrase_evidence": phrase,
                        "negated": False,
                        "source_text": sentence,
                    }
                )

    return edges


def _slugify(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", value.lower()).strip("_")
    return slug or "unknown"


def load_demo_policy_text(payer: str, medication: str) -> str | None:
    """Load a curated local policy text fixture for the payer/medication pair."""
    candidates = [
        POLICY_FIXTURES_DIR / f"{_slugify(payer)}__{_slugify(medication)}.txt",
        POLICY_FIXTURES_DIR / f"{_slugify(payer)}.txt",
        POLICY_FIXTURES_DIR / f"{_slugify(medication)}.txt",
    ]
    for candidate in candidates:
        if candidate.exists():
            return candidate.read_text(encoding="utf-8")
    return None


def _infer_documentation_format(sentence: str) -> str:
    lower = sentence.lower()
    if "lab" in lower or "%" in lower:
        return "lab report"
    if "imaging" in lower or "x-ray" in lower or "xray" in lower:
        return "imaging report"
    if "therapy" in lower or "treatment" in lower or "failure" in lower:
        return "treatment history"
    if "diagnosis" in lower or "diagnosed" in lower:
        return "diagnosis note"
    return "clinical note"


def _extract_threshold(sentence: str) -> str | None:
    percent_match = re.search(r"(\d+%|\d+\.\d+%)", sentence)
    if percent_match:
        return percent_match.group(1)

    number_match = re.search(r"\b(\d+(?:\.\d+)?)\b", sentence)
    if number_match:
        return number_match.group(1)

    return None


def extract_flat_policy_rules(
    policy_text: str,
    *,
    payer: str,
    medication: str,
) -> dict[str, Any]:
    """Extract demo-scope flat policy rules from curated policy text."""
    normalized = re.sub(r"\s+", " ", policy_text).strip()
    raw_sentences = re.split(r"(?<=[.!?])\s+", normalized)
    criteria: list[dict[str, Any]] = []

    for index, sentence in enumerate(raw_sentences, start=1):
        sentence = sentence.strip()
        if not sentence:
            continue
        edges = detect_cue_phrases(sentence)
        criteria.append(
            {
                "criterion_id": f"criterion_{index}",
                "criterion": sentence,
                "evidence_required": _infer_documentation_format(sentence),
                "threshold": _extract_threshold(sentence),
                "documentation_format": _infer_documentation_format(sentence),
                "negated": any(edge["negated"] for edge in edges),
                "cue_phrases": [edge["cue_phrase_evidence"] for edge in edges],
                "edge_types": [edge["edge_type"].value for edge in edges],
            }
        )

    return {
        "payer": payer,
        "medication": medication,
        "policy_version_hash": hashlib.sha256(normalized.encode("utf-8")).hexdigest()[:12],
        "criteria": criteria,
    }
