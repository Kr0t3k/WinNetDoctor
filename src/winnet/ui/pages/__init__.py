"""Six Fluent pages of WinNet Doctor."""

from .events import EventsPage
from .fixes import FixesPage
from .hardware import HardwarePage
from .network import NetworkPage
from .overview import OverviewPage
from .settings import SettingsPage

__all__ = [
    "EventsPage",
    "FixesPage",
    "HardwarePage",
    "NetworkPage",
    "OverviewPage",
    "SettingsPage",
]
