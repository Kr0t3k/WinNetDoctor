"""Animated 240-degree Fluent arc speedometer for the Network speed test."""

from __future__ import annotations

import math
from collections.abc import Callable

from PySide6.QtCore import Property, QEasingCurve, QPointF, QPropertyAnimation, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QWidget

from winnet.ui.theme import ThemePalette, build_palette
from winnet.ui.widgets.scroll import animations_allowed

# Non-linear Mbps scale markers across the 240-degree dial (0 -> 1000 Mbps)
_SCALE_STOPS: tuple[tuple[float, float, str], ...] = (
    (0.0, 0.0, "0"),
    (10.0, 0.16, "10"),
    (50.0, 0.34, "50"),
    (100.0, 0.50, "100"),
    (250.0, 0.67, "250"),
    (500.0, 0.84, "500"),
    (1000.0, 1.0, "1G"),
)


def mbps_to_fraction(mbps: float) -> float:
    """Map throughput in Mbps onto [0.0, 1.0] using a readable piecewise-log dial curve."""
    val = max(0.0, float(mbps))
    for i in range(1, len(_SCALE_STOPS)):
        v0, f0, _ = _SCALE_STOPS[i - 1]
        v1, f1, _ = _SCALE_STOPS[i]
        if val <= v1:
            t = (val - v0) / max(1e-6, v1 - v0)
            return f0 + t * (f1 - f0)
    return 1.0


