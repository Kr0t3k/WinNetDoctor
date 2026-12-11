"""PawnIO Microsoft-signed kernel driver CPU die temperature source (Intel MSR / AMD SMN)."""

from __future__ import annotations

import ctypes
import logging
import os
import sys
from pathlib import Path
from typing import Any

from ...paths import resource_path
from ._win32 import WIN32_ERRORS, get_kernel32

logger = logging.getLogger(__name__)

_HRESULT_ACCESS_DENIED = -2147024891  # 0x80070005 as signed 32-bit long
_MSR_IA32_THERM_STATUS = 0x0000019C
_MSR_IA32_TEMPERATURE_TARGET = 0x000001A2
_MSR_IA32_PACKAGE_THERM_STATUS = 0x000001B1
_AMD_SMN_THM_TCON_CUR_TMP = 0x00059800


def parse_intel_msr_temp(tj_raw: int | None, status_raw: int) -> float | None:
    """Compute Intel CPU die temperature (C) from MSR_IA32_TEMPERATURE_TARGET & thermal status MSR."""
    if not ((status_raw >> 31) & 1):
        return None
    tj_max = ((tj_raw >> 16) & 0xFF) if tj_raw is not None else 0
    if not (50 <= tj_max <= 130):
        tj_max = 100
    digital_readout = (status_raw >> 16) & 0x7F
    temp_c = float(tj_max - digital_readout)
    return round(temp_c, 1) if 5.0 <= temp_c <= 125.0 else None


def parse_amd_smn_tctl(raw_val: int) -> float | None:
    """Compute AMD Family 17h/19h/1Ah Tctl temperature (C) from SMN 0x00059800."""
    val = raw_val & 0xFFFFFFFF
    tctl = ((val >> 21) & 0x7FF) * 0.125
    if (val >> 19) & 1:  # CUR_TEMP_RANGE_SEL: -49 C offset
        tctl -= 49.0
    return round(tctl, 1) if 5.0 <= tctl <= 125.0 else None


def _configure_pawnio(dll: Any) -> None:
    dll.pawnio_open.argtypes = [ctypes.POINTER(ctypes.c_void_p)]
    dll.pawnio_open.restype = ctypes.c_long

    dll.pawnio_close.argtypes = [ctypes.c_void_p]
    dll.pawnio_close.restype = ctypes.c_long

    dll.pawnio_load.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t]
    dll.pawnio_load.restype = ctypes.c_long

    dll.pawnio_execute.argtypes = [
        ctypes.c_void_p,
        ctypes.c_char_p,
        ctypes.POINTER(ctypes.c_uint64),
        ctypes.c_size_t,
        ctypes.POINTER(ctypes.c_uint64),
        ctypes.c_size_t,
        ctypes.POINTER(ctypes.c_size_t),
    ]
    dll.pawnio_execute.restype = ctypes.c_long


