"""Filesystem locations used by the app (bundled resources, settings, logs)."""

from __future__ import annotations

import os
import sys
from pathlib import Path

from .version import APP_ID


def resource_path(*parts: str) -> Path:
    """Path to a bundled read-only asset, valid both from source and inside a PyInstaller build."""
    base = getattr(sys, "_MEIPASS", None)
    if base:
        return Path(base, "winnet", "assets", *parts)
    return Path(__file__).resolve().parent.joinpath("assets", *parts)


def _env_dir(var: str) -> Path:
    value = os.environ.get(var)
    return Path(value) if value else Path.home()


def settings_dir() -> Path:
    """Roaming per-user settings: %APPDATA%/WinNetDoctor."""
    return _env_dir("APPDATA") / APP_ID


def logs_dir() -> Path:
    """Local (non-roaming) logs: %LOCALAPPDATA%/WinNetDoctor/logs."""
    return _env_dir("LOCALAPPDATA") / APP_ID / "logs"
