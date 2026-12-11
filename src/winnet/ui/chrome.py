"""Application chrome widgets: Left Navigation Rail, Top Command Bar, and Bottom Status Bar."""

from __future__ import annotations

from PySide6.QtCore import QRectF, QSize, Qt, Signal
from PySide6.QtGui import QAction, QColor, QIcon, QPainter
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QMenu,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from winnet.paths import resource_path
from winnet.ui.icons import svg_icon, svg_pixmap
from winnet.ui.theme import ThemePalette
from winnet.ui.widgets import BadgeLabel, make_divider, repolish
from winnet.version import APP_NAME, __version__


class NavRailButton(QPushButton):
    """Fluent left navigation item with Windows 11 active left-edge accent pill."""

    def __init__(
        self,
        label: str,
        icon_name: str,
        palette: ThemePalette,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(label, parent)
        self._icon_name = icon_name
        self._palette = palette
        self._active = False
        self.setObjectName("NavBtn")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setIconSize(QSize(16, 16))
        self.setProperty("active", False)
        self.setAccessibleName(f"{label} page")
        self.apply_theme(palette)

    def set_active(self, active: bool) -> None:
        self._active = bool(active)
        self.setProperty("active", self._active)
        self._update_icon()
        repolish(self)

    def apply_theme(self, palette: ThemePalette) -> None:
        self._palette = palette
        self._update_icon()
        self.update()

    def _update_icon(self) -> None:
        col = self._palette.accent_text if self._active else self._palette.text_secondary
        self.setIcon(svg_icon(self._icon_name, col, size=16))

    def paintEvent(self, event) -> None:  # type: ignore[override]
        super().paintEvent(event)
        if not self._active:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(self._palette.accent))
        pill_h = min(18.0, self.height() * 0.52)
        y = (self.height() - pill_h) / 2.0
        painter.drawRoundedRect(QRectF(2.0, y, 3.0, pill_h), 1.5, 1.5)
        painter.end()


