"""Crisp inline SVG vector icons rendered via QtSvg and dynamically tinted to theme tokens."""

from __future__ import annotations

from functools import lru_cache

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

# All icons use a clean 20x20 viewBox, 1.6px stroke, rounded caps and joins.
_SVG_BODY: dict[str, str] = {
    "overview": (
        '<rect x="2.5" y="2.5" width="6.2" height="6.2" rx="1.4"/>'
        '<rect x="11.3" y="2.5" width="6.2" height="6.2" rx="1.4"/>'
        '<rect x="2.5" y="11.3" width="6.2" height="6.2" rx="1.4"/>'
        '<rect x="11.3" y="11.3" width="6.2" height="6.2" rx="1.4"/>'
    ),
    "network": (
        '<circle cx="10" cy="10" r="7.5"/>'
        '<path d="M2.8 10h14.4"/>'
        '<path d="M10 2.5a11 11 0 0 1 0 15"/>'
        '<path d="M10 2.5a11 11 0 0 0 0 15"/>'
    ),
    "hardware": (
        '<rect x="5" y="5" width="10" height="10" rx="1.6"/>'
        '<rect x="7.8" y="7.8" width="4.4" height="4.4" rx="0.6"/>'
        '<path d="M8 2.2v2.8M12 2.2v2.8M8 15v2.8M12 15v2.8M2.2 8h2.8M2.2 12h2.8M15 8h2.8M15 12h2.8"/>'
    ),
    "events": (
        '<path d="M4 4.5h12a1.5 1.5 0 0 1 1.5 1.5v8A1.5 1.5 0 0 1 16 15.5H4A1.5 1.5 0 0 1 2.5 14V6A1.5 1.5 0 0 1 4 4.5z"/>'
        '<path d="M6 8.5h8M6 12h5"/>'
    ),
    "fixes": (
        '<path d="M12.6 4.4a3.6 3.6 0 0 0-4.4 4.8L3.4 14a1.6 1.6 0 1 0 2.3 2.3l4.8-4.8a3.6 3.6 0 0 0 4.8-4.4l-2.1 2.1-1.9-.6-.6-1.9 1.9-2.3z"/>'
    ),
    "settings": (
        '<circle cx="10" cy="10" r="2.8"/>'
        '<path d="M10 2.5v2M10 15.5v2M2.5 10h2M15.5 10h2'
        'M4.7 4.7l1.4 1.4M13.9 13.9l1.4 1.4M15.3 4.7l-1.4 1.4M6.1 13.9l-1.4 1.4"/>'
    ),
    "scan": (
        '<path d="M16.5 10a6.5 6.5 0 1 1-1.9-4.6"/>'
        '<path d="M16.5 3.5v3.2h-3.2"/>'
    ),
    "speed": (
        '<path d="M3.5 14.5a7.5 7.5 0 1 1 13 0"/>'
        '<path d="M10 11.5l3.6-3.6"/>'
        '<circle cx="10" cy="11.5" r="1.2"/>'
    ),
    "export": (
        '<path d="M10 3v9.2"/>'
        '<path d="M6.8 6.2L10 3l3.2 3.2"/>'
        '<path d="M3.5 12.5v3a1.5 1.5 0 0 0 1.5 1.5h10a1.5 1.5 0 0 0 1.5-1.5v-3"/>'
    ),
    "copy": (
        '<rect x="7" y="7" width="9.5" height="9.5" rx="1.6"/>'
        '<path d="M13 7V5.1A1.6 1.6 0 0 0 11.4 3.5H5.1A1.6 1.6 0 0 0 3.5 5.1v6.3A1.6 1.6 0 0 0 5.1 13H7"/>'
    ),
    "check": '<path d="M4.2 10.4l3.6 3.6 8-8"/>',
    "shield": (
        '<path d="M10 2.5l6 2.5v4.8c0 3.8-2.6 6.4-6 7.7-3.4-1.3-6-3.9-6-7.7V5l6-2.5z"/>'
    ),
    "shield_check": (
        '<path d="M10 2.5l6 2.5v4.8c0 3.8-2.6 6.4-6 7.7-3.4-1.3-6-3.9-6-7.7V5l6-2.5z"/>'
        '<path d="M7.3 10.2l1.8 1.8 3.6-3.7"/>'
    ),
    "status_ok": (
        '<circle cx="10" cy="10" r="7.5"/>'
        '<path d="M6.8 10.2l2.1 2.1 4.3-4.4"/>'
    ),
    "status_warn": (
        '<path d="M10 3.2L17.4 16a1 1 0 0 1-.86 1.5H3.46A1 1 0 0 1 2.6 16L10 3.2z"/>'
        '<path d="M10 8v3.8"/>'
        '<circle cx="10" cy="14.3" r="0.6" fill="currentColor"/>'
    ),
    "status_error": (
        '<circle cx="10" cy="10" r="7.5"/>'
        '<path d="M7.3 7.3l5.4 5.4M12.7 7.3l-5.4 5.4"/>'
    ),
    "status_info": (
        '<circle cx="10" cy="10" r="7.5"/>'
        '<path d="M10 9.2v4.6"/>'
        '<circle cx="10" cy="6.4" r="0.6" fill="currentColor"/>'
    ),
    "refresh": (
        '<path d="M16.2 9.8a6.2 6.2 0 1 1-1.5-4.1"/>'
        '<path d="M16.2 3.8v2.8h-2.8"/>'
    ),
    "chevron_right": '<path d="M7.5 5l5 5-5 5"/>',
    "chevron_down": '<path d="M5 7.5l5 5 5-5"/>',
    "folder": (
        '<path d="M2.8 6a1.5 1.5 0 0 1 1.5-1.5h3.5l1.6 1.8h6.3a1.5 1.5 0 0 1 1.5 1.5v6.7a1.5 1.5 0 0 1-1.5 1.5H4.3a1.5 1.5 0 0 1-1.5-1.5V6z"/>'
    ),
    "external_link": (
        '<path d="M11.5 3.5h5v5"/>'
        '<path d="M9.5 10.5l7-7"/>'
        '<path d="M15.5 11.5v3.5a1.5 1.5 0 0 1-1.5 1.5H5a1.5 1.5 0 0 1-1.5-1.5V6A1.5 1.5 0 0 1 5 4.5h3.5"/>'
    ),
    "search": (
        '<circle cx="8.8" cy="8.8" r="5.3"/>'
        '<path d="M12.8 12.8l4 4"/>'
    ),
    "sun": (
        '<circle cx="10" cy="10" r="3.4"/>'
        '<path d="M10 2.5v1.8M10 15.7v1.8M2.5 10h1.8M15.7 10h1.8'
        'M4.7 4.7l1.3 1.3M14 14l1.3 1.3M15.3 4.7L14 6M6 14l-1.3 1.3"/>'
    ),
    "moon": '<path d="M15.8 12.6A6.8 6.8 0 0 1 7.4 4.2a6.8 6.8 0 1 0 8.4 8.4z"/>',
    "monitor": (
        '<rect x="2.8" y="3.5" width="14.4" height="10" rx="1.5"/>'
        '<path d="M7.2 16.5h5.6M10 13.5v3"/>'
    ),
    "wifi": (
        '<path d="M2.8 7.6a10.2 10.2 0 0 1 14.4 0"/>'
        '<path d="M5.4 10.5a6.6 6.6 0 0 1 9.2 0"/>'
        '<path d="M8 13.3a3 3 0 0 1 4 0"/>'
        '<circle cx="10" cy="16" r="0.7" fill="currentColor"/>'
    ),
    "ethernet": (
        '<rect x="3" y="4" width="14" height="10.5" rx="1.5"/>'
        '<path d="M6.5 4v3M9 4v3M11 4v3M13.5 4v3M7.5 14.5v2h5v-2"/>'
    ),
    "gpu": (
        '<rect x="2.5" y="5.5" width="15" height="9" rx="1.5"/>'
        '<circle cx="8" cy="10" r="2.3"/>'
        '<path d="M13 8.2h2.2M13 11.8h2.2"/>'
    ),
    "ram": (
        '<rect x="2.5" y="6" width="15" height="8" rx="1.4"/>'
        '<path d="M6 14v2M9 14v2M11 14v2M14 14v2M6 8.8h2v2.4H6zM12 8.8h2v2.4h-2z"/>'
    ),
    "motherboard": (
        '<rect x="3" y="3" width="14" height="14" rx="1.6"/>'
        '<rect x="6" y="6" width="4" height="4" rx="0.6"/>'
        '<path d="M12.5 6.5h2M12.5 9.5h2M6 13.2h8"/>'
    ),
    "os_window": (
        '<rect x="3" y="3" width="6.2" height="6.2" rx="0.8"/>'
        '<rect x="10.8" y="3" width="6.2" height="6.2" rx="0.8"/>'
        '<rect x="3" y="10.8" width="6.2" height="6.2" rx="0.8"/>'
        '<rect x="10.8" y="10.8" width="6.2" height="6.2" rx="0.8"/>'
    ),
    "battery": (
        '<rect x="2.5" y="6" width="13.5" height="8" rx="1.5"/>'
        '<path d="M17.5 8.5v3"/>'
        '<path d="M5.5 8.8v2.4M8.5 8.8v2.4"/>'
    ),
    "disk": (
        '<rect x="3" y="4.5" width="14" height="11" rx="1.8"/>'
        '<path d="M3 11.5h14"/>'
        '<circle cx="14" cy="13.5" r="0.6" fill="currentColor"/>'
    ),
    "lock": (
        '<rect x="4.5" y="9" width="11" height="8" rx="1.5"/>'
        '<path d="M7 9V6.5a3 3 0 0 1 6 0V9"/>'
    ),
    "play": '<path d="M6.5 4.8l8.5 5.2-8.5 5.2V4.8z"/>',
    "trash": (
        '<path d="M4 5.8h12M8 5.8V4.2a1 1 0 0 1 1-1h2a1 1 0 0 1 1 1v1.6"/>'
        '<path d="M5.5 5.8l.8 10.2a1.4 1.4 0 0 0 1.4 1.3h4.6a1.4 1.4 0 0 0 1.4-1.3l.8-10.2"/>'
    ),
    "terminal": (
        '<rect x="2.5" y="4" width="15" height="12" rx="1.6"/>'
        '<path d="M6 8.2l2.4 2-2.4 2M10.5 12.2h3.5"/>'
    ),
    "app_fallback": (
        '<rect x="3" y="3" width="14" height="14" rx="2.5"/>'
        '<path d="M7 10h6M10 7v6"/>'
    ),
}


