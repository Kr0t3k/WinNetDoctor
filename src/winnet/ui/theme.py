"""Windows 11 Fluent Design 2 theme engine, WCAG accent derivation, and DWM integration."""

from __future__ import annotations

import colorsys
import ctypes
import logging
import re
import sys
from dataclasses import asdict, dataclass

from .qss import build_qss

logger = logging.getLogger(__name__)

DEFAULT_ACCENT_HEX = "#0067c0"
_HEX_RE = re.compile(r"^#?([0-9a-fA-F]{6})$")


# ---------------------------------------------------------------------------
# WCAG 2.1 Color Math & Accessible Shade Derivation
# ---------------------------------------------------------------------------


def normalize_hex(color: str, fallback: str = DEFAULT_ACCENT_HEX) -> str:
    """Validate and normalize a 6-digit hex color string to '#rrggbb'."""
    match = _HEX_RE.match((color or "").strip())
    if not match:
        return fallback.lower()
    return f"#{match.group(1).lower()}"


def hex_to_rgb(color: str) -> tuple[int, int, int]:
    """Convert '#rrggbb' to (r, g, b) integers in [0, 255]."""
    norm = normalize_hex(color)
    return int(norm[1:3], 16), int(norm[3:5], 16), int(norm[5:7], 16)


def rgb_to_hex(r: int, g: int, b: int) -> str:
    """Convert (r, g, b) integers in [0, 255] to '#rrggbb'."""
    rc = max(0, min(255, int(r)))
    gc = max(0, min(255, int(g)))
    bc = max(0, min(255, int(b)))
    return f"#{rc:02x}{gc:02x}{bc:02x}"


def _linearize_channel(channel: int) -> float:
    srgb = channel / 255.0
    if srgb <= 0.04045:
        return srgb / 12.92
    return ((srgb + 0.055) / 1.055) ** 2.4


def relative_luminance(color: str) -> float:
    """Compute WCAG 2.1 relative luminance in [0.0, 1.0]."""
    r, g, b = hex_to_rgb(color)
    return 0.2126 * _linearize_channel(r) + 0.7152 * _linearize_channel(g) + 0.0722 * _linearize_channel(b)


def contrast_ratio(fg: str, bg: str) -> float:
    """Compute WCAG 2.1 contrast ratio in [1.0, 21.0]."""
    l1 = relative_luminance(fg)
    l2 = relative_luminance(bg)
    lighter = max(l1, l2)
    darker = min(l1, l2)
    return (lighter + 0.05) / (darker + 0.05)


def blend_hex(fg: str, bg: str, alpha: float) -> str:
    """Alpha-composite foreground over opaque background into an opaque '#rrggbb'."""
    a = max(0.0, min(1.0, float(alpha)))
    fr, fg_c, fb = hex_to_rgb(fg)
    br, bg_c, bb = hex_to_rgb(bg)
    return rgb_to_hex(
        round(fr * a + br * (1.0 - a)),
        round(fg_c * a + bg_c * (1.0 - a)),
        round(fb * a + bb * (1.0 - a)),
    )


def _hls_to_hex(h: float, lightness: float, s: float) -> str:
    r, g, b = colorsys.hls_to_rgb(h % 1.0, max(0.0, min(1.0, lightness)), max(0.0, min(1.0, s)))
    return rgb_to_hex(round(r * 255), round(g * 255), round(b * 255))


