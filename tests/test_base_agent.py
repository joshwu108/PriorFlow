"""
Unit tests for agents.base — shared agent utilities.

Coverage:
  • load_chart loads valid JSON and returns dict
  • load_chart raises FileNotFoundError for missing MRN
  • save_output writes JSON to output directory
  • get_browser_config returns headless setting from env
  • get_sensitive_data returns credential dict from env
"""

import json
import pytest
from pathlib import Path

from agents.base import (
    load_chart,
    save_output,
    get_browser_config,
    get_sensitive_data,
    get_prescriber_email,
)


class TestLoadChart:
    def test_loads_valid_chart(self):
        chart = load_chart("MRN-00421")
        assert isinstance(chart, dict)
        assert "patient" in chart
        assert chart["patient"]["mrn"] == "MRN-00421"

    def test_raises_for_missing_mrn(self):
        with pytest.raises(FileNotFoundError):
            load_chart("MRN-DOES-NOT-EXIST")

    def test_returns_complete_structure(self):
        chart = load_chart("MRN-00421")
        assert "insurance" in chart
        assert "diagnosis" in chart
        assert "provider" in chart


class TestSaveOutput:
    def test_writes_json_file(self, tmp_path, monkeypatch):
        import agents.base as base_mod
        monkeypatch.setattr(base_mod, "OUTPUT_DIR", tmp_path)

        data = {"mrn": "MRN-TEST", "status": "ok"}
        result_path = save_output("test_output.json", data)

        assert result_path.exists()
        with open(result_path) as f:
            saved = json.load(f)
        assert saved == data

    def test_returns_path_object(self, tmp_path, monkeypatch):
        import agents.base as base_mod
        monkeypatch.setattr(base_mod, "OUTPUT_DIR", tmp_path)

        result = save_output("test.json", {"key": "val"})
        assert isinstance(result, Path)
        assert result.name == "test.json"


class TestGetBrowserConfig:
    def test_default_headless_false(self, monkeypatch):
        monkeypatch.delenv("BROWSER_HEADLESS", raising=False)
        config = get_browser_config()
        assert config["headless"] is False

    def test_headless_true(self, monkeypatch):
        monkeypatch.setenv("BROWSER_HEADLESS", "true")
        config = get_browser_config()
        assert config["headless"] is True

    def test_headless_false_explicit(self, monkeypatch):
        monkeypatch.setenv("BROWSER_HEADLESS", "false")
        config = get_browser_config()
        assert config["headless"] is False

    def test_headless_case_insensitive(self, monkeypatch):
        monkeypatch.setenv("BROWSER_HEADLESS", "TRUE")
        config = get_browser_config()
        assert config["headless"] is True


class TestGetSensitiveData:
    def test_returns_dict_with_expected_keys(self):
        data = get_sensitive_data()
        assert isinstance(data, dict)
        assert "cmm_username" in data
        assert "cmm_password" in data
        assert "stedi_email" in data
        assert "stedi_password" in data

    def test_reads_from_env(self, monkeypatch):
        monkeypatch.setenv("CMM_USERNAME", "test_user")
        monkeypatch.setenv("CMM_PASSWORD", "test_pass")
        data = get_sensitive_data()
        assert data["cmm_username"] == "test_user"
        assert data["cmm_password"] == "test_pass"

    def test_defaults_to_empty_string(self, monkeypatch):
        import agents.base as base_mod

        monkeypatch.delenv("CMM_USERNAME", raising=False)
        monkeypatch.delenv("CMM_PASSWORD", raising=False)
        monkeypatch.setattr(base_mod, "load_project_env", lambda: None)
        monkeypatch.setattr(base_mod, "dotenv_values", lambda _path: {})
        data = get_sensitive_data()
        assert data["cmm_username"] == ""
        assert data["cmm_password"] == ""


class TestGetPrescriberEmail:
    def test_reads_from_env(self, monkeypatch):
        monkeypatch.setenv("PRESCRIBER_EMAIL", "prescriber@example.com")
        assert get_prescriber_email() == "prescriber@example.com"

    def test_defaults_to_empty_string(self, monkeypatch):
        import agents.base as base_mod

        monkeypatch.delenv("PRESCRIBER_EMAIL", raising=False)
        monkeypatch.setattr(base_mod, "load_project_env", lambda: None)
        monkeypatch.setattr(base_mod, "ENV_PATH", Path("/tmp/nonexistent.env"))
        monkeypatch.setattr(base_mod, "ENV_LOCAL_PATH", Path("/tmp/nonexistent.env.local"))
        assert get_prescriber_email() == ""
