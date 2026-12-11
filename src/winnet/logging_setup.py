"""Application-wide logging: rotating file in %LOCALAPPDATA%/WinNetDoctor/logs plus stderr."""

from __future__ import annotations

import logging
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

from .paths import logs_dir

LOG_FILE_NAME = "winnet.log"
_FORMAT = "%(asctime)s %(levelname)-7s %(threadName)s %(name)s: %(message)s"


def configure_logging(level: int = logging.INFO) -> Path | None:
    """Configure the root logger once. Returns the log file path (or None if it is not writable)."""
    root = logging.getLogger()
    if getattr(configure_logging, "_done", False):
        return getattr(configure_logging, "_path", None)
    root.setLevel(level)
    fmt = logging.Formatter(_FORMAT)

    log_path: Path | None = None
    try:
        directory = logs_dir()
        directory.mkdir(parents=True, exist_ok=True)
        log_path = directory / LOG_FILE_NAME
        fh = RotatingFileHandler(log_path, maxBytes=1_000_000, backupCount=3, encoding="utf-8")
        fh.setFormatter(fmt)
        root.addHandler(fh)
    except OSError:
        log_path = None

    # A windowed PyInstaller build has no console: sys.stderr is None there.
    if sys.stderr is not None:
        sh = logging.StreamHandler(sys.stderr)
        sh.setFormatter(fmt)
        sh.setLevel(logging.WARNING)
        root.addHandler(sh)

    configure_logging._done = True  # type: ignore[attr-defined]
    configure_logging._path = log_path  # type: ignore[attr-defined]
    return log_path
