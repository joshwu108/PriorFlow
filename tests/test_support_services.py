import importlib
import logging
import sys
import types
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

import server.main as main
import server.observability as observability
from server.auth import require_api_key
from server.config import settings
from server.services.notification import send_alert
from shared.models import AlertPayload, Portal


@pytest.mark.asyncio
async def test_require_api_key_skips_when_disabled(monkeypatch):
    monkeypatch.setattr(settings, "PRIORFLOW_API_KEY", "")

    assert await require_api_key(None) is None


@pytest.mark.asyncio
async def test_require_api_key_rejects_invalid_key(monkeypatch):
    monkeypatch.setattr(settings, "PRIORFLOW_API_KEY", "expected")

    with pytest.raises(Exception) as exc_info:
        await require_api_key("wrong")

    assert exc_info.value.status_code == 403
    assert exc_info.value.detail == "Invalid API key"


@pytest.mark.asyncio
async def test_send_alert_returns_true_and_logs(caplog):
    payload = AlertPayload(
        patient_name="Jane Doe",
        mrn="MRN-001",
        event_type="submitted",
        portal=Portal.COVERMYMEDS,
        details="PA submitted",
        timestamp=datetime.now(UTC),
    )

    with caplog.at_level(logging.INFO, logger="server.services.notification"):
        result = await send_alert(payload)

    assert result is True
    assert "Notification stub invoked for MRN-001" in caplog.text


def test_initialize_laminar_returns_false_when_sdk_missing(monkeypatch):
    monkeypatch.setattr(observability, "Laminar", None)
    monkeypatch.setattr(observability, "Instruments", None)
    monkeypatch.setattr(observability, "_initialized", False)

    assert observability.initialize_laminar() is False


def test_initialize_laminar_returns_true_when_already_initialized(monkeypatch):
    class FakeLaminar:
        @staticmethod
        def is_initialized():
            return True

    monkeypatch.setattr(observability, "Laminar", FakeLaminar)
    monkeypatch.setattr(observability, "Instruments", SimpleNamespace())
    monkeypatch.setattr(observability, "_initialized", False)

    assert observability.initialize_laminar() is True
    assert observability._initialized is True


def test_initialize_laminar_short_circuits_when_flag_already_set(monkeypatch):
    monkeypatch.setattr(observability, "_initialized", True)
    monkeypatch.setattr(observability, "Laminar", object())
    monkeypatch.setattr(observability, "Instruments", object())

    assert observability.initialize_laminar() is True


def test_initialize_laminar_returns_false_without_api_key(monkeypatch):
    class FakeLaminar:
        @staticmethod
        def is_initialized():
            return False

    monkeypatch.setattr(observability, "Laminar", FakeLaminar)
    monkeypatch.setattr(observability, "Instruments", SimpleNamespace(BROWSER_USE="browser", BROWSER_USE_SESSION="session", PLAYWRIGHT="playwright"))
    monkeypatch.setattr(observability, "_initialized", False)
    monkeypatch.delenv("LMNR_PROJECT_API_KEY", raising=False)
    monkeypatch.delenv("LAMINAR_API_KEY", raising=False)

    assert observability.initialize_laminar() is False


def test_initialize_laminar_success(monkeypatch):
    class FakeLaminar:
        initialized = False
        kwargs = None

        @classmethod
        def is_initialized(cls):
            return cls.initialized

        @classmethod
        def initialize(cls, **kwargs):
            cls.kwargs = kwargs
            cls.initialized = True

    instruments = SimpleNamespace(
        BROWSER_USE="browser",
        BROWSER_USE_SESSION="session",
        PLAYWRIGHT="playwright",
    )

    monkeypatch.setattr(observability, "Laminar", FakeLaminar)
    monkeypatch.setattr(observability, "Instruments", instruments)
    monkeypatch.setattr(observability, "_initialized", False)
    monkeypatch.setenv("LMNR_PROJECT_API_KEY", "lmnr-key")
    monkeypatch.setenv("LMNR_BASE_URL", "https://laminar.example")
    monkeypatch.setenv("ENVIRONMENT", "test")

    assert observability.initialize_laminar() is True
    assert FakeLaminar.kwargs["project_api_key"] == "lmnr-key"
    assert FakeLaminar.kwargs["base_url"] == "https://laminar.example"
    assert FakeLaminar.kwargs["metadata"]["environment"] == "test"
    assert FakeLaminar.kwargs["disabled_instruments"] == {
        instruments.BROWSER_USE,
        instruments.BROWSER_USE_SESSION,
        instruments.PLAYWRIGHT,
    }


def test_initialize_laminar_handles_initialize_failure(monkeypatch):
    class FakeLaminar:
        @staticmethod
        def is_initialized():
            return False

        @staticmethod
        def initialize(**_kwargs):
            raise RuntimeError("boom")

    monkeypatch.setattr(observability, "Laminar", FakeLaminar)
    monkeypatch.setattr(
        observability,
        "Instruments",
        SimpleNamespace(BROWSER_USE="browser", BROWSER_USE_SESSION="session", PLAYWRIGHT="playwright"),
    )
    monkeypatch.setattr(observability, "_initialized", False)
    monkeypatch.setenv("LAMINAR_API_KEY", "legacy-key")

    assert observability.initialize_laminar() is False


