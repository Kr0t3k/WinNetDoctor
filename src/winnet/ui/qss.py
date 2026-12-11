"""Unified Fluent Design Qt Style Sheet (QSS) generator driven strictly by ThemePalette tokens."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .theme import ThemePalette


def build_qss(p: ThemePalette) -> str:
    """Generate the complete Fluent Design application QSS from semantic palette tokens."""
    return f"""
QMainWindow, QDialog, QWidget {{
    background-color: {p.bg_window};
    color: {p.text_primary};
    font-family: 'Segoe UI Variable Text', 'Segoe UI', sans-serif;
    font-size: 13px;
}}

QLabel {{
    background-color: transparent;
    border: none;
    color: {p.text_primary};
}}

#TransparentWrap {{
    background-color: transparent;
    border: none;
}}

QScrollArea, QScrollArea > QWidget > QWidget {{
    background-color: {p.bg_window};
    border: none;
}}

QScrollArea#CardScroll, QScrollArea#CardScroll > QWidget > QWidget {{
    background-color: {p.bg_card};
    border: none;
}}

QScrollBar {{
    background: transparent;
    border: none;
}}

QAbstractScrollArea::corner {{
    background: transparent;
    border: none;
}}

/* ---- Application Chrome ---- */

#NavRail {{
    background-color: {p.bg_rail};
    border-right: 1px solid {p.border};
}}

#CommandBar {{
    background-color: {p.bg_window};
    border-bottom: 1px solid {p.border};
}}

#StatusBarFrame {{
    background-color: {p.bg_rail};
    border-top: 1px solid {p.border};
}}

#ProgressStrip {{
    background-color: {p.bg_rail};
    border-bottom: 1px solid {p.border};
}}

/* ---- Cards & Surfaces ---- */

#Card, #HeroCard, #SettingsCard {{
    background-color: {p.bg_card};
    border: 1px solid {p.border};
    border-radius: 8px;
}}

#SubSurface, #KpiTile, #MetricBox {{
    background-color: {p.bg_surface};
    border: 1px solid {p.border};
    border-radius: 6px;
}}

#MetricBox[data-active="true"] {{
    background-color: {p.accent_soft_bg};
    border: 1px solid {p.accent};
}}

#InteractiveCard {{
    background-color: {p.bg_surface};
    border: 1px solid {p.border};
    border-radius: 8px;
    padding: 1px;
}}
#InteractiveCard:hover {{
    background-color: {p.bg_surface_hover};
    border: 1px solid {p.border_strong};
}}
#InteractiveCard:focus {{
    border: 2px solid {p.focus_ring};
    padding: 0px;
}}

#InsetPanel {{
    background-color: {p.bg_inset};
    border: 1px solid {p.border};
    border-radius: 6px;
}}

/* ---- Fluent InfoBar (Severity-driven) ---- */

#InfoBar {{
    background-color: {p.bg_surface};
    border: 1px solid {p.border};
    border-left: 4px solid {p.accent};
    border-radius: 6px;
}}
#InfoBar[data-severity="OK"] {{
    background-color: {p.success_bg};
    border: 1px solid {p.success_border};
    border-left: 4px solid {p.success};
}}
#InfoBar[data-severity="INFO"] {{
    background-color: {p.info_bg};
    border: 1px solid {p.info_border};
    border-left: 4px solid {p.accent};
}}
#InfoBar[data-severity="WARNING"] {{
    background-color: {p.warning_bg};
    border: 1px solid {p.warning_border};
    border-left: 4px solid {p.warning};
}}
#InfoBar[data-severity="CRITICAL"] {{
    background-color: {p.danger_bg};
    border: 1px solid {p.danger_border};
    border-left: 4px solid {p.danger};
}}

/* ---- Typography Roles ---- */

#PageTitle {{
    font-family: 'Segoe UI Variable Display', 'Segoe UI', sans-serif;
    font-size: 21px;
    font-weight: 600;
    color: {p.text_primary};
}}

#HeroHeadline {{
    font-family: 'Segoe UI Variable Display', 'Segoe UI', sans-serif;
    font-size: 20px;
    font-weight: 600;
    color: {p.text_primary};
}}

#SectionTitle, #CardTitle {{
    font-size: 14px;
    font-weight: 600;
    color: {p.text_primary};
}}

