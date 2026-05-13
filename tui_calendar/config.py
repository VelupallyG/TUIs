"""Configuration for tui-calendar."""

import json
from pathlib import Path

CONFIG_DIR = Path.home() / ".config" / "tui-calendar"
CONFIG_PATH = CONFIG_DIR / "config.json"

DEFAULT_CALENDARS_DIR = Path.home() / ".local" / "share" / "calendars"


def load_config() -> dict:
    if CONFIG_PATH.exists():
        return json.loads(CONFIG_PATH.read_text())
    return {}


def save_config(config: dict) -> None:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    CONFIG_PATH.write_text(json.dumps(config, indent=2))


def get_calendars_dir() -> Path:
    config = load_config()
    return Path(config.get("calendars_dir", str(DEFAULT_CALENDARS_DIR)))


def get_calendar_paths() -> list[tuple[str, Path]]:
    """Return list of (name, path) for each discovered calendar."""
    base = get_calendars_dir()
    if not base.exists():
        return []
    calendars = []
    for d in sorted(base.iterdir()):
        if d.is_dir() and any(d.glob("*.ics")):
            calendars.append((d.name, d))
    return calendars
