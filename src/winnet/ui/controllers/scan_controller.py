"""Scan, speed test, and live process-refresh worker orchestration controller."""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import QObject, Signal

from winnet.ui.settings import AppSettings
from winnet.ui.workers import ProcessRefreshWorker, ScanWorker, SpeedtestWorker

from .worker_registry import WorkerRegistry


class ScanController(QObject):
    """Coordinates full diagnostic scans, opt-in speed tests, and on-demand process refreshes."""

    scan_started = Signal()
    scan_progress = Signal(int, int, str)
    scan_completed = Signal(dict)
    scan_failed = Signal(str)

    speedtest_started = Signal()
    speedtest_stage = Signal(str, dict)
    speedtest_completed = Signal(dict)

    proc_refresh_started = Signal(str)
    proc_refresh_completed = Signal(str, dict)

    def __init__(
        self,
        registry: WorkerRegistry,
        settings: AppSettings,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._registry = registry
        self._settings = settings
        self.scan_worker: ScanWorker | None = None
        self.speed_worker: SpeedtestWorker | None = None
        self.proc_workers: dict[str, ProcessRefreshWorker] = {}

    @property
    def is_scan_running(self) -> bool:
        return self._registry.is_running(self.scan_worker)

    @property
    def is_speed_running(self) -> bool:
        return self._registry.is_running(self.speed_worker)

    def start_scan(self) -> bool:
        if self.is_scan_running or self.is_speed_running:
            return False
        self.scan_started.emit()
        worker = ScanWorker(
            sanitize=False,
            include_speedtest=self._settings.include_speedtest_in_scan,
            external_lookups=self._settings.external_lookups,
            parent=self,
        )
        self.scan_worker = worker
        worker.progress.connect(self.scan_progress.emit)
        worker.finished_ok.connect(self._on_scan_finished)
        worker.failed.connect(self._on_scan_failed)
        worker.finished.connect(lambda w=worker: self._clear_scan(w))
        self._registry.track(worker)
        worker.start()
        return True

    def _clear_scan(self, worker: ScanWorker) -> None:
        if self.scan_worker is worker:
            self.scan_worker = None

    def _on_scan_finished(self, report: dict[str, Any]) -> None:
        self.scan_completed.emit(report)

    def _on_scan_failed(self, err: str) -> None:
        self.scan_failed.emit(err)

    def start_speedtest(self) -> bool:
        if self.is_speed_running or self.is_scan_running:
            return False
        self.speedtest_started.emit()
        worker = SpeedtestWorker(parent=self)
        self.speed_worker = worker
        worker.stage_update.connect(self.speedtest_stage.emit)
        worker.finished_speed.connect(self.speedtest_completed.emit)
        worker.finished.connect(lambda w=worker: self._clear_speed(w))
        self._registry.track(worker)
        worker.start()
        return True

    def _clear_speed(self, worker: SpeedtestWorker) -> None:
        if self.speed_worker is worker:
            self.speed_worker = None

    def refresh_processes(self, kind: str) -> bool:
        if self._registry.is_running(self.proc_workers.get(kind)):
            return False
        self.proc_refresh_started.emit(kind)
        worker = ProcessRefreshWorker(kind, parent=self)
        worker.finished_procs.connect(self.proc_refresh_completed.emit)
        worker.finished.connect(lambda k=kind, w=worker: self._clear_proc(k, w))
        self.proc_workers[kind] = worker
        self._registry.track(worker)
        worker.start()
        return True

    def _clear_proc(self, kind: str, worker: ProcessRefreshWorker) -> None:
        if self.proc_workers.get(kind) is worker:
            self.proc_workers.pop(kind, None)

    def all_workers(self) -> tuple[Any, ...]:
        return (self.scan_worker, self.speed_worker, *self.proc_workers.values())
