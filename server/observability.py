"""Laminar initialization and shared tracing helpers."""

import json
import logging
import os
from typing import Any

from tools.phi_redact import phi_redact

try:
    from lmnr import Laminar
    from lmnr.opentelemetry_lib.tracing.instruments import Instruments
except Exception:  # noqa: BLE001
    Laminar = None  # type: ignore[assignment]
    Instruments = None  # type: ignore[assignment]

logger = logging.getLogger(__name__)

_initialized = False
_PREVIEW_LIMIT = 200


def _laminar_is_initialized() -> bool:
    if Laminar is None:
        return False
    checker = getattr(Laminar, "is_initialized", None)
    if not callable(checker):
        return False
    try:
        return bool(checker())
    except Exception:  # noqa: BLE001
        logger.warning("Laminar initialization check failed", exc_info=True)
        return False


def _call_laminar(method_names: tuple[str, ...], *args: Any, **kwargs: Any) -> Any:
    if Laminar is None:
        return None
    for method_name in method_names:
        method = getattr(Laminar, method_name, None)
        if callable(method):
            return method(*args, **kwargs)
    return None


def _stringify_preview(value: Any) -> str:
    if value in (None, ""):
        return ""
    if isinstance(value, str):
        return value
    try:
        return json.dumps(value, default=str)
    except TypeError:
        return str(value)


def _redacted_preview(value: Any, demographics: dict[str, Any] | None = None) -> str:
    text = _stringify_preview(value)
    if not text:
        return ""
    return phi_redact(text, demographics)[:_PREVIEW_LIMIT]


def initialize_laminar() -> bool:
    """Initialize Laminar once for this process.

    Uses LMNR_PROJECT_API_KEY (preferred) with LAMINAR_API_KEY fallback.
    """
    global _initialized

    if _initialized:
        return True
    if Laminar is None or Instruments is None:
        logger.info("Laminar SDK not installed; tracing disabled")
        return False
    if _laminar_is_initialized():
        _initialized = True
        return True

    api_key = os.getenv("LMNR_PROJECT_API_KEY") or os.getenv("LAMINAR_API_KEY")
    if not api_key:
        logger.info("Laminar disabled: LMNR_PROJECT_API_KEY not set")
        return False

    base_url = os.getenv("LMNR_BASE_URL")
    environment = os.getenv("ENVIRONMENT", "local")

    kwargs = {
        "project_api_key": api_key,
        "disabled_instruments": {
            Instruments.BROWSER_USE,
            Instruments.BROWSER_USE_SESSION,
            Instruments.PLAYWRIGHT,
        },
        "metadata": {
            "service": "priorflow",
            "environment": environment,
        },
    }
    if base_url:
        kwargs["base_url"] = base_url

    try:
        Laminar.initialize(**kwargs)
        _initialized = True
        logger.info("Laminar initialized")
        return True
    except Exception:  # noqa: BLE001
        logger.warning("Laminar initialization failed; tracing disabled", exc_info=True)
        return False


def set_trace_metadata(metadata: dict[str, Any]) -> None:
    """Attach non-PHI metadata to the active Laminar trace."""
    if not metadata or not _laminar_is_initialized():
        return
    _call_laminar(("set_trace_metadata", "setTraceMetadata"), metadata)


def set_trace_session_id(session_id: str) -> None:
    """Attach a stable session ID to the active Laminar trace."""
    if not session_id or not _laminar_is_initialized():
        return
    _call_laminar(("set_trace_session_id", "setTraceSessionId"), session_id)


def set_redacted_previews(
    input_text: Any | None = None,
    output_text: Any | None = None,
    demographics: dict[str, Any] | None = None,
) -> None:
    """Attach PHI-redacted prompt/response previews to the active span."""
    if not _laminar_is_initialized():
        return

    attributes: dict[str, str] = {}
    input_preview = _redacted_preview(input_text, demographics)
    output_preview = _redacted_preview(output_text, demographics)
    if input_preview:
        attributes["input_preview"] = input_preview
    if output_preview:
        attributes["output_preview"] = output_preview
    if not attributes:
        return

    _call_laminar(("set_span_attributes", "setSpanAttributes"), attributes)


def shutdown_laminar() -> None:
    """Flush and shut down Laminar exporter for short-lived processes."""
    global _initialized

    if Laminar is None or not _laminar_is_initialized():
        return
    try:
        _call_laminar(("flush",))
        _call_laminar(("shutdown",))
        _initialized = False
    except Exception:  # noqa: BLE001
        logger.warning("Laminar shutdown failed", exc_info=True)
