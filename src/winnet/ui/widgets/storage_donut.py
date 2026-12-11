"""Fluent ring/donut chart for logical storage volume usage."""

from __future__ import annotations

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QWidget

from winnet.ui.theme import ThemePalette, build_palette


class StorageDonutWidget(QWidget):
    """Crisp ring chart displaying logical volume used percentage with semantic warning thresholds."""

    def __init__(self, palette: ThemePalette | None = None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedSize(124, 124)
        self._palette = palette or build_palette("dark")
        self._used_pct: float = 0.0
        self._has_data: bool = False
        self._font_pct = QFont("Segoe UI Variable Display", 17, QFont.Weight.Bold)
        self._font_sub = QFont("Segoe UI Variable Text", 8, QFont.Weight.Medium)
        self._font_empty = QFont("Segoe UI Variable Display", 15, QFont.Weight.Bold)
        self._refresh_brushes()

    def _refresh_brushes(self) -> None:
        p = self._palette
        stroke = 11.0
        self._pen_free = QPen(QColor(p.donut_free), stroke, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        self._pen_danger = QPen(QColor(p.danger), stroke, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        self._pen_warning = QPen(QColor(p.warning), stroke, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        self._pen_accent = QPen(QColor(p.accent), stroke, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        self._col_text = QColor(p.text_primary)
        self._col_muted = QColor(p.text_muted)

    def apply_theme(self, palette: ThemePalette) -> None:
        self._palette = palette
        self._refresh_brushes()
        self.update()

    def set_usage(self, used_pct: float | None) -> None:
        if used_pct is None:
            self._has_data = False
            self._used_pct = 0.0
        else:
            self._has_data = True
            self._used_pct = max(0.0, min(100.0, float(used_pct)))
        self.update()

    def paintEvent(self, _event) -> None:  # type: ignore[override]
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        stroke = 11.0
        margin = stroke / 2.0 + 6.0
        side = min(self.width(), self.height()) - 2.0 * margin
        rect = QRectF((self.width() - side) / 2.0, (self.height() - side) / 2.0, side, side)

        # Free space ring
        painter.setPen(self._pen_free)
        painter.drawArc(rect, 0, 360 * 16)

        if self._has_data:
            if self._used_pct >= 90.0:
                used_pen = self._pen_danger
            elif self._used_pct >= 80.0:
                used_pen = self._pen_warning
            else:
                used_pen = self._pen_accent

            if self._used_pct > 0.2:
                painter.setPen(used_pen)
                span = round(-360.0 * 16.0 * (self._used_pct / 100.0))
                painter.drawArc(rect, 90 * 16, span)

            painter.setPen(self._col_text)
            painter.setFont(self._font_pct)
            painter.drawText(rect.adjusted(0, -9, 0, -9), Qt.AlignmentFlag.AlignCenter, f"{self._used_pct:.0f}%")

            painter.setPen(self._col_muted)
            painter.setFont(self._font_sub)
            painter.drawText(rect.adjusted(0, 15, 0, 15), Qt.AlignmentFlag.AlignCenter, "used")
        else:
            painter.setPen(self._col_muted)
            painter.setFont(self._font_empty)
            painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, "--")

        painter.end()
