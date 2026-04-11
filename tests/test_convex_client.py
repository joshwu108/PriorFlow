"""
Mock-based integration tests for ConvexClient.

Tests verify:
  • Correct HTTP payload construction for mutation() and query()
  • Proper camelCase key conversion in db_client helpers
  • Error propagation on Convex-level errors and HTTP errors
  • Disabled-state behaviour (no base_url / deploy_key configured)
  • Fallback path in save_pa_request (upsert → create)
  • Null-optional omission in eligibility and PA request payloads
"""

from __future__ import annotations

import pytest
from datetime import datetime, UTC
from unittest.mock import AsyncMock, MagicMock, patch

from server.services.convex_client import ConvexClient
from shared.models import (
    EligibilityResult,
    PARequest,
    PAStatusEnum,
    PAStatusUpdate,
    Portal,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_client(base_url: str = "https://convex.example", deploy_key: str = "dev:test") -> ConvexClient:
    """Return a ConvexClient with test credentials bypassing env lookup."""
    client = object.__new__(ConvexClient)
    client.base_url = base_url
    client.deploy_key = deploy_key
    return client


def _mock_http_response(payload: dict):
    """Return an async-context-manager mock that returns `payload` from .json()."""
    mock_response = MagicMock()
    mock_response.raise_for_status = MagicMock(return_value=None)
    mock_response.json.return_value = payload

    mock_session = AsyncMock()
    mock_session.post = AsyncMock(return_value=mock_response)

    mock_cm = MagicMock()
    mock_cm.__aenter__ = AsyncMock(return_value=mock_session)
    mock_cm.__aexit__ = AsyncMock(return_value=None)
    return mock_cm, mock_session


# ---------------------------------------------------------------------------
# ConvexClient.enabled property
# ---------------------------------------------------------------------------


def test_enabled_when_configured():
    client = _make_client()
    assert client.enabled is True


def test_disabled_when_missing_base_url():
    client = _make_client(base_url="", deploy_key="dev:test")
    assert client.enabled is False


def test_disabled_when_missing_deploy_key():
    client = _make_client(base_url="https://convex.example", deploy_key="")
    assert client.enabled is False


# ---------------------------------------------------------------------------
# ConvexClient.mutation — payload structure
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_mutation_posts_to_correct_endpoint():
    client = _make_client()
    mock_cm, mock_session = _mock_http_response({"value": "doc_1"})

    with patch("server.services.convex_client.httpx.AsyncClient", return_value=mock_cm):
        await client.mutation("patients:upsertByMrn", {"mrn": "MRN-00421"})

    call_args = mock_session.post.call_args
    url: str = call_args[0][0]
    assert url.endswith("/api/mutation")


@pytest.mark.asyncio
async def test_mutation_sends_function_name_in_path_key():
    client = _make_client()
    mock_cm, mock_session = _mock_http_response({"value": "doc_1"})

    with patch("server.services.convex_client.httpx.AsyncClient", return_value=mock_cm):
        await client.mutation("patients:upsertByMrn", {"mrn": "MRN-00421"})

    payload = mock_session.post.call_args.kwargs["json"]
    assert payload["path"] == "patients:upsertByMrn"


@pytest.mark.asyncio
async def test_mutation_includes_args_in_body():
    client = _make_client()
    mock_cm, mock_session = _mock_http_response({"value": "doc_1"})
    args = {"mrn": "MRN-00421", "firstName": "Alex"}

    with patch("server.services.convex_client.httpx.AsyncClient", return_value=mock_cm):
        await client.mutation("patients:upsertByMrn", args)

    payload = mock_session.post.call_args.kwargs["json"]
    assert payload["args"] == args


@pytest.mark.asyncio
async def test_mutation_sends_authorization_header():
    client = _make_client(deploy_key="dev:secret-key")
    mock_cm, mock_session = _mock_http_response({"value": "doc_1"})

    with patch("server.services.convex_client.httpx.AsyncClient", return_value=mock_cm):
        await client.mutation("fn:name", {})

    headers = mock_session.post.call_args.kwargs["headers"]
    assert headers["Authorization"] == "Convex dev:secret-key"


@pytest.mark.asyncio
async def test_mutation_returns_value_field():
    client = _make_client()
    mock_cm, _ = _mock_http_response({"value": "returned-id"})

    with patch("server.services.convex_client.httpx.AsyncClient", return_value=mock_cm):
        result = await client.mutation("fn:name", {})

    assert result == "returned-id"


@pytest.mark.asyncio
async def test_mutation_raises_on_convex_error_status():
    client = _make_client()
    mock_cm, _ = _mock_http_response({"status": "error", "errorMessage": "function not found"})

    with patch("server.services.convex_client.httpx.AsyncClient", return_value=mock_cm):
        with pytest.raises(RuntimeError, match="function not found"):
            await client.mutation("badFn:name", {})


@pytest.mark.asyncio
async def test_mutation_raises_http_error():
    client = _make_client()
    mock_response = MagicMock()
    import httpx
    mock_response.raise_for_status.side_effect = httpx.HTTPStatusError(
        "404", request=MagicMock(), response=MagicMock()
    )
    mock_session = AsyncMock()
    mock_session.post = AsyncMock(return_value=mock_response)
    mock_cm = MagicMock()
    mock_cm.__aenter__ = AsyncMock(return_value=mock_session)
    mock_cm.__aexit__ = AsyncMock(return_value=None)

    with patch("server.services.convex_client.httpx.AsyncClient", return_value=mock_cm):
        with pytest.raises(httpx.HTTPStatusError):
            await client.mutation("fn:name", {})


# ---------------------------------------------------------------------------
# ConvexClient.query — mirrors mutation behaviour
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_query_posts_to_api_query_endpoint():
    client = _make_client()
    mock_cm, mock_session = _mock_http_response({"value": [{"mrn": "MRN-00421"}]})

    with patch("server.services.convex_client.httpx.AsyncClient", return_value=mock_cm):
        await client.query("patients:list", {})

    url: str = mock_session.post.call_args[0][0]
    assert url.endswith("/api/query")


@pytest.mark.asyncio
async def test_query_sends_correct_function_name():
    client = _make_client()
    mock_cm, mock_session = _mock_http_response({"value": []})

    with patch("server.services.convex_client.httpx.AsyncClient", return_value=mock_cm):
        await client.query("patients:getByMrn", {"mrn": "MRN-00421"})

    payload = mock_session.post.call_args.kwargs["json"]
    assert payload["path"] == "patients:getByMrn"


# ---------------------------------------------------------------------------
# Disabled-client guard
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_mutation_raises_when_client_disabled():
    client = _make_client(base_url="", deploy_key="")
    with pytest.raises(RuntimeError, match="Convex not configured"):
        await client.mutation("fn:name", {})


@pytest.mark.asyncio
async def test_query_raises_when_client_disabled():
    client = _make_client(base_url="", deploy_key="")
    with pytest.raises(RuntimeError, match="Convex not configured"):
        await client.query("fn:name", {})


# ---------------------------------------------------------------------------
# db_client helpers — Convex payload correctness
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_save_eligibility_calls_correct_mutation(monkeypatch):
    """save_eligibility_result uses the eligibilityChecks:upsert mutation."""
    import tools.db_client as db_client

    monkeypatch.setattr(db_client.convex_client, "base_url", "https://convex.example")
    monkeypatch.setattr(db_client.convex_client, "deploy_key", "dev:test")

    captured: dict = {}

    async def fake_mutation(fn: str, args: dict):
        captured.setdefault("calls", []).append(fn)
        captured["last_args"] = args
        return "doc_1"

    async def fake_ensure(**_kw):
        return True

    monkeypatch.setattr(db_client.convex_client, "mutation", fake_mutation)
    monkeypatch.setattr(db_client, "ensure_pa_request_entry", fake_ensure)

    result = EligibilityResult(
        mrn="MRN-00421",
        portal=Portal.STEDI,
        payer="Aetna",
        coverage_active=True,
        pa_required=True,
        checked_at=datetime.now(UTC),
    )
    await db_client.save_eligibility_result(result)

    assert "eligibilityChecks:upsert" in captured["calls"]
    args = captured["last_args"]
    assert args["mrn"] == "MRN-00421"
    assert args["coverageActive"] is True
    assert args["paRequired"] is True


@pytest.mark.asyncio
async def test_save_eligibility_omits_none_optional_fields(monkeypatch):
    """None optional fields must be absent from the Convex payload."""
    import tools.db_client as db_client

    monkeypatch.setattr(db_client.convex_client, "base_url", "https://convex.example")
    monkeypatch.setattr(db_client.convex_client, "deploy_key", "dev:test")

    captured: dict = {}

    async def fake_mutation(fn: str, args: dict):
        if fn == "eligibilityChecks:upsert":
            captured["args"] = args
        return "doc_1"

    async def fake_ensure(**_kw):
        return True

    monkeypatch.setattr(db_client.convex_client, "mutation", fake_mutation)
    monkeypatch.setattr(db_client, "ensure_pa_request_entry", fake_ensure)

    result = EligibilityResult(
        mrn="MRN-00421",
        portal=Portal.STEDI,
        payer="Aetna",
        coverage_active=True,
        copay=None,
        deductible=None,
        out_of_pocket_max=None,
        pa_required=False,
        pa_required_reason=None,
        raw_response=None,
        checked_at=datetime.now(UTC),
    )
    await db_client.save_eligibility_result(result)

    args = captured["args"]
    assert "copay" not in args
    assert "deductible" not in args
    assert "outOfPocketMax" not in args
    assert "paRequiredReason" not in args
    assert "rawResponse" not in args


@pytest.mark.asyncio
async def test_save_pa_request_calls_upsert_mutation(monkeypatch):
    """save_pa_request uses paRequests:upsertByMrnPortal."""
    import tools.db_client as db_client

    monkeypatch.setattr(db_client.convex_client, "base_url", "https://convex.example")
    monkeypatch.setattr(db_client.convex_client, "deploy_key", "dev:test")

    captured: dict = {}

    async def fake_mutation(fn: str, args: dict):
        captured.setdefault("calls", []).append(fn)
        captured["last_args"] = args
        return "doc_1"

    monkeypatch.setattr(db_client.convex_client, "mutation", fake_mutation)

    now = datetime.now(UTC)
    request = PARequest(
        mrn="MRN-00421",
        portal=Portal.COVERMYMEDS,
        medication_or_procedure="Humira 40mg",
        status=PAStatusEnum.SUBMITTED,
        fields_filled=["patient_name"],
        gaps_detected=[],
        created_at=now,
        updated_at=now,
    )
    await db_client.save_pa_request(request)

    assert "paRequests:upsertByMrnPortal" in captured["calls"]
    args = captured["last_args"]
    assert args["mrn"] == "MRN-00421"
    assert args["medicationOrProcedure"] == "Humira 40mg"
    assert args["status"] == "submitted"


@pytest.mark.asyncio
async def test_save_pa_request_omits_none_optional_fields(monkeypatch):
    """None optional fields (justificationSummary, submissionId, gifPath) must be absent."""
    import tools.db_client as db_client

    monkeypatch.setattr(db_client.convex_client, "base_url", "https://convex.example")
    monkeypatch.setattr(db_client.convex_client, "deploy_key", "dev:test")

    captured: dict = {}

    async def fake_mutation(fn: str, args: dict):
        if fn == "paRequests:upsertByMrnPortal":
            captured["args"] = args
        return "doc_1"

    monkeypatch.setattr(db_client.convex_client, "mutation", fake_mutation)

    now = datetime.now(UTC)
    request = PARequest(
        mrn="MRN-00421",
        portal=Portal.COVERMYMEDS,
        medication_or_procedure="Humira 40mg",
        status=PAStatusEnum.SUBMITTED,
        fields_filled=["patient_name"],
        gaps_detected=[],
        justification_summary=None,
        submission_id=None,
        gif_path=None,
        created_at=now,
        updated_at=now,
    )
    await db_client.save_pa_request(request)

    args = captured["args"]
    assert "justificationSummary" not in args
    assert "submissionId" not in args
    assert "gifPath" not in args


@pytest.mark.asyncio
async def test_save_pa_request_falls_back_to_create(monkeypatch):
    """When upsertByMrnPortal raises 'Function not found', fall back to create."""
    import tools.db_client as db_client

    monkeypatch.setattr(db_client.convex_client, "base_url", "https://convex.example")
    monkeypatch.setattr(db_client.convex_client, "deploy_key", "dev:test")

    calls: list[str] = []

    async def fake_mutation(fn: str, args: dict):
        calls.append(fn)
        if fn == "paRequests:upsertByMrnPortal":
            raise RuntimeError("Function not found")
        return "doc_1"

    monkeypatch.setattr(db_client.convex_client, "mutation", fake_mutation)

    now = datetime.now(UTC)
    request = PARequest(
        mrn="MRN-00421",
        portal=Portal.COVERMYMEDS,
        medication_or_procedure="Humira 40mg",
        status=PAStatusEnum.SUBMITTED,
        fields_filled=["patient_name"],
        gaps_detected=[],
        created_at=now,
        updated_at=now,
    )
    await db_client.save_pa_request(request)

    assert calls == ["paRequests:upsertByMrnPortal", "paRequests:create"]


@pytest.mark.asyncio
async def test_save_status_update_merges_existing_file(tmp_path, monkeypatch):
    """save_status_update patches the status in the existing pa_submission JSON."""
    import tools.db_client as db_client
    from datetime import timedelta

    monkeypatch.setattr(db_client, "OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(db_client.convex_client, "base_url", "")

    now = datetime.now(UTC)
    existing = {"mrn": "MRN-00421", "status": "submitted", "medication_or_procedure": "Humira 40mg"}
    pa_file = tmp_path / "pa_submission_MRN-00421.json"
    import json
    pa_file.write_text(json.dumps(existing))

    update = PAStatusUpdate(
        request_id="pa-MRN-00421",
        mrn="MRN-00421",
        portal=Portal.COVERMYMEDS,
        status=PAStatusEnum.APPROVED,
        checked_at=now + timedelta(minutes=5),
    )
    await db_client.save_status_update(update)

    data = json.loads(pa_file.read_text())
    assert data["status"] == "approved"
    assert data["medication_or_procedure"] == "Humira 40mg"
