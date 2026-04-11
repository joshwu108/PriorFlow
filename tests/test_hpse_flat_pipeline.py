"""Tests for HPSE flat extraction pipeline and policy fixture wiring."""

from tools import hpse_flat_pipeline as flat


def test_resolve_aetna_humira_fixture():
    chart = {
        "insurance": {"payer": "Aetna"},
        "medication": {"name": "Humira"},
    }
    path = flat.resolve_policy_fixture_path(chart)
    assert path is not None
    assert path.name == "aetna_humira.txt"


def test_resolve_uhc_keytruda_fixture():
    chart = {
        "insurance": {"payer": "UnitedHealthcare"},
        "medication": {"name": "Keytruda"},
    }
    path = flat.resolve_policy_fixture_path(chart)
    assert path is not None
    assert path.name == "uhc_keytruda_j9271.txt"


def test_run_flat_extraction_includes_pass1_cues():
    text = (
        "Biologic therapy is covered when accompanied by documented lab results. "
        "Keytruda is authorized following failure of at least two prior lines."
    )
    payload = flat.run_flat_extraction(text)
    assert payload["mode"] == "hpse_flat"
    assert payload["criterion_count"] >= 1
    any_cue = any(
        row.get("pass1_cue_hits")
        for row in payload["criteria"]
    )
    assert any_cue


def test_build_policy_context_has_version_hash():
    chart = {
        "insurance": {"payer": "Aetna"},
        "medication": {"name": "Humira"},
    }
    ctx = flat.build_policy_context_for_prompt(chart)
    assert ctx is not None
    assert len(ctx.get("policy_version_hash", "")) == 16
    assert ctx.get("fixture_path", "").endswith("aetna_humira.txt")


def test_format_policy_block_contains_json_and_headers():
    chart = {
        "insurance": {"payer": "Aetna"},
        "medication": {"name": "Humira"},
    }
    ctx = flat.build_policy_context_for_prompt(chart)
    assert ctx is not None
    block = flat.format_policy_block_for_pa_prompt(ctx)
    assert "POLICY CONTEXT (HPSE flat extraction" in block
    assert "Structured JSON" in block
    assert "hpse_flat" in block
    # Ensure JSON fragment is valid array content
    assert "[" in block


def test_unknown_payer_returns_no_context():
    chart = {
        "insurance": {"payer": "UnknownPayerXYZ"},
        "medication": {"name": "UnknownMed"},
    }
    assert flat.build_policy_context_for_prompt(chart) is None
