"""Tracked QThread worker registry with graceful shutdown on window close."""

from __future__ import annotations

import logging
from collections.abc import Iterable

from PySide6.QtCore import QObject, QThread

logger = logging.getLogger(__name__)


class WorkerRegistry(QObject):
    """Tracks active QThread workers and shuts them down safely without QThread.terminate()."""

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._active: set[QThread] = set()
        self._exiting: list[QThread] = []

    @staticmethod
    def is_running(worker: QThread | None) -> bool:
        """Return True when `worker` is an alive, currently running QThread."""
        if worker is None:
            return False
        try:
            return bool(worker.isRunning())
        except RuntimeError:
            return False

    def track(self, worker: QThread) -> None:
        """Register a QThread for lifecycle cleanup and automatic deletion on finish."""
        self._active.add(worker)
        worker.finished.connect(lambda w=worker: self._active.discard(w))
        worker.finished.connect(worker.deleteLater)

    def shutdown_all(self, extra_workers: Iterable[QThread | None] = (), *, wait_ms: int = 220) -> bool:
        """
        Disconnect, interrupt, and wait briefly on all active workers.

        Returns True if any worker remains blocked in Win32/socket calls (caller should exit via os._exit).
        """
        tracked: list[QThread] = []
        seen_ids: set[int] = set()
        for w in (*self._active, *extra_workers):
            if w is not None and id(w) not in seen_ids:
                seen_ids.add(id(w))
                tracked.append(w)

        still_running = False
        for worker in tracked:
            if not self.is_running(worker):
                continue
            try:
                if hasattr(worker, "blockSignals"):
                    worker.blockSignals(True)
            except (RuntimeError, TypeError) as exc:
                logger.debug("Worker blockSignals note: %s", exc)
            if hasattr(worker, "requestInterruption"):
                worker.requestInterruption()
            if hasattr(worker, "wait") and not worker.wait(wait_ms):
                # Never call QThread.terminate() on a Python thread; detach and let os._exit() finish cleanly.
                if isinstance(worker, QThread):
                    worker.setParent(None)
                still_running = True
                self._exiting.append(worker)
        return still_running
