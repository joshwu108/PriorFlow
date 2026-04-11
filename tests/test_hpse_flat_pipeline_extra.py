from tools import hpse_flat_pipeline as flat


def test_extract_flat_policy_rows_marks_imaging_as_radiology_report():
    rows = flat.extract_flat_policy_rows(
        "Recent imaging must be provided prior to approval."
    )

    assert rows[0]["documentation_format"] == "Radiology report"


def test_resolve_policy_fixture_path_uses_generic_filename(monkeypatch, tmp_path):
    monkeypatch.setattr(flat, "POLICY_FIXTURES_DIR", tmp_path)
    fixture = tmp_path / "custompayer_custommed.txt"
    fixture.write_text("Policy text", encoding="utf-8")

    path = flat.resolve_policy_fixture_path(
        {"insurance": {"payer": "Custom Payer"}, "medication": {"name": "Custom Med"}}
    )

    assert path == fixture


def test_format_policy_block_truncates_large_json():
    payload = {
        "mode": "hpse_flat",
        "policy_version_hash": "abc123",
        "fixture_path": "policy.txt",
        "criteria": [
            {
                "criterion": "x" * 7000,
                "evidence_required": "Clinical documentation",
                "threshold": "Not numerically specified",
                "documentation_format": "Clinical notes",
                "pass1_cue_hits": [],
            }
        ],
    }

    block = flat.format_policy_block_for_pa_prompt(payload)

    assert "… (truncated)" in block
