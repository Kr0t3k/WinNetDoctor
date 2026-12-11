"""Settings page: Appearance, Privacy & Network preferences, external hosts transparency, logs, and About."""

from __future__ import annotations

import os
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from PySide6.QtCore import QSize, Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QIcon
from PySide6.QtWidgets import (
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from winnet.core import sanitize_text
from winnet.logging_setup import LOG_FILE_NAME
from winnet.paths import logs_dir, resource_path
from winnet.ui.icons import svg_icon, svg_pixmap
from winnet.ui.settings import AppSettings
from winnet.ui.theme import ThemePalette
from winnet.ui.widgets import (
    BadgeLabel,
    FluentToggleSwitch,
    fit_table_no_scroll,
    make_card,
    make_divider,
    make_table,
    repolish,
    wrap_scroll,
)
from winnet.version import APP_NAME, AUTHOR, REPO_URL, __version__

_SHORTCUTS: tuple[tuple[str, str], ...] = (
    ("Ctrl+R", "Run full diagnostic scan"),
    ("Ctrl+T", "Run internet speed test"),
    ("Ctrl+E", "Export standalone HTML report"),
    ("Ctrl+Shift+E", "Export JSON report"),
    ("Ctrl+Shift+C", "Copy ticket-ready summary"),
    ("Ctrl+P", "Toggle Privacy Mode"),
    ("Ctrl+1 .. Ctrl+6", "Switch navigation pages"),
    ("F1", "Open Settings & About"),
)


class SettingsPage(QWidget):
    """Grouped Windows 11 Settings-style preferences, transparency table, logs, and About card."""

    theme_changed = Signal(str)
    privacy_default_changed = Signal(bool)
    include_speedtest_changed = Signal(bool)
    external_lookups_changed = Signal(bool)
    respect_animations_changed = Signal(bool)
    open_logs_requested = Signal()
    elevate_requested = Signal()
    install_pawnio_requested = Signal()

    def __init__(
        self,
        palette: ThemePalette,
        settings: AppSettings,
        external_hosts: Sequence[dict[str, Any]],
        log_path: Path | None = None,
        respect_animations_fn: Callable[[], bool] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._palette = palette
        self._settings = settings
        self._respect_animations_fn = respect_animations_fn or (lambda: True)
        self._toggles: list[FluentToggleSwitch] = []
        self._raw_log_path: Path = log_path or (logs_dir() / LOG_FILE_NAME)
        self._privacy_mode: bool = False

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        content = QWidget()
        lay = QVBoxLayout(content)
        lay.setContentsMargins(24, 18, 24, 24)
        lay.setSpacing(16)

        # ---- 1. Appearance ----
        app_card, app_lay = make_card("Appearance", object_name="SettingsCard")

        theme_row = QHBoxLayout()
        theme_row.setSpacing(12)
        t_col = QVBoxLayout()
        t_col.setSpacing(2)
        t_lbl = QLabel("App theme")
        t_lbl.setObjectName("SubTitle")
        t_sub = QLabel("Follow your Windows Dark/Light mode automatically or choose a fixed theme.")
        t_sub.setObjectName("CaptionText")
        t_sub.setWordWrap(True)
        t_col.addWidget(t_lbl)
        t_col.addWidget(t_sub)
        theme_row.addLayout(t_col, 1)

        seg_row = QHBoxLayout()
        seg_row.setSpacing(6)
        self.btn_theme_system = self._make_theme_btn("Follow Windows", "system")
        self.btn_theme_light = self._make_theme_btn("Light", "light")
        self.btn_theme_dark = self._make_theme_btn("Dark", "dark")
        self._theme_buttons = (
            ("system", "monitor", self.btn_theme_system),
            ("light", "sun", self.btn_theme_light),
            ("dark", "moon", self.btn_theme_dark),
        )
        for _k, _ico, btn in self._theme_buttons:
            seg_row.addWidget(btn)
        theme_row.addLayout(seg_row)
        app_lay.addLayout(theme_row)

        app_lay.addWidget(make_divider())

        self.chk_animations = self._add_toggle_row(
            app_lay,
            "Respect Windows animation effects",
            "Automatically disables smooth scroll physics and gauge animations when Windows animations are off.",
            settings.respect_animations,
            self.respect_animations_changed.emit,
        )
        lay.addWidget(app_card)

        # ---- 2. Privacy & Network ----
        priv_card, priv_lay = make_card("Privacy & Network", object_name="SettingsCard")

        self.chk_privacy = self._add_toggle_row(
            priv_lay,
            "Enable Privacy Mode by default",
            "Masks hostnames, IP addresses, Wi-Fi SSID, and usernames on startup without rescanning.",
            settings.privacy_mode,
            self.privacy_default_changed.emit,
        )
        priv_lay.addWidget(make_divider())

        self.chk_speedtest = self._add_toggle_row(
            priv_lay,
            "Include speed test during full scan",
            "Off by default. Running a speed test transfers ~50–500 MB depending on connection speed.",
            settings.include_speedtest_in_scan,
            self.include_speedtest_changed.emit,
        )
        priv_lay.addWidget(make_divider())

        self.chk_external = self._add_toggle_row(
            priv_lay,
            "Allow external lookups (ISP & DNS owner)",
            "Queries public metadata services for your ISP name, city, and public IP during scans.",
            settings.external_lookups,
            self.external_lookups_changed.emit,
        )
        priv_lay.addWidget(make_divider())

        ext_hdr = QLabel("External Services Transparency")
        ext_hdr.setObjectName("SubTitle")
        ext_sub = QLabel("Every external host WinNet Doctor may contact and why:")
        ext_sub.setObjectName("CaptionText")
        priv_lay.addWidget(ext_hdr)
        priv_lay.addWidget(ext_sub)

        self.tbl_hosts = make_table(["Host", "Purpose", "Optional"])
        self.tbl_hosts.horizontalHeader().setStretchLastSection(False)
        self.tbl_hosts.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.tbl_hosts.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.tbl_hosts.setWordWrap(True)
        self.tbl_hosts.setRowCount(len(external_hosts))
        for i, h in enumerate(external_hosts):
            self.tbl_hosts.setItem(i, 0, QTableWidgetItem(str(h.get("host") or "")))
            self.tbl_hosts.setItem(i, 1, QTableWidgetItem(str(h.get("purpose") or "")))
            raw_opt = h.get("optional")
            opt_txt = ("Yes" if raw_opt else "No (Core)") if isinstance(raw_opt, bool) else str(raw_opt or "No")
            self.tbl_hosts.setItem(i, 2, QTableWidgetItem(opt_txt))
        fit_table_no_scroll(self.tbl_hosts)
        priv_lay.addWidget(self.tbl_hosts)
        lay.addWidget(priv_card)

        # ---- 3. Diagnostics & Logs ----
        log_card, log_lay = make_card("Diagnostics & Logs", object_name="SettingsCard")
        log_row = QHBoxLayout()
        log_row.setSpacing(12)
        log_col = QVBoxLayout()
        log_col.setSpacing(2)
        l_title = QLabel("Application log file")
        l_title.setObjectName("SubTitle")
        self.lbl_log_path = QLabel(str(self._raw_log_path))
        self.lbl_log_path.setObjectName("MonoLabel")
        self.lbl_log_path.setWordWrap(True)
        self.lbl_log_path.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        log_col.addWidget(l_title)
        log_col.addWidget(self.lbl_log_path)
        log_row.addLayout(log_col, 1)

        self.btn_open_logs = QPushButton("Open Logs Folder")
        self.btn_open_logs.setObjectName("SecondaryBtn")
        self.btn_open_logs.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_open_logs.setIconSize(QSize(15, 15))
        self.btn_open_logs.clicked.connect(self.open_logs_requested.emit)
        log_row.addWidget(self.btn_open_logs)
        log_lay.addLayout(log_row)

        log_lay.addWidget(make_divider())

        # Standalone CPU Hardware Sensor (PawnIO) status row
        cpu_row = QHBoxLayout()
        cpu_row.setSpacing(12)
        cpu_col = QVBoxLayout()
        cpu_col.setSpacing(2)
        c_title = QLabel("Standalone CPU Die Temperature Sensor (PawnIO)")
        c_title.setObjectName("SubTitle")
        self.lbl_cpu_sensor_desc = QLabel(
            "Reads Intel/AMD CPU die temperatures directly without running Core Temp or HWiNFO64 "
            "when the Microsoft-signed PawnIO driver is installed and the app runs as Administrator."
        )
        self.lbl_cpu_sensor_desc.setObjectName("CaptionText")
        self.lbl_cpu_sensor_desc.setWordWrap(True)
        cpu_col.addWidget(c_title)
        cpu_col.addWidget(self.lbl_cpu_sensor_desc)
        cpu_row.addLayout(cpu_col, 1)

        self.badge_cpu_sensor = BadgeLabel("Checking...", variant="neutral")
        cpu_row.addWidget(self.badge_cpu_sensor)

        self.btn_cpu_sensor_action = QPushButton("Install PawnIO Driver")
        self.btn_cpu_sensor_action.setObjectName("SecondaryBtn")
        self.btn_cpu_sensor_action.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_cpu_sensor_action.setIconSize(QSize(14, 14))
        self.btn_cpu_sensor_action.clicked.connect(self._on_cpu_sensor_action)
        self._cpu_sensor_mode = "install"
        self._cpu_sensor_installing = False
        cpu_row.addWidget(self.btn_cpu_sensor_action)
        log_lay.addLayout(cpu_row)

        lay.addWidget(log_card)

        # ---- 4. About & Keyboard Shortcuts ----
        about_card, about_lay = make_card("About", object_name="SettingsCard")
        ab_row = QHBoxLayout()
        ab_row.setSpacing(14)

        self._app_icon_lbl = QLabel()
        self._app_icon_lbl.setFixedSize(44, 44)
        ico_file = resource_path("app_icon.ico")
        if ico_file.exists():
            self._app_icon_lbl.setPixmap(QIcon(str(ico_file)).pixmap(44, 44))
        ab_row.addWidget(self._app_icon_lbl, 0, Qt.AlignmentFlag.AlignTop)

        ab_col = QVBoxLayout()
        ab_col.setSpacing(3)
        name_row = QHBoxLayout()
        name_row.setSpacing(8)
        n_lbl = QLabel(APP_NAME)
        n_lbl.setObjectName("CardTitle")
        name_row.addWidget(n_lbl)
        name_row.addWidget(BadgeLabel(f"v{__version__}", variant="accent"))
        name_row.addWidget(BadgeLabel("MIT License", variant="neutral"))
        name_row.addStretch(1)
        ab_col.addLayout(name_row)

        auth_lbl = QLabel(f"Windows PC & network diagnostics desktop application by {AUTHOR}.")
        auth_lbl.setObjectName("MutedText")
        auth_lbl.setWordWrap(True)
        ab_col.addWidget(auth_lbl)

        self.btn_repo = QPushButton(REPO_URL)
        self.btn_repo.setObjectName("LinkBtn")
        self.btn_repo.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_repo.setIconSize(QSize(13, 13))
        self.btn_repo.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(REPO_URL)))
        ab_col.addWidget(self.btn_repo, 0, Qt.AlignmentFlag.AlignLeft)
        ab_row.addLayout(ab_col, 1)
        about_lay.addLayout(ab_row)

        about_lay.addWidget(make_divider())

        sc_title = QLabel("Keyboard Shortcuts")
        sc_title.setObjectName("SubTitle")
        about_lay.addWidget(sc_title)

        sc_grid = QGridLayout()
        sc_grid.setHorizontalSpacing(22)
        sc_grid.setVerticalSpacing(6)
        for idx, (keys, desc) in enumerate(_SHORTCUTS):
            ri = idx // 2
            ci = (idx % 2) * 2
            k_badge = BadgeLabel(keys, variant="neutral")
            d_lbl = QLabel(desc)
            d_lbl.setObjectName("MutedText")
            sc_grid.addWidget(k_badge, ri, ci, Qt.AlignmentFlag.AlignLeft)
            sc_grid.addWidget(d_lbl, ri, ci + 1, Qt.AlignmentFlag.AlignLeft)
        sc_grid.setColumnStretch(1, 1)
        sc_grid.setColumnStretch(3, 1)
        about_lay.addLayout(sc_grid)

        lay.addWidget(about_card)
        lay.addStretch(1)

        outer.addWidget(wrap_scroll(content))
        self.sync_settings(settings)
        self.apply_theme(palette)

    def _make_theme_btn(self, text: str, mode: str) -> QPushButton:
        btn = QPushButton(text)
        btn.setObjectName("ChipBtn")
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.setIconSize(QSize(14, 14))
        btn.clicked.connect(lambda _=False, m=mode: self._select_theme(m))
        return btn

    def _add_toggle_row(
        self,
        parent_lay: QVBoxLayout,
        title: str,
        description: str,
        initial: bool,
        callback,
    ) -> FluentToggleSwitch:
        row = QHBoxLayout()
        row.setSpacing(12)
        col = QVBoxLayout()
        col.setSpacing(2)
        tl = QLabel(title)
        tl.setObjectName("SubTitle")
        dl = QLabel(description)
        dl.setObjectName("CaptionText")
        dl.setWordWrap(True)
        col.addWidget(tl)
        col.addWidget(dl)
        row.addLayout(col, 1)

        toggle = FluentToggleSwitch(
            self._palette,
            checked=initial,
            respect_animations_fn=self._respect_animations_fn,
        )
        toggle.setAccessibleName(title)
        toggle.toggled.connect(callback)
        self._toggles.append(toggle)
        row.addWidget(toggle, 0, Qt.AlignmentFlag.AlignVCenter)
        parent_lay.addLayout(row)
        return toggle

    def _select_theme(self, mode: str) -> None:
        self._highlight_theme(mode)
        self.theme_changed.emit(mode)

    def _highlight_theme(self, mode: str) -> None:
        for key, _ico, btn in self._theme_buttons:
            btn.setProperty("active", key == mode)
            repolish(btn)

    def set_privacy_mode(self, enabled: bool) -> None:
        self._privacy_mode = bool(enabled)
        self.lbl_log_path.setText(self._format_log_path())

    def _format_log_path(self) -> str:
        raw = str(self._raw_log_path)
        if not self._privacy_mode:
            return raw
        redacted = raw
        local_app = os.environ.get("LOCALAPPDATA", "").strip().rstrip("\\/")
        if local_app and (
            redacted.lower().startswith(local_app.lower() + "\\")
            or redacted.lower().startswith(local_app.lower() + "/")
        ):
            redacted = "%LOCALAPPDATA%" + redacted[len(local_app) :]
        return sanitize_text(redacted)

    def sync_settings(self, settings: AppSettings) -> None:
        self._settings = settings
        self._highlight_theme(settings.theme)
        for chk, val in (
            (self.chk_animations, settings.respect_animations),
            (self.chk_privacy, settings.privacy_mode),
            (self.chk_speedtest, settings.include_speedtest_in_scan),
            (self.chk_external, settings.external_lookups),
        ):
            chk.blockSignals(True)
            chk.setChecked(val)
            chk.blockSignals(False)

    def _on_cpu_sensor_action(self) -> None:
        if self._cpu_sensor_mode == "elevate":
            self.elevate_requested.emit()
        else:
            self.install_pawnio_requested.emit()

    def set_pawnio_installing(self, busy: bool) -> None:
        self._cpu_sensor_installing = bool(busy)
        self.btn_cpu_sensor_action.setEnabled(not busy)
        if busy:
            self.badge_cpu_sensor.setText("Installing...")
            self.badge_cpu_sensor.set_variant("info")
            self.btn_cpu_sensor_action.setText("Installing...")
        else:
            last_src = getattr(self, "_last_cpu_sensor_source", "")
            last_st = getattr(self, "_last_cpu_sensor_status", "")
            if last_src or last_st:
                self.update_cpu_sensor_status(last_src, last_st)

    def update_cpu_sensor_status(self, source: str, status: str) -> None:
        self._last_cpu_sensor_source = source
        self._last_cpu_sensor_status = status
        if self._cpu_sensor_installing:
            return
        if source:
            self.badge_cpu_sensor.setText(source)
            self.badge_cpu_sensor.set_variant("ok")
            self.btn_cpu_sensor_action.setVisible(False)
        elif status == "needs_admin":
            self.badge_cpu_sensor.setText("Admin required")
            self.badge_cpu_sensor.set_variant("warning")
            self._cpu_sensor_mode = "elevate"
            self.btn_cpu_sensor_action.setEnabled(True)
            self.btn_cpu_sensor_action.setText("Restart as Administrator")
            self.btn_cpu_sensor_action.setIcon(svg_icon("lock", self._palette.text_primary, size=14))
            self.btn_cpu_sensor_action.setVisible(True)
        elif status == "driver_missing":
            self.badge_cpu_sensor.setText("Driver not installed")
            self.badge_cpu_sensor.set_variant("neutral")
            self._cpu_sensor_mode = "install"
            self.btn_cpu_sensor_action.setEnabled(True)
            self.btn_cpu_sensor_action.setText("Install PawnIO Driver")
            self.btn_cpu_sensor_action.setIcon(svg_icon("shield_check", self._palette.text_primary, size=14))
            self.btn_cpu_sensor_action.setVisible(True)
        else:
            self.badge_cpu_sensor.setText("Unavailable")
            self.badge_cpu_sensor.set_variant("neutral")
            self.btn_cpu_sensor_action.setVisible(False)

    def apply_theme(self, palette: ThemePalette) -> None:
        self._palette = palette
        for toggle in self._toggles:
            toggle.apply_theme(palette)
        for key, ico_name, btn in self._theme_buttons:
            active = key == self._settings.theme
            col = palette.accent_text if active else palette.text_secondary
            btn.setIcon(svg_icon(ico_name, col, size=14))
        self.btn_open_logs.setIcon(svg_icon("folder", palette.text_primary, size=15))
        ico_act = "lock" if self._cpu_sensor_mode == "elevate" else "shield_check"
        self.btn_cpu_sensor_action.setIcon(svg_icon(ico_act, palette.text_primary, size=14))
        self.btn_repo.setIcon(svg_icon("external_link", palette.accent_text, size=13))
        if self._app_icon_lbl.pixmap().isNull():
            self._app_icon_lbl.setPixmap(svg_pixmap("shield_check", palette.accent_text, size=36))
