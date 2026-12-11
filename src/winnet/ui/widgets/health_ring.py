"""Fluent Health Ring widget displaying diagnostic score (0-100) and status."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import Property, QEasingCurve, QPropertyAnimation, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QWidget

from winnet.ui.theme import ThemePalette, build_palette
from winnet.ui.widgets.scroll import animations_allowed


class HealthRingWidget(QWidget):
    """Smooth antialiased circular score ring with animated progress sweep."""

    def __init__(
        self,
        palette: ThemePalette | None = None,
        respect_animations_fn: Callable[[], bool] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setFixedSize(144, 144)
        self._palette = palette or build_palette("dark")
        self._respect_animations_fn = respect_animations_fn or (lambda: True)
        self._score: int | None = None
        self._display_score: float = 0.0
        self._status: str = "READY"

        self._anim = QPropertyAnimation(self, b"displayScore", self)
        self._anim.setDuration(420)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)

    @property
    def status(self) -> str:
        return self._status

    def get_display_score(self) -> float:
        return self._display_score

    def set_display_score(self, value: float) -> None:
        self._display_score = float(value)
        self.update()

    displayScore = Property(float, get_display_score, set_display_score)

    def apply_theme(self, palette: ThemePalette) -> None:
        self._palette = palette
        self.update()

    def set_score(self, score: int | None, status: str) -> None:
        self._score = score
        self._status = (status or "READY").upper()
        self.setAccessibleName(f"Health score {score if score is not None else 'pending'} out of 100, {self._status}")
        self._anim.stop()
        if score is None:
            self._display_score = 0.0
            self.update()
            return
        target = float(max(0, min(100, score)))
        if animations_allowed(self._respect_animations_fn()):
            self._anim.setStartValue(self._display_score)
            self._anim.setEndValue(target)
            self._anim.start()
        else:
            self._display_score = target
            self.update()

    def _status_color(self) -> QColor:
        if self._score is None:
            return QColor(self._palette.text_muted)
        if self._status == "HEALTHY":
            return QColor(self._palette.success)
        if self._status == "WARNING":
            return QColor(self._palette.warning)
        return QColor(self._palette.danger)

    def paintEvent(self, _event) -> None:  # type: ignore[override]
        p = self._palette
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        stroke = 10.0
        inset = stroke / 2.0 + 6.0
        side = min(self.width(), self.height()) - 2.0 * inset
        rect = QRectF((self.width() - side) / 2.0, (self.height() - side) / 2.0, side, side)

        # Track circle
        painter.setPen(QPen(QColor(p.gauge_track), stroke, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        painter.drawArc(rect, 0, 360 * 16)

        ring_col = self._status_color()
        if self._score is not None and self._display_score > 0.0:
            painter.setPen(QPen(ring_col, stroke, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            span = round(-360.0 * 16.0 * (self._display_score / 100.0))
            painter.drawArc(rect, 90 * 16, span)

        # Center numeric score
        num_txt = str(round(self._display_score)) if self._score is not None else "--"
        painter.setPen(QColor(p.text_primary))
        painter.setFont(QFont("Segoe UI Variable Display", 24, QFont.Weight.Bold))
        painter.drawText(rect.adjusted(0, -14, 0, -14), Qt.AlignmentFlag.AlignCenter, num_txt)

        # "/ 100" caption
        painter.setPen(QColor(p.text_muted))
        painter.setFont(QFont("Segoe UI Variable Text", 8.5, QFont.Weight.Medium))
        sub_txt = "/ 100" if self._score is not None else self._status
        painter.drawText(rect.adjusted(0, 18, 0, 18), Qt.AlignmentFlag.AlignCenter, sub_txt)

        painter.end()