#SubTitle {{
    font-size: 13px;
    font-weight: 600;
    color: {p.text_primary};
}}

#BodyText {{
    font-size: 13px;
    color: {p.text_secondary};
}}

#MutedText {{
    font-size: 12px;
    color: {p.text_muted};
}}

#CaptionText {{
    font-size: 11.5px;
    color: {p.text_muted};
}}

#KpiLabel {{
    font-size: 11px;
    font-weight: 600;
    color: {p.text_muted};
}}

#KpiValue {{
    font-family: 'Segoe UI Variable Display', 'Segoe UI', sans-serif;
    font-size: 22px;
    font-weight: 700;
    color: {p.text_primary};
}}

#KpiValueLarge {{
    font-family: 'Segoe UI Variable Display', 'Segoe UI', sans-serif;
    font-size: 26px;
    font-weight: 700;
    color: {p.text_primary};
}}

#AccentText {{
    font-size: 12.5px;
    font-weight: 600;
    color: {p.accent_text};
}}

#MonoLabel {{
    font-family: 'Cascadia Mono', 'Consolas', monospace;
    font-size: 11.5px;
    color: {p.text_muted};
}}

#BrandTitle {{
    font-size: 14px;
    font-weight: 600;
    color: {p.text_primary};
}}

#BrandSub {{
    font-size: 11px;
    color: {p.text_muted};
}}

#Divider {{
    background-color: {p.border_subtle};
    max-height: 1px;
    min-height: 1px;
    border: none;
}}

#VDivider {{
    background-color: {p.border_subtle};
    max-width: 1px;
    min-width: 1px;
    border: none;
}}

/* ---- Semantic Badges & Pills ---- */

QLabel#Badge {{
    font-size: 11px;
    font-weight: 600;
    border-radius: 4px;
    padding: 2px 8px;
    background-color: {p.bg_surface_hover};
    color: {p.text_secondary};
    border: 1px solid {p.border};
}}
QLabel#Badge[data-variant="ok"] {{
    background-color: {p.success_bg};
    color: {p.success_text};
    border: 1px solid {p.success_border};
}}
QLabel#Badge[data-variant="warning"] {{
    background-color: {p.warning_bg};
    color: {p.warning_text};
    border: 1px solid {p.warning_border};
}}
QLabel#Badge[data-variant="danger"] {{
    background-color: {p.danger_bg};
    color: {p.danger_text};
    border: 1px solid {p.danger_border};
}}
QLabel#Badge[data-variant="info"] {{
    background-color: {p.info_bg};
    color: {p.accent_text};
    border: 1px solid {p.info_border};
}}
QLabel#Badge[data-variant="accent"] {{
    background-color: {p.accent_soft_bg};
    color: {p.accent_text};
    border: 1px solid {p.accent_soft_border};
}}

/* ---- Navigation Rail Items ---- */

QPushButton#NavBtn {{
    background-color: transparent;
    border: 1px solid transparent;
    border-radius: 6px;
    padding: 8px 12px 8px 14px;
    text-align: left;
    color: {p.text_secondary};
    font-size: 13px;
    font-weight: 500;
}}
QPushButton#NavBtn:hover {{
    background-color: {p.nav_hover_bg};
    color: {p.text_primary};
}}
QPushButton#NavBtn[active="true"] {{
    background-color: {p.nav_active_bg};
    color: {p.text_primary};
    font-weight: 600;
}}
QPushButton#NavBtn:focus {{
    border: 2px solid {p.focus_ring};
    padding: 7px 11px 7px 13px;
}}

/* ---- Buttons ---- */

QPushButton#PrimaryBtn {{
    background-color: {p.accent};
    color: {p.accent_fg};
    border: 1px solid transparent;
    border-radius: 6px;
    padding: 6px 14px;
    font-size: 13px;
    font-weight: 600;
}}
QPushButton#PrimaryBtn:hover {{
    background-color: {p.accent_hover};
}}
QPushButton#PrimaryBtn:pressed {{
    background-color: {p.accent_pressed};
}}
QPushButton#PrimaryBtn:disabled {{
    background-color: {p.btn_disabled_bg};
    color: {p.btn_disabled_fg};
}}
QPushButton#PrimaryBtn:focus {{
    border: 2px solid {p.text_primary};
    padding: 5px 13px;
}}

