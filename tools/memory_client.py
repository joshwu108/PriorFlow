"""Local-first memory artifacts with optional Supermemory v4 syncing."""

from __future__ import annotations

import json
import logging
import os
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
MEMORY_DIR = PROJECT_ROOT / "output" / "memory"
CACHE_TTL_SECONDS = 3600

_cache: dict[str, tuple[float, dict[str, Any]]] = {}


def _slugify(value: str) -> str:
    slug = "".join(ch.lower() if ch.isalnum() else "_" for ch in value).strip("_")
    while "__" in slug:
        slug = slug.replace("__", "_")
    return slug or "unknown"


def _now() -> datetime:
    return datetime.now(UTC)


def _ensure_memory_dir() -> None:
    MEMORY_DIR.mkdir(parents=True, exist_ok=True)


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w") as f:
        json.dump(payload, f, indent=2, default=str)


def _load_json(path: Path) -> dict[str, Any] | None:
    try:
        with path.open() as f:
            data = json.load(f)
        return data if isinstance(data, dict) else None
    except Exception:
        logger.warning("Failed to load memory artifact %s", path, exc_info=True)
        return None


def _cache_get(key: str) -> dict[str, Any] | None:
    cached = _cache.get(key)
    if not cached:
        return None
    expires_at, payload = cached
    if expires_at < time.time():
        _cache.pop(key, None)
        return None
    return payload


def _cache_set(key: str, payload: dict[str, Any]) -> None:
    _cache[key] = (time.time() + CACHE_TTL_SECONDS, payload)


def _cache_invalidate(prefix: str) -> None:
    for key in list(_cache):
        if key.startswith(prefix):
            _cache.pop(key, None)


def _api_key() -> str:
    return os.getenv("SUPERMEMORY_API_KEY", "").strip()


def _container_tag(payer: str) -> str:
    return f"priorflow:{_slugify(payer or 'demo')}"


def _serialize_review_fields(review_fields: list[dict[str, Any]] | list[Any] | None) -> list[dict[str, Any]]:
    if not review_fields:
        return []
    serialized: list[dict[str, Any]] = []
    for field in review_fields:
        if hasattr(field, "model_dump"):
            serialized.append(field.model_dump(mode="json"))
        elif isinstance(field, dict):
            serialized.append(field)
    return serialized


def _local_memory_files() -> list[Path]:
    _ensure_memory_dir()
    return sorted(MEMORY_DIR.glob("*.json"))


def _local_entries() -> list[dict[str, Any]]:
    entries: list[dict[str, Any]] = []
    for path in _local_memory_files():
        payload = _load_json(path)
        if payload:
            entries.append(payload)
    return entries


def _recent_outcome(entries: list[dict[str, Any]]) -> dict[str, Any] | None:
    outcomes = [entry for entry in entries if entry.get("type") == "pa_outcome"]
    if not outcomes:
        return None
    return sorted(outcomes, key=lambda entry: entry.get("created_at", ""), reverse=True)[0]


def _historical_accuracy_by_field(entries: list[dict[str, Any]], payer: str = "") -> dict[str, float]:
    totals: dict[str, float] = {}
    counts: dict[str, int] = {}
    for entry in entries:
        if entry.get("type") != "pa_outcome":
            continue
        if payer and entry.get("payer") != payer:
            continue
        for field in entry.get("review_fields", []) or []:
            field_name = str(field.get("field_name") or field.get("fieldName") or "")
            if not field_name:
                continue
            try:
                confidence = float(field.get("confidence") or 0.0)
            except (TypeError, ValueError):
                confidence = 0.0
            totals[field_name] = totals.get(field_name, 0.0) + confidence
            counts[field_name] = counts.get(field_name, 0) + 1
    return {
        field_name: round(totals[field_name] / counts[field_name], 4)
        for field_name in totals
        if counts.get(field_name)
    }


def _policy_entry(entries: list[dict[str, Any]], payer: str = "", medication: str = "") -> dict[str, Any] | None:
    matches = [
        entry
        for entry in entries
        if entry.get("type") == "policy_rules"
        and (not payer or entry.get("payer") == payer)
        and (not medication or entry.get("medication") == medication)
    ]
    if not matches:
        return None
    return sorted(matches, key=lambda entry: entry.get("created_at", ""), reverse=True)[0]


