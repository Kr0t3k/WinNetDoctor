"""Validated persistent user settings stored in %APPDATA%/WinNetDoctor/settings.json."""

from __future__ import annotations

import json
import logging
from dataclasses import asdict, dataclass
from pathlib import Path

from winnet.paths import settings_dir

logger = logging.getLogger(__name__)

VALID_THEMES = ("system", "light", "dark")
SETTINGS_FILENAME = "settings.json"


@dataclass
class AppSettings:
    """User-configurable preferences for WinNet Doctor."""

    theme: str = "system"
    privacy_mode: bool = False
    include_speedtest_in_scan: bool = False
    external_lookups: bool = True
    respect_animations: bool = True

    def normalized(self) -> AppSettings:
        theme = self.theme if self.theme in VALID_THEMES else "system"
        return AppSettings(
            theme=theme,
            privacy_mode=bool(self.privacy_mode),
            include_speedtest_in_scan=bool(self.include_speedtest_in_scan),
            external_lookups=bool(self.external_lookups),
            respect_animations=bool(self.respect_animations),
        )


def settings_file_path(override: Path | None = None) -> Path:
    """Return the settings JSON file path."""
    if override is not None:
        return override
    return settings_dir() / SETTINGS_FILENAME


def load_settings(path: Path | None = None) -> AppSettings:
    """Load and validate persisted settings, falling back to safe defaults on error."""
    target = settings_file_path(path)
    defaults = AppSettings()
    if not target.exists():
        return defaults

    try:
        raw = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        logger.warning("Failed to read settings from %s: %s", target, exc)
        return defaults

    if not isinstance(raw, dict):
        return defaults

    theme = raw.get("theme", defaults.theme)
    if theme not in VALID_THEMES:
        theme = defaults.theme

    return AppSettings(
        theme=theme,
        privacy_mode=raw["privacy_mode"] if isinstance(raw.get("privacy_mode"), bool) else defaults.privacy_mode,
        include_speedtest_in_scan=(
            raw["include_speedtest_in_scan"]
            if isinstance(raw.get("include_speedtest_in_scan"), bool)
            else defaults.include_speedtest_in_scan
        ),
        external_lookups=(
            raw["external_lookups"]
            if isinstance(raw.get("external_lookups"), bool)
            else defaults.external_lookups
        ),
        respect_animations=(
            raw["respect_animations"]
            if isinstance(raw.get("respect_animations"), bool)
            else defaults.respect_animations
        ),
    )


def save_settings(settings: AppSettings, path: Path | None = None) -> bool:
    """Persist settings to disk as indented UTF-8 JSON. Returns True on success."""
    target = settings_file_path(path)
    payload = asdict(settings.normalized())
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        tmp.replace(target)
        return True
    except OSError as exc:
        logger.warning("Failed to save settings to %s: %s", target, exc)
        return False
