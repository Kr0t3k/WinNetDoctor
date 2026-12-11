"""Fluent Design expand-on-hover scrollbar and physics smooth scrolling."""

from __future__ import annotations

import ctypes
import logging
import math
import sys
import time
from collections.abc import Callable

from PySide6.QtCore import (
    Property,
    QEasingCurve,
    QElapsedTimer,
    QEvent,
    QObject,
    QPropertyAnimation,
    QRectF,
    Qt,
    QTimer,
)
from PySide6.QtGui import QColor, QGuiApplication, QPainter, QWheelEvent
from PySide6.QtWidgets import (
    QAbstractItemView,
    QAbstractScrollArea,
    QApplication,
    QPlainTextEdit,
    QScrollBar,
    QTableWidget,
    QWidget,
)

from winnet.ui.theme import ThemePalette, build_palette

logger = logging.getLogger(__name__)

_SPI_GETCLIENTAREAANIMATION = 0x1042


def is_windows_animations_enabled() -> bool:
    """Return False when Windows Accessibility 'Animation effects' is disabled."""
    if sys.platform != "win32":
        return True
    try:
        import ctypes.wintypes as wt

        user32 = ctypes.WinDLL("user32")
        spi = user32.SystemParametersInfoW
        spi.argtypes = [wt.UINT, wt.UINT, ctypes.c_void_p, wt.UINT]
        spi.restype = wt.BOOL

        enabled = ctypes.c_int(1)
        ok = spi(_SPI_GETCLIENTAREAANIMATION, 0, ctypes.byref(enabled), 0)
        if ok:
            return bool(enabled.value)
    except (OSError, AttributeError, ctypes.ArgumentError, ValueError) as exc:
        logger.debug("SystemParametersInfoW animation query failed: %s", exc)
    return True


def animations_allowed(respect_os: bool) -> bool:
    """Determine whether UI transitions should animate given user preference and OS setting."""
    if not respect_os:
        return True
    return is_windows_animations_enabled()


class FluentScrollBar(QScrollBar):
    """Windows 11 Fluent scrollbar: 4px pill at rest, expanding smoothly to 8px on hover."""

    def __init__(
        self,
        orientation: Qt.Orientation,
        palette: ThemePalette | None = None,
        respect_animations_fn: Callable[[], bool] | None = None,
        bg_token: str = "bg_window",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(orientation, parent)
        self._palette = palette or build_palette("dark")
        self._respect_animations_fn = respect_animations_fn or (lambda: True)
        self._bg_token = bg_token
        self._thickness = 4.0
        self._hovered = False
        self._pressed = False

        self.setMouseTracking(True)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent, True)
        if orientation == Qt.Orientation.Vertical:
            self.setFixedWidth(12)
        else:
            self.setFixedHeight(12)

        self._bg_color = QColor(self._palette[self._bg_token])
        self._track_hover_color = QColor(self._palette.scroll_track_hover)
        self._track_hover_color.setAlpha(155)
        self._col_pressed = QColor(self._palette.accent)
        self._col_hovered = QColor(self._palette.scroll_thumb_hover)
        self._col_rest = QColor(self._palette.scroll_thumb)

        self._anim = QPropertyAnimation(self, b"thumbThickness", self)
        self._anim.setDuration(140)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)

    def get_thumb_thickness(self) -> float:
        return self._thickness

    def set_thumb_thickness(self, val: float) -> None:
        self._thickness = float(val)
        self.update()

    thumbThickness = Property(float, get_thumb_thickness, set_thumb_thickness)

    def apply_theme(self, palette: ThemePalette) -> None:
        self._palette = palette
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent, True)
        self._bg_color = QColor(palette[self._bg_token])
        self._track_hover_color = QColor(palette.scroll_track_hover)
        self._track_hover_color.setAlpha(155)
        self._col_pressed = QColor(palette.accent)
        self._col_hovered = QColor(palette.scroll_thumb_hover)
        self._col_rest = QColor(palette.scroll_thumb)
        self.update()

    def _animate_thickness(self, target: float) -> None:
        self._anim.stop()
        if not animations_allowed(self._respect_animations_fn()):
            self._thickness = target
            self.update()
            return
        self._anim.setStartValue(self._thickness)
        self._anim.setEndValue(target)
        self._anim.start()

    def enterEvent(self, event) -> None:  # type: ignore[override]
        self._hovered = True
        self._animate_thickness(8.0)
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # type: ignore[override]
        self._hovered = False
        if not self._pressed:
            self._animate_thickness(4.0)
        super().leaveEvent(event)

    def mousePressEvent(self, event) -> None:  # type: ignore[override]
        self._pressed = True
        self.update()
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # type: ignore[override]
        self._pressed = False
        if not self._hovered:
            self._animate_thickness(4.0)
        self.update()
        super().mouseReleaseEvent(event)

    def paintEvent(self, _event) -> None:  # type: ignore[override]
        painter = QPainter(self)
        painter.fillRect(self.rect(), self._bg_color)
        if self.maximum() <= self.minimum():
            painter.end()
            return
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        is_v = self.orientation() == Qt.Orientation.Vertical
        margin = 2.0
        span_total = (self.height() if is_v else self.width()) - 2.0 * margin
        if span_total <= 4:
            painter.end()
            return

        if self._hovered or self._pressed:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(self._track_hover_color)
            if is_v:
                painter.drawRoundedRect(QRectF(1.0, margin, self.width() - 2.0, span_total), 5.0, 5.0)
            else:
                painter.drawRoundedRect(QRectF(margin, 1.0, span_total, self.height() - 2.0), 5.0, 5.0)

        rng = self.maximum() - self.minimum()
        page = max(1, self.pageStep())
        total_units = rng + page
        thumb_len = min(span_total, max(28.0, span_total * (page / total_units)))
        avail = max(0.0, span_total - thumb_len)
        ratio = (self.value() - self.minimum()) / max(1, rng)
        pos = margin + avail * ratio

        if self._pressed:
            col = self._col_pressed
        elif self._hovered:
            col = self._col_hovered
        else:
            col = self._col_rest

        thick = self._thickness
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(col)
        if is_v:
            x = (self.width() - thick) / 2.0
            painter.drawRoundedRect(QRectF(x, pos, thick, thumb_len), thick / 2.0, thick / 2.0)
        else:
            y = (self.height() - thick) / 2.0
            painter.drawRoundedRect(QRectF(pos, y, thumb_len, thick), thick / 2.0, thick / 2.0)
        painter.end()


