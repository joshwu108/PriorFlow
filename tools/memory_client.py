"""Supermemory integration for storing PA outcomes for future recall."""

import os
from typing import Any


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
        return True
    except Exception as exc:  # noqa: BLE001
        print(f"[memory_client] Failed to store PA outcome: {exc}")
        return False
