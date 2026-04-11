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