def _solve_lightness_for_contrast(
    h: float,
    s: float,
    start_l: float,
    surfaces: tuple[str, ...],
    min_ratio: float,
    direction: str,
) -> tuple[str, float]:
    """Adjust HLS lightness upward ('lighter') or downward ('darker') until contrast >= min_ratio."""

    def worst_contrast(lightness: float) -> float:
        cand = _hls_to_hex(h, lightness, s)
        return min(contrast_ratio(cand, surf) for surf in surfaces)

    if worst_contrast(start_l) >= min_ratio:
        return _hls_to_hex(h, start_l, s), start_l

    if direction == "lighter":
        lo, hi = start_l, 0.98
        if worst_contrast(hi) < min_ratio:
            return _hls_to_hex(h, hi, min(s, 0.25)), hi
        for _ in range(28):
            mid = (lo + hi) / 2.0
            if worst_contrast(mid) >= min_ratio:
                hi = mid
            else:
                lo = mid
        return _hls_to_hex(h, hi, s), hi

    lo, hi = 0.04, start_l
    if worst_contrast(lo) < min_ratio:
        return _hls_to_hex(h, lo, min(s, 0.25)), lo
    for _ in range(28):
        mid = (lo + hi) / 2.0
        if worst_contrast(mid) >= min_ratio:
            lo = mid
        else:
            hi = mid
    return _hls_to_hex(h, lo, s), lo


# ---------------------------------------------------------------------------
# Windows OS Theme, Accent Color, and DWM Titlebar Integration
# ---------------------------------------------------------------------------


def detect_windows_theme() -> str:
    """Detect Windows 'Apps mode' preference ('light' or 'dark') from HKCU Registry."""
    if sys.platform != "win32":
        return "dark"
    try:
        import winreg

        key_path = r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path) as key:
            val, _ = winreg.QueryValueEx(key, "AppsUseLightTheme")
            return "light" if int(val) == 1 else "dark"
    except (OSError, ValueError, ImportError) as exc:
        logger.debug("Could not read Windows AppsUseLightTheme: %s", exc)
        return "dark"


def detect_windows_accent() -> str:
    """Read Windows DWM accent color from HKCU Registry with Fluent blue fallback."""
    if sys.platform != "win32":
        return DEFAULT_ACCENT_HEX
    try:
        import winreg

        key_path = r"Software\Microsoft\Windows\DWM"
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path) as key:
            try:
                raw_abgr, _ = winreg.QueryValueEx(key, "AccentColor")
                val = int(raw_abgr) & 0xFFFFFFFF
                r = val & 0xFF
                g = (val >> 8) & 0xFF
                b = (val >> 16) & 0xFF
                return rgb_to_hex(r, g, b)
            except OSError:
                raw_argb, _ = winreg.QueryValueEx(key, "ColorizationColor")
                val = int(raw_argb) & 0xFFFFFFFF
                r = (val >> 16) & 0xFF
                g = (val >> 8) & 0xFF
                b = val & 0xFF
                return rgb_to_hex(r, g, b)
    except (OSError, ValueError, ImportError) as exc:
        logger.debug("Could not read Windows DWM accent color: %s", exc)
        return DEFAULT_ACCENT_HEX


def apply_windows_titlebar_theme(hwnd: int, is_dark: bool) -> None:
    """Sync Windows 10/11 native titlebar dark mode and Windows 11 rounded corners."""
    if sys.platform != "win32" or not hwnd:
        return
    try:
        import ctypes.wintypes as wt

        dwmapi = ctypes.WinDLL("dwmapi")
        dwm_set = dwmapi.DwmSetWindowAttribute
        dwm_set.argtypes = [wt.HWND, wt.DWORD, ctypes.c_void_p, wt.DWORD]
        dwm_set.restype = ctypes.c_long

        hwnd_arg = int(hwnd)
        val = ctypes.c_int(1 if is_dark else 0)
        res = dwm_set(hwnd_arg, 20, ctypes.byref(val), ctypes.sizeof(val))
        if res != 0:
            dwm_set(hwnd_arg, 19, ctypes.byref(val), ctypes.sizeof(val))
        # DWMWA_WINDOW_CORNER_PREFERENCE (33) -> DWMWCP_ROUND (2); ignored on Win10.
        corner = ctypes.c_int(2)
        dwm_set(hwnd_arg, 33, ctypes.byref(corner), ctypes.sizeof(corner))
    except (OSError, AttributeError, ctypes.ArgumentError, ValueError) as exc:
        logger.debug("DwmSetWindowAttribute unavailable: %s", exc)


