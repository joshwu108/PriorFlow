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

import re
from enum import Enum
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