QPushButton#SecondaryBtn {{
    background-color: {p.bg_card};
    color: {p.text_primary};
    border: 1px solid {p.border_strong};
    border-radius: 6px;
    padding: 6px 12px;
    font-size: 13px;
    font-weight: 500;
}}
QPushButton#SecondaryBtn:hover {{
    background-color: {p.bg_surface_hover};
    border-color: {p.border_strong};
}}
QPushButton#SecondaryBtn:pressed {{
    background-color: {p.bg_surface_pressed};
}}
QPushButton#SecondaryBtn:disabled {{
    background-color: {p.btn_disabled_bg};
    color: {p.btn_disabled_fg};
    border-color: {p.border};
}}
QPushButton#SecondaryBtn:focus {{
    border: 2px solid {p.focus_ring};
    padding: 5px 11px;
}}
QPushButton#SecondaryBtn::menu-indicator {{
    image: none;
    width: 0px;
}}
QPushButton#SecondaryBtn[data-menu="true"] {{
    padding-right: 26px;
}}
QPushButton#SecondaryBtn[data-menu="true"]:focus {{
    padding: 5px 25px 5px 11px;
}}

QPushButton#ToggleBtn {{
    background-color: {p.bg_card};
    color: {p.text_secondary};
    border: 1px solid {p.border_strong};
    border-radius: 6px;
    padding: 6px 12px;
    font-size: 13px;
    font-weight: 500;
}}
QPushButton#ToggleBtn:hover {{
    background-color: {p.bg_surface_hover};
    color: {p.text_primary};
}}
QPushButton#ToggleBtn:checked {{
    background-color: {p.accent_soft_bg};
    color: {p.accent_text};
    border: 1px solid {p.accent};
    font-weight: 600;
}}
QPushButton#ToggleBtn:focus {{
    border: 2px solid {p.focus_ring};
    padding: 5px 11px;
}}

QPushButton#SoftAccentBtn {{
    background-color: {p.accent_soft_bg};
    color: {p.accent_text};
    border: 1px solid {p.accent_soft_border};
    border-radius: 6px;
    padding: 6px 12px;
    font-size: 12.5px;
    font-weight: 600;
}}
QPushButton#SoftAccentBtn:hover {{
    background-color: {p.accent};
    color: {p.accent_fg};
    border-color: {p.accent};
}}
QPushButton#SoftAccentBtn:disabled {{
    background-color: {p.btn_disabled_bg};
    color: {p.btn_disabled_fg};
    border-color: {p.border};
}}
QPushButton#SoftAccentBtn:focus {{
    border: 2px solid {p.focus_ring};
    padding: 5px 11px;
}}

QPushButton#GhostBtn {{
    background-color: transparent;
    color: {p.text_secondary};
    border: 1px solid transparent;
    border-radius: 6px;
    padding: 4px 8px;
    font-size: 12px;
    font-weight: 500;
}}
QPushButton#GhostBtn:hover {{
    background-color: {p.bg_surface_hover};
    color: {p.text_primary};
}}
QPushButton#GhostBtn:focus {{
    border: 2px solid {p.focus_ring};
    padding: 3px 7px;
}}

QPushButton#IconBtn {{
    background-color: transparent;
    color: {p.text_secondary};
    border: 1px solid transparent;
    border-radius: 6px;
    padding: 4px;
}}
QPushButton#IconBtn:hover {{
    background-color: {p.bg_surface_hover};
    border-color: {p.border};
}}
QPushButton#IconBtn:disabled {{
    color: {p.btn_disabled_fg};
}}
QPushButton#IconBtn:focus {{
    border: 2px solid {p.focus_ring};
    padding: 3px;
}}

QPushButton#ChipBtn, QPushButton#FilterChip {{
    background-color: {p.bg_surface};
    color: {p.text_secondary};
    border: 1px solid {p.border};
    border-radius: 6px;
    padding: 4px 10px;
    font-size: 12px;
    font-weight: 500;
}}
QPushButton#ChipBtn:hover, QPushButton#FilterChip:hover {{
    background-color: {p.bg_surface_hover};
    color: {p.text_primary};
}}
QPushButton#ChipBtn[active="true"], QPushButton#ChipBtn:checked,
QPushButton#FilterChip[active="true"], QPushButton#FilterChip:checked {{
    background-color: {p.accent_soft_bg};
    color: {p.accent_text};
    border: 1px solid {p.accent};
    font-weight: 600;
}}
QPushButton#ChipBtn:focus, QPushButton#FilterChip:focus {{
    border: 2px solid {p.focus_ring};
    padding: 3px 9px;
}}

