"""Primary Fluent desktop window composing chrome, 6 pages, shortcuts, and controllers."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QGuiApplication, QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import QHBoxLayout, QMainWindow, QStackedWidget, QVBoxLayout, QWidget

from winnet.core import EXTERNAL_HOSTS, is_user_admin, list_safe_fixes
from winnet.paths import resource_path
from winnet.ui.chrome import CommandBarWidget, NavRailWidget, StatusBarWidget
from winnet.ui.controllers import (
    ChromePresenter,
    ElevationController,
    ExportController,
    FixController,
    ReportStore,
    ScanController,
    TelemetryController,
    WorkerRegistry,
)
from winnet.ui.pages import EventsPage, FixesPage, HardwarePage, NetworkPage, OverviewPage, SettingsPage
from winnet.ui.settings import AppSettings, load_settings, save_settings
from winnet.ui.theme import ThemePalette, build_palette
from winnet.ui.widgets import FluentScrollBar, attach_fluent_scrolling
from winnet.version import APP_NAME, __version__

logger = logging.getLogger(__name__)
_PAGE_TITLES: tuple[str, ...] = ("Overview", "Network", "Hardware", "Events", "Fixes", "Settings")


class WinNetDoctorWindow(QMainWindow):
    """Primary Windows 11 Fluent desktop window for WinNet Doctor."""

    def __init__(
        self,
        *,
        auto_scan: bool = True,
        start_live_monitor: bool = True,
        settings_path: Path | None = None,
        accent_hex: str | None = None,
        log_path: Path | None = None,
        is_admin: bool | None = None,
        fix_worker_factory: Any = None,
    ) -> None:
        super().__init__()
        self._settings_path, self._accent_override, self._log_path = settings_path, accent_hex, log_path
        self.settings: AppSettings = load_settings(settings_path)
        self.palette: ThemePalette = build_palette(self.settings.theme, accent_hex=accent_hex)
        self._is_admin: bool = bool(is_user_admin()) if is_admin is None else bool(is_admin)
        self._need_clean_os_exit: bool = False
        self._fluent_scrollbars: list[FluentScrollBar] = []

        self.setWindowTitle(f"{APP_NAME} {__version__}")
        self.setMinimumSize(1080, 620)
        ico = resource_path("app_icon.ico")
        if ico.exists():
            self.setWindowIcon(QIcon(str(ico)))

        self.worker_registry = WorkerRegistry(self)
        self.report_store = ReportStore(privacy_active=bool(self.settings.privacy_mode), parent=self)
        self.telemetry_controller = TelemetryController(enabled=start_live_monitor, parent=self)
        self.live_monitor = self.telemetry_controller.monitor

        self._build_layout(self.telemetry_controller.disks_meta)
        self._fluent_scrollbars = attach_fluent_scrolling(self, self.palette, respect_animations_fn=self._respect_animations)
        self._init_controllers(fix_worker_factory=fix_worker_factory)
        self._connect_signals()
        self._setup_shortcuts()

        self.apply_theme(self.settings.theme, persist=False)
        self.presenter.sync_privacy(self.palette, self.report_store.privacy_active)
        self._size_and_center()
        self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self.setFocus()

        try:
            hints = QGuiApplication.styleHints()
            if hasattr(hints, "colorSchemeChanged"):
                hints.colorSchemeChanged.connect(self._on_os_color_scheme_changed)
        except (AttributeError, RuntimeError) as exc:
            logger.debug("colorSchemeChanged signal unavailable: %s", exc)

        self._resize_fit_timer = QTimer(self)
        self._resize_fit_timer.setSingleShot(True)
        self._resize_fit_timer.setInterval(70)
        self._resize_fit_timer.timeout.connect(self.page_network.refit_tables)

        self._speed_hide_timer = QTimer(self)
        self._speed_hide_timer.setSingleShot(True)
        self._speed_hide_timer.setInterval(2000)
        self._speed_hide_timer.timeout.connect(self.page_network.hide_speed_progress)

        self.telemetry_controller.start()
        if auto_scan:
            self.start_scan()

    def _build_layout(self, disks_meta: list[dict[str, Any]]) -> None:
        root = QWidget()
        self.setCentralWidget(root)
        main_h = QHBoxLayout(root)
        main_h.setContentsMargins(0, 0, 0, 0)
        main_h.setSpacing(0)

        self.nav_rail = NavRailWidget(self.palette)
        self.nav_buttons = self.nav_rail.buttons
        main_h.addWidget(self.nav_rail)

        right = QWidget()
        right_v = QVBoxLayout(right)
        right_v.setContentsMargins(0, 0, 0, 0)
        right_v.setSpacing(0)

        self.command_bar = CommandBarWidget(self.palette, privacy_active=self.report_store.privacy_active)
        self.lbl_page_title = self.command_bar.lbl_page_title
        self.badge_scan_status = self.command_bar.badge_scan_status
        self.btn_run_scan = self.command_bar.btn_run_scan
        self.btn_speedtest = self.command_bar.btn_speedtest
        self.btn_export = self.command_bar.btn_export
        self.btn_copy = self.command_bar.btn_copy
        self.btn_privacy = self.command_bar.btn_privacy
        right_v.addWidget(self.command_bar)

        self.pages = QStackedWidget()
        self.page_overview = OverviewPage(self.palette, disks_meta, self._respect_animations)
        self.page_network = NetworkPage(self.palette, self._respect_animations)
        self.page_hardware = HardwarePage(self.palette, self._respect_animations)
        self.page_events = EventsPage(self.palette, self._respect_animations)
        self.page_fixes = FixesPage(self.palette, list_safe_fixes(), self._is_admin)
        self.page_settings = SettingsPage(
            self.palette, self.settings, EXTERNAL_HOSTS,
            log_path=self._log_path, respect_animations_fn=self._respect_animations,
        )
        for page in (
            self.page_overview, self.page_network, self.page_hardware,
            self.page_events, self.page_fixes, self.page_settings,
        ):
            self.pages.addWidget(page)
        right_v.addWidget(self.pages, 1)

        self.status_bar_widget = StatusBarWidget(is_admin=self._is_admin)
        self.btn_status_privacy = self.status_bar_widget.btn_privacy
        self.btn_status_warnings = self.status_bar_widget.btn_warnings
        right_v.addWidget(self.status_bar_widget)
        main_h.addWidget(right, 1)

    def _init_controllers(self, *, fix_worker_factory: Any = None) -> None:
        self.presenter = ChromePresenter(
            self, nav_rail=self.nav_rail, command_bar=self.command_bar, status_bar=self.status_bar_widget,
            page_overview=self.page_overview, page_network=self.page_network, page_hardware=self.page_hardware,
            page_events=self.page_events, page_fixes=self.page_fixes, page_settings=self.page_settings,
            report_store=self.report_store, settings=self.settings,
            scrollbars=self._fluent_scrollbars, respect_animations_fn=self._respect_animations,
        )
        self.scan_controller = ScanController(self.worker_registry, self.settings, parent=self)
        self.fix_controller = FixController(
            self, self.page_fixes, self.report_store, self.worker_registry,
            is_admin_fn=lambda: self._is_admin,
            is_network_busy_fn=lambda: self.scan_controller.is_scan_running or self.scan_controller.is_speed_running,
            worker_factory=fix_worker_factory,
        )
        self.elevation_controller = ElevationController(
            self, self.page_settings, self.worker_registry, is_admin_fn=lambda: self._is_admin
        )
        self.export_controller = ExportController(
            self, self.report_store,
            btn_copy_bar=self.btn_copy, btn_copy_overview=self.page_overview.btn_copy_ticket,
            log_path=self._log_path,
        )

    def _connect_signals(self) -> None:
        self.nav_rail.page_selected.connect(self.switch_page)
        self.command_bar.scan_requested.connect(self.start_scan)
        self.command_bar.speedtest_requested.connect(self.start_speedtest_from_command_bar)
        self.command_bar.export_html_requested.connect(self.export_html_report)
        self.command_bar.export_json_requested.connect(self.export_json_report)
        self.command_bar.copy_summary_requested.connect(self.copy_ticket_summary)
        self.command_bar.privacy_toggled.connect(self.set_privacy_mode)
        self.status_bar_widget.privacy_clicked.connect(self.toggle_privacy_mode)
        self.status_bar_widget.warnings_clicked.connect(lambda: self.presenter.open_warnings_dialog(self.palette))
        self.status_bar_widget.open_logs_clicked.connect(self.open_logs_folder)

        self.page_overview.fix_requested.connect(self._on_overview_fix_requested)
        self.page_overview.copy_summary_requested.connect(self.copy_ticket_summary)
        self.page_overview.warnings_requested.connect(lambda: self.presenter.open_warnings_dialog(self.palette))
        self.page_overview.cpu_sensor_action_requested.connect(self.elevation_controller.handle_cpu_sensor_action)
        self.page_network.speedtest_requested.connect(self.start_speedtest)
        self.page_hardware.proc_refresh_requested.connect(self.refresh_processes)
        self.page_fixes.fix_triggered.connect(self.trigger_fix)
        self.page_fixes.elevate_requested.connect(self.relaunch_as_admin)

        self.page_settings.theme_changed.connect(lambda mode: self.apply_theme(mode, persist=True))
        self.page_settings.privacy_default_changed.connect(lambda v: self._save_setting("privacy_mode", v, sync_privacy=True))
        self.page_settings.include_speedtest_changed.connect(lambda v: self._save_setting("include_speedtest_in_scan", v))
        self.page_settings.external_lookups_changed.connect(lambda v: self._save_setting("external_lookups", v, refresh_net=True))
        self.page_settings.respect_animations_changed.connect(lambda v: self._save_setting("respect_animations", v))
        self.page_settings.open_logs_requested.connect(self.open_logs_folder)
        self.page_settings.elevate_requested.connect(self.relaunch_as_admin)
        self.page_settings.install_pawnio_requested.connect(self.install_pawnio_sensor_driver)

        self.report_store.privacy_changed.connect(lambda on: self.presenter.sync_privacy(self.palette, on))
        self.report_store.report_changed.connect(self.presenter.render_report)
        self.telemetry_controller.sample_ready.connect(self.presenter.on_live_sample)

        sc = self.scan_controller
        sc.scan_started.connect(self.presenter.on_scan_started)
        sc.scan_progress.connect(self.presenter.on_scan_progress)
        sc.scan_completed.connect(self._on_scan_done)
        sc.scan_failed.connect(self.presenter.on_scan_failed)
        sc.speedtest_started.connect(self._on_speedtest_started)
        sc.speedtest_stage.connect(self.page_network.on_speedtest_stage)
        sc.speedtest_completed.connect(self.handle_speedtest_result)
        sc.proc_refresh_started.connect(lambda k: self.page_hardware.set_proc_refreshing(k, True))
        sc.proc_refresh_completed.connect(self.handle_process_refresh)

        self.fix_controller.elevation_requested.connect(self.relaunch_as_admin)
        self.fix_controller.disk_space_refresh_requested.connect(self.telemetry_controller.refresh_disk_space)
        self.elevation_controller.cpu_sensor_reload_requested.connect(self.telemetry_controller.reload_cpu_sensor)
        self.elevation_controller.close_window_requested.connect(self.close)

    def _setup_shortcuts(self) -> None:
        pairs = [
            ("Ctrl+R", self.start_scan), ("Ctrl+T", self.start_speedtest_from_command_bar),
            ("Ctrl+E", self.export_html_report), ("Ctrl+Shift+E", self.export_json_report),
            ("Ctrl+Shift+C", self.copy_ticket_summary), ("Ctrl+P", self.toggle_privacy_mode),
            ("F1", lambda: self.switch_page(5)),
            *((f"Ctrl+{i + 1}", lambda idx=i: self.switch_page(idx)) for i in range(6)),
        ]
        self._shortcuts: list[QShortcut] = []
        for seq, slot in pairs:
            sc = QShortcut(QKeySequence(seq), self)
            sc.activated.connect(slot)
            self._shortcuts.append(sc)

    def _respect_animations(self) -> bool:
        return bool(self.settings.respect_animations)

    def _size_and_center(self) -> None:
        screen = QGuiApplication.primaryScreen()
        if screen is None:
            self.resize(1160, 740)
            return
        avail = screen.availableGeometry()
        tw = max(1080, min(int(avail.width() * 0.72), 1320, avail.width() - 48))
        th = max(640, min(int(avail.height() * 0.78), 840, avail.height() - 48))
        self.resize(tw, th)
        self.move(avail.x() + (avail.width() - tw) // 2, avail.y() + (avail.height() - th) // 2)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    @property
    def is_admin(self) -> bool:
        return self._is_admin

    @property
    def needs_clean_os_exit(self) -> bool:
        return self._need_clean_os_exit

    @property
    def fix_worker(self) -> Any:
        return self.fix_controller.fix_worker

    @property
    def shortcut_sequences(self) -> set[str]:
        return {sc.key().toString() for sc in self._shortcuts}

    def display_report(self) -> dict[str, Any] | None:
        return self.report_store.display_report()

    def current_report(self, *, raw: bool = False) -> dict[str, Any] | None:
        return self.report_store.current_report(raw=raw)

    def set_report(self, report: dict[str, Any]) -> None:
        self.page_hardware.cache_raw_report_icons(report)
        self.btn_export.setEnabled(True)
        self.btn_copy.setEnabled(True)
        self.report_store.set_report(report)
        if self.report_store.privacy_active:
            self.page_fixes.set_privacy_mode(True, extra_tokens=self.report_store.extra_privacy_tokens())

    load_report = set_report

    def apply_theme(self, mode: str, *, persist: bool = False) -> None:
        if persist:
            self.settings.theme = mode
            save_settings(self.settings, self._settings_path)
        self.palette = build_palette(mode, accent_hex=self._accent_override)
        self.presenter.apply_palette(self.palette)

    def switch_page(self, index: int) -> None:
        if not (0 <= index < self.pages.count()):
            return
        self.pages.setCurrentIndex(index)
        self.lbl_page_title.setText(_PAGE_TITLES[index])
        self.nav_rail.set_active_index(index)
        if index == 1:
            QTimer.singleShot(0, self.page_network.refit_tables)

    def toggle_privacy_mode(self) -> None:
        self.report_store.toggle_privacy_mode()

    def set_privacy_mode(self, enabled: bool) -> None:
        self.report_store.set_privacy_mode(enabled)

    def start_scan(self) -> None:
        self.scan_controller.start_scan()

    def start_speedtest_from_command_bar(self) -> None:
        if not (self.scan_controller.is_scan_running or self.scan_controller.is_speed_running):
            self.switch_page(1)
            self.start_speedtest()

    def start_speedtest(self) -> None:
        self._speed_hide_timer.stop()
        self.scan_controller.start_speedtest()

    def refresh_processes(self, kind: str) -> None:
        self.scan_controller.refresh_processes(kind)

    def trigger_fix(self, action_id: str, impact: str = "none") -> None:
        self.fix_controller.trigger_fix(action_id, impact)

    def handle_fix_result(self, res: dict[str, Any]) -> None:
        self.fix_controller.handle_fix_result(res)

    def handle_scan_failed(self, err: str) -> None:
        self.presenter.on_scan_failed(err)

    def handle_speedtest_result(self, spd: dict[str, Any]) -> None:
        self.btn_run_scan.setEnabled(True)
        self.btn_speedtest.setEnabled(True)
        self.page_network.on_speedtest_finished(spd)
        self._speed_hide_timer.start()
        if (disp := self.report_store.merge_speedtest(spd)) is not None:
            self.page_overview.update_report(disp)
            self.presenter.update_chrome_from_report(disp)

    def handle_process_refresh(self, kind: str, data: dict[str, Any]) -> None:
        self.page_hardware.set_proc_refreshing(kind, False)
        key = "top_ram" if kind == "ram" else "top_cpu"
        if plist := (data.get(key) or []):
            self.page_hardware.cache_raw_process_icons(plist)
            self.page_hardware.update_processes(kind, self.report_store.merge_processes(key, plist))

    def install_pawnio_sensor_driver(self) -> None:
        self.elevation_controller.install_pawnio_sensor_driver()

    def relaunch_as_admin(self) -> None:
        self.elevation_controller.relaunch_as_admin()

    def copy_ticket_summary(self) -> None:
        self.export_controller.copy_ticket_summary()

    def export_html_report(self) -> None:
        self.export_controller.export_html_report()

    def export_json_report(self) -> None:
        self.export_controller.export_json_report()

    def open_logs_folder(self) -> None:
        self.export_controller.open_logs_folder()

    # ------------------------------------------------------------------
    # Internal Helpers & Lifecycle
    # ------------------------------------------------------------------

    def _on_os_color_scheme_changed(self, _scheme: Any) -> None:
        if self.settings.theme == "system":
            self.apply_theme("system", persist=False)

    def _save_setting(self, attr: str, value: bool, *, sync_privacy: bool = False, refresh_net: bool = False) -> None:
        setattr(self.settings, attr, value)
        save_settings(self.settings, self._settings_path)
        if sync_privacy:
            self.set_privacy_mode(value)
        if refresh_net and (disp := self.display_report()) is not None:
            self.page_network.update_report(disp, external_lookups_enabled=self.settings.external_lookups)

    def _on_scan_done(self, report: dict[str, Any]) -> None:
        self.presenter.set_scan_busy(False)
        self.set_report(report)

    def _on_speedtest_started(self) -> None:
        self.btn_run_scan.setEnabled(False)
        self.btn_speedtest.setEnabled(False)
        self.page_network.set_speedtest_running(True)

    def _on_overview_fix_requested(self, action_id: str) -> None:
        self.switch_page(4)
        if action_id and action_id != "__open_fixes__":
            self.page_fixes.focus_fix(action_id)

    def resizeEvent(self, event: Any) -> None:  # type: ignore[override]
        super().resizeEvent(event)
        if hasattr(self, "_resize_fit_timer"):
            self._resize_fit_timer.start()

    def closeEvent(self, event: Any) -> None:  # type: ignore[override]
        self._resize_fit_timer.stop()
        self._speed_hide_timer.stop()
        self.telemetry_controller.close()
        extra = (
            *self.scan_controller.all_workers(),
            self.fix_controller.fix_worker,
            self.elevation_controller.pawnio_worker,
        )
        if self.worker_registry.shutdown_all(extra):
            self._need_clean_os_exit = True
        self.hide()
        event.accept()