def test_observability_module_can_import_sdk_variant(monkeypatch):
    fake_lmnr = types.ModuleType("lmnr")

    class FakeLaminar:
        @staticmethod
        def is_initialized():
            return False

    fake_lmnr.Laminar = FakeLaminar
    fake_pkg = types.ModuleType("lmnr.opentelemetry_lib")
    fake_tracing = types.ModuleType("lmnr.opentelemetry_lib.tracing")
    fake_instruments_mod = types.ModuleType("lmnr.opentelemetry_lib.tracing.instruments")
    fake_instruments_mod.Instruments = SimpleNamespace(
        BROWSER_USE="browser",
        BROWSER_USE_SESSION="session",
        PLAYWRIGHT="playwright",
    )

    with monkeypatch.context() as ctx:
        ctx.setitem(sys.modules, "lmnr", fake_lmnr)
        ctx.setitem(sys.modules, "lmnr.opentelemetry_lib", fake_pkg)
        ctx.setitem(sys.modules, "lmnr.opentelemetry_lib.tracing", fake_tracing)
        ctx.setitem(sys.modules, "lmnr.opentelemetry_lib.tracing.instruments", fake_instruments_mod)
        reloaded = importlib.reload(observability)
        assert reloaded.Laminar is FakeLaminar
        assert reloaded.Instruments is fake_instruments_mod.Instruments

    importlib.reload(observability)


def test_shutdown_laminar_flushes_and_shuts_down(monkeypatch):
    calls: list[str] = []

    class FakeLaminar:
        @staticmethod
        def is_initialized():
            return True

        @staticmethod
        def flush():
            calls.append("flush")

        @staticmethod
        def shutdown():
            calls.append("shutdown")

    monkeypatch.setattr(observability, "Laminar", FakeLaminar)

    observability.shutdown_laminar()

    assert calls == ["flush", "shutdown"]


def test_shutdown_laminar_noops_when_uninitialized(monkeypatch):
    class FakeLaminar:
        @staticmethod
        def is_initialized():
            return False

    monkeypatch.setattr(observability, "Laminar", FakeLaminar)

    observability.shutdown_laminar()


def test_shutdown_laminar_logs_failure(monkeypatch, caplog):
    class FakeLaminar:
        @staticmethod
        def is_initialized():
            return True

        @staticmethod
        def flush():
            raise RuntimeError("flush failed")

        @staticmethod
        def shutdown():
            return None

    monkeypatch.setattr(observability, "Laminar", FakeLaminar)

    with caplog.at_level(logging.WARNING, logger="server.observability"):
        observability.shutdown_laminar()

    assert "Laminar shutdown failed" in caplog.text


def test_frontend_url_added_to_cors_origins(monkeypatch):
    with monkeypatch.context() as ctx:
        ctx.setattr(main.settings, "FRONTEND_URL", "https://frontend.example")
        ctx.setattr(main.settings, "ALLOWED_HOSTS", "api.example,localhost")
        reloaded = importlib.reload(main)
        assert "https://frontend.example" in reloaded._origins
        assert any(m.cls.__name__ == "TrustedHostMiddleware" for m in reloaded.app.user_middleware)

    importlib.reload(main)


def test_agentmail_webhook_dispatches_status_check(monkeypatch):
    client = TestClient(main.app)
    captured: dict[str, str] = {}

    async def fake_dispatch(mrn: str):
        captured["mrn"] = mrn
        return "run-1"

    monkeypatch.setattr("server.services.orchestrator.dispatch_status_check", fake_dispatch)

    response = client.post(
        "/api/webhooks/agentmail",
        json={"inbox": {"username": "pa-mrn-001"}},
    )

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert captured["mrn"] == "MRN-001"


def test_agentmail_webhook_rejects_invalid_secret(monkeypatch):
    client = TestClient(main.app)
    monkeypatch.setattr(main.settings, "AGENTMAIL_WEBHOOK_SECRET", "secret")

    response = client.post(
        "/api/webhooks/agentmail",
        json={"inbox": {"username": "pa-mrn-001"}},
        headers={"X-Priorflow-Webhook-Secret": "wrong"},
    )

    assert response.status_code == 403
    assert response.json()["detail"] == "Invalid webhook authentication"


def test_agentmail_webhook_handles_dispatch_failure(monkeypatch, caplog):
    client = TestClient(main.app)

    async def fake_dispatch(_mrn: str):
        raise RuntimeError("dispatch failed")

    monkeypatch.setattr("server.services.orchestrator.dispatch_status_check", fake_dispatch)

    with caplog.at_level(logging.WARNING, logger="server.main"):
        response = client.post(
            "/api/webhooks/agentmail",
            json={"inbox": {"username": "pa-mrn-001"}},
        )

    assert response.status_code == 200
    assert "Failed to dispatch status check from webhook" in caplog.text


@pytest.mark.asyncio
async def test_on_shutdown_calls_shutdown_laminar(monkeypatch):
    called = {"value": False}

    def fake_shutdown():
        called["value"] = True

    monkeypatch.setattr(main, "shutdown_laminar", fake_shutdown)

    await main.on_shutdown()

    assert called["value"] is True