class MenuPushButton(QPushButton):
    """Secondary command bar button rendering a crisp SVG chevron_down for its dropdown menu."""

    def __init__(self, label: str, palette: ThemePalette, parent: QWidget | None = None) -> None:
        super().__init__(label, parent)
        self._palette = palette
        self.setObjectName("SecondaryBtn")
        self.setProperty("data-menu", True)

    def apply_theme(self, palette: ThemePalette) -> None:
        self._palette = palette
        self.update()

    def paintEvent(self, event) -> None:  # type: ignore[override]
        super().paintEvent(event)
        col = self._palette.text_primary if self.isEnabled() else self._palette.btn_disabled_fg
        pm = svg_pixmap("chevron_down", col, size=12)
        painter = QPainter(self)
        painter.drawPixmap(self.width() - 20, (self.height() - 12) // 2, pm)
        painter.end()


class NavRailWidget(QFrame):
    """210px Windows 11 Fluent left navigation rail with 6 destinations."""

    page_selected = Signal(int)

    def __init__(self, palette: ThemePalette, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("NavRail")
        self.setFixedWidth(210)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 14, 10, 12)
        lay.setSpacing(4)

        brand_row = QHBoxLayout()
        brand_row.setContentsMargins(6, 0, 4, 4)
        brand_row.setSpacing(10)
        self.brand_icon_lbl = QLabel()
        self.brand_icon_lbl.setFixedSize(28, 28)
        ico = resource_path("app_icon.ico")
        if ico.exists():
            self.brand_icon_lbl.setPixmap(QIcon(str(ico)).pixmap(28, 28))
        brand_row.addWidget(self.brand_icon_lbl)

        brand_col = QVBoxLayout()
        brand_col.setSpacing(0)
        b_name = QLabel(APP_NAME)
        b_name.setObjectName("BrandTitle")
        b_ver = QLabel(f"v{__version__}")
        b_ver.setObjectName("BrandSub")
        brand_col.addWidget(b_name)
        brand_col.addWidget(b_ver)
        brand_row.addLayout(brand_col, 1)
        lay.addLayout(brand_row)

        lay.addSpacing(4)
        lay.addWidget(make_divider())
        lay.addSpacing(4)

        self.buttons: list[NavRailButton] = []
        top_destinations = (
            ("Overview", "overview"),
            ("Network", "network"),
            ("Hardware", "hardware"),
            ("Events", "events"),
            ("Fixes", "fixes"),
        )
        for idx, (label, ico_name) in enumerate(top_destinations):
            btn = NavRailButton(label, ico_name, palette)
            btn.clicked.connect(lambda _=False, i=idx: self.page_selected.emit(i))
            lay.addWidget(btn)
            self.buttons.append(btn)

        lay.addStretch(1)
        lay.addWidget(make_divider())
        lay.addSpacing(4)

        btn_settings = NavRailButton("Settings", "settings", palette)
        btn_settings.clicked.connect(lambda: self.page_selected.emit(5))
        lay.addWidget(btn_settings)
        self.buttons.append(btn_settings)
        self.buttons[0].set_active(True)

    def set_active_index(self, index: int) -> None:
        for i, btn in enumerate(self.buttons):
            btn.set_active(i == index)

    def apply_theme(self, palette: ThemePalette) -> None:
        if self.brand_icon_lbl.pixmap().isNull():
            self.brand_icon_lbl.setPixmap(svg_pixmap("shield_check", palette.accent_text, size=24))
        for btn in self.buttons:
            btn.apply_theme(palette)


class CommandBarWidget(QWidget):
    """Top contextual command bar with primary scan actions, export menu, privacy toggle, and progress strip."""

    scan_requested = Signal()
    speedtest_requested = Signal()
    export_html_requested = Signal()
    export_json_requested = Signal()
    copy_summary_requested = Signal()
    privacy_toggled = Signal(bool)

    def __init__(self, palette: ThemePalette, *, privacy_active: bool, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        bar = QFrame()
        bar.setObjectName("CommandBar")
        lay = QHBoxLayout(bar)
        lay.setContentsMargins(20, 12, 20, 12)
        lay.setSpacing(8)

        self.lbl_page_title = QLabel("Overview")
        self.lbl_page_title.setObjectName("PageTitle")
        self.badge_scan_status = BadgeLabel("Ready", variant="neutral")
        lay.addWidget(self.lbl_page_title)
        lay.addSpacing(6)
        lay.addWidget(self.badge_scan_status)
        lay.addStretch(1)

        self.btn_run_scan = QPushButton("Run Scan")
        self.btn_run_scan.setObjectName("PrimaryBtn")
        self.btn_run_scan.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_run_scan.setIconSize(QSize(15, 15))
        self.btn_run_scan.setToolTip("Run a full diagnostic scan (Ctrl+R)")
        self.btn_run_scan.clicked.connect(self.scan_requested.emit)

        self.btn_speedtest = QPushButton("Speed Test")
        self.btn_speedtest.setObjectName("SecondaryBtn")
        self.btn_speedtest.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_speedtest.setIconSize(QSize(15, 15))
        self.btn_speedtest.setToolTip("Open Network and run speed test (Ctrl+T)")
        self.btn_speedtest.clicked.connect(self.speedtest_requested.emit)

        self.btn_export = MenuPushButton("Export", palette)
        self.btn_export.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_export.setIconSize(QSize(15, 15))
        self.btn_export.setEnabled(False)
        self.btn_export.setToolTip("Export report as HTML (Ctrl+E) or JSON (Ctrl+Shift+E)")
        self.export_menu = QMenu(self)
        act_html = QAction("Export HTML Report...", self)
        act_html.triggered.connect(self.export_html_requested.emit)
        act_json = QAction("Export JSON Report...", self)
        act_json.triggered.connect(self.export_json_requested.emit)
        self.export_menu.addAction(act_html)
        self.export_menu.addAction(act_json)
        self.btn_export.setMenu(self.export_menu)

        self.btn_copy = QPushButton("Copy Summary")
        self.btn_copy.setObjectName("SecondaryBtn")
        self.btn_copy.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_copy.setIconSize(QSize(15, 15))
        self.btn_copy.setEnabled(False)
        self.btn_copy.setToolTip("Copy ticket-ready summary to clipboard (Ctrl+Shift+C)")
        self.btn_copy.clicked.connect(self.copy_summary_requested.emit)

        self.btn_privacy = QPushButton("Privacy")
        self.btn_privacy.setObjectName("ToggleBtn")
        self.btn_privacy.setCheckable(True)
        self.btn_privacy.setChecked(privacy_active)
        self.btn_privacy.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_privacy.setIconSize(QSize(15, 15))
        self.btn_privacy.setToolTip("Mask hostnames, IPs, Wi-Fi SSID, and usernames without rescanning (Ctrl+P)")
        self.btn_privacy.setAccessibleName("Toggle Privacy Mode")
        self.btn_privacy.toggled.connect(self.privacy_toggled.emit)

        for w in (self.btn_run_scan, self.btn_speedtest, self.btn_export, self.btn_copy, self.btn_privacy):
            lay.addWidget(w)
        outer.addWidget(bar)

        self.prog_strip = QFrame()
        self.prog_strip.setObjectName("ProgressStrip")
        ps_lay = QHBoxLayout(self.prog_strip)
        ps_lay.setContentsMargins(24, 6, 24, 6)
        ps_lay.setSpacing(14)
        self.lbl_prog = QLabel("Starting diagnostic scan...")
        self.lbl_prog.setObjectName("AccentText")
        self.lbl_prog.setMinimumWidth(300)
        self.prog_bar = QProgressBar()
        self.prog_bar.setRange(0, 100)
        self.prog_bar.setTextVisible(False)
        ps_lay.addWidget(self.lbl_prog)
        ps_lay.addWidget(self.prog_bar, 1)
        self.prog_strip.setVisible(False)
        outer.addWidget(self.prog_strip)

    def apply_theme(self, palette: ThemePalette, *, privacy_active: bool) -> None:
        self.btn_run_scan.setIcon(svg_icon("scan", palette.accent_fg, size=15))
        self.btn_speedtest.setIcon(svg_icon("speed", palette.text_primary, size=15))
        self.btn_export.setIcon(svg_icon("export", palette.text_primary, size=15))
        self.btn_export.apply_theme(palette)
        self.btn_copy.setIcon(svg_icon("copy", palette.text_primary, size=15))
        if privacy_active:
            self.btn_privacy.setIcon(svg_icon("shield_check", palette.accent_text, size=15))
        else:
            self.btn_privacy.setIcon(svg_icon("shield", palette.text_secondary, size=15))


class StatusBarWidget(QFrame):
    """Compact 30px Fluent status strip showing timestamp, Privacy badge, privilege, warnings, and logs link."""

    privacy_clicked = Signal()
    warnings_clicked = Signal()
    open_logs_clicked = Signal()

    def __init__(self, *, is_admin: bool, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("StatusBarFrame")
        self.setFixedHeight(30)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(18, 2, 18, 2)
        lay.setSpacing(12)

        self.lbl_last_scan = QLabel("Not scanned yet")
        self.lbl_last_scan.setObjectName("CaptionText")
        lay.addWidget(self.lbl_last_scan)
        lay.addWidget(make_divider(vertical=True))

        self.btn_privacy = QPushButton("Privacy: OFF")
        self.btn_privacy.setObjectName("LinkBtn")
        self.btn_privacy.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_privacy.clicked.connect(self.privacy_clicked.emit)
        lay.addWidget(self.btn_privacy)
        lay.addWidget(make_divider(vertical=True))

        self.lbl_elevation = QLabel("Administrator" if is_admin else "Standard user")
        self.lbl_elevation.setObjectName("CaptionText")
        lay.addWidget(self.lbl_elevation)

        self.btn_warnings = QPushButton("")
        self.btn_warnings.setObjectName("LinkBtn")
        self.btn_warnings.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_warnings.setVisible(False)
        self.btn_warnings.clicked.connect(self.warnings_clicked.emit)
        lay.addWidget(self.btn_warnings)

        lay.addStretch(1)

        self.btn_open_logs = QPushButton("Open Logs")
        self.btn_open_logs.setObjectName("LinkBtn")
        self.btn_open_logs.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_open_logs.setIconSize(QSize(13, 13))
        self.btn_open_logs.clicked.connect(self.open_logs_clicked.emit)
        lay.addWidget(self.btn_open_logs)

    def apply_theme(self, palette: ThemePalette) -> None:
        self.btn_open_logs.setIcon(svg_icon("folder", palette.accent_text, size=13))