def _build_svg(name: str, color: str) -> bytes:
    body = _SVG_BODY.get(name, _SVG_BODY["status_info"])
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 20 20" '
        f'fill="none" stroke="{color}" stroke-width="1.6" '
        'stroke-linecap="round" stroke-linejoin="round" '
        f'color="{color}">{body}</svg>'
    )
    return svg.encode("utf-8")


@lru_cache(maxsize=512)
def _render_pixmap_cached(name: str, color: str, size: int, scale_x100: int) -> QPixmap:
    dpr = max(1.0, scale_x100 / 100.0)
    px_size = max(1, round(size * dpr))
    pm = QPixmap(px_size, px_size)
    pm.fill(Qt.GlobalColor.transparent)
    renderer = QSvgRenderer(QByteArray(_build_svg(name, color)))
    painter = QPainter(pm)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    renderer.render(painter, QRectF(0, 0, px_size, px_size))
    painter.end()
    pm.setDevicePixelRatio(dpr)
    return pm


def svg_pixmap(name: str, color: str, size: int = 16, dpr: float = 2.0) -> QPixmap:
    """Render a crisp HiDPI QPixmap of the named SVG icon tinted to `color`."""
    return _render_pixmap_cached(name, color, size, round(dpr * 100))


def svg_icon(name: str, color: str, size: int = 16, dpr: float = 2.0) -> QIcon:
    """Return a QIcon rendered from the named inline SVG tinted to `color`."""
    return QIcon(svg_pixmap(name, color, size=size, dpr=dpr))
