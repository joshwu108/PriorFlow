"""Supermemory integration for storing PA outcomes for future recall."""

import logging
import os
from typing import Any

logger = logging.getLogger(__name__)


def store_pa_outcome(
    mrn: str,
    payer: str,
    medication: str,
    status: str,
    justification: str,
) -> bool:
    """Store a PA submission outcome in Supermemory.

    In demo mode (no SUPERMEMORY_API_KEY) this is a no-op that returns True.
    """
    api_key = os.getenv("SUPERMEMORY_API_KEY", "").strip()
    if not api_key:
        logger.debug(
            "Supermemory persistence skipped in demo mode for %s",
            mrn,
            extra={"mrn": mrn, "component": "supermemory", "action": "store_pa_outcome"},
        )
        return True

    try:
        import httpx

        payload: dict[str, Any] = {
            "content": (
                f"PA outcome for {mrn} ({payer}): {medication} — {status}. "
                f"Justification: {justification[:500]}"
            ),
            "metadata": {
                "mrn": mrn,
                "payer": payer,
                "medication": medication,
                "status": status,
            },
        }
        response = httpx.post(
            "https://api.supermemory.ai/v1/memories",
            headers={"Authorization": f"Bearer {api_key}"},
            json=payload,
            timeout=10.0,
        )
        response.raise_for_status()
        logger.info(
            "Stored PA outcome in Supermemory for %s",
            mrn,
            extra={"mrn": mrn, "component": "supermemory", "action": "store_pa_outcome"},
        )
        return True
    except Exception:  # noqa: BLE001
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
    """Return a lightweight memory summary for the review UI.

    The live Supermemory retrieval workflow is not yet wired to a stable search
    endpoint, so we return a deterministic scaffold that keeps the API contract
    stable in both demo mode and configured environments.
    """
    memory_enabled = bool(os.getenv("SUPERMEMORY_API_KEY", "").strip())

    payer_insights: list[dict[str, str]] = []
    if payer:
        payer_insights.append(
            {
                "payer": payer,
                "summary": (
                    f"Reuse known {payer} documentation patterns when similar PA "
                    "submissions are encountered."
                ),
            }
        )

    patient_history = [
        {
            "mrn": mrn,
            "summary": (
                "Supermemory is ready for historical recall."
                if memory_enabled
                else "Supermemory is running in demo mode; no persisted history is available."
            ),
        }
    ]

    successful_patterns: list[dict[str, str]] = []
    if medication or diagnosis:
        successful_patterns.append(
            {
                "pattern": (
                    f"Pair {medication or 'the requested therapy'} with "
                    f"{diagnosis or 'supporting clinical evidence'} and include "
                    "recent chart documentation."
                ),
            }
        )

    return {
        "payer_insights": payer_insights,
        "patient_history": patient_history,
        "successful_patterns": successful_patterns,
        "memory_enabled": memory_enabled,
    }
