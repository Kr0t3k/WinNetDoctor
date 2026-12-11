"""Custom network visualization widgets: 5-bar signal strength, DNS bar comparison, and route timeline."""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from winnet.ui.theme import ThemePalette, build_palette
from winnet.ui.widgets.common import BadgeLabel


class SignalBarsWidget(QWidget):
    """5-bar rising signal strength indicator (Wi-Fi quality or full accent bars for Ethernet)."""

    def __init__(self, palette: ThemePalette | None = None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedSize(40, 22)
        self._palette = palette or build_palette("dark")
        self._filled = 0
        self._variant = "neutral"

    def apply_theme(self, palette: ThemePalette) -> None:
        self._palette = palette
        self.update()

    @property
    def filled_bars(self) -> int:
        return self._filled

    def set_signal(self, pct: int | None, *, wired: bool = False) -> None:
        if wired:
            self._filled = 5
            self._variant = "accent"
        elif pct is None or pct <= 0:
            self._filled = 0
            self._variant = "neutral"
        else:
            self._filled = max(1, min(5, round(pct / 20)))
            if pct >= 70:
                self._variant = "ok"
            elif pct >= 45:
                self._variant = "warning"
            else:
                self._variant = "danger"
        self.update()

    def paintEvent(self, _event) -> None:  # type: ignore[override]
        p = self._palette
        color_map = {
            "accent": p.accent,
            "ok": p.success,
            "warning": p.warning,
            "danger": p.danger,
            "neutral": p.text_muted,
        }
        active_col = QColor(color_map.get(self._variant, p.accent))
        empty_col = QColor(p.gauge_track)

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)

        bar_w = 5.0
        gap = 3.0
        base_y = self.height() - 2.0
        heights = (6.0, 9.0, 12.0, 15.0, 18.0)

        for i, h in enumerate(heights):
            x = 2.0 + i * (bar_w + gap)
            y = base_y - h
            painter.setBrush(active_col if i < self._filled else empty_col)
            painter.drawRoundedRect(QRectF(x, y, bar_w, h), 2.0, 2.0)

        painter.end()


class _HorizontalBar(QWidget):
    """Single crisp horizontal proportional bar used by DNS benchmark and route hops."""

    def __init__(
        self,
        ratio: float,
        color_token: str,
        palette: ThemePalette,
        *,
        height: int = 10,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._ratio = max(0.0, min(1.0, float(ratio)))
        self._color_token = color_token
        self._palette = palette
        self.setFixedHeight(height)
        self.setMinimumWidth(80)

    def apply_theme(self, palette: ThemePalette) -> None:
        self._palette = palette
        self.update()

    def paintEvent(self, _event) -> None:  # type: ignore[override]
        p = self._palette
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)

        h = float(self.height())
        w = float(self.width())
        r = h / 2.0

        painter.setBrush(QColor(p.gauge_track))
        painter.drawRoundedRect(QRectF(0, 0, w, h), r, r)

        if self._ratio > 0.0:
            fill_w = max(h, w * self._ratio)
            painter.setBrush(QColor(p[self._color_token]))
            painter.drawRoundedRect(QRectF(0, 0, min(w, fill_w), h), r, r)

        painter.end()


