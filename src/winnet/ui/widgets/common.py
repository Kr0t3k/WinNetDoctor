"""Shared Fluent layout primitives: cards, tables, badges, InfoBars, and formatting helpers."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import (
    Property,
    QEasingCurve,
    QEvent,
    QObject,
    QPointF,
    QPropertyAnimation,
    QRectF,
    QSize,
    Qt,
    Signal,
)
from PySide6.QtGui import QColor, QFont, QKeyEvent, QMouseEvent, QPainter, QPen
from PySide6.QtWidgets import (
    QAbstractButton,
    QAbstractScrollArea,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QScrollArea,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from winnet.ui.icons import svg_pixmap
from winnet.ui.theme import ThemePalette
from winnet.ui.widgets.scroll import animations_allowed


def repolish(widget: QWidget) -> None:
    """Force Qt to re-evaluate QSS dynamic property selectors on `widget`."""
    style = widget.style()
    if style is not None:
        style.unpolish(widget)
        style.polish(widget)
    widget.update()


def format_uptime(hours: float) -> str:
    """Format uptime hours into a compact human-readable duration."""
    val = max(0.0, float(hours or 0.0))
    h_int = int(val)
    if h_int >= 24:
        return f"{h_int // 24}d {h_int % 24}h"
    return f"{val:.1f}h"


def format_cpu_time(sec: float) -> str:
    """Format cumulative CPU seconds into a readable timestamp."""
    s = max(0.0, float(sec or 0.0))
    if s >= 3600:
        h = int(s // 3600)
        m = int((s % 3600) // 60)
        return f"{h}h {m:02d}m"
    if s >= 60:
        m = int(s // 60)
        rem = int(s % 60)
        return f"{m}m {rem:02d}s"
    return f"{s:.1f} s"


def format_ram_mb(mb: float) -> str:
    """Format RAM usage given in megabytes as MB or GB."""
    val = max(0.0, float(mb or 0.0))
    if val >= 1024.0:
        return f"{val / 1024.0:.2f} GB"
    return f"{val:.0f} MB"


def format_bytes_mb(byte_count: int | float | None) -> str:
    """Format a byte count cleanly in MB or GB."""
    if not byte_count or byte_count <= 0:
        return "0 MB"
    mb = float(byte_count) / (1024.0 * 1024.0)
    if mb >= 1024.0:
        return f"{mb / 1024.0:.2f} GB"
    return f"{mb:.1f} MB"


def make_card(
    title: str | None = None,
    subtitle: str | None = None,
    *,
    object_name: str = "Card",
) -> tuple[QFrame, QVBoxLayout]:
    """Create a Fluent surface card with generous 18px/16px padding."""
    frame = QFrame()
    frame.setObjectName(object_name)
    lay = QVBoxLayout(frame)
    lay.setContentsMargins(18, 16, 18, 16)
    lay.setSpacing(10)
    if title:
        lbl = QLabel(title)
        lbl.setObjectName("CardTitle")
        lay.addWidget(lbl)
    if subtitle:
        sub = QLabel(subtitle)
        sub.setObjectName("MutedText")
        sub.setWordWrap(True)
        lay.addWidget(sub)
    return frame, lay


def make_divider(*, vertical: bool = False) -> QFrame:
    """Return a subtle 1px hairline divider styled by the active theme."""
    line = QFrame()
    line.setObjectName("VDivider" if vertical else "Divider")
    line.setFrameShape(QFrame.Shape.VLine if vertical else QFrame.Shape.HLine)
    return line


def wrap_scroll(widget: QWidget) -> QScrollArea:
    """Wrap a page widget inside a borderless resizable QScrollArea."""
    sc = QScrollArea()
    sc.setWidgetResizable(True)
    sc.setFrameShape(QFrame.Shape.NoFrame)
    sc.setWidget(widget)
    return sc


def make_table(headers: list[str]) -> QTableWidget:
    """Create a keyboard-accessible Fluent read-only QTableWidget."""
    tbl = QTableWidget(0, len(headers))
    tbl.setHorizontalHeaderLabels(headers)
    tbl.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
    tbl.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
    tbl.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
    tbl.setAlternatingRowColors(True)
    tbl.verticalHeader().setVisible(False)
    tbl.horizontalHeader().setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
    tbl.horizontalHeader().setStretchLastSection(True)
    tbl.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
    tbl.setShowGrid(False)
    return tbl


class _RowHoverCursorFilter(QObject):
    """Apply PointingHandCursor only when hovering over an actual populated row."""

    def __init__(self, tbl: QTableWidget) -> None:
        super().__init__(tbl)
        self._tbl = tbl
        self._pointing = False

    def eventFilter(self, _obj: QObject, event: QEvent) -> bool:  # type: ignore[override]
        etype = event.type()
        if etype == QEvent.Type.MouseMove:
            pos = event.position().toPoint() if hasattr(event, "position") else event.pos()
            over_row = self._tbl.indexAt(pos).isValid()
            if over_row != self._pointing:
                self._pointing = over_row
                vp = self._tbl.viewport()
                if over_row:
                    vp.setCursor(Qt.CursorShape.PointingHandCursor)
                else:
                    vp.unsetCursor()
        elif etype in (QEvent.Type.Leave, QEvent.Type.HoverLeave) and self._pointing:
            self._pointing = False
            self._tbl.viewport().unsetCursor()
        return False


def install_row_hover_cursor(tbl: QTableWidget) -> None:
    """Attach per-row pointing-hand hover cursor to a clickable table."""
    tbl.setMouseTracking(True)
    vp = tbl.viewport()
    vp.setMouseTracking(True)
    vp.unsetCursor()
    tbl.unsetCursor()
    flt = _RowHoverCursorFilter(tbl)
    vp.installEventFilter(flt)
    tbl._row_cursor_filter = flt  # type: ignore[attr-defined]


def fit_table_no_scroll(tbl: QTableWidget) -> None:
    """Resize a QTableWidget height to fit all rows cleanly without an inner vertical scrollbar."""
    tbl.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    tbl.setSizeAdjustPolicy(QAbstractScrollArea.SizeAdjustPolicy.AdjustToContents)
    tbl.resizeRowsToContents()
    hdr = tbl.horizontalHeader()
    hdr_h = max(hdr.height(), hdr.sizeHint().height(), 32)
    rows_h = sum(max(tbl.rowHeight(r), 32) for r in range(tbl.rowCount()))
    if tbl.rowCount() == 0:
        rows_h = 38
    hbar = tbl.horizontalScrollBar()
    hbar_h = hbar.sizeHint().height() if hbar.isVisible() else 0
    total_h = hdr_h + rows_h + tbl.frameWidth() * 2 + hbar_h + 6
    tbl.setMinimumHeight(total_h)
    tbl.setMaximumHeight(total_h)


def status_table_item(text: str, kind: str, palette: ThemePalette) -> QTableWidgetItem:
    """Create a centered semantic status cell colored strictly from ThemePalette."""
    item = QTableWidgetItem(text)
    item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
    item.setFont(QFont("Segoe UI Variable Text", 9, QFont.Weight.DemiBold))
    kind_u = (kind or "").upper()
    color_map = {
        "OK": palette.success_text,
        "HEALTHY": palette.success_text,
        "OPEN": palette.success_text,
        "FAST": palette.success_text,
        "FASTEST": palette.success_text,
        "WARNING": palette.warning_text,
        "MODERATE": palette.warning_text,
        "FILTERED": palette.warning_text,
        "CRITICAL": palette.danger_text,
        "ERROR": palette.danger_text,
        "BLOCKED": palette.danger_text,
        "TIMEOUT": palette.danger_text,
    }
    item.setForeground(QColor(color_map.get(kind_u, palette.text_secondary)))
    return item


class BadgeLabel(QLabel):
    """Semantic pill badge styled via QSS `data-variant` property (zero inline colors)."""

    clicked = Signal()

    def __init__(self, text: str = "", variant: str = "neutral", parent: QWidget | None = None) -> None:
        super().__init__(text, parent)
        self._clickable = False
        self._default_focus_policy = self.focusPolicy()
        self.setObjectName("Badge")
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.set_variant(variant)

    def set_variant(self, variant: str) -> None:
        self.setProperty("data-variant", variant)
        repolish(self)

    def set_clickable(self, enabled: bool) -> None:
        self._clickable = bool(enabled)
        self.setCursor(Qt.CursorShape.PointingHandCursor if self._clickable else Qt.CursorShape.ArrowCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus if self._clickable else self._default_focus_policy)

    def keyPressEvent(self, event: QKeyEvent) -> None:  # type: ignore[override]
        if self._clickable and event.key() in (
            Qt.Key.Key_Return,
            Qt.Key.Key_Enter,
            Qt.Key.Key_Space,
        ):
            self.clicked.emit()
            event.accept()
            return
        super().keyPressEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # type: ignore[override]
        if (
            self._clickable
            and event.button() == Qt.MouseButton.LeftButton
            and self.rect().contains(event.position().toPoint())
        ):
            self.clicked.emit()
            event.accept()
            return
        super().mouseReleaseEvent(event)


class KpiTile(QFrame):
    """Compact Fluent metric tile showing label, bold figure, and supporting metadata."""

    def __init__(self, label: str, value: str = "--", subtitle: str = "", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("KpiTile")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 12, 14, 12)
        lay.setSpacing(3)

        self.lbl_title = QLabel(label.upper())
        self.lbl_title.setObjectName("KpiLabel")
        self.lbl_value = QLabel(value)
        self.lbl_value.setObjectName("KpiValue")
        self.lbl_sub = QLabel(subtitle)
        self.lbl_sub.setObjectName("CaptionText")
        self.lbl_sub.setWordWrap(True)

        lay.addWidget(self.lbl_title)
        lay.addWidget(self.lbl_value)
        lay.addWidget(self.lbl_sub)

    def set_data(self, value: str, subtitle: str = "") -> None:
        self.lbl_value.setText(value)
        self.lbl_sub.setText(subtitle)


class InteractiveCard(QFrame):
    """Clickable and keyboard-activatable Fluent card with SVG icon and subtle chevron affordance."""

    activated = Signal()

    def __init__(
        self,
        icon_name: str,
        category: str,
        palette: ThemePalette,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._icon_name = icon_name
        self._palette = palette
        self.setObjectName("InteractiveCard")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAccessibleName(f"{category} hardware details")

        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 14, 14, 14)
        lay.setSpacing(6)

        hdr = QHBoxLayout()
        hdr.setSpacing(8)
        self._icon_lbl = QLabel()
        self._icon_lbl.setFixedSize(18, 18)
        hdr.addWidget(self._icon_lbl)

        self.lbl_cat = QLabel(category.upper())
        self.lbl_cat.setObjectName("KpiLabel")
        hdr.addWidget(self.lbl_cat, 1)

        self._chevron_lbl = QLabel()
        self._chevron_lbl.setFixedSize(16, 16)
        hdr.addWidget(self._chevron_lbl)
        lay.addLayout(hdr)

        self.lbl_value = QLabel("Scanning...")
        self.lbl_value.setObjectName("SubTitle")
        self.lbl_value.setWordWrap(True)
        lay.addWidget(self.lbl_value)

        self.lbl_sub = QLabel("--")
        self.lbl_sub.setObjectName("CaptionText")
        self.lbl_sub.setWordWrap(True)
        lay.addWidget(self.lbl_sub)
        lay.addStretch(1)

        self.apply_theme(palette)

    def apply_theme(self, palette: ThemePalette) -> None:
        self._palette = palette
        self._icon_lbl.setPixmap(svg_pixmap(self._icon_name, palette.accent_text, size=16))
        self._chevron_lbl.setPixmap(svg_pixmap("chevron_right", palette.text_muted, size=14))

    def set_content(self, value: str, subtitle: str) -> None:
        self.lbl_value.setText(value)
        self.lbl_sub.setText(subtitle)

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:  # type: ignore[override]
        if event.button() == Qt.MouseButton.LeftButton and self.rect().contains(event.position().toPoint()):
            self.activated.emit()
            event.accept()
            return
        super().mouseDoubleClickEvent(event)

    def keyPressEvent(self, event: QKeyEvent) -> None:  # type: ignore[override]
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self.activated.emit()
            event.accept()
            return
        super().keyPressEvent(event)


class InfoBar(QFrame):
    """Windows 11 Fluent InfoBar with severity accent, SVG icon, detail, and optional action button."""

    def __init__(
        self,
        severity: str,
        title: str,
        detail: str,
        palette: ThemePalette,
        *,
        category: str = "",
        action_text: str = "",
        button_text: str = "",
        on_action: Callable[[], None] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._severity = (severity or "INFO").upper()
        self._palette = palette
        self.setObjectName("InfoBar")
        self.setProperty("data-severity", self._severity)

        outer = QHBoxLayout(self)
        outer.setContentsMargins(14, 12, 14, 12)
        outer.setSpacing(12)

        self._icon_lbl = QLabel()
        self._icon_lbl.setFixedSize(20, 20)
        outer.addWidget(self._icon_lbl, 0, Qt.AlignmentFlag.AlignTop)

        body = QVBoxLayout()
        body.setSpacing(3)

        hdr_row = QHBoxLayout()
        hdr_row.setSpacing(8)
        if category:
            cat_badge = BadgeLabel(category, variant=self._badge_variant())
            hdr_row.addWidget(cat_badge, 0, Qt.AlignmentFlag.AlignVCenter)
        self.lbl_title = QLabel(title)
        self.lbl_title.setObjectName("SubTitle")
        self.lbl_title.setWordWrap(True)
        hdr_row.addWidget(self.lbl_title, 1)
        body.addLayout(hdr_row)

        if detail:
            self.lbl_detail = QLabel(detail)
            self.lbl_detail.setObjectName("BodyText")
            self.lbl_detail.setWordWrap(True)
            body.addWidget(self.lbl_detail)

        if action_text:
            self.lbl_action = QLabel(f"Recommended: {action_text}")
            self.lbl_action.setObjectName("AccentText")
            self.lbl_action.setWordWrap(True)
            body.addWidget(self.lbl_action)

        outer.addLayout(body, 1)

        self.action_btn: QPushButton | None = None
        if button_text and on_action is not None:
            btn = QPushButton(button_text)
            btn.setObjectName("SoftAccentBtn")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(on_action)
            outer.addWidget(btn, 0, Qt.AlignmentFlag.AlignVCenter)
            self.action_btn = btn

        self.apply_theme(palette)

    def _badge_variant(self) -> str:
        if self._severity == "CRITICAL":
            return "danger"
        if self._severity == "WARNING":
            return "warning"
        if self._severity == "OK":
            return "ok"
        return "info"

    def apply_theme(self, palette: ThemePalette) -> None:
        self._palette = palette
        icon_map = {
            "OK": ("status_ok", palette.success_text),
            "WARNING": ("status_warn", palette.warning_text),
            "CRITICAL": ("status_error", palette.danger_text),
            "INFO": ("status_info", palette.accent_text),
        }
        icon_name, icon_col = icon_map.get(self._severity, ("status_info", palette.accent_text))
        self._icon_lbl.setPixmap(svg_pixmap(icon_name, icon_col, size=18))
        repolish(self)


class FluentToggleSwitch(QAbstractButton):
    """Authentic Windows 11 Fluent toggle switch with animated circular knob and keyboard focus ring."""

    def __init__(
        self,
        palette: ThemePalette,
        *,
        checked: bool = False,
        respect_animations_fn: Callable[[], bool] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._palette = palette
        self._respect_animations_fn = respect_animations_fn or (lambda: True)
        self.setCheckable(True)
        self.setChecked(checked)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(44, 24)
        self._knob_pos = 1.0 if checked else 0.0

        self._anim = QPropertyAnimation(self, b"knobPos", self)
        self._anim.setDuration(140)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.toggled.connect(self._on_toggled)

    def get_knob_pos(self) -> float:
        return self._knob_pos

    def set_knob_pos(self, val: float) -> None:
        self._knob_pos = float(val)
        self.update()

    knobPos = Property(float, get_knob_pos, set_knob_pos)

    def sizeHint(self) -> QSize:
        return QSize(44, 24)

    def apply_theme(self, palette: ThemePalette) -> None:
        self._palette = palette
        self.update()

    def _on_toggled(self, checked: bool) -> None:
        target = 1.0 if checked else 0.0
        self._anim.stop()
        if animations_allowed(self._respect_animations_fn()):
            self._anim.setStartValue(self._knob_pos)
            self._anim.setEndValue(target)
            self._anim.start()
        else:
            self._knob_pos = target
            self.update()

    def setChecked(self, checked: bool) -> None:  # type: ignore[override]
        super().setChecked(checked)
        if self.signalsBlocked():
            self._anim.stop()
            self._knob_pos = 1.0 if checked else 0.0
            self.update()

    def paintEvent(self, _event) -> None:  # type: ignore[override]
        p = self._palette
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        track_rect = QRectF(2.0, 2.0, 40.0, 20.0)
        if self.hasFocus():
            painter.setPen(QPen(QColor(p.focus_ring), 1.8))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(QRectF(0.9, 0.9, 42.2, 22.2), 11.1, 11.1)

        if self.isChecked():
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(p.accent))
            painter.drawRoundedRect(track_rect, 10.0, 10.0)
            knob_col = QColor(p.accent_fg)
        else:
            painter.setPen(QPen(QColor(p.border_strong), 1.2))
            painter.setBrush(QColor(p.bg_inset))
            painter.drawRoundedRect(track_rect, 10.0, 10.0)
            knob_col = QColor(p.text_muted)

        cx = 12.0 + self._knob_pos * 20.0
        cy = 12.0
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(knob_col)
        painter.drawEllipse(QPointF(cx, cy), 6.0, 6.0)
        painter.end()