# ---------------------------------------------------------------------------
# Semantic Palette Definition
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ThemePalette:
    """Complete semantic color token set for Fluent Dark and Fluent Light themes."""

    name: str
    accent_source: str

    # Neutral Fluent surfaces
    bg_window: str
    bg_rail: str
    bg_card: str
    bg_surface: str
    bg_surface_hover: str
    bg_surface_pressed: str
    bg_inset: str
    bg_table_alt: str
    bg_header: str

    # Borders & dividers
    border: str
    border_strong: str
    border_subtle: str

    # Typography
    text_primary: str
    text_secondary: str
    text_muted: str
    text_disabled: str

    # Derived accessible accent tokens
    accent: str
    accent_hover: str
    accent_pressed: str
    accent_fg: str
    accent_text: str
    accent_soft_bg: str
    accent_soft_border: str
    nav_hover_bg: str
    nav_active_bg: str
    selection_bg: str
    selection_fg: str
    focus_ring: str

    # Semantic status tokens
    success: str
    success_text: str
    success_bg: str
    success_border: str
    warning: str
    warning_text: str
    warning_bg: str
    warning_border: str
    danger: str
    danger_text: str
    danger_bg: str
    danger_border: str
    info_bg: str
    info_border: str

    # Data visualization & controls
    chart_cpu: str
    chart_ram: str
    chart_gpu: str
    chart_disk: str
    chart_upload: str
    chart_grid: str
    gauge_track: str
    donut_free: str
    console_text: str
    btn_disabled_bg: str
    btn_disabled_fg: str
    scroll_thumb: str
    scroll_thumb_hover: str
    scroll_track_hover: str

    def __getitem__(self, key: str) -> str:
        return getattr(self, key)

    def as_dict(self) -> dict[str, str]:
        return asdict(self)

    @property
    def is_dark(self) -> bool:
        return self.name == "dark"


_DARK_BASE: dict[str, str] = {
    "bg_window": "#202020",
    "bg_rail": "#272727",
    "bg_card": "#2c2c2c",
    "bg_surface": "#262626",
    "bg_surface_hover": "#323232",
    "bg_surface_pressed": "#232323",
    "bg_inset": "#1a1a1a",
    "bg_table_alt": "#282828",
    "bg_header": "#252525",
    "border": "#3a3a3a",
    "border_strong": "#4c4c4c",
    "border_subtle": "#333333",
    "text_primary": "#f3f3f3",
    "text_secondary": "#cccccc",
    "text_muted": "#b2b2b2",
    "text_disabled": "#767676",
    "success": "#6ccb5f",
    "success_text": "#78d96b",
    "success_bg": "#1d301e",
    "success_border": "#305732",
    "warning": "#f7c948",
    "warning_text": "#ffd966",
    "warning_bg": "#362c16",
    "warning_border": "#634f20",
    "danger": "#f2707e",
    "danger_text": "#ff99a4",
    "danger_bg": "#3b1d22",
    "danger_border": "#6e2e38",
    "info_bg": "#1d2c3a",
    "info_border": "#314d68",
    "chart_ram": "#c29ffa",
    "chart_gpu": "#f7c948",
    "chart_disk": "#6ccb5f",
    "chart_upload": "#c29ffa",
    "chart_grid": "#343434",
    "gauge_track": "#3d3d3d",
    "donut_free": "#3d3d3d",
    "console_text": "#9be392",
    "btn_disabled_bg": "#2b2b2b",
    "btn_disabled_fg": "#7a7a7a",
    "scroll_thumb": "#5c5c5c",
    "scroll_thumb_hover": "#7e7e7e",
    "scroll_track_hover": "#2b2b2b",
}