class DnsBenchmarkWidget(QWidget):
    """Horizontal proportional bar comparison for DNS resolvers (Current vs Cloudflare/Google/Quad9)."""

    def __init__(self, palette: ThemePalette | None = None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("TransparentWrap")
        self._palette = palette or build_palette("dark")
        self._rows_data: list[dict[str, Any]] = []
        self._bars: list[_HorizontalBar] = []

        self._lay = QVBoxLayout(self)
        self._lay.setContentsMargins(0, 0, 0, 0)
        self._lay.setSpacing(8)

        self._placeholder = QLabel("Run a scan to benchmark DNS resolvers.")
        self._placeholder.setObjectName("MutedText")
        self._lay.addWidget(self._placeholder)

    def apply_theme(self, palette: ThemePalette) -> None:
        self._palette = palette
        for bar in self._bars:
            bar.apply_theme(palette)

    def set_results(self, dns_rows: list[dict[str, Any]]) -> None:
        self._rows_data = list(dns_rows or [])
        self._rebuild()

    def _clear(self) -> None:
        self._bars.clear()
        while self._lay.count():
            item = self._lay.takeAt(0)
            w = item.widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()

    def _rebuild(self) -> None:
        self._clear()
        if not self._rows_data:
            lbl = QLabel("No DNS benchmark results available.")
            lbl.setObjectName("MutedText")
            self._lay.addWidget(lbl)
            return

        valid_ms = [float(d["avg_ms"]) for d in self._rows_data if d.get("ok") and d.get("avg_ms") is not None]
        max_ms = max(valid_ms) if valid_ms else 100.0
        scale_max = max(max_ms * 1.12, 30.0)

        cur_row = next(
            (d for d in self._rows_data if d.get("is_current") or str(d.get("provider", "")).startswith("Current DNS")),
            None,
        )
        cur_ms = float(cur_row["avg_ms"]) if (cur_row and cur_row.get("ok") and cur_row.get("avg_ms") is not None) else None

        for d in self._rows_data:
            is_cur = bool(d.get("is_current") or str(d.get("provider", "")).startswith("Current DNS"))
            is_fast = bool(d.get("is_fastest"))
            ok = bool(d.get("ok")) and d.get("avg_ms") is not None
            ms = float(d["avg_ms"]) if ok else None

            row_frame = QFrame()
            row_frame.setObjectName("SubSurface")
            rl = QHBoxLayout(row_frame)
            rl.setContentsMargins(12, 9, 12, 9)
            rl.setSpacing(12)

            # Left: provider + IP + badges
            left_col = QVBoxLayout()
            left_col.setSpacing(2)
            name_row = QHBoxLayout()
            name_row.setSpacing(6)
            p_lbl = QLabel(str(d.get("provider") or "DNS"))
            p_lbl.setObjectName("SubTitle")
            name_row.addWidget(p_lbl)
            if is_fast:
                name_row.addWidget(BadgeLabel("Fastest", variant="ok"))
            if is_cur:
                name_row.addWidget(BadgeLabel("Active", variant="accent"))
            name_row.addStretch(1)
            left_col.addLayout(name_row)

            ip_lbl = QLabel(str(d.get("server") or "N/A"))
            ip_lbl.setObjectName("MonoLabel")
            left_col.addWidget(ip_lbl)

            left_wrap = QWidget()
            left_wrap.setObjectName("TransparentWrap")
            left_wrap.setLayout(left_col)
            left_wrap.setMinimumWidth(210)
            left_wrap.setMaximumWidth(260)
            rl.addWidget(left_wrap)

            # Middle: proportional bar
            if not ok or ms is None:
                ratio, tok = 0.0, "danger"
            elif is_fast or ms <= 20.0:
                ratio, tok = ms / scale_max, "success"
            elif ms <= 70.0:
                ratio, tok = ms / scale_max, "accent"
            elif ms <= 130.0:
                ratio, tok = ms / scale_max, "warning"
            else:
                ratio, tok = ms / scale_max, "danger"

            bar = _HorizontalBar(ratio, tok, self._palette, height=10)
            self._bars.append(bar)
            rl.addWidget(bar, 1)

            # Right: latency + delta
            right_col = QVBoxLayout()
            right_col.setSpacing(1)
            ms_lbl = QLabel(f"{ms:.1f} ms" if ms is not None else "Timeout")
            ms_lbl.setObjectName("SubTitle")
            ms_lbl.setAlignment(Qt.AlignmentFlag.AlignRight)
            right_col.addWidget(ms_lbl)

            if is_cur:
                delta_txt = "Current resolver"
            elif ms is not None and cur_ms is not None:
                delta = round(ms - cur_ms, 1)
                if delta < -0.5:
                    delta_txt = f"{abs(delta):.1f} ms faster"
                elif delta > 0.5:
                    delta_txt = f"+{delta:.1f} ms slower"
                else:
                    delta_txt = "Same speed"
            else:
                delta_txt = "No response" if not ok else "Measured"

            delta_lbl = QLabel(delta_txt)
            delta_lbl.setObjectName("CaptionText")
            delta_lbl.setAlignment(Qt.AlignmentFlag.AlignRight)
            right_col.addWidget(delta_lbl)

            right_wrap = QWidget()
            right_wrap.setObjectName("TransparentWrap")
            right_wrap.setLayout(right_col)
            right_wrap.setMinimumWidth(112)
            rl.addWidget(right_wrap)

            self._lay.addWidget(row_frame)


class _HopNodeIndicator(QWidget):
    """Painted hop circle and vertical connector line for the route timeline."""

    def __init__(
        self,
        hop_num: int,
        color_token: str,
        is_first: bool,
        is_last: bool,
        palette: ThemePalette,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setFixedSize(28, 38)
        self._hop_num = hop_num
        self._color_token = color_token
        self._is_first = is_first
        self._is_last = is_last
        self._palette = palette

    def apply_theme(self, palette: ThemePalette) -> None:
        self._palette = palette
        self.update()

    def paintEvent(self, _event) -> None:  # type: ignore[override]
        p = self._palette
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        cx = self.width() / 2.0
        cy = self.height() / 2.0
        r = 10.0

        line_pen = QPen(QColor(p.border_strong), 1.8)
        painter.setPen(line_pen)
        if not self._is_first:
            painter.drawLine(QPointF(cx, 0.0), QPointF(cx, cy - r))
        if not self._is_last:
            painter.drawLine(QPointF(cx, cy + r), QPointF(cx, float(self.height())))

        node_col = QColor(p[self._color_token])
        painter.setPen(QPen(node_col, 1.8))
        painter.setBrush(QColor(p.bg_card))
        painter.drawEllipse(QPointF(cx, cy), r, r)

        painter.setPen(QColor(p.text_primary))
        painter.setFont(QFont("Segoe UI Variable Text", 8, QFont.Weight.DemiBold))
        painter.drawText(QRectF(cx - r, cy - r, r * 2, r * 2), Qt.AlignmentFlag.AlignCenter, str(self._hop_num))
        painter.end()


class RouteTimelineWidget(QWidget):
    """Clean vertical hop-by-hop route timeline showing local gateway -> ISP -> internet hops."""

    def __init__(self, palette: ThemePalette | None = None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("TransparentWrap")
        self._palette = palette or build_palette("dark")
        self._nodes: list[_HopNodeIndicator] = []
        self._bars: list[_HorizontalBar] = []

        self._lay = QVBoxLayout(self)
        self._lay.setContentsMargins(0, 0, 0, 0)
        self._lay.setSpacing(0)

        placeholder = QLabel("Route trace will appear after a scan completes.")
        placeholder.setObjectName("MutedText")
        self._lay.addWidget(placeholder)

    def apply_theme(self, palette: ThemePalette) -> None:
        self._palette = palette
        for node in self._nodes:
            node.apply_theme(palette)
        for bar in self._bars:
            bar.apply_theme(palette)

    def set_hops(self, hops: list[dict[str, Any]], isp_name: str = "ISP") -> None:
        self._nodes.clear()
        self._bars.clear()
        while self._lay.count():
            item = self._lay.takeAt(0)
            w = item.widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()

        if not hops:
            lbl = QLabel("No traceroute hops recorded.")
            lbl.setObjectName("MutedText")
            self._lay.addWidget(lbl)
            return

        valid_ms = [float(h["avg_ms"]) for h in hops if h.get("avg_ms") is not None]
        scale_max = max(max(valid_ms) * 1.15, 40.0) if valid_ms else 100.0
        total = len(hops)

        isp_clean = (isp_name or "").strip()
        isp_low = isp_clean.lower()
        show_isp_name = bool(
            isp_clean
            and isp_low != "isp"
            and not isp_low.startswith(("skipped", "unknown", "disabled"))
            and "external lookups off" not in isp_low
        )

        for idx, h in enumerate(hops):
            hnum = int(h.get("hop", idx + 1))
            ip_txt = str(h.get("ip") or "*")
            ms = h.get("avg_ms")

            if hnum == 1:
                segment = "Local Router / Gateway"
            elif hnum <= 3:
                segment = f"ISP Network ({isp_clean})" if show_isp_name else "ISP Network"
            else:
                segment = "Internet Backbone"

            if ms is None:
                tok, variant, status_txt = "warning", "warning", "Filtered"
                ratio = 0.0
                ms_txt = "* (No ICMP)"
            elif float(ms) <= 40.0:
                tok, variant, status_txt = "success", "ok", "Fast"
                ratio = float(ms) / scale_max
                ms_txt = f"{float(ms):.1f} ms"
            elif float(ms) <= 120.0:
                tok, variant, status_txt = "warning", "warning", "Moderate"
                ratio = float(ms) / scale_max
                ms_txt = f"{float(ms):.1f} ms"
            else:
                tok, variant, status_txt = "danger", "danger", "High lag"
                ratio = float(ms) / scale_max
                ms_txt = f"{float(ms):.1f} ms"

            row_w = QWidget()
            row_w.setObjectName("TransparentWrap")
            rl = QHBoxLayout(row_w)
            rl.setContentsMargins(4, 0, 4, 0)
            rl.setSpacing(12)

            node = _HopNodeIndicator(
                hnum, tok, is_first=(idx == 0), is_last=(idx == total - 1), palette=self._palette
            )
            self._nodes.append(node)
            rl.addWidget(node)

            seg_col = QVBoxLayout()
            seg_col.setSpacing(1)
            seg_lbl = QLabel(segment)
            seg_lbl.setObjectName("SubTitle")
            ip_lbl = QLabel(ip_txt)
            ip_lbl.setObjectName("MonoLabel")
            seg_col.addWidget(seg_lbl)
            seg_col.addWidget(ip_lbl)

            seg_wrap = QWidget()
            seg_wrap.setObjectName("TransparentWrap")
            seg_wrap.setLayout(seg_col)
            seg_wrap.setMinimumWidth(200)
            seg_wrap.setMaximumWidth(250)
            rl.addWidget(seg_wrap)

            bar = _HorizontalBar(ratio, tok, self._palette, height=8)
            self._bars.append(bar)
            rl.addWidget(bar, 1)

            ms_lbl = QLabel(ms_txt)
            ms_lbl.setObjectName("MonoLabel")
            ms_lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            ms_lbl.setMinimumWidth(78)
            rl.addWidget(ms_lbl)

            badge = BadgeLabel(status_txt, variant=variant)
            badge.setMinimumWidth(74)
            rl.addWidget(badge, 0, Qt.AlignmentFlag.AlignVCenter)

            self._lay.addWidget(row_w)
