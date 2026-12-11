"""Thin live telemetry facade composing modular Win32 sensors."""

from __future__ import annotations

from typing import Any

from .models import LiveSample
from .sensors import (
    CpuLoadSensor,
    DiskMonitor,
    LiveCpuTempSensor,
    LiveGpuSensor,
    discover_physical_disks_fast,
    get_fixed_drive_letters,
    read_memory_sample,
)

__all__ = [
    "LiveResourceMonitor",
    "discover_physical_disks_fast",
    "get_fixed_drive_letters",
]


class LiveResourceMonitor:
    """Samples live Windows CPU, RAM, GPU, and per-disk I/O metrics via modular Win32 sensors."""

    def __init__(self) -> None:
        self._cpu_load = CpuLoadSensor()
        self._disk_monitor = DiskMonitor()
        self.disks_meta: list[dict[str, Any]] = self._disk_monitor.disks_meta
        self._tick_count = 0
        self._cpu_temp_sensor = LiveCpuTempSensor()
        self._gpu_sensor = LiveGpuSensor()

    def reload_cpu_sensor(self) -> None:
        """Re-initialize the CPU temperature sensor (e.g. immediately after installing PawnIO)."""
        self._cpu_temp_sensor.close()
        self._cpu_temp_sensor = LiveCpuTempSensor()

    def refresh_disk_space(self) -> None:
        """Refresh cached free/total gigabytes for every discovered physical disk."""
        self._disk_monitor.refresh_disk_space()

    def close(self) -> None:
        """Release all native PDH, GPU, and PawnIO handles."""
        self._cpu_temp_sensor.close()
        self._gpu_sensor.close()

    def sample(self) -> LiveSample:
        """Collect one live telemetry tick for CPU, RAM, GPU, and physical disks."""
        self._tick_count += 1
        if self._tick_count % 5 == 0:
            self._disk_monitor.refresh_disk_space()
        if self._tick_count % 3 == 0:
            self._disk_monitor.refresh_disk_temps()

        cpu_pct = self._cpu_load.sample()
        ram_pct, ram_used_gb, ram_total_gb = read_memory_sample()
        disks_out = self._disk_monitor.sample()
        cpu_temp_c, cpu_temp_source, cpu_temp_status = self._cpu_temp_sensor.sample()
        gpu_sample = self._gpu_sensor.sample()

        return {
            "cpu_pct": cpu_pct,
            "cpu_temp_c": cpu_temp_c,
            "cpu_temp_source": cpu_temp_source,
            "cpu_temp_status": cpu_temp_status,
            "ram_pct": ram_pct,
            "ram_used_gb": ram_used_gb,
            "ram_total_gb": ram_total_gb,
            "gpu": gpu_sample,
            "disks": disks_out,
        }