def _detect_refresh_hz(widget: QWidget) -> float:
    """Return the active display refresh rate in Hz (clamped to [60, 240])."""
    try:
        win = widget.window()
        screen = win.screen() if win is not None else None
        if screen is None:
            screen = QGuiApplication.primaryScreen()
        if screen is not None:
            hz = float(screen.refreshRate() or 0.0)
            if hz >= 30.0:
                return max(60.0, min(240.0, hz))
    except (AttributeError, RuntimeError, ValueError):
        pass
    return 60.0


class SmoothScrollBehavior(QObject):
    """Display-paced critically-damped smooth scrolling controller for a QAbstractScrollArea."""

    def __init__(
        self,
        scroll_area: QAbstractScrollArea,
        *,
        respect_animations_fn: Callable[[], bool] | None = None,
        isolate: bool = False,
        step_px: float = 140.0,
        tau_sec: float = 0.088,
    ) -> None:
        super().__init__(scroll_area)
        self._area = scroll_area
        self._respect_animations_fn = respect_animations_fn or (lambda: True)
        self.isolate = isolate
        self._step_px = float(step_px)
        self._tau = float(tau_sec)

        sb = self._area.verticalScrollBar()
        self._pos = float(sb.value())
        self._target = float(sb.value())
        self._updating_sb = False
        self._last_wheel_ts = 0.0
        self._rapid_streak = 0
        self._refresh_hz = 60.0
        self._frame_ms = 16

        self._clock = QElapsedTimer()
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._timer.timeout.connect(self._tick)

        if isinstance(self._area, QAbstractItemView):
            self._area.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
            self._area.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)

        sb.valueChanged.connect(self._on_external_sb_change)

    def _sync_display_pacing(self) -> None:
        hz = _detect_refresh_hz(self._area)
        self._refresh_hz = hz
        self._frame_ms = max(4, min(16, round(1000.0 / hz)))

    def can_scroll_vertically(self) -> bool:
        try:
            if self._area.verticalScrollBarPolicy() == Qt.ScrollBarPolicy.ScrollBarAlwaysOff:
                return False
            sb = self._area.verticalScrollBar()
            return sb.maximum() > sb.minimum()
        except RuntimeError:
            return False

    def _on_external_sb_change(self, val: int) -> None:
        if self._updating_sb:
            return
        self._timer.stop()
        self._pos = float(val)
        self._target = float(val)

    def _tick(self) -> None:
        try:
            sb = self._area.verticalScrollBar()
        except RuntimeError:
            self._timer.stop()
            return

        t_tick = time.perf_counter()
        dt = min(0.05, max(0.001, self._clock.restart() / 1000.0))
        lo, hi = float(sb.minimum()), float(sb.maximum())
        self._target = max(lo, min(hi, self._target))

        diff = self._target - self._pos
        done = False
        if abs(diff) <= 0.5:
            self._pos = self._target
            done = True
        else:
            alpha = 1.0 - math.exp(-dt / self._tau)
            step = diff * alpha
            # Keep a C1-continuous minimum settle velocity (~1 px/frame at monitor Hz)
            # so short-scroll pages never crawl at 15-30 Hz during the exponential tail.
            min_vel = max(120.0, min(200.0, self._refresh_hz))
            min_step = min_vel * dt
            if abs(step) < min_step:
                step = math.copysign(min(abs(diff), min_step), diff)
            self._pos += step
            if abs(self._target - self._pos) <= 0.5:
                self._pos = self._target
                done = True

        new_int = round(self._pos)
        if new_int != sb.value():
            self._updating_sb = True
            try:
                sb.setValue(new_int)
            finally:
                self._updating_sb = False

        if not done:
            spent_ms = int((time.perf_counter() - t_tick) * 1000.0)
            self._timer.start(max(1, self._frame_ms - spent_ms))

    def handle_wheel(self, event: QWheelEvent) -> bool:
        if not self.can_scroll_vertically():
            return False

        pix_y = event.pixelDelta().y()
        ang_y = event.angleDelta().y()
        if pix_y == 0 and ang_y == 0:
            return False

        sb = self._area.verticalScrollBar()
        lo, hi = float(sb.minimum()), float(sb.maximum())
        scrolling_up = (pix_y > 0) or (pix_y == 0 and ang_y > 0)
        scrolling_down = (pix_y < 0) or (pix_y == 0 and ang_y < 0)

        if self.isolate:
            cur_val = sb.value()
            if (scrolling_up and cur_val <= sb.minimum()) or (scrolling_down and cur_val >= sb.maximum()):
                self._timer.stop()
                self._pos = float(cur_val)
                self._target = float(cur_val)
                event.accept()
                return True

        smooth_ok = animations_allowed(self._respect_animations_fn())

        if pix_y != 0:
            delta_px = float(-pix_y)
        else:
            now = time.perf_counter()
            if (now - self._last_wheel_ts) < 0.16:
                self._rapid_streak = min(6, self._rapid_streak + 1)
            else:
                self._rapid_streak = 0
            self._last_wheel_ts = now
            boost = 1.0 + (self._rapid_streak * 0.10)
            delta_px = -(ang_y / 120.0) * self._step_px * boost

        if not smooth_ok:
            self._timer.stop()
            nv = max(lo, min(hi, float(sb.value()) + delta_px))
            self._pos = self._target = nv
            self._updating_sb = True
            try:
                sb.setValue(round(nv))
            finally:
                self._updating_sb = False
            event.accept()
            return True

        was_idle = not self._timer.isActive()
        if was_idle:
            self._sync_display_pacing()
            self._pos = float(sb.value())
            self._target = self._pos

        if (delta_px > 0 and self._target < self._pos) or (delta_px < 0 and self._target > self._pos):
            self._target = self._pos

        self._target = max(lo, min(hi, self._target + delta_px))
        if was_idle and abs(self._target - self._pos) > 0.5:
            self._clock.start()
            self._timer.start(1)
        event.accept()
        return True


