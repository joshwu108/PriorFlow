"""Build and send PA status alert payloads via Agentmail."""

import os
from datetime import datetime, UTC

from shared.models import AlertPayload, Portal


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


def create_pa_inbox(mrn: str) -> None:
    """Create (or verify) a dedicated Agentmail inbox for a patient's PA.

    In demo mode (no AGENTMAIL_API_KEY) this is a no-op.
    """
    api_key = os.getenv("AGENTMAIL_API_KEY", "").strip()
    if not api_key:
        print(f"[alert_sender] Demo mode — inbox creation skipped for {mrn}")
        return

    try:
        import httpx

        httpx.post(
            "https://api.agentmail.to/inboxes",
            headers={"Authorization": f"Bearer {api_key}"},
            json={"mrn": mrn, "label": f"PA-{mrn}"},
            timeout=10.0,
        )
    except Exception as exc:  # noqa: BLE001
        print(f"[alert_sender] Failed to create inbox for {mrn}: {exc}")


async def send_pa_alert(payload: AlertPayload) -> bool:
    """Send alert via Agentmail. Returns True on success.

    In demo mode (no AGENTMAIL_API_KEY), logs and returns True.
    """
    api_key = os.getenv("AGENTMAIL_API_KEY", "").strip()
    if not api_key:
        print(
            f"[alert_sender] Demo mode — alert not sent: {payload.event_type} "
            f"for {payload.patient_name} ({payload.mrn})"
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
            return True
    except Exception as exc:  # noqa: BLE001
        print(f"[alert_sender] Failed to send alert: {exc}")
        return False