_LIGHT_BASE: dict[str, str] = {
    "bg_window": "#f3f3f3",
    "bg_rail": "#eaeaea",
    "bg_card": "#ffffff",
    "bg_surface": "#f9f9f9",
    "bg_surface_hover": "#efefef",
    "bg_surface_pressed": "#e5e5e5",
    "bg_inset": "#f5f5f5",
    "bg_table_alt": "#fafafa",
    "bg_header": "#f3f3f3",
    "border": "#e5e5e5",
    "border_strong": "#c9c9c9",
    "border_subtle": "#ededed",
    "text_primary": "#1a1a1a",
    "text_secondary": "#3f3f3f",
    "text_muted": "#5c5c5c",
    "text_disabled": "#9a9a9a",
    "success": "#0f7b0f",
    "success_text": "#0b6a0b",
    "success_bg": "#e7f6e7",
    "success_border": "#a6d6a6",
    "warning": "#9d5d00",
    "warning_text": "#7d4900",
    "warning_bg": "#fff4ce",
    "warning_border": "#e5c56b",
    "danger": "#c42b1c",
    "danger_text": "#a61d10",
    "danger_bg": "#fde7e9",
    "danger_border": "#ebb0b6",
    "info_bg": "#eaf3fb",
    "info_border": "#b5d2ee",
    "chart_ram": "#6b3fa0",
    "chart_gpu": "#9d5d00",
    "chart_disk": "#0f7b0f",
    "chart_upload": "#6b3fa0",
    "chart_grid": "#e2e2e2",
    "gauge_track": "#e0e0e0",
    "donut_free": "#e2e2e2",
    "console_text": "#0c5e2c",
    "btn_disabled_bg": "#ededed",
    "btn_disabled_fg": "#949494",
    "scroll_thumb": "#9e9e9e",
    "scroll_thumb_hover": "#737373",
    "scroll_track_hover": "#e4e4e4",
}


