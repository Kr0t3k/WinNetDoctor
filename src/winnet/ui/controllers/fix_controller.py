"""Safe remediation workflow controller: confirmations, admin gating, execution, and result handling."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import QMessageBox, QWidget

from winnet.ui.pages.fixes import FixesPage
from winnet.ui.workers import FixWorker

from .report_store import ReportStore
from .worker_registry import WorkerRegistry

_CONFIRM_PROMPTS: dict[str, tuple[str, str]] = {
    "brief_disconnect": (
        "Confirm Network Action",
        "This action will briefly disconnect your network for ~3 seconds.\n\nContinue?",
    ),
    "brief_shell_restart": (
        "Confirm Desktop Restart",
        "This will restart Windows Explorer (Taskbar and open File Explorer windows "
        "will briefly close for ~2 seconds).\n\nContinue?",
    ),
    "reboot_required": (
        "Confirm Network Stack Reset",
        "Resetting Winsock and TCP/IP clears network stack hooks and requires a "
        "Windows restart to take full effect.\n\nContinue?",
    ),
}


class FixController(QObject):
    """Coordinates Safe Remediation confirmations, worker execution, elevation requests, and triage updates."""

    elevation_requested = Signal()
    disk_space_refresh_requested = Signal()

    def __init__(
        self,
        parent_widget: QWidget,
        page_fixes: FixesPage,
        report_store: ReportStore,
        registry: WorkerRegistry,
        *,
        is_admin_fn: Callable[[], bool],
        is_network_busy_fn: Callable[[], bool],
        worker_factory: Callable[..., Any] | None = None,
    ) -> None:
        super().__init__(parent_widget)
        self._parent_widget = parent_widget
        self._page_fixes = page_fixes
        self._report_store = report_store
        self._registry = registry
        self._is_admin_fn = is_admin_fn
        self._is_network_busy_fn = is_network_busy_fn
        self._worker_factory = worker_factory
        self.fix_worker: Any = None

    def trigger_fix(self, action_id: str, impact: str = "none") -> bool:
        """Confirm impact if needed and launch FixWorker for `action_id`."""
        if self._registry.is_running(self.fix_worker):
            return False
        eff_impact = (impact or "none").strip().lower()
        if eff_impact == "none":
            eff_impact = self._page_fixes.get_fix_impact(action_id).strip().lower()

        if eff_impact in ("brief_disconnect", "reboot_required") and self._is_network_busy_fn():
            QMessageBox.information(
                self._parent_widget,
                "Scan or Speed Test Running",
                "Wait for the active diagnostic scan or speed test to finish before running "
                "a network-disrupting remediation.",
            )
            return False

        # Skip the impact confirmation when the action requires Administrator and we are not elevated
        # so standard users only get the single elevation prompt instead of two modals in a row.
        requires_admin = self._page_fixes.get_fix_requires_admin(action_id)
        if eff_impact == "none" and action_id == "renew_dhcp":
            eff_impact = "brief_disconnect"
        if eff_impact in _CONFIRM_PROMPTS and not (requires_admin and not self._is_admin_fn()):
            dlg_title, dlg_msg = _CONFIRM_PROMPTS[eff_impact]
            ans = QMessageBox.question(
                self._parent_widget,
                dlg_title,
                dlg_msg,
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            if ans != QMessageBox.StandardButton.Yes:
                return False

        self._page_fixes.set_running(True, action_id)
        self._page_fixes.log_fix_started(action_id)
        factory = self._worker_factory if self._worker_factory is not None else FixWorker
        worker = factory(action_id, parent=self._parent_widget)
        self.fix_worker = worker
        worker.finished_fix.connect(self.handle_fix_result)
        worker.finished.connect(lambda w=worker: self._clear_worker(w))
        self._registry.track(worker)
        worker.start()
        return True

    def _clear_worker(self, worker: Any) -> None:
        if self.fix_worker is worker:
            self.fix_worker = None

    def handle_fix_result(self, res: dict[str, Any]) -> None:
        """Process a completed FixResult, update console/badges, prompt for admin/reboot, and refresh triage."""
        self._page_fixes.set_running(False)
        action_id = str(res.get("action_id") or "")
        title = str(res.get("title") or action_id or "Fix")
        ok = bool(res.get("ok"))
        needs_admin = bool(res.get("needs_admin"))
        raw_dur = res.get("duration_s")
        duration_s = float(raw_dur) if isinstance(raw_dur, (int, float)) else None

        self._page_fixes.log_fix_result(res)
        if action_id:
            self._page_fixes.record_fix_result(
                action_id,
                ok=ok,
                needs_admin=needs_admin,
                duration_s=duration_s,
            )

        if needs_admin:
            ans = QMessageBox.question(
                self._parent_widget,
                "Administrator Privileges Required",
                f"'{title}' requires Windows Administrator privileges.\n\n"
                "Restart WinNet Doctor as Administrator now?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            if ans == QMessageBox.StandardButton.Yes:
                self.elevation_requested.emit()
            return

        if res.get("reboot_required"):
            body_prefix = (
                f"'{title}' completed successfully."
                if ok
                else f"'{title}' partially applied changes that require a restart."
            )
            QMessageBox.information(
                self._parent_widget,
                "Windows Restart Required",
                f"{body_prefix}\n\n"
                "Please restart Windows so the network stack reset takes full effect.",
            )

        if action_id == "clear_temp" and ok:
            rem_mb = res.get("remaining_temp_mb")
            temp_mb_arg = float(rem_mb) if isinstance(rem_mb, (int, float)) else None
            if self._report_store.raw_report is not None:
                self._report_store.mark_temp_cleaned(temp_mb_arg)
                self.disk_space_refresh_requested.emit()
            elif temp_mb_arg is not None:
                self._page_fixes.set_temp_size_mb(temp_mb_arg)