class PawnIoCpuTempSource:
    """
    Standalone direct CPU die temperature reader using the Microsoft-signed PawnIO driver
    (C:\\Program Files\\PawnIO\\PawnIOLib.dll) and signed LGPL-2.1 modules (IntelMSR / AMDFamily17).
    Implements the TemperatureSource protocol.
    """

    def __init__(self) -> None:
        self._dll: Any = None
        self._handle = ctypes.c_void_p()
        self._mode: str = ""  # "intel" | "amd"
        self._tj_max_raw: int | None = None
        self.status: str = "driver_missing"  # "ok" | "needs_admin" | "driver_missing" | "unsupported"
        if sys.platform != "win32":
            self.status = "unsupported"
            return
        self._init_pawnio()

    @property
    def name(self) -> str:
        if self._mode == "intel":
            return "PawnIO Direct MSR"
        if self._mode == "amd":
            return "PawnIO AMD SMN"
        return "PawnIO"

    @staticmethod
    def _find_dll() -> Path | None:
        candidates = [
            Path(os.environ.get("PROGRAMFILES", r"C:\Program Files")) / "PawnIO" / "PawnIOLib.dll",
            Path(r"C:\Program Files\PawnIO\PawnIOLib.dll"),
        ]
        for path in candidates:
            if path.is_file():
                return path
        return None

    def _init_pawnio(self) -> None:
        dll_path = self._find_dll()
        if dll_path is None:
            self.status = "driver_missing"
            return
        try:
            dll = ctypes.WinDLL(str(dll_path), use_last_error=True)
            _configure_pawnio(dll)
        except WIN32_ERRORS as exc:
            logger.debug("PawnIOLib.dll load failed: %s", exc)
            self.status = "driver_missing"
            return

        for mode, filename in (("intel", "IntelMSR.bin"), ("amd", "AMDFamily17.bin")):
            mod_path = resource_path("pawnio", filename)
            if not mod_path.is_file():
                continue
            handle = ctypes.c_void_p()
            opened = False
            try:
                hr = dll.pawnio_open(ctypes.byref(handle))
                if hr < 0:
                    self.status = "needs_admin" if hr == _HRESULT_ACCESS_DENIED else "driver_missing"
                    logger.debug("pawnio_open returned HRESULT 0x%08X", hr & 0xFFFFFFFF)
                    return
                opened = True
                blob = mod_path.read_bytes()
                buf = ctypes.create_string_buffer(blob, len(blob))
                hr_load = dll.pawnio_load(handle, buf, len(blob))
                if hr_load >= 0:
                    self._dll = dll
                    self._handle = handle
                    self._mode = mode
                    self.status = "ok"
                    if mode == "intel":
                        self._tj_max_raw = self._exec_single(b"ioctl_read_msr", _MSR_IA32_TEMPERATURE_TARGET)
                    logger.info("PawnIO CPU sensor active (%s via %s)", mode, filename)
                    return
            except WIN32_ERRORS as exc:
                logger.debug("PawnIO module init (%s) failed: %s", filename, exc)
            finally:
                if opened and self.status != "ok":
                    try:
                        dll.pawnio_close(handle)
                    except WIN32_ERRORS as exc:
                        logger.debug("pawnio_close cleanup failed: %s", exc)

        self.status = "unsupported"

    def _exec_single(self, name: bytes, arg0: int) -> int | None:
        if not self._dll or not self._handle:
            return None
        in_arr = (ctypes.c_uint64 * 1)(arg0 & 0xFFFFFFFFFFFFFFFF)
        out_arr = (ctypes.c_uint64 * 1)(0)
        ret_sz = ctypes.c_size_t(0)
        try:
            hr = self._dll.pawnio_execute(self._handle, name, in_arr, 1, out_arr, 1, ctypes.byref(ret_sz))
            if hr >= 0 and ret_sz.value >= 1:
                return int(out_arr[0])
        except WIN32_ERRORS as exc:
            logger.debug("pawnio_execute(%s) failed: %s", name.decode("ascii", errors="ignore"), exc)
        return None

    def read(self) -> float | None:
        if self.status != "ok" or not self._dll:
            return None
        if self._mode == "intel":
            pkg = self._exec_single(b"ioctl_read_msr", _MSR_IA32_PACKAGE_THERM_STATUS)
            if pkg is not None:
                temp = parse_intel_msr_temp(self._tj_max_raw, pkg)
                if temp is not None:
                    return temp
            core = self._exec_single(b"ioctl_read_msr", _MSR_IA32_THERM_STATUS)
            if core is not None:
                return parse_intel_msr_temp(self._tj_max_raw, core)
            return None

        if self._mode == "amd":
            k32 = get_kernel32()
            mutex = None
            acquired = False
            try:
                if k32 is not None:
                    mutex = k32.CreateMutexW(None, 0, "Global\\Access_PCI")
                    if mutex:
                        wait_rc = k32.WaitForSingleObject(mutex, 200)
                        acquired = wait_rc in (0, 0x00000080)  # WAIT_OBJECT_0 or WAIT_ABANDONED
                raw = self._exec_single(b"ioctl_read_smn", _AMD_SMN_THM_TCON_CUR_TMP)
                if raw is not None:
                    return parse_amd_smn_tctl(raw)
            finally:
                if acquired and mutex and k32 is not None:
                    try:
                        k32.ReleaseMutex(mutex)
                    except WIN32_ERRORS as exc:
                        logger.debug("ReleaseMutex(Access_PCI) failed: %s", exc)
                if mutex and k32 is not None:
                    try:
                        k32.CloseHandle(mutex)
                    except WIN32_ERRORS as exc:
                        logger.debug("CloseHandle(Access_PCI) failed: %s", exc)
        return None

    def close(self) -> None:
        if self._dll and self._handle:
            try:
                self._dll.pawnio_close(self._handle)
            except WIN32_ERRORS as exc:
                logger.debug("pawnio_close failed: %s", exc)
            self._handle = ctypes.c_void_p()
            self._dll = None
