"""HPSE flat extraction (Pass 1 + minimal flat criteria list).

When full graph assembly is unavailable or skipped, policy prose is processed as:
  1) Pass 1: cue-phrase detection per sentence (``tools.hpse.detect_cue_phrases``).
  2) Flat mode: each non-trivial sentence becomes a row
     ``{criterion, evidence_required, threshold, documentation_format}`` with
     light heuristics for demo / hackathon use.

Fixture policy texts live under ``data/fixtures/policies/*.txt`` and are selected
from chart ``insurance.payer`` + ``medication.name`` (and optional procedure).
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any

from tools.hpse import detect_cue_phrases

PROJECT_ROOT = Path(__file__).resolve().parent.parent
POLICY_FIXTURES_DIR = PROJECT_ROOT / "data" / "fixtures" / "policies"

# Explicit (payer_slug, med_slug) → filename for stable demos.
_POLICY_FIXTURE_MAP: dict[tuple[str, str], str] = {
    ("aetna", "humira"): "aetna_humira.txt",
    ("uhc", "keytruda"): "uhc_keytruda_j9271.txt",
    ("unitedhealthcare", "keytruda"): "uhc_keytruda_j9271.txt",
    ("united healthcare", "keytruda"): "uhc_keytruda_j9271.txt",
}


def _slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", s.lower().strip())


def _split_sentences(block: str) -> list[str]:
    """Split policy text into sentences; keep section headers as single units."""
    lines = [ln.strip() for ln in block.splitlines() if ln.strip()]
    out: list[str] = []
    for line in lines:
        if re.match(r"^[A-Za-z].*—", line) or (
            len(line) < 120 and not re.search(r"[.!?]\s", line)
        ):
            out.append(line)
            continue
        parts = re.split(r"(?<=[.!?])\s+", line)
        for p in parts:
            p = p.strip()
            if len(p) > 15:
                out.append(p)
    return out


_THRESHOLD_RE = re.compile(
    r"\b(\d+(?:\.\d+)?\s*(?:%|mg/dL|mm/hr|IU/mL|days?|months?|years?))\b",
    re.IGNORECASE,
)


def _infer_evidence_required(text: str) -> str:
    t = text.lower()
    if "lab" in t or "pd-l1" in t or "quantiferon" in t or "esr" in t or "crp" in t:
        return "Laboratory documentation"
    if "imaging" in t or "x-ray" in t or "ct" in t or "mri" in t:
        return "Imaging documentation"
    if "clinical" in t or "notes" in t or "documentation" in t:
        return "Clinical documentation"
    return "Per policy criterion"


def _infer_documentation_format(text: str) -> str:
    t = text.lower()
    if "form" in t or "prior authorization" in t:
        return "Prior authorization packet"
    if "lab" in t:
        return "Lab report"
    if "imaging" in t:
        return "Radiology report"
    return "Clinical notes"


def _extract_thresholds(text: str) -> str:
    found = _THRESHOLD_RE.findall(text)
    return "; ".join(found) if found else ""


def extract_flat_policy_rows(policy_text: str) -> list[dict[str, Any]]:
    """Run minimal flat HPSE: sentences + cue phrases + heuristic metadata rows."""
    rows: list[dict[str, Any]] = []
    for sentence in _split_sentences(policy_text):
        cues = detect_cue_phrases(sentence)
        rows.append(
            {
                "criterion": sentence,
                "evidence_required": _infer_evidence_required(sentence),
                "threshold": _extract_thresholds(sentence) or "Not numerically specified",
                "documentation_format": _infer_documentation_format(sentence),
                "pass1_cue_hits": [
                    {
                        "edge_type": str(c["edge_type"]),
                        "cue_phrase_evidence": c["cue_phrase_evidence"],
                        "negated": c["negated"],
                    }
                    for c in cues
                ],
            }
        )
    return rows


def run_flat_extraction(policy_text: str) -> dict[str, Any]:
    """Full flat-mode payload for caching / prompts."""
    criteria = extract_flat_policy_rows(policy_text)
    return {
        "mode": "hpse_flat",
        "criteria": criteria,
        "criterion_count": len(criteria),
    }


def resolve_policy_fixture_path(chart: dict[str, Any]) -> Path | None:
    """Pick a fixture ``.txt`` path from chart payer + medication name."""
    insurance = chart.get("insurance") or {}
    med = chart.get("medication") or {}
    payer_raw = str(insurance.get("payer") or "")
    med_name = str(med.get("name") or "")
    payer_s = _slug(payer_raw)
    med_s = _slug(med_name)

    if payer_s and med_s:
        key = (payer_s, med_s)
        if key in _POLICY_FIXTURE_MAP:
            p = POLICY_FIXTURES_DIR / _POLICY_FIXTURE_MAP[key]
            if p.is_file():
                return p

    # Generic: {payer}_{med}.txt
    if payer_s and med_s:
        guess = POLICY_FIXTURES_DIR / f"{payer_s}_{med_s}.txt"
        if guess.is_file():
            return guess

    return None


def load_policy_fixture_text(chart: dict[str, Any]) -> str | None:
    """Load policy prose from a fixture file when available."""
    path = resolve_policy_fixture_path(chart)
    if not path:
        return None
    return path.read_text(encoding="utf-8")


def build_policy_context_for_prompt(chart: dict[str, Any]) -> dict[str, Any] | None:
    """Load fixture + flat extraction for injection into agent prompts."""
    text = load_policy_fixture_text(chart)
    if not text:
        return None
    payload = run_flat_extraction(text)
    path = resolve_policy_fixture_path(chart)
    payload["fixture_path"] = str(path) if path else None
    payload["policy_version_hash"] = hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]
    return payload


def format_policy_block_for_pa_prompt(payload: dict[str, Any]) -> str:
    """Human-readable block for CoverMyMeds task prompt (checklist style)."""
    lines: list[str] = [
        "",
        "═══ POLICY CONTEXT (HPSE flat extraction — address in free-text / clinical fields) ═══",
        f"Mode: {payload.get('mode', 'hpse_flat')} | policy_version_hash: {payload.get('policy_version_hash', 'n/a')}",
        f"Fixture: {payload.get('fixture_path', 'unknown')}",
        "Use this as a criterion checklist when entering clinical justification or notes:",
        "",
    ]
    for i, row in enumerate(payload.get("criteria") or [], start=1):
        cues = row.get("pass1_cue_hits") or []
        cue_note = ""
        if cues:
            cue_note = f" [cues: {', '.join(c['cue_phrase_evidence'] for c in cues)}]"
        lines.append(
            f"  {i}. {row.get('criterion', '')}{cue_note}\n"
            f"     Evidence: {row.get('evidence_required')} | "
            f"Threshold: {row.get('threshold')} | "
            f"Format: {row.get('documentation_format')}"
        )
    lines.append("")
    lines.append("Structured JSON (for traceability):")
    raw_json = json.dumps(payload.get("criteria", []), indent=2)
    if len(raw_json) > 6000:
        lines.append(raw_json[:6000] + "\n… (truncated)")
    else:
        lines.append(raw_json)
    return "\n".join(lines)
