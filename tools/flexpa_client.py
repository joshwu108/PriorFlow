"""
Flexpa FHIR client for optional coverage and claims enrichment.

Queries Flexpa API for FHIR-formatted coverage, EOB, and claims data.
Optional integration — cleanly disabled when FLEXPA_SECRET_KEY is absent.

Currently not wired into the active agent path but available for
supplementary data enrichment.
"""

import logging
import os
from typing import Optional

import httpx

logger = logging.getLogger(__name__)

FLEXPA_API_URL = "https://api.flexpa.com/fhir"


def _extract_entries(bundle: Optional[dict]) -> list[dict]:
    """Extract resource entries from a FHIR Bundle.

    Returns a list of resource dicts from the Bundle's entry array.
    Handles None input, non-Bundle types, missing entries, and
    entries without a resource key.
    """
    if not bundle or not isinstance(bundle, dict):
        return []

    if bundle.get("resourceType") != "Bundle":
        return []

    entries = bundle.get("entry", [])
    if not isinstance(entries, list):
        return []

    return [
        entry["resource"]
        for entry in entries
        if isinstance(entry, dict) and "resource" in entry
    ]


class FlexpaClient:
    """Client for Flexpa FHIR API access."""

    def __init__(self):
        self.secret_key = os.getenv("FLEXPA_SECRET_KEY", "")

    @property
    def enabled(self) -> bool:
        return bool(self.secret_key)

    async def get_coverage(self, access_token: str) -> list[dict]:
        """Fetch Coverage resources for a patient."""
        if not self.enabled:
            return []

        try:
            bundle = await self._get(f"{FLEXPA_API_URL}/Coverage", access_token)
            return _extract_entries(bundle)
        except Exception:
            logger.warning("Failed to fetch coverage from Flexpa", exc_info=True)
            return []

    async def get_eob(self, access_token: str) -> list[dict]:
        """Fetch ExplanationOfBenefit resources for a patient."""
        if not self.enabled:
            return []

        try:
            bundle = await self._get(f"{FLEXPA_API_URL}/ExplanationOfBenefit", access_token)
            return _extract_entries(bundle)
        except Exception:
            logger.warning("Failed to fetch EOB from Flexpa", exc_info=True)
            return []

    async def _get(self, url: str, access_token: str) -> dict:
        """Make authenticated GET request to Flexpa FHIR API."""
        async with httpx.AsyncClient(timeout=15.0) as client:
            response = await client.get(
                url,
                headers={
                    "Authorization": f"Bearer {access_token}",
                    "x-flexpa-secret": self.secret_key,
                },
            )
            response.raise_for_status()
            return response.json()
