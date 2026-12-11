"""Live 1-second hardware telemetry timer and sensor reload controller."""

from __future__ import annotations

import logging
from typing import Any

from PySide6.QtCore import QObject, QTimer, Signal

from winnet.core import LiveResourceMonitor

logger = logging.getLogger(__name__)


class TelemetryController(QObject):
    """Owns LiveResourceMonitor and drives 1-second live telemetry ticks."""

    sample_ready = Signal(dict)

    def __init__(self, *, enabled: bool = True, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.monitor: LiveResourceMonitor | None = LiveResourceMonitor() if enabled else None
        self.disks_meta: list[dict[str, Any]] = self.monitor.disks_meta if self.monitor is not None else []
        self._timer = QTimer(self)
        self._timer.setInterval(1000)
        self._timer.timeout.connect(self.tick)

    def start(self) -> None:
        if self.monitor is not None:
            self._timer.start()
            self.tick()

    def tick(self) -> None:
        if self.monitor is None:
            return
        try:
            sample = self.monitor.sample()
        except (RuntimeError, AttributeError, OSError, ValueError, KeyError, TypeError) as exc:
            logger.debug("LiveResourceMonitor.sample() failed: %s", exc)
            return
        self.sample_ready.emit(dict(sample))

    def refresh_disk_space(self) -> None:
        if self.monitor is not None:
            self.monitor.refresh_disk_space()
            self.tick()

    def reload_cpu_sensor(self) -> None:
        if self.monitor is not None:
            self.monitor.reload_cpu_sensor()
            self.tick()

    def close(self) -> None:
        self._timer.stop()
        if self.monitor is not None:
            self.monitor.close()
