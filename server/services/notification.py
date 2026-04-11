"""
Notification service — sends alerts via Agentmail.

Owned by Dev 1. Skeleton for Phase 3 implementation.
"""

import logging

from shared.models import AlertPayload

logger = logging.getLogger(__name__)


async def send_alert(payload: AlertPayload) -> bool:
    """Send a PA status alert via Agentmail.

    TODO: Dev 1 — Implement in Phase 3:
    1. Format email from AlertPayload
    2. Call Agentmail API to send
    3. Return success/failure
    """
    logger.info(
        "Notification stub invoked for %s on %s",
        payload.mrn,
        payload.portal.value,
        extra={
            "mrn": payload.mrn,
            "component": "notification",
            "action": "send_alert",
            "event_type": payload.event_type,
        },
    )
    return True
