"""
Shared agent utilities.

Common configuration, logging wrapper, and helper functions
used by all three agents. Owned by Dev 1.
"""

import os
import json
from pathlib import Path
from dotenv import dotenv_values, load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
ENV_PATH = PROJECT_ROOT / ".env"
ENV_LOCAL_PATH = PROJECT_ROOT / ".env.local"
DATA_DIR = PROJECT_ROOT / "data" / "charts"
OUTPUT_DIR = PROJECT_ROOT / "output"
OUTPUT_DIR.mkdir(exist_ok=True)


def load_project_env() -> None:
    """Load repo-root env files regardless of current working directory."""
    load_dotenv(ENV_PATH, override=False)
    load_dotenv(ENV_LOCAL_PATH, override=True)


def get_env_value(name: str, default: str = "") -> str:
    """Read env vars with repo-root dotenv fallback.

    Live shell env wins. Root `.env.local` overrides `.env`.
    """
    current = os.getenv(name)
    if current not in (None, ""):
        return current

    merged: dict[str, str] = {}
    for path in (ENV_PATH, ENV_LOCAL_PATH):
        if path.exists():
            merged.update(
                {
                    key: value
                    for key, value in dotenv_values(path).items()
                    if value not in (None, "")
                }
            )
    return str(merged.get(name, default))


load_project_env()


def load_chart(mrn: str) -> dict:
    """Load a patient chart from the data/charts directory."""
    chart_file = DATA_DIR / f"{mrn}.json"
    if not chart_file.exists():
        raise FileNotFoundError(f"Chart not found: {chart_file}")
    with open(chart_file) as f:
        return json.load(f)


def save_output(filename: str, data: dict) -> Path:
    """Save agent output to the output directory."""
    output_file = OUTPUT_DIR / filename
    with open(output_file, "w") as f:
        json.dump(data, f, indent=2, default=str)
    return output_file


def get_browser_config() -> dict:
    """Get common browser configuration for agents."""
    return {
        "headless": get_env_value("BROWSER_HEADLESS", "false").lower() == "true",
    }


def get_sensitive_data() -> dict:
    """Get portal credentials as sensitive data dict for Browser Use agents."""
    load_project_env()
    return {
        "cmm_username": get_env_value("CMM_USERNAME", "").strip(),
        "cmm_password": get_env_value("CMM_PASSWORD", "").strip(),
        "stedi_email": get_env_value("STEDI_EMAIL", "").strip(),
        "stedi_password": get_env_value("STEDI_PASSWORD", "").strip(),
    }


def get_prescriber_email() -> str:
    """Read the configured prescriber handoff email from project env files."""
    load_project_env()
    return get_env_value("PRESCRIBER_EMAIL", "").strip()
