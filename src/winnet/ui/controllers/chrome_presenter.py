"""Presenter updating top command bar, status bar, theme, and pages from report/scan states."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from PySide6.QtCore import QObject
from PySide6.QtWidgets import QMainWindow, QMessageBox

from winnet.core import recommended_fixes_for_report
from winnet.ui.chrome import CommandBarWidget, NavRailWidget, StatusBarWidget
from winnet.ui.dialogs import ScanWarningsDialog
from winnet.ui.pages import EventsPage, FixesPage, HardwarePage, NetworkPage, OverviewPage, SettingsPage
from winnet.ui.settings import AppSettings
from winnet.ui.theme import ThemePalette, apply_windows_titlebar_theme, build_qss
from winnet.ui.widgets import FluentScrollBar

from .report_store import ReportStore


class ChromePresenter(QObject):
    """Synchronizes window chrome, Fluent theme, and page views with application state."""

    def __init__(
        self,
        window: QMainWindow,
        *,
        nav_rail: NavRailWidget,
        command_bar: CommandBarWidget,
        status_bar: StatusBarWidget,
        page_overview: OverviewPage,
        page_network: NetworkPage,
        page_hardware: HardwarePage,
        page_events: EventsPage,
        page_fixes: FixesPage,
        page_settings: SettingsPage,
        report_store: ReportStore,
        settings: AppSettings,
        scrollbars: list[FluentScrollBar],
        respect_animations_fn: Callable[[], bool],
    ) -> None:
        super().__init__(window)
        self._window = window
        self._nav_rail = nav_rail
        self._command_bar = command_bar
        self._status_bar = status_bar
        self._page_overview = page_overview
        self._page_network = page_network
        self._page_hardware = page_hardware
        self._page_events = page_events
        self._page_fixes = page_fixes
        self._page_settings = page_settings
        self._pages = (page_overview, page_network, page_hardware, page_events, page_fixes, page_settings)
        self._report_store = report_store
        self._settings = settings
        self._scrollbars = scrollbars
        self._respect_animations_fn = respect_animations_fn

    def apply_palette(self, palette: ThemePalette) -> None:
        self._window.setStyleSheet(build_qss(palette))
        apply_windows_titlebar_theme(int(self._window.winId()), palette.is_dark)
        self._nav_rail.apply_theme(palette)
        self._command_bar.apply_theme(palette, privacy_active=self._report_store.privacy_active)
        self._status_bar.apply_theme(palette)
        for sb in self._scrollbars:
            sb.apply_theme(palette)
        for page in self._pages:
            page.apply_theme(palette)
        if (disp := self._report_store.display_report()) is not None:
            self.render_report(disp)

    def sync_privacy(self, palette: ThemePalette, enabled: bool) -> None:
        self._command_bar.btn_privacy.blockSignals(True)
        self._command_bar.btn_privacy.setChecked(enabled)
        self._command_bar.btn_privacy.blockSignals(False)
        self._command_bar.apply_theme(palette, privacy_active=enabled)
        self._status_bar.btn_privacy.setText("Privacy: ON" if enabled else "Privacy: OFF")
        self._page_overview.set_privacy_mode(enabled)
        self._page_settings.set_privacy_mode(enabled)
        self._page_fixes.set_privacy_mode(enabled, extra_tokens=self._report_store.extra_privacy_tokens())

    def update_chrome_from_report(self, report: dict[str, Any]) -> None:
        score = report.get("health_score")
        status = str(report.get("overall_status") or "HEALTHY").upper()
        if score is not None:
            variant = "ok" if status == "HEALTHY" else ("warning" if status == "WARNING" else "danger")
            self._command_bar.badge_scan_status.setText(f"{status.title()} · {score}/100")
            self._command_bar.badge_scan_status.set_variant(variant)
        if gen := str(report.get("generated_at") or ""):
            self._status_bar.lbl_last_scan.setText(f"Last scan: {gen}")
        errs = report.get("errors") or []
        self._status_bar.btn_warnings.setText(f"{len(errs)} scan warning{'s' if len(errs) != 1 else ''}")
        self._status_bar.btn_warnings.setVisible(bool(errs))

    def render_report(self, report: dict[str, Any]) -> None:
        self._page_overview.update_report(report)
        self._page_network.update_report(report, external_lookups_enabled=self._settings.external_lookups)
        self._page_hardware.update_report(report)
        self._page_events.update_report(report)
        rec_source = self._report_store.raw_report if self._report_store.raw_report is not None else report
        raw_temp_mb = (rec_source.get("system") or {}).get("temp_size_mb")
        temp_mb_val = float(raw_temp_mb) if isinstance(raw_temp_mb, (int, float)) else None
        self._page_fixes.set_recommendations(recommended_fixes_for_report(rec_source), temp_size_mb=temp_mb_val)
        self.update_chrome_from_report(report)

    def set_scan_busy(self, busy: bool) -> None:
        self._command_bar.btn_run_scan.setEnabled(not busy)
        self._command_bar.btn_run_scan.setText("Scanning..." if busy else "Run Scan")
        self._command_bar.btn_speedtest.setEnabled(not busy)
        self._page_network.set_speed_busy(busy)
        self._command_bar.prog_strip.setVisible(busy)

    def on_scan_started(self) -> None:
        self.set_scan_busy(True)
        self._command_bar.badge_scan_status.setText("Scanning...")
        self._command_bar.badge_scan_status.set_variant("info")
        self._command_bar.prog_bar.setValue(8)
        self._command_bar.lbl_prog.setText("Starting diagnostic scan...")
        self._page_overview.set_scanning_state(True)

    def on_scan_progress(self, step: int, total: int, msg: str) -> None:
        self._command_bar.lbl_prog.setText(f"[{step}/{total}] {msg}")
        self._command_bar.prog_bar.setValue(max(10, int((step / max(1, total)) * 100)))

    def on_scan_failed(self, err: str) -> None:
        self.set_scan_busy(False)
        self._command_bar.badge_scan_status.setText("Scan failed")
        self._command_bar.badge_scan_status.set_variant("danger")
        self._page_overview.set_scan_error(err)
        QMessageBox.critical(self._window, "Scan Error", f"Diagnostic scan failed:\n{err}")

    def on_live_sample(self, sample: dict[str, Any]) -> None:
        self._page_overview.update_live_sample(sample)
        self._page_hardware.set_last_live_sample(sample)
        self._page_settings.update_cpu_sensor_status(
            str(sample.get("cpu_temp_source") or ""), str(sample.get("cpu_temp_status") or "")
        )

    def open_warnings_dialog(self, palette: ThemePalette) -> None:
        if errs := ((self._report_store.display_report() or {}).get("errors") or []):
            ScanWarningsDialog(errs, palette, self._respect_animations_fn, self._window).exec()
