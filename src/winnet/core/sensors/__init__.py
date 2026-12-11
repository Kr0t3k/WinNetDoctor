"""Modular Win32 live hardware telemetry sensors (CPU, RAM, disks, GPU, thermal)."""

from .cpu_load import CpuLoadSensor
from .cpu_temp import LiveCpuTempSensor
from .cpu_temp_acpi import AcpiThermalZoneSource, parse_pdh_thermal_samples
from .cpu_temp_coretemp import CORETEMP_MIN_BYTES, CoreTempSource, parse_coretemp_buffer
from .cpu_temp_hwinfo import (
    HWINFO_HEADER_FMT,
    HWINFO_HEADER_SIZE,
    HWINFO_SIGNATURE,
    HwInfoSource,
    parse_hwinfo_buffer,
)
from .cpu_temp_pawnio import PawnIoCpuTempSource, parse_amd_smn_tctl, parse_intel_msr_temp
from .disks import DiskMonitor, discover_physical_disks_fast, get_fixed_drive_letters
from .gpu import LiveGpuSensor
from .gpu_amd import AmdAdlBackend
from .gpu_intel import IntelIgclBackend
from .gpu_nvidia import NvidiaNvmlBackend
from .gpu_pdh import PdhGpuUtilSensor, aggregate_pdh_gpu_util, get_primary_gpu_name_fast
from .memory import read_memory_sample
from .protocol import GpuVendorBackend, TemperatureSource

__all__ = [
    "CORETEMP_MIN_BYTES",
    "HWINFO_HEADER_FMT",
    "HWINFO_HEADER_SIZE",
    "HWINFO_SIGNATURE",
    "AcpiThermalZoneSource",
    "AmdAdlBackend",
    "CoreTempSource",
    "CpuLoadSensor",
    "DiskMonitor",
    "GpuVendorBackend",
    "HwInfoSource",
    "IntelIgclBackend",
    "LiveCpuTempSensor",
    "LiveGpuSensor",
    "NvidiaNvmlBackend",
    "PawnIoCpuTempSource",
    "PdhGpuUtilSensor",
    "TemperatureSource",
    "aggregate_pdh_gpu_util",
    "discover_physical_disks_fast",
    "get_fixed_drive_letters",
    "get_primary_gpu_name_fast",
    "parse_amd_smn_tctl",
    "parse_coretemp_buffer",
    "parse_hwinfo_buffer",
    "parse_intel_msr_temp",
    "parse_pdh_thermal_samples",
    "read_memory_sample",
]
