"""NVIDIA NVML GPU temperature and utilization backend (trusted absolute paths only)."""

from __future__ import annotations

import ctypes
import logging
import os
import sys
from typing import Any

from ._win32 import LOAD_LIBRARY_SEARCH_DLL_LOAD_DIR, LOAD_LIBRARY_SEARCH_SYSTEM32, WIN32_ERRORS

logger = logging.getLogger(__name__)


class _NVMLUtilization(ctypes.Structure):
    _fields_ = [("gpu", ctypes.c_uint), ("memory", ctypes.c_uint)]


def _configure_nvml(nvml: Any) -> None:
    nvml.nvmlInit_v2.argtypes = []
    nvml.nvmlInit_v2.restype = ctypes.c_int

    nvml.nvmlDeviceGetHandleByIndex_v2.argtypes = [ctypes.c_uint, ctypes.POINTER(ctypes.c_void_p)]
    nvml.nvmlDeviceGetHandleByIndex_v2.restype = ctypes.c_int

    if hasattr(nvml, "nvmlDeviceGetName"):
        nvml.nvmlDeviceGetName.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_uint]
        nvml.nvmlDeviceGetName.restype = ctypes.c_int

    nvml.nvmlDeviceGetTemperature.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.POINTER(ctypes.c_uint)]
    nvml.nvmlDeviceGetTemperature.restype = ctypes.c_int

    nvml.nvmlDeviceGetUtilizationRates.argtypes = [ctypes.c_void_p, ctypes.POINTER(_NVMLUtilization)]
    nvml.nvmlDeviceGetUtilizationRates.restype = ctypes.c_int

    nvml.nvmlShutdown.argtypes = []
    nvml.nvmlShutdown.restype = ctypes.c_int


class NvidiaNvmlBackend:
    """NVIDIA NVML telemetry backend loaded strictly from System32 or NVSMI."""

    def __init__(self, sys_root: str | None = None, program_files: str | None = None) -> None:
        self._nvml: Any = None
        self._handle = ctypes.c_void_p()
        self._ok = False
        self._device_name: str | None = None
        if sys.platform != "win32":
            return

        root = sys_root if sys_root is not None else os.environ.get("SYSTEMROOT", r"C:\Windows")
        pf = program_files if program_files is not None else os.environ.get("PROGRAMFILES", r"C:\Program Files")
        candidates: list[tuple[str, int]] = []
        sys32_nvml = os.path.join(root, "System32", "nvml.dll")
        if os.path.isfile(sys32_nvml):
            candidates.append((sys32_nvml, LOAD_LIBRARY_SEARCH_SYSTEM32))
        nvml_nvsmi = os.path.join(pf, "NVIDIA Corporation", "NVSMI", "nvml.dll")
        if os.path.isfile(nvml_nvsmi):
            candidates.append((nvml_nvsmi, LOAD_LIBRARY_SEARCH_DLL_LOAD_DIR | LOAD_LIBRARY_SEARCH_SYSTEM32))

        for cand, winmode in candidates:
            inited = False
            nvml: Any = None
            try:
                nvml = ctypes.CDLL(cand, winmode=winmode)
                _configure_nvml(nvml)
                if nvml.nvmlInit_v2() == 0:
                    inited = True
                    if nvml.nvmlDeviceGetHandleByIndex_v2(0, ctypes.byref(self._handle)) == 0:
                        self._nvml = nvml
                        self._ok = True
                        if hasattr(nvml, "nvmlDeviceGetName"):
                            name_buf = ctypes.create_string_buffer(96)
                            if nvml.nvmlDeviceGetName(self._handle, name_buf, 96) == 0:
                                nm = name_buf.value.decode("utf-8", errors="ignore").strip()
                                if nm:
                                    self._device_name = nm
                        break
            except WIN32_ERRORS as exc:
                logger.debug("NVML probe skipped for %s: %s", cand, exc)
            finally:
                if inited and not self._ok and nvml is not None:
                    try:
                        nvml.nvmlShutdown()
                    except WIN32_ERRORS as exc:
                        logger.debug("nvmlShutdown cleanup after failed init failed: %s", exc)
                    self._handle = ctypes.c_void_p()

    @property
    def active(self) -> bool:
        return self._ok

    @property
    def device_name(self) -> str | None:
        return self._device_name

    def sample(self, *, need_util: bool) -> tuple[float | None, float | None]:
        if not self._ok or not self._nvml:
            return None, None
        temp_c: float | None = None
        util_pct: float | None = None
        try:
            t_val = ctypes.c_uint(0)
            if self._nvml.nvmlDeviceGetTemperature(self._handle, 0, ctypes.byref(t_val)) == 0:
                temp_c = float(t_val.value)
            if need_util:
                u = _NVMLUtilization()
                if self._nvml.nvmlDeviceGetUtilizationRates(self._handle, ctypes.byref(u)) == 0:
                    util_pct = float(max(0, min(100, u.gpu)))
        except WIN32_ERRORS as exc:
            logger.debug("NVML sample failed: %s", exc)
        return temp_c, util_pct

    def close(self) -> None:
        if self._ok and self._nvml:
            try:
                self._nvml.nvmlShutdown()
            except WIN32_ERRORS as exc:
                logger.debug("nvmlShutdown failed: %s", exc)
            self._ok = False
            self._handle = ctypes.c_void_p()
