"""Build and send PA status alert payloads via Agentmail."""

import logging
import os
from datetime import datetime, UTC

from shared.models import AlertPayload, Portal

logger = logging.getLogger(__name__)


def build_approval_alert(
    patient_name: str, mrn: str, portal: Portal, details: str
) -> AlertPayload:
    return AlertPayload(
        patient_name=patient_name,
        mrn=mrn,
        event_type="approved",
        portal=portal,
        details=details,
        timestamp=datetime.now(UTC),
    )


def build_denial_alert(
    patient_name: str, mrn: str, portal: Portal, details: str
) -> AlertPayload:
    return AlertPayload(
        patient_name=patient_name,
        mrn=mrn,
        event_type="denied",
        portal=portal,
        details=details,
        timestamp=datetime.now(UTC),
    )


def build_delay_alert(
    patient_name: str, mrn: str, portal: Portal, days: int
) -> AlertPayload:
    return AlertPayload(
        patient_name=patient_name,
        mrn=mrn,
        event_type="delayed",
        portal=portal,
        details=f"PA determination delayed by {days} days",
        timestamp=datetime.now(UTC),
    )


def create_pa_inbox(mrn: str) -> bool:
    """Create (or verify) a dedicated Agentmail inbox for a patient's PA.

    In demo mode (no AGENTMAIL_API_KEY) this is a no-op.
    """
    api_key = os.getenv("AGENTMAIL_API_KEY", "").strip()
    if not api_key:
        logger.info(
            "Agentmail inbox creation skipped in demo mode for %s",
            mrn,
            extra={"mrn": mrn, "component": "agentmail", "action": "create_inbox"},
        )
        return True

    try:
        import httpx

        response = httpx.post(
            "https://api.agentmail.to/inboxes",
            headers={"Authorization": f"Bearer {api_key}"},
            json={"mrn": mrn, "label": f"PA-{mrn}"},
            timeout=10.0,
        )
        response.raise_for_status()
        logger.info(
            "Created or verified Agentmail inbox for %s",
            mrn,
            extra={"mrn": mrn, "component": "agentmail", "action": "create_inbox"},
        )
        return True
    except Exception:  # noqa: BLE001
        logger.warning(
            "Failed to create Agentmail inbox for %s",
            mrn,
            extra={"mrn": mrn, "component": "agentmail", "action": "create_inbox"},
            exc_info=True,
        )
        return False


async def send_pa_alert(payload: AlertPayload) -> bool:
    """Send alert via Agentmail. Returns True on success.

    In demo mode (no AGENTMAIL_API_KEY), logs and returns True.
    """
    api_key = os.getenv("AGENTMAIL_API_KEY", "").strip()
    if not api_key:
        logger.info(
            "Agentmail alert skipped in demo mode: %s for %s",
            payload.event_type,
            payload.mrn,
            extra={
                "mrn": payload.mrn,
                "component": "agentmail",
                "action": "send_alert",
                "event_type": payload.event_type,
            },
        )
        return True

    try:
        import httpx

        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.post(
                "https://api.agentmail.to/send",
                headers={"Authorization": f"Bearer {api_key}"},
                json=payload.model_dump(mode="json"),
            )
            response.raise_for_status()
            logger.info(
                "Sent Agentmail alert %s for %s",
                payload.event_type,
                payload.mrn,
                extra={
                    "mrn": payload.mrn,
                    "component": "agentmail",
                    "action": "send_alert",
                    "event_type": payload.event_type,
                },
            )
            return True
    except Exception:  # noqa: BLE001
        logger.warning(
            "Failed to send Agentmail alert %s for %s",
            payload.event_type,
            payload.mrn,
            extra={
                "mrn": payload.mrn,
                "component": "agentmail",
                "action": "send_alert",
                "event_type": payload.event_type,
            },
            exc_info=True,
        )
        return False


def get_pa_email_history(mrn: str) -> list[dict[str, str]]:
    """Return inbox history for a PA case.

    The mailbox history endpoint is not wired in local demo mode yet, so we
    expose a stable empty-state contract for the frontend and tests.
    """
    api_key = os.getenv("AGENTMAIL_API_KEY", "").strip()
    if not api_key:
        logger.info(
            "Agentmail history lookup skipped in demo mode for %s",
            mrn,
            extra={"mrn": mrn, "component": "agentmail", "action": "get_email_history"},
        )
        return []

    logger.info(
        "Agentmail history lookup not yet implemented for %s",
        mrn,
        extra={"mrn": mrn, "component": "agentmail", "action": "get_email_history"},
    )
    return []
