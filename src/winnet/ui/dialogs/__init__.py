"""Modal Fluent detail dialogs for Hardware, RAM modules, Physical Disks, and scan warnings."""

from .disk_dialog import DiskHealthDialog
from .hardware_dialogs import (
    HardwareDetailsDialog,
    RamDetailsDialog,
    ScanWarningsDialog,
    open_cpu_dialog,
    open_gpu_dialog,
    open_mobo_dialog,
    open_os_dialog,
    open_power_dialog,
    open_ram_dialog,
)

__all__ = [
    "DiskHealthDialog",
    "HardwareDetailsDialog",
    "RamDetailsDialog",
    "ScanWarningsDialog",
    "open_cpu_dialog",
    "open_gpu_dialog",
    "open_mobo_dialog",
    "open_os_dialog",
    "open_power_dialog",
    "open_ram_dialog",
]
