"""Live RAM utilization reader via Win32 GlobalMemoryStatusEx."""

from __future__ import annotations

import ctypes
import logging

from ._win32 import MEMORYSTATUSEX, WIN32_ERRORS, get_kernel32

logger = logging.getLogger(__name__)


def read_memory_sample() -> tuple[float, float, float]:
    """Return (ram_pct, ram_used_gb, ram_total_gb)."""
    k32 = get_kernel32()
    if k32 is None:
        return 0.0, 0.0, 0.0
    try:
        ms = MEMORYSTATUSEX()
        ms.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
        if k32.GlobalMemoryStatusEx(ctypes.byref(ms)):
            ram_total_gb = round(ms.ullTotalPhys / (1024**3), 1)
            ram_used_gb = round((ms.ullTotalPhys - ms.ullAvailPhys) / (1024**3), 1)
            ram_pct = round(((ms.ullTotalPhys - ms.ullAvailPhys) / max(1, ms.ullTotalPhys)) * 100.0, 1)
            return ram_pct, ram_used_gb, ram_total_gb
    except WIN32_ERRORS as exc:
        logger.debug("GlobalMemoryStatusEx failed: %s", exc)
    return 0.0, 0.0, 0.0
