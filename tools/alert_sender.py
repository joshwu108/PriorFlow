"""
Alert notification service via Agentmail.

Sends PA-related alerts (approval, denial, delay, submission, error)
and manages PA-specific inboxes for inbound email tracking.

Used by the orchestrator and agents to notify about PA status changes.
"""

import logging
import os
from datetime import datetime, UTC
from typing import Optional

import httpx

from shared.models import AlertPayload, Portal

logger = logging.getLogger(__name__)

AGENTMAIL_API_KEY = os.getenv("AGENTMAIL_API_KEY", "")
AGENTMAIL_BASE_URL = "https://api.agentmail.to/v1"


def build_approval_alert(
    patient_name: str,
    mrn: str,
    portal: Portal,
    notes: str,
) -> AlertPayload:
    """Build an AlertPayload for a PA approval."""
    return AlertPayload(
        patient_name=patient_name,
        mrn=mrn,
        event_type="approved",
        portal=portal,
        details=f"Prior authorization APPROVED for {patient_name} ({mrn}). {notes}",
        timestamp=datetime.now(UTC),
    )


def build_denial_alert(
    patient_name: str,
    mrn: str,
    portal: Portal,
    reason: str,
) -> AlertPayload:
    """Build an AlertPayload for a PA denial."""
    return AlertPayload(
        patient_name=patient_name,
        mrn=mrn,
        event_type="denied",
        portal=portal,
        details=f"Prior authorization DENIED for {patient_name} ({mrn}). Reason: {reason}",
        timestamp=datetime.now(UTC),
    )


def build_delay_alert(
    patient_name: str,
    mrn: str,
    portal: Portal,
    days: int,
) -> AlertPayload:
    """Build an AlertPayload for a PA processing delay."""
    return AlertPayload(
        patient_name=patient_name,
        mrn=mrn,
        event_type="delayed",
        portal=portal,
        details=f"PA for {patient_name} ({mrn}) has been pending for {days} days without determination.",
        timestamp=datetime.now(UTC),
    )


async def send_pa_alert(payload: AlertPayload) -> bool:
    """Send a PA alert via Agentmail.

    Always logs to console. Sends email if AGENTMAIL_API_KEY is configured.
    Returns True if the alert was sent (or logged) successfully.
    """
    # Always log to console
    print(f"[ALERT] {payload.event_type.upper()}: {payload.details}")

    if not AGENTMAIL_API_KEY:
        logger.info("Agentmail not configured, alert logged to console only")
        return True

    try:
        inbox_address = f"pa-{payload.mrn.lower()}@agentmail.to"
        email_body = (
            f"PriorFlow Alert: {payload.event_type.upper()}\n\n"
            f"Patient: {payload.patient_name}\n"
            f"MRN: {payload.mrn}\n"
            f"Portal: {payload.portal.value}\n"
            f"Time: {payload.timestamp.isoformat()}\n\n"
            f"{payload.details}"
        )

        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.post(
                f"{AGENTMAIL_BASE_URL}/send",
                json={
                    "from": inbox_address,
                    "to": inbox_address,
                    "subject": f"PA {payload.event_type.upper()}: {payload.patient_name} ({payload.mrn})",
                    "body": email_body,
                },
                headers={"Authorization": f"Bearer {AGENTMAIL_API_KEY}"},
            )
            response.raise_for_status()
        return True
    except Exception:
        logger.warning("Failed to send Agentmail alert", exc_info=True)
        return True  # Non-blocking: alert failure shouldn't break the flow


def create_pa_inbox(mrn: str) -> Optional[str]:
    """Create (or ensure) an Agentmail inbox for a PA case.

    Inbox username follows the pattern: pa-{mrn_lowercase}
    Returns the inbox address or None if Agentmail is not configured.
    """
    if not AGENTMAIL_API_KEY:
        logger.info("Agentmail not configured, skipping inbox creation for %s", mrn)
        return None

    inbox_username = f"pa-{mrn.lower()}"
    logger.info("PA inbox: %s@agentmail.to", inbox_username)

    try:
        # Best-effort inbox creation — Agentmail auto-creates on first use
        import httpx as _httpx
        with _httpx.Client(timeout=10.0) as client:
            client.post(
                f"{AGENTMAIL_BASE_URL}/inboxes",
                json={"username": inbox_username},
                headers={"Authorization": f"Bearer {AGENTMAIL_API_KEY}"},
            )
    except Exception:
        logger.debug("Inbox creation request failed (may already exist)", exc_info=True)

    return f"{inbox_username}@agentmail.to"


async def get_pa_email_history(mrn: str) -> list[dict]:
    """Retrieve email thread history for a PA case from Agentmail.

    Returns a list of email message dicts, or an empty list if
    Agentmail is not configured or the request fails.
    """
    if not AGENTMAIL_API_KEY:
        return []

    inbox_username = f"pa-{mrn.lower()}"

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(
                f"{AGENTMAIL_BASE_URL}/inboxes/{inbox_username}/messages",
                headers={"Authorization": f"Bearer {AGENTMAIL_API_KEY}"},
            )
            response.raise_for_status()
            data = response.json()
            return data.get("messages", data) if isinstance(data, dict) else data
    except Exception:
        logger.warning("Failed to fetch email history for %s", mrn, exc_info=True)
        return []
