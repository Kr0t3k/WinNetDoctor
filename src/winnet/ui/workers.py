"""Background QThread workers bridging the diagnostics engine to Qt signals."""

from __future__ import annotations

import logging
from typing import Any

from PySide6.QtCore import QObject, QThread, Signal

from winnet.core import (
    collect_top_processes,
    install_pawnio_driver,
    run_diagnostic_scan,
    run_full_speedtest,
    run_safe_fix,
)

logger = logging.getLogger(__name__)


class ScanWorker(QThread):
    """Runs a full diagnostic scan on a background thread with step progress updates."""

    progress = Signal(int, int, str)
    finished_ok = Signal(dict)
    failed = Signal(str)

    def __init__(
        self,
        *,
        sanitize: bool = False,
        include_speedtest: bool = False,
        external_lookups: bool = True,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self.sanitize = sanitize
        self.include_speedtest = include_speedtest
        self.external_lookups = external_lookups

    def run(self) -> None:
        try:
            def _on_progress(step: int, total: int, msg: str) -> None:
                if not self.isInterruptionRequested():
                    self.progress.emit(step, total, msg)

            report = run_diagnostic_scan(
                sanitize=self.sanitize,
                progress_cb=_on_progress,
                include_speedtest=self.include_speedtest,
                external_lookups=self.external_lookups,
            )
            if not self.isInterruptionRequested():
                self.finished_ok.emit(report)
        except Exception as exc:
            logger.exception("Diagnostic scan worker failed")
            if not self.isInterruptionRequested():
                self.failed.emit(str(exc))


class SpeedtestWorker(QThread):
    """Runs the opt-in multi-stream speed test with live stage callbacks."""

    stage_update = Signal(str, dict)
    finished_speed = Signal(dict)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)

    def run(self) -> None:
        try:
            def _on_stage(stage: str, data: dict[str, Any]) -> None:
                if not self.isInterruptionRequested():
                    self.stage_update.emit(stage, data)

            result = run_full_speedtest(on_stage=_on_stage)
        except Exception as exc:
            logger.exception("Speedtest worker failed")
            result = {
                "ok": False,
                "skipped": False,
                "download_mbps": None,
                "upload_mbps": None,
                "ping_ms": None,
                "jitter_ms": None,
                "error": str(exc),
            }
        if not self.isInterruptionRequested():
            self.finished_speed.emit(result)


class FixWorker(QThread):
    """Executes a safe remediation action off the UI thread."""

    finished_fix = Signal(dict)

    def __init__(self, action_id: str, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.action_id = action_id

    def run(self) -> None:
        try:
            result = run_safe_fix(self.action_id)
        except Exception as exc:
            logger.exception("Safe fix worker failed for %s", self.action_id)
            result = {
                "action_id": self.action_id,
                "ok": False,
                "title": self.action_id,
                "output": f"Error: {exc}",
                "needs_admin": False,
            }
        if not self.isInterruptionRequested():
            self.finished_fix.emit(result)


class ProcessRefreshWorker(QThread):
    """Refreshes top RAM or CPU processes off the UI thread."""

    finished_procs = Signal(str, dict)

    def __init__(self, kind: str, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.kind = kind

    def run(self) -> None:
        try:
            data = collect_top_processes(self.kind)
        except (OSError, RuntimeError, ValueError, KeyError, TypeError, LookupError) as exc:
            logger.warning("Process refresh failed (%s): %s", self.kind, exc)
            data = {"top_ram": [], "top_cpu": []}
        if not self.isInterruptionRequested():
            self.finished_procs.emit(self.kind, data)


class PawnIoInstallWorker(QThread):
    """Downloads, SHA-256 verifies, and installs the Microsoft-signed PawnIO driver off the UI thread."""

    finished_install = Signal(dict)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)

    def run(self) -> None:
        try:
            res = install_pawnio_driver()
        except (OSError, RuntimeError, ValueError) as exc:
            logger.warning("PawnIO install worker failed: %s", exc)
            res = {
                "ok": False,
                "reboot_required": False,
                "cancelled": False,
                "message": f"Installation failed: {exc}",
            }
        if not self.isInterruptionRequested():
            self.finished_install.emit(res)
