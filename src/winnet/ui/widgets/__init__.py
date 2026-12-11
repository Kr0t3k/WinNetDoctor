"""Reusable Fluent widgets for WinNet Doctor."""

from .common import (
    BadgeLabel,
    FluentToggleSwitch,
    InfoBar,
    InteractiveCard,
    KpiTile,
    fit_table_no_scroll,
    format_bytes_mb,
    format_cpu_time,
    format_ram_mb,
    format_uptime,
    install_row_hover_cursor,
    make_card,
    make_divider,
    make_table,
    repolish,
    status_table_item,
    wrap_scroll,
)
from .health_ring import HealthRingWidget
from .network_visuals import DnsBenchmarkWidget, RouteTimelineWidget, SignalBarsWidget
from .scroll import FluentScrollBar, SmoothScrollBehavior, animations_allowed, attach_fluent_scrolling
from .sparkline import LiveSparklineWidget, TelemetryCard
from .speedometer import SpeedometerWidget, mbps_to_fraction
from .storage_donut import StorageDonutWidget

__all__ = [
    "BadgeLabel",
    "DnsBenchmarkWidget",
    "FluentScrollBar",
    "FluentToggleSwitch",
    "HealthRingWidget",
    "InfoBar",
    "InteractiveCard",
    "KpiTile",
    "LiveSparklineWidget",
    "RouteTimelineWidget",
    "SignalBarsWidget",
    "SmoothScrollBehavior",
    "SpeedometerWidget",
    "StorageDonutWidget",
    "TelemetryCard",
    "animations_allowed",
    "attach_fluent_scrolling",
    "fit_table_no_scroll",
    "format_bytes_mb",
    "format_cpu_time",
    "format_ram_mb",
    "format_uptime",
    "install_row_hover_cursor",
    "make_card",
    "make_divider",
    "make_table",
    "mbps_to_fraction",
    "repolish",
    "status_table_item",
    "wrap_scroll",
]
