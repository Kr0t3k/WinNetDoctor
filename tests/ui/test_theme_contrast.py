"""WCAG 2.1 AA contrast verification across Fluent Light/Dark themes and extreme accent colors."""

from __future__ import annotations

from pathlib import Path

import pytest

from winnet.ui.settings import AppSettings, load_settings, save_settings
from winnet.ui.theme import (
    DEFAULT_ACCENT_HEX,
    build_palette,
    build_qss,
    contrast_ratio,
    normalize_hex,
)

EXTREME_ACCENTS = [
    DEFAULT_ACCENT_HEX,  # Windows 11 Fluent blue
    "#ffff00",           # Pure bright yellow
    "#001133",           # Very dark navy
    "#ff00aa",           # Neon pink
    "#4c4a48",           # Windows Graphite neutral grey
    "#000000",           # Pure black
    "#ffffff",           # Pure white
    "#00ff88",           # Neon mint
    "#d13438",           # Crimson red
]


@pytest.mark.parametrize("mode", ["dark", "light"])
@pytest.mark.parametrize("accent", EXTREME_ACCENTS)
def test_wcag_aa_contrast_all_pairs(mode: str, accent: str) -> None:
    """Every text-on-surface, button, badge, and derived accent pair must meet WCAG 2.1 AA (>= 4.5:1)."""
    p = build_palette(mode, accent_hex=accent)
    assert p.name == mode

    pairs: list[tuple[str, str, str]] = [
        # Primary, secondary, and muted body typography across surfaces
        ("text_primary on bg_window", p.text_primary, p.bg_window),
        ("text_primary on bg_rail", p.text_primary, p.bg_rail),
        ("text_primary on bg_card", p.text_primary, p.bg_card),
        ("text_primary on bg_surface", p.text_primary, p.bg_surface),
        ("text_primary on bg_surface_hover", p.text_primary, p.bg_surface_hover),
        ("text_primary on bg_inset", p.text_primary, p.bg_inset),
        ("text_secondary on bg_window", p.text_secondary, p.bg_window),
        ("text_secondary on bg_rail", p.text_secondary, p.bg_rail),
        ("text_secondary on bg_card", p.text_secondary, p.bg_card),
        ("text_secondary on bg_surface", p.text_secondary, p.bg_surface),
        ("text_muted on bg_window", p.text_muted, p.bg_window),
        ("text_muted on bg_rail", p.text_muted, p.bg_rail),
        ("text_muted on bg_card", p.text_muted, p.bg_card),
        ("text_muted on bg_surface", p.text_muted, p.bg_surface),
        ("text_muted on bg_header", p.text_muted, p.bg_header),
        # Primary accent button states
        ("accent_fg on accent", p.accent_fg, p.accent),
        ("accent_fg on accent_hover", p.accent_fg, p.accent_hover),
        ("accent_fg on accent_pressed", p.accent_fg, p.accent_pressed),
        # Derived accent text across all containers and tinted pills
        ("accent_text on bg_window", p.accent_text, p.bg_window),
        ("accent_text on bg_rail", p.accent_text, p.bg_rail),
        ("accent_text on bg_card", p.accent_text, p.bg_card),
        ("accent_text on bg_surface", p.accent_text, p.bg_surface),
        ("accent_text on bg_surface_hover", p.accent_text, p.bg_surface_hover),
        ("accent_text on bg_inset", p.accent_text, p.bg_inset),
        ("accent_text on accent_soft_bg", p.accent_text, p.accent_soft_bg),
        ("accent_text on nav_active_bg", p.accent_text, p.nav_active_bg),
        ("accent_text on info_bg", p.accent_text, p.info_bg),
        ("accent_text on success_bg", p.accent_text, p.success_bg),
        ("accent_text on warning_bg", p.accent_text, p.warning_bg),
        ("accent_text on danger_bg", p.accent_text, p.danger_bg),
        # Navigation active & selection readability
        ("text_primary on nav_active_bg", p.text_primary, p.nav_active_bg),
        ("selection_fg on selection_bg", p.selection_fg, p.selection_bg),
        # Semantic status badges & InfoBars
        ("success_text on bg_card", p.success_text, p.bg_card),
        ("success_text on success_bg", p.success_text, p.success_bg),
        ("warning_text on bg_card", p.warning_text, p.bg_card),
        ("warning_text on warning_bg", p.warning_text, p.warning_bg),
        ("danger_text on bg_card", p.danger_text, p.bg_card),
        ("danger_text on danger_bg", p.danger_text, p.danger_bg),
        # Console readability
        ("console_text on bg_inset", p.console_text, p.bg_inset),
    ]

    for label, fg, bg in pairs:
        ratio = contrast_ratio(fg, bg)
        assert ratio >= 4.5, (
            f"[{mode} / accent={accent}] {label} ({fg} on {bg}) contrast={ratio:.2f}:1 < 4.5:1"
        )


def test_dark_and_light_surfaces_are_neutral_grey() -> None:
    """Ensure the Fluent surfaces use neutral grey tones rather than blue-tinted navy."""
    dark = build_palette("dark", accent_hex=DEFAULT_ACCENT_HEX)
    light = build_palette("light", accent_hex=DEFAULT_ACCENT_HEX)
    assert dark.bg_window == "#202020"
    assert dark.bg_rail == "#272727"
    assert dark.bg_card == "#2c2c2c"
    assert light.bg_window == "#f3f3f3"
    assert light.bg_rail == "#eaeaea"
    assert light.bg_card == "#ffffff"


def test_build_qss_contains_focus_and_tokens() -> None:
    p = build_palette("dark", accent_hex="#0067c0")
    qss = build_qss(p)
    assert p.bg_window in qss
    assert p.accent in qss
    assert ":focus" in qss
    assert "Segoe UI Variable Text" in qss


def test_normalize_hex_fallback() -> None:
    assert normalize_hex("0067C0") == "#0067c0"
    assert normalize_hex("not-a-color") == DEFAULT_ACCENT_HEX


def test_settings_roundtrip_and_invalid_file(tmp_path: Path) -> None:
    cfg = tmp_path / "settings.json"
    # Missing file returns safe defaults (speed test opt-in OFF by default).
    default_s = load_settings(cfg)
    assert default_s.theme == "system"
    assert default_s.privacy_mode is False
    assert default_s.include_speedtest_in_scan is False
    assert default_s.external_lookups is True
    assert default_s.respect_animations is True

    updated = AppSettings(
        theme="light",
        privacy_mode=True,
        include_speedtest_in_scan=True,
        external_lookups=False,
        respect_animations=False,
    )
    assert save_settings(updated, cfg) is True
    loaded = load_settings(cfg)
    assert loaded == updated

    # Corrupted JSON falls back gracefully without raising.
    cfg.write_text("{corrupt json", encoding="utf-8")
    recovered = load_settings(cfg)
    assert recovered == AppSettings()