QPushButton#LinkBtn {{
    background-color: transparent;
    color: {p.accent_text};
    border: 1px solid transparent;
    border-radius: 4px;
    padding: 2px 4px;
    font-size: 11.5px;
    font-weight: 600;
}}
QPushButton#LinkBtn:hover {{
    text-decoration: underline;
}}
QPushButton#LinkBtn:focus {{
    border: 1px solid {p.focus_ring};
    border-radius: 4px;
}}

/* ---- Inputs, Menus, Tables & Editors ---- */

QLineEdit {{
    background-color: {p.bg_inset};
    color: {p.text_primary};
    border: 1px solid {p.border_strong};
    border-bottom: 2px solid {p.border_strong};
    border-radius: 6px;
    padding: 6px 10px;
    font-size: 13px;
    selection-background-color: {p.selection_bg};
    selection-color: {p.selection_fg};
}}
QLineEdit:focus {{
    border: 1px solid {p.border_strong};
    border-bottom: 2px solid {p.accent};
}}
QLineEdit#SearchInput, QLineEdit#SearchInput:focus {{
    background-color: transparent;
    border: none;
    padding: 4px 4px;
}}

QMenu {{
    background-color: {p.bg_card};
    color: {p.text_primary};
    border: 1px solid {p.border_strong};
    border-radius: 8px;
    padding: 4px;
}}
QMenu::item {{
    padding: 7px 14px;
    border-radius: 5px;
    background-color: transparent;
}}
QMenu::item:selected {{
    background-color: {p.bg_surface_hover};
    color: {p.text_primary};
}}
QMenu::separator {{
    height: 1px;
    background-color: {p.border_subtle};
    margin: 4px 8px;
}}

QTableWidget {{
    background-color: {p.bg_card};
    alternate-background-color: {p.bg_table_alt};
    border: 1px solid {p.border};
    border-radius: 6px;
    gridline-color: {p.border_subtle};
    color: {p.text_primary};
    selection-background-color: {p.selection_bg};
    selection-color: {p.selection_fg};
}}
QTableWidget:focus {{
    border: 1px solid {p.focus_ring};
}}
QHeaderView::section {{
    background-color: {p.bg_header};
    color: {p.text_muted};
    padding: 7px 10px;
    border: none;
    border-bottom: 1px solid {p.border};
    font-size: 11px;
    font-weight: 600;
    text-transform: uppercase;
}}
QTableWidget::item {{
    padding: 6px 8px;
    border-bottom: 1px solid {p.border_subtle};
}}
QTableWidget::item:selected {{
    background-color: {p.selection_bg};
    color: {p.selection_fg};
}}

QPlainTextEdit {{
    background-color: {p.bg_inset};
    border: 1px solid {p.border};
    border-radius: 6px;
    color: {p.text_primary};
    font-family: 'Cascadia Mono', 'Consolas', monospace;
    font-size: 12px;
    padding: 10px;
    selection-background-color: {p.selection_bg};
    selection-color: {p.selection_fg};
}}
QPlainTextEdit:focus {{
    border: 1px solid {p.focus_ring};
}}
QPlainTextEdit#ConsoleBox {{
    color: {p.console_text};
}}

QProgressBar {{
    background-color: {p.gauge_track};
    border: none;
    border-radius: 3px;
    height: 5px;
}}
QProgressBar::chunk {{
    background-color: {p.accent};
    border-radius: 3px;
}}

QSplitter::handle {{
    background-color: {p.border_subtle};
    width: 1px;
    height: 1px;
}}
QSplitter::handle:hover {{
    background-color: {p.accent};
}}

QToolTip {{
    background-color: {p.bg_card};
    color: {p.text_primary};
    border: 1px solid {p.border_strong};
    border-radius: 6px;
    padding: 5px 9px;
    font-size: 12px;
}}
"""