class SpeedometerWidget(QWidget):
    """240-degree Fluent arc speedometer with smooth needle/arc transitions across test stages."""

    def __init__(
        self,
        palette: ThemePalette | None = None,
        respect_animations_fn: Callable[[], bool] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setFixedSize(218, 192)
        self._palette = palette or build_palette("dark")
        self._respect_animations_fn = respect_animations_fn or (lambda: True)

        self._fraction: float = 0.0
        self._display_value: str = "--"
        self._unit: str = "Mbps"
        self._stage_label: str = "Ready"
        self._stage: str = "idle"

        self._anim = QPropertyAnimation(self, b"dialFraction", self)
        self._anim.setDuration(240)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)

    def get_dial_fraction(self) -> float:
        return self._fraction

    def set_dial_fraction(self, val: float) -> None:
        self._fraction = max(0.0, min(1.0, float(val)))
        self.update()

    dialFraction = Property(float, get_dial_fraction, set_dial_fraction)

    def apply_theme(self, palette: ThemePalette) -> None:
        self._palette = palette
        self.update()

    def _animate_to(self, target: float) -> None:
        clamped = max(0.0, min(1.0, float(target)))
        self._anim.stop()
        if animations_allowed(self._respect_animations_fn()):
            self._anim.setStartValue(self._fraction)
            self._anim.setEndValue(clamped)
            self._anim.start()
        else:
            self._fraction = clamped
            self.update()

    def set_idle(self, mbps: float | None = None, caption: str = "Ready to test") -> None:
        self._stage = "idle"
        self._unit = "Mbps"
        self._stage_label = caption
        if mbps is not None:
            self._display_value = f"{mbps:.1f}"
            self._animate_to(mbps_to_fraction(mbps))
        else:
            self._display_value = "--"
            self._animate_to(0.0)

    def set_stage(self, stage: str, *, mbps: float | None = None, ping_ms: float | None = None) -> None:
        self._stage = stage
        if stage == "ping":
            self._unit = "ms"
            self._display_value = f"{ping_ms:.1f}" if ping_ms is not None else "..."
            self._stage_label = "Measuring ping"
            self._animate_to(0.18 if ping_ms is None else max(0.08, min(0.85, 1.0 - (ping_ms / 180.0))))
        elif stage == "download":
            self._unit = "Mbps"
            val = float(mbps or 0.0)
            self._display_value = f"{val:.1f}"
            self._stage_label = "Download"
            self._animate_to(mbps_to_fraction(val))
        elif stage == "transition":
            self._unit = "Mbps"
            self._stage_label = "Preparing upload"
            self._animate_to(0.0)
        elif stage == "upload":
            self._unit = "Mbps"
            val = float(mbps or 0.0)
            self._display_value = f"{val:.1f}" if val > 0 else "..."
            self._stage_label = "Upload"
            self._animate_to(mbps_to_fraction(val))
        elif stage == "done":
            self._unit = "Mbps"
            if mbps is not None:
                self._display_value = f"{mbps:.1f}"
                self._animate_to(mbps_to_fraction(mbps))
            else:
                self._display_value = "--"
                self._animate_to(0.0)
            self._stage_label = "Download speed"

    def _active_color(self) -> QColor:
        p = self._palette
        if self._stage == "ping":
            return QColor(p.success)
        if self._stage == "upload":
            return QColor(p.chart_upload)
        if self._stage == "transition":
            return QColor(p.accent_text)
        return QColor(p.accent)

    def paintEvent(self, _event) -> None:  # type: ignore[override]
        p = self._palette
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        cx = self.width() / 2.0
        cy = self.height() * 0.52
        radius = min(self.width(), self.height()) * 0.40
        arc_rect = QRectF(cx - radius, cy - radius, radius * 2.0, radius * 2.0)

        # 240-degree sweep: starts at 210 deg (bottom-left) clockwise to -30 deg (bottom-right)
        start_deg = 210.0
        total_sweep = -240.0
        stroke = 11.0

        # Background track arc
        painter.setPen(QPen(QColor(p.gauge_track), stroke, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        painter.drawArc(arc_rect, round(start_deg * 16), round(total_sweep * 16))

        # Active value arc
        active_col = self._active_color()
        if self._fraction > 0.005:
            painter.setPen(QPen(active_col, stroke, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            painter.drawArc(arc_rect, round(start_deg * 16), round(total_sweep * self._fraction * 16))

        # Subtle tick labels around outer perimeter
        painter.setFont(QFont("Segoe UI Variable Text", 7.5))
        for _mbps, frac, label in _SCALE_STOPS:
            deg = start_deg + total_sweep * frac
            rad = math.radians(deg)
            tx = cx + (radius + 17.0) * math.cos(rad)
            ty = cy - (radius + 17.0) * math.sin(rad)
            painter.setPen(QColor(p.text_muted))
            painter.drawText(QRectF(tx - 16, ty - 7, 32, 14), Qt.AlignmentFlag.AlignCenter, label)

        # Crisp pointer needle dot along the arc rim
        needle_deg = start_deg + total_sweep * self._fraction
        n_rad = math.radians(needle_deg)
        nx = cx + radius * math.cos(n_rad)
        ny = cy - radius * math.sin(n_rad)
        painter.setPen(QPen(QColor(p.bg_card), 2.2))
        painter.setBrush(active_col)
        painter.drawEllipse(QPointF(nx, ny), 5.5, 5.5)

        # Center numeric readout
        painter.setPen(QColor(p.text_primary))
        painter.setFont(QFont("Segoe UI Variable Display", 24, QFont.Weight.Bold))
        painter.drawText(QRectF(cx - 75, cy - 28, 150, 36), Qt.AlignmentFlag.AlignCenter, self._display_value)

        # Unit caption
        painter.setPen(QColor(p.text_muted))
        painter.setFont(QFont("Segoe UI Variable Text", 9, QFont.Weight.DemiBold))
        painter.drawText(QRectF(cx - 60, cy + 9, 120, 18), Qt.AlignmentFlag.AlignCenter, self._unit)

        # Stage label at bottom
        painter.setPen(active_col if self._stage != "idle" else QColor(p.text_muted))
        painter.setFont(QFont("Segoe UI Variable Text", 8.5, QFont.Weight.DemiBold))
        painter.drawText(QRectF(cx - 85, cy + 36, 170, 20), Qt.AlignmentFlag.AlignCenter, self._stage_label)

        painter.end()
