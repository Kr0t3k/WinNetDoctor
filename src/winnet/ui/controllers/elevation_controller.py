"""UAC elevation relaunch and PawnIO CPU temperature driver installation controller."""

from __future__ import annotations

import ctypes
import logging
import os
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import QMessageBox, QWidget

from winnet.core import PAWNIO_VERSION
from winnet.ui.pages.settings import SettingsPage
from winnet.ui.workers import PawnIoInstallWorker

from .worker_registry import WorkerRegistry

logger = logging.getLogger(__name__)


class ElevationController(QObject):
    """Handles explicit Windows UAC elevation and verified PawnIO driver installation."""

    cpu_sensor_reload_requested = Signal()
    close_window_requested = Signal()

    def __init__(
        self,
        parent_widget: QWidget,
        page_settings: SettingsPage,
        registry: WorkerRegistry,
        *,
        is_admin_fn: Callable[[], bool],
    ) -> None:
        super().__init__(parent_widget)
        self._parent_widget = parent_widget
        self._page_settings = page_settings
        self._registry = registry
        self._is_admin_fn = is_admin_fn
        self.pawnio_worker: PawnIoInstallWorker | None = None

    def handle_cpu_sensor_action(self, action: str) -> None:
        if action == "elevate":
            ans = QMessageBox.question(
                self._parent_widget,
                "Enable Live CPU Die Temperature",
                "The PawnIO hardware sensor driver is already installed.\n\n"
                "Restart WinNet Doctor as Administrator now to start reading live CPU temperature?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            if ans == QMessageBox.StandardButton.Yes:
                self.relaunch_as_admin()
        elif action == "install":
            self.install_pawnio_sensor_driver()

    def install_pawnio_sensor_driver(self) -> None:
        """Confirm and install the official Microsoft WHQL-signed PawnIO driver with SHA-256 verification."""
        if self._registry.is_running(self.pawnio_worker):
            return
        ans = QMessageBox.question(
            self._parent_widget,
            f"Install PawnIO {PAWNIO_VERSION} CPU Sensor Driver",
            "Windows restricts user-mode apps from reading desktop CPU die temperatures directly.\n\n"
            f"WinNet Doctor can download (3.4 MB, SHA-256 verified) and install the official "
            f"Microsoft WHQL-signed open-source PawnIO v{PAWNIO_VERSION} kernel driver "
            "(used by LibreHardwareMonitor and FanControl).\n\n"
            "Once installed, WinNet Doctor reads real CPU temperatures directly without opening "
            "Core Temp or HWiNFO64. Windows will ask for Administrator approval (UAC).\n\n"
            "Continue?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if ans != QMessageBox.StandardButton.Yes:
            return
        self._page_settings.set_pawnio_installing(True)
        worker = PawnIoInstallWorker(parent=self._parent_widget)
        self.pawnio_worker = worker
        worker.finished.connect(lambda w=worker: self._clear_pawnio(w))
        worker.finished_install.connect(self._on_pawnio_install_done)
        self._registry.track(worker)
        worker.start()

    def _clear_pawnio(self, worker: PawnIoInstallWorker) -> None:
        if self.pawnio_worker is worker:
            self.pawnio_worker = None

    def _on_pawnio_install_done(self, res: dict[str, Any]) -> None:
        self._page_settings.set_pawnio_installing(False)
        self.cpu_sensor_reload_requested.emit()

        if res.get("cancelled"):
            return
        if not res.get("ok"):
            QMessageBox.warning(
                self._parent_widget,
                "PawnIO Installation",
                str(res.get("message") or "Installation failed."),
            )
            return
        if res.get("reboot_required"):
            QMessageBox.information(self._parent_widget, "PawnIO Installed", str(res.get("message")))
            return
        if self._is_admin_fn():
            QMessageBox.information(
                self._parent_widget,
                "CPU Temperature Sensor Active",
                "PawnIO kernel driver installed successfully. Live CPU die temperature is now active.",
            )
            return

        ans = QMessageBox.question(
            self._parent_widget,
            "PawnIO Driver Installed",
            "The Microsoft-signed PawnIO kernel driver was installed successfully.\n\n"
            "Restart WinNet Doctor as Administrator now to start reading live CPU temperature?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if ans == QMessageBox.StandardButton.Yes:
            self.relaunch_as_admin()

    def relaunch_as_admin(self) -> None:
        """Explicitly relaunch elevated via Windows UAC ShellExecuteW('runas')."""
        if sys.platform != "win32":
            QMessageBox.information(
                self._parent_widget, "Elevation", "Administrator relaunch is only supported on Windows."
            )
            return
        try:
            import ctypes.wintypes as wt

            shell32 = ctypes.WinDLL("shell32")
            shell_exec = shell32.ShellExecuteW
            shell_exec.argtypes = [
                wt.HWND,
                wt.LPCWSTR,
                wt.LPCWSTR,
                wt.LPCWSTR,
                wt.LPCWSTR,
                ctypes.c_int,
            ]
            shell_exec.restype = wt.HINSTANCE

            exe = sys.executable
            is_frozen = bool(getattr(sys, "frozen", False))
            if is_frozen:
                work_dir = os.getcwd()
                params = subprocess.list2cmdline(sys.argv[1:])
            else:
                src_root = Path(__file__).resolve().parents[3]
                work_dir = str(src_root)
                raw_pypath = os.environ.get("PYTHONPATH")
                if raw_pypath:
                    abs_entries = [
                        str(Path(entry).resolve()) for entry in raw_pypath.split(os.pathsep) if entry.strip()
                    ]
                    if work_dir not in abs_entries:
                        abs_entries.insert(0, work_dir)
                    os.environ["PYTHONPATH"] = os.pathsep.join(abs_entries)
                params = subprocess.list2cmdline(["-m", "winnet", *sys.argv[1:]])

            rc = int(shell_exec(None, "runas", exe, params, work_dir, 1) or 0)
            if rc > 32:
                self.close_window_requested.emit()
            else:
                logger.info("UAC elevation was cancelled or declined (rc=%s)", rc)
        except (OSError, AttributeError, ctypes.ArgumentError, ValueError) as exc:
            logger.warning("Failed to relaunch elevated: %s", exc)
            QMessageBox.warning(
                self._parent_widget,
                "Elevation Failed",
                f"Could not request Administrator elevation:\n{exc}",
            )
