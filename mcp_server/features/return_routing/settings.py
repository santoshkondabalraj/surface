"""Loads settings.yaml. Read on every request, so edits apply without a restart."""

from datetime import date
from pathlib import Path

import yaml

SETTINGS_PATH = Path(__file__).parent / "settings.yaml"


def load_settings() -> dict:
    with SETTINGS_PATH.open(encoding="utf-8") as f:
        return yaml.safe_load(f)


def as_of_date(settings: dict) -> date:
    """The date treated as "today"; the real date when as_of_date is null."""
    value = settings.get("as_of_date")
    if value is None:
        return date.today()
    return value if isinstance(value, date) else date.fromisoformat(str(value))
