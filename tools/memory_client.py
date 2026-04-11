"""
Supermemory integration for PA workflow memory and insights.

Stores PA outcomes and retrieves payer-specific insights to
enrich justification generation and improve submission quality.

Optional integration — cleanly disabled when SUPERMEMORY_API_KEY is absent.
"""

import logging
import os
from typing import Optional

import httpx

logger = logging.getLogger(__name__)

SUPERMEMORY_API_KEY = os.getenv("SUPERMEMORY_API_KEY", "")
SUPERMEMORY_BASE_URL = os.getenv("SUPERMEMORY_BASE_URL", "https://api.supermemory.ai/v1")


async def get_memory_insights(
    mrn: str,
    payer: Optional[str] = None,
    medication: Optional[str] = None,
    diagnosis: Optional[str] = None,
) -> dict:
    """Retrieve PA workflow insights from Supermemory.

    Returns a dict with:
    - payer_insights: Known payer-specific requirements and patterns
    - patient_history: Previous PA outcomes for this patient
    - successful_patterns: Strategies that led to approvals
    - memory_enabled: Whether Supermemory is configured
    """
    if not SUPERMEMORY_API_KEY:
        return {
            "payer_insights": [],
            "patient_history": [],
            "successful_patterns": [],
            "memory_enabled": False,
        }

    try:
        query_parts = [f"PA insights for MRN {mrn}"]
        if payer:
            query_parts.append(f"payer: {payer}")
        if medication:
            query_parts.append(f"medication: {medication}")
        if diagnosis:
            query_parts.append(f"diagnosis: {diagnosis}")

        async with httpx.AsyncClient(timeout=15.0) as client:
            response = await client.post(
                f"{SUPERMEMORY_BASE_URL}/search",
                json={"query": " | ".join(query_parts), "limit": 10},
                headers={"Authorization": f"Bearer {SUPERMEMORY_API_KEY}"},
            )
            response.raise_for_status()
            results = response.json()

        return {
            "payer_insights": _filter_by_type(results, "payer"),
            "patient_history": _filter_by_type(results, "patient"),
            "successful_patterns": _filter_by_type(results, "pattern"),
            "memory_enabled": True,
        }
    except Exception:
        logger.warning("Failed to fetch memory insights", exc_info=True)
        return {
            "payer_insights": [],
            "patient_history": [],
            "successful_patterns": [],
            "memory_enabled": True,  # Configured but errored
        }


async def store_pa_outcome(mrn: str, outcome_data: dict) -> bool:
    """Store a PA outcome in Supermemory for future reference.

    Captures approval/denial patterns, justification strategies,
    and payer-specific behaviors to improve future submissions.

    Returns True if stored successfully, False otherwise.
    """
    if not SUPERMEMORY_API_KEY:
        logger.info("Supermemory not configured, skipping outcome storage for %s", mrn)
        return False

    try:
        content = (
            f"PA Outcome for MRN {mrn}: "
            f"Status={outcome_data.get('status', 'unknown')}, "
            f"Medication={outcome_data.get('medication_or_procedure', 'unknown')}, "
            f"Portal={outcome_data.get('portal', 'unknown')}, "
            f"Fields filled={len(outcome_data.get('fields_filled', []))}, "
            f"Gaps={len(outcome_data.get('gaps_detected', []))}"
        )
        if outcome_data.get("justification_summary"):
            content += f"\nJustification: {outcome_data['justification_summary'][:500]}"

        async with httpx.AsyncClient(timeout=15.0) as client:
            response = await client.post(
                f"{SUPERMEMORY_BASE_URL}/memories",
                json={
                    "content": content,
                    "metadata": {
                        "type": "pa_outcome",
                        "mrn": mrn,
                        "status": outcome_data.get("status"),
                        "portal": outcome_data.get("portal"),
                    },
                },
                headers={"Authorization": f"Bearer {SUPERMEMORY_API_KEY}"},
            )
            response.raise_for_status()
        return True
    except Exception:
        logger.warning("Failed to store PA outcome in Supermemory", exc_info=True)
        return False


def _filter_by_type(results: dict, type_prefix: str) -> list[dict]:
    """Filter Supermemory search results by metadata type prefix."""
    items = results.get("results", results.get("data", []))
    if not isinstance(items, list):
        return []
    return [
        item for item in items
        if isinstance(item, dict) and
        str(item.get("metadata", {}).get("type", "")).startswith(type_prefix)
    ]
