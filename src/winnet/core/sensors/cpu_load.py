"""Live CPU load percentage sampler via Win32 GetSystemTimes."""

from __future__ import annotations

import ctypes
import logging

from ._win32 import FILETIME, WIN32_ERRORS, get_kernel32

logger = logging.getLogger(__name__)


class CpuLoadSensor:
    """Computes total system CPU utilization between consecutive ticks."""

    def __init__(self) -> None:
        self._prev_idle, self._prev_kernel, self._prev_user = self._read_cpu_times()
        self._initialized = True

    @staticmethod
    def _ft_to_int(ft: FILETIME) -> int:
        return (ft.dwHighDateTime << 32) | ft.dwLowDateTime

    def _read_cpu_times(self) -> tuple[int, int, int]:
        k32 = get_kernel32()
        if k32 is None:
            return 0, 0, 0
        idle, kernel, user = FILETIME(), FILETIME(), FILETIME()
        try:
            if k32.GetSystemTimes(ctypes.byref(idle), ctypes.byref(kernel), ctypes.byref(user)):
                return self._ft_to_int(idle), self._ft_to_int(kernel), self._ft_to_int(user)
        except WIN32_ERRORS as exc:
            logger.debug("GetSystemTimes failed: %s", exc)
        return 0, 0, 0

    def sample(self) -> float:
        """Return total CPU utilization percentage (0.0-100.0)."""
        idle, kernel, user = self._read_cpu_times()
        cpu_pct = 0.0
        if self._initialized:
            d_idle = idle - self._prev_idle
            d_kernel = kernel - self._prev_kernel
            d_user = user - self._prev_user
            total = d_kernel + d_user
            if total > 0:
                cpu_pct = max(0.0, min(100.0, round(((total - d_idle) / total) * 100.0, 1)))
        self._prev_idle, self._prev_kernel, self._prev_user = idle, kernel, user
        self._initialized = True
        return cpu_pct