def _summarize_entries(entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    summaries: list[dict[str, Any]] = []
    for entry in entries:
        summary = {
            "id": entry.get("id"),
            "type": entry.get("type"),
            "created_at": entry.get("created_at"),
        }
        if entry.get("type") == "pa_outcome":
            summary.update(
                {
                    "mrn": entry.get("mrn"),
                    "payer": entry.get("payer"),
                    "medication": entry.get("medication"),
                    "status": entry.get("status"),
                    "confidence_score": entry.get("confidence_score"),
                    "policy_rules_ref": entry.get("policy_rules_ref"),
                }
            )
        elif entry.get("type") == "policy_rules":
            summary.update(
                {
                    "payer": entry.get("payer"),
                    "medication": entry.get("medication"),
                    "policy_rules_ref": entry.get("id"),
                    "criteria_count": len(entry.get("criteria", []) or []),
                }
            )
        else:
            summary.update({k: v for k, v in entry.items() if k not in {"criteria", "review_fields", "justification"}})
        summaries.append(summary)
    return summaries


def _remote_headers(api_key: str) -> dict[str, str]:
    return {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }


def _search_remote_memories(
    *,
    payer: str,
    mrn: str = "",
    medication: str = "",
    diagnosis: str = "",
) -> list[dict[str, Any]]:
    api_key = _api_key()
    if not api_key:
        return []

    try:
        import httpx

        query = " ".join(part for part in [mrn, medication, diagnosis, payer] if part).strip() or payer or "prior authorization"
        response = httpx.post(
            "https://api.supermemory.ai/v4/search",
            headers=_remote_headers(api_key),
            json={
                "q": query,
                "containerTag": _container_tag(payer),
                "searchMode": "memories",
                "limit": 10,
                "threshold": 0.2,
            },
            timeout=10.0,
        )
        response.raise_for_status()
        payload = response.json()
        results = payload.get("results", [])
        return results if isinstance(results, list) else []
    except Exception:
        logger.warning("Remote Supermemory search failed for payer=%s mrn=%s", payer, mrn, exc_info=True)
        return []


def store_policy_rules(
    *,
    payer: str,
    medication: str,
    policy_payload: dict[str, Any],
) -> str:
    """Persist extracted policy rules locally and best-effort remotely."""
    _ensure_memory_dir()
    policy_ref = f"policy_rules:{_slugify(payer)}:{_slugify(medication)}:{policy_payload['policy_version_hash']}"
    local_payload = {
        "id": policy_ref,
        "type": "policy_rules",
        "payer": payer,
        "medication": medication,
        "policy_version_hash": policy_payload["policy_version_hash"],
        "criteria": policy_payload.get("criteria", []),
        "created_at": _now().isoformat(),
    }
    _write_json(MEMORY_DIR / f"policy_rules_{_slugify(payer)}_{_slugify(medication)}.json", local_payload)
    _cache_invalidate("memory_insights:")

    api_key = _api_key()
    if not api_key:
        return policy_ref

    try:
        import httpx

        memories = [
            {
                "content": criterion.get("criterion", ""),
                "isStatic": True,
                "metadata": {
                    "type": "policy_rule",
                    "policy_rules_ref": policy_ref,
                    "payer": payer,
                    "medication": medication,
                    "criterion_id": criterion.get("criterion_id"),
                },
            }
            for criterion in policy_payload.get("criteria", [])
            if criterion.get("criterion")
        ]
        if memories:
            response = httpx.post(
                "https://api.supermemory.ai/v4/memories",
                headers=_remote_headers(api_key),
                json={
                    "memories": memories,
                    "containerTag": _container_tag(payer),
                },
                timeout=10.0,
            )
            response.raise_for_status()
    except Exception:
        logger.warning("Failed to store policy rules in Supermemory for %s / %s", payer, medication, exc_info=True)

    return policy_ref


def store_pa_outcome(
    mrn: str,
    payer: str,
    medication: str,
    status: str,
    justification: str,
    *,
    policy_rules_ref: str | None = None,
    confidence_score: float | None = None,
    review_fields: list[dict[str, Any]] | list[Any] | None = None,
) -> bool:
    """Store a PA submission outcome locally and best-effort in Supermemory."""
    _ensure_memory_dir()
    timestamp = _now()
    local_payload: dict[str, Any] = {
        "id": f"pa_outcome:{mrn}:{int(timestamp.timestamp())}",
        "type": "pa_outcome",
        "mrn": mrn,
        "payer": payer,
        "medication": medication,
        "status": status,
        "justification": justification[:2000],
        "policy_rules_ref": policy_rules_ref,
        "confidence_score": confidence_score,
        "review_fields": _serialize_review_fields(review_fields),
        "created_at": timestamp.isoformat(),
    }
    _write_json(MEMORY_DIR / f"pa_outcome_{mrn}_{timestamp.strftime('%Y%m%d%H%M%S')}.json", local_payload)
    _cache_invalidate("memory_insights:")

    api_key = _api_key()
    if not api_key:
        logger.debug(
            "Supermemory persistence skipped in demo mode for %s",
            mrn,
            extra={"mrn": mrn, "component": "supermemory", "action": "store_pa_outcome"},
        )
        return True

    try:
        import httpx

        summary_bits = [f"PA outcome for {mrn}", payer, medication, status]
        content = " | ".join(bit for bit in summary_bits if bit) + f" | Justification: {justification[:500]}"
        response = httpx.post(
            "https://api.supermemory.ai/v4/memories",
            headers=_remote_headers(api_key),
            json={
                "memories": [
                    {
                        "content": content,
                        "isStatic": False,
                        "metadata": {
                            "type": "pa_outcome",
                            "mrn": mrn,
                            "payer": payer,
                            "medication": medication,
                            "status": status,
                            "policy_rules_ref": policy_rules_ref or "",
                            "confidence_score": confidence_score if confidence_score is not None else "",
                        },
                    }
                ],
                "containerTag": _container_tag(payer),
            },
            timeout=10.0,
        )
        response.raise_for_status()
        logger.info(
            "Stored PA outcome in Supermemory for %s",
            mrn,
            extra={"mrn": mrn, "component": "supermemory", "action": "store_pa_outcome"},
        )
        return True
    except Exception:
        logger.warning(
            "Failed to store PA outcome in Supermemory for %s",
            mrn,
            extra={"mrn": mrn, "component": "supermemory", "action": "store_pa_outcome"},
            exc_info=True,
        )
        return False


def get_memory_insights(
    mrn: str,
    payer: str = "",
    medication: str = "",
    diagnosis: str = "",
) -> dict[str, Any]:
    """Return normalized memory insights from local artifacts and remote search.

    The payload includes the richer internal fields used by post-processing as
    well as compatibility keys expected by the API contract.
    """
    cache_key = f"memory_insights:{mrn}:{payer}:{medication}:{diagnosis}"
    cached = _cache_get(cache_key)
    if cached is not None:
        return cached

    local_entries = _local_entries()
    matching_entries = [
        entry
        for entry in local_entries
        if (
            entry.get("type") == "policy_rules"
            or entry.get("mrn") == mrn
            or (payer and entry.get("payer") == payer)
        )
    ]

    recent_outcome = _recent_outcome(
        [entry for entry in matching_entries if entry.get("mrn") == mrn]
    )
    resolved_payer = payer or (recent_outcome.get("payer") if recent_outcome else "") or ""
    resolved_medication = (
        medication or (recent_outcome.get("medication") if recent_outcome else "") or ""
    )

    policy_entry = _policy_entry(matching_entries, resolved_payer, resolved_medication)
    historical_accuracy = _historical_accuracy_by_field(local_entries, resolved_payer)

    source = "local"
    remote_entries: list[dict[str, Any]] = []
    if resolved_payer:
        remote_entries = _search_remote_memories(
            payer=resolved_payer,
            mrn=mrn,
            medication=resolved_medication,
            diagnosis=diagnosis,
        )
        if remote_entries:
            source = "hybrid"

    payer_insights: list[dict[str, Any]] = []
    if resolved_payer:
        insight: dict[str, Any] = {"payer": resolved_payer, "source": source}
        if policy_entry:
            insight["policy_rules_ref"] = policy_entry.get("id")
            insight["criteria_count"] = len(policy_entry.get("criteria", []) or [])
        elif remote_entries:
            insight["summary"] = (
                remote_entries[0].get("memory")
                or remote_entries[0].get("chunk")
                or "Remote payer memory available."
            )
        else:
            insight["summary"] = f"No prior {resolved_payer} memory artifacts found yet."
        payer_insights.append(insight)

    patient_history = [
        {
            "mrn": entry.get("mrn"),
            "status": entry.get("status"),
            "created_at": entry.get("created_at"),
            "medication": entry.get("medication"),
        }
        for entry in matching_entries
        if entry.get("type") == "pa_outcome" and entry.get("mrn") == mrn
    ]
    if not patient_history:
        patient_history = [
            {
                "mrn": mrn,
                "summary": "No patient-specific memory artifacts found yet.",
            }
        ]

    successful_patterns = [
        {
            "field_name": field_name,
            "historical_accuracy": score,
        }
        for field_name, score in sorted(
            historical_accuracy.items(),
            key=lambda item: item[1],
            reverse=True,
        )
    ]
    if not successful_patterns and (resolved_medication or diagnosis):
        successful_patterns = [
            {
                "pattern": (
                    f"Pair {resolved_medication or 'the requested therapy'} with "
                    f"{diagnosis or 'supporting clinical evidence'} and include recent chart documentation."
                )
            }
        ]

    payload = {
        "entries": _summarize_entries(matching_entries)
        + [
            {
                "id": result.get("id"),
                "type": "remote_memory",
                "created_at": result.get("updatedAt"),
                "memory": result.get("memory") or result.get("chunk"),
                "metadata": result.get("metadata"),
            }
            for result in remote_entries
        ],
        "recent_outcome": recent_outcome,
        "historical_accuracy_by_field": historical_accuracy,
        "policy_rules_ref": (
            (policy_entry or {}).get("id")
            or (recent_outcome or {}).get("policy_rules_ref")
        ),
        "source": source,
        "payer_insights": payer_insights,
        "patient_history": patient_history,
        "successful_patterns": successful_patterns,
        "memory_enabled": bool(_api_key()),
    }
    _cache_set(cache_key, payload)
    return payload