def _derive_accent_tokens(mode: str, accent_hex: str, base: dict[str, str]) -> dict[str, str]:
    """Derive WCAG-AA accessible accent fill, ink, hover, pressed, soft, and text shades."""
    src = normalize_hex(accent_hex)
    r, g, b = hex_to_rgb(src)
    h, lightness, s = colorsys.rgb_to_hls(r / 255.0, g / 255.0, b / 255.0)

    if mode == "dark":
        # Windows 11 Fluent Dark uses a luminous accent fill paired with dark ink.
        accent_fg = "#111111"
        target_start = max(lightness, 0.62)
        accent, l_btn = _solve_lightness_for_contrast(
            h, s, target_start, (accent_fg, base["bg_surface_hover"]), min_ratio=5.2, direction="lighter"
        )
        # Ensure hover and pressed remain >= 4.8:1 against dark ink while staying visually distinct.
        l_hover = min(0.92, l_btn + 0.05) if l_btn <= 0.85 else max(0.50, l_btn - 0.05)
        accent_hover, _ = _solve_lightness_for_contrast(
            h, s, l_hover, (accent_fg,), min_ratio=4.8, direction="lighter"
        )
        l_pressed = max(0.45, l_btn - 0.06)
        accent_pressed, _ = _solve_lightness_for_contrast(
            h, s, l_pressed, (accent_fg,), min_ratio=4.8, direction="lighter"
        )

        accent_soft_bg = blend_hex(accent, base["bg_card"], 0.14)
        accent_soft_border = blend_hex(accent, base["bg_card"], 0.42)
        nav_active_bg = blend_hex(accent, base["bg_rail"], 0.14)
        nav_hover_bg = blend_hex(base["text_primary"], base["bg_rail"], 0.06)
        selection_bg = blend_hex(accent, base["bg_card"], 0.20)
        selection_fg = (
            base["text_primary"]
            if contrast_ratio(base["text_primary"], selection_bg) >= contrast_ratio("#111111", selection_bg)
            else "#111111"
        )

        text_surfaces = (
            base["bg_card"],
            base["bg_surface"],
            base["bg_surface_hover"],
            base["bg_rail"],
            base["bg_window"],
            base["bg_inset"],
            accent_soft_bg,
            nav_active_bg,
            base["info_bg"],
            base["success_bg"],
            base["warning_bg"],
            base["danger_bg"],
        )
        accent_text, _ = _solve_lightness_for_contrast(
            h, s, max(l_btn, 0.68), text_surfaces, min_ratio=5.0, direction="lighter"
        )
    else:
        # Windows 11 Fluent Light uses a rich accent fill paired with crisp white ink.
        accent_fg = "#ffffff"
        accent, l_btn = _solve_lightness_for_contrast(
            h, s, min(lightness, 0.48), (accent_fg, base["bg_window"]), min_ratio=5.2, direction="darker"
        )
        if l_btn > 0.18:
            l_hover = max(0.08, l_btn - 0.05)
            l_pressed = max(0.05, l_btn - 0.09)
        else:
            l_hover = min(0.32, l_btn + 0.06)
            l_pressed = min(0.38, l_btn + 0.11)
        accent_hover, _ = _solve_lightness_for_contrast(
            h, s, l_hover, (accent_fg,), min_ratio=4.8, direction="darker"
        )
        accent_pressed, _ = _solve_lightness_for_contrast(
            h, s, l_pressed, (accent_fg,), min_ratio=4.8, direction="darker"
        )

        accent_soft_bg = blend_hex(accent, base["bg_card"], 0.10)
        accent_soft_border = blend_hex(accent, base["bg_card"], 0.36)
        nav_active_bg = blend_hex(accent, base["bg_rail"], 0.11)
        nav_hover_bg = blend_hex(base["text_primary"], base["bg_rail"], 0.05)
        selection_bg = blend_hex(accent, base["bg_card"], 0.14)
        selection_fg = base["text_primary"]

        text_surfaces = (
            base["bg_card"],
            base["bg_surface"],
            base["bg_surface_hover"],
            base["bg_rail"],
            base["bg_window"],
            base["bg_inset"],
            accent_soft_bg,
            nav_active_bg,
            base["info_bg"],
            base["success_bg"],
            base["warning_bg"],
            base["danger_bg"],
        )
        accent_text, _ = _solve_lightness_for_contrast(
            h, s, min(l_btn, 0.42), text_surfaces, min_ratio=5.0, direction="darker"
        )

    return {
        "accent": accent,
        "accent_hover": accent_hover,
        "accent_pressed": accent_pressed,
        "accent_fg": accent_fg,
        "accent_text": accent_text,
        "accent_soft_bg": accent_soft_bg,
        "accent_soft_border": accent_soft_border,
        "nav_hover_bg": nav_hover_bg,
        "nav_active_bg": nav_active_bg,
        "selection_bg": selection_bg,
        "selection_fg": selection_fg,
        "focus_ring": accent,
        "chart_cpu": accent_text,
    }


def build_palette(mode: str = "system", accent_hex: str | None = None) -> ThemePalette:
    """Build a complete WCAG-verified Fluent ThemePalette for 'dark', 'light', or 'system'."""
    norm_mode = (mode or "system").strip().lower()
    if norm_mode == "system":
        resolved = detect_windows_theme()
    elif norm_mode == "light":
        resolved = "light"
    else:
        resolved = "dark"

    raw_accent = normalize_hex(accent_hex) if accent_hex else detect_windows_accent()
    base = _LIGHT_BASE if resolved == "light" else _DARK_BASE
    derived = _derive_accent_tokens(resolved, raw_accent, base)
    return ThemePalette(
        name=resolved,
        accent_source=raw_accent,
        **base,
        **derived,
    )


__all__ = [
    "DEFAULT_ACCENT_HEX",
    "ThemePalette",
    "apply_windows_titlebar_theme",
    "blend_hex",
    "build_palette",
    "build_qss",
    "contrast_ratio",
    "detect_windows_accent",
    "detect_windows_theme",
    "hex_to_rgb",
    "normalize_hex",
    "relative_luminance",
    "rgb_to_hex",
]