class _GlobalSmoothWheelRouter(QObject):
    """Application-level wheel router delivering wheel events to the nearest scrollable container."""

    def __init__(self, app: QApplication) -> None:
        super().__init__(app)
        self._registry: dict[int, SmoothScrollBehavior] = {}
        app.installEventFilter(self)

    def register(self, area: QAbstractScrollArea, behavior: SmoothScrollBehavior) -> None:
        key = id(area)
        self._registry[key] = behavior
        area.destroyed.connect(lambda _obj=None, k=key: self._registry.pop(k, None))

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # type: ignore[override]
        if event.type() != QEvent.Type.Wheel:
            return False
        if not isinstance(event, QWheelEvent) or not isinstance(watched, QWidget):
            return False
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            return False

        widget: QWidget | None = watched
        while widget is not None:
            beh = self._registry.get(id(widget))
            if beh is not None and beh.can_scroll_vertically():
                return beh.handle_wheel(event)
            try:
                widget = widget.parentWidget()
            except RuntimeError:
                return False
        return False


_ROUTER_ATTR = "_winnet_smooth_wheel_router"


def _get_wheel_router() -> _GlobalSmoothWheelRouter | None:
    app = QApplication.instance()
    if not isinstance(app, QApplication):
        return None
    router = getattr(app, _ROUTER_ATTR, None)
    if router is None:
        router = _GlobalSmoothWheelRouter(app)
        setattr(app, _ROUTER_ATTR, router)
    return router


def attach_fluent_scrolling(
    root: QWidget,
    palette: ThemePalette,
    respect_animations_fn: Callable[[], bool] | None = None,
) -> list[FluentScrollBar]:
    """Attach FluentScrollBar and SmoothScrollBehavior to every QAbstractScrollArea under `root`."""
    router = _get_wheel_router()
    bars: list[FluentScrollBar] = []
    fn = respect_animations_fn or (lambda: True)
    for area in root.findChildren(QAbstractScrollArea):
        is_inner = isinstance(area, (QTableWidget, QPlainTextEdit))
        if isinstance(area, QPlainTextEdit):
            bg_token = "bg_inset"
        elif isinstance(area, QTableWidget) or area.objectName() == "CardScroll":
            bg_token = "bg_card"
        else:
            bg_token = "bg_window"
        vbar = FluentScrollBar(Qt.Orientation.Vertical, palette, fn, bg_token, area)
        hbar = FluentScrollBar(Qt.Orientation.Horizontal, palette, fn, bg_token, area)
        area.setVerticalScrollBar(vbar)
        area.setHorizontalScrollBar(hbar)
        bars.extend([vbar, hbar])
        beh = SmoothScrollBehavior(
            area,
            respect_animations_fn=fn,
            isolate=is_inner,
            step_px=90.0 if is_inner else 140.0,
            tau_sec=0.080 if is_inner else 0.088,
        )
        if router is not None:
            router.register(area, beh)
    return bars
