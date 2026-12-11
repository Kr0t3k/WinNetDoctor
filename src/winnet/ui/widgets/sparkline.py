"""Real-time sparkline chart and Fluent telemetry card for CPU, RAM, GPU, and physical disks."""

from __future__ import annotations

from collections import deque

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from winnet.ui.theme import ThemePalette, build_palette
from winnet.ui.widgets.common import BadgeLabel


class LiveSparklineWidget(QWidget):
    """Crisp single-series real-time area sparkline driven by a ThemePalette color token."""

    def __init__(
        self,
        color_token: str = "chart_cpu",
        palette: ThemePalette | None = None,
        max_points: int = 45,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setMinimumHeight(80)
        self._color_token = color_token
        self._palette = palette or build_palette("dark")
        self._max_points = max_points
        self._hist: deque[float] = deque([0.0] * max_points, maxlen=max_points)

    def apply_theme(self, palette: ThemePalette) -> None:
        self._palette = palette
        self.update()

    def push(self, value: float) -> None:
        self._hist.append(max(0.0, min(100.0, float(value))))
        self.update()

    def paintEvent(self, _event) -> None:  # type: ignore[override]
        p = self._palette
        series_hex = p[self._color_token]
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        pad_l, pad_r, pad_t, pad_b = 26.0, 6.0, 6.0, 6.0
        w = max(24.0, self.width() - pad_l - pad_r)
        h = max(24.0, self.height() - pad_t - pad_b)

        # Inset chart well
        painter.setPen(QPen(QColor(p.border_subtle), 1.0))
        painter.setBrush(QColor(p.bg_inset))
        painter.drawRoundedRect(QRectF(pad_l, pad_t, w, h), 6.0, 6.0)

        # Horizontal 0 / 50 / 100 gridlines
        grid_pen = QPen(QColor(p.chart_grid), 1.0, Qt.PenStyle.DotLine)
        painter.setFont(QFont("Segoe UI Variable Text", 7.5))
        for pct in (0, 50, 100):
            y = pad_t + h - (pct / 100.0) * h
            if pct == 50:
                painter.setPen(grid_pen)
                painter.drawLine(QPointF(pad_l + 1, y), QPointF(pad_l + w - 1, y))
            painter.setPen(QColor(p.text_muted))
            painter.drawText(
                QRectF(0, y - 6, pad_l - 4, 12),
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                f"{pct}",
            )

        pts = list(self._hist)
        if len(pts) >= 2:
            step_x = w / (self._max_points - 1)
            line_path = QPainterPath()
            fill_path = QPainterPath()

            x0 = pad_l
            y0 = pad_t + h - (pts[0] / 100.0) * h
            line_path.moveTo(x0, y0)
            fill_path.moveTo(x0, pad_t + h)
            fill_path.lineTo(x0, y0)

            for i in range(1, len(pts)):
                xi = pad_l + i * step_x
                yi = pad_t + h - (pts[i] / 100.0) * h
                line_path.lineTo(xi, yi)
                fill_path.lineTo(xi, yi)

            fill_path.lineTo(pad_l + (len(pts) - 1) * step_x, pad_t + h)
            fill_path.closeSubpath()

            grad = QLinearGradient(0, pad_t, 0, pad_t + h)
            c_top = QColor(series_hex)
            c_top.setAlpha(72 if p.is_dark else 52)
            c_bot = QColor(series_hex)
            c_bot.setAlpha(4)
            grad.setColorAt(0.0, c_top)
            grad.setColorAt(1.0, c_bot)

            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(grad)
            painter.drawPath(fill_path)

            painter.setPen(QPen(QColor(series_hex), 2.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawPath(line_path)

        painter.end()


class TelemetryCard(QFrame):
    """Fluent telemetry card combining title, optional drive tag, live readout, temperature pill, and sparkline."""

    temp_badge_clicked = Signal()

    def __init__(
        self,
        title: str,
        color_token: str,
        palette: ThemePalette,
        *,
        tag_text: str = "",
        show_temp_badge: bool = False,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("Card")
        self._palette = palette
        self._color_token = color_token

        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 13, 16, 13)
        lay.setSpacing(8)

        hdr = QHBoxLayout()
        hdr.setSpacing(6)
        self.lbl_title = QLabel(title)
        self.lbl_title.setObjectName("SubTitle")
        hdr.addWidget(self.lbl_title)

        self.tag_badge: BadgeLabel | None = None
        if tag_text:
            self.tag_badge = BadgeLabel(tag_text, variant="accent")
            hdr.addWidget(self.tag_badge)

        hdr.addStretch(1)

        self.lbl_value = QLabel("--")
        self.lbl_value.setObjectName("SubTitle")
        hdr.addWidget(self.lbl_value)

        self.temp_badge: BadgeLabel | None = None
        if show_temp_badge:
            self.temp_badge = BadgeLabel("--°C", variant="neutral")
            self.temp_badge.clicked.connect(self.temp_badge_clicked.emit)
            hdr.addWidget(self.temp_badge)

        lay.addLayout(hdr)

        self.sparkline = LiveSparklineWidget(color_token=color_token, palette=palette)
        lay.addWidget(self.sparkline)

        self.lbl_sub = QLabel("Live monitoring...")
        self.lbl_sub.setObjectName("CaptionText")
        lay.addWidget(self.lbl_sub)

        self.apply_theme(palette)

    def apply_theme(self, palette: ThemePalette) -> None:
        self._palette = palette
        self.sparkline.apply_theme(palette)

    def push_sample(self, pct: float, value_text: str, sub_text: str | None = None) -> None:
        self.sparkline.push(pct)
        self.lbl_value.setText(value_text)
        if sub_text is not None:
            self.lbl_sub.setText(sub_text)

    def set_temperature(
        self,
        temp_c: float | None,
        *,
        warn_at: float = 65.0,
        crit_at: float = 80.0,
        tooltip: str | None = None,
        placeholder_text: str = "N/A °C",
        placeholder_variant: str = "neutral",
        clickable: bool = False,
    ) -> None:
        if self.temp_badge is None:
            return
        if tooltip is not None:
            self.temp_badge.setToolTip(tooltip)
        self.temp_badge.set_clickable(clickable)
        if temp_c is None:
            self.temp_badge.setText(placeholder_text)
            self.temp_badge.set_variant(placeholder_variant)
            return
        self.temp_badge.setText(f"{temp_c:.0f}°C")
        if temp_c >= crit_at:
            self.temp_badge.set_variant("danger")
        elif temp_c >= warn_at:
            self.temp_badge.set_variant("warning")
        else:
            self.temp_badge.set_variant("ok")
