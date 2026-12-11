"""Shared Win32 ctypes structures, DLL loaders, and constants for live telemetry sensors."""

from __future__ import annotations

import ctypes
import logging
import struct
import sys
import threading
from typing import Any

logger = logging.getLogger(__name__)

WIN32_ERRORS = (OSError, AttributeError, ValueError, TypeError, struct.error, ctypes.ArgumentError)
INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value
LOAD_LIBRARY_SEARCH_DLL_LOAD_DIR = 0x00000100
LOAD_LIBRARY_SEARCH_SYSTEM32 = 0x00000800


class FILETIME(ctypes.Structure):
    _fields_ = [("dwLowDateTime", ctypes.c_uint32), ("dwHighDateTime", ctypes.c_uint32)]


class MEMORYSTATUSEX(ctypes.Structure):
    _fields_ = [
        ("dwLength", ctypes.c_uint32),
        ("dwMemoryLoad", ctypes.c_uint32),
        ("ullTotalPhys", ctypes.c_uint64),
        ("ullAvailPhys", ctypes.c_uint64),
        ("ullTotalPageFile", ctypes.c_uint64),
        ("ullAvailPageFile", ctypes.c_uint64),
        ("ullTotalVirtual", ctypes.c_uint64),
        ("ullAvailVirtual", ctypes.c_uint64),
        ("ullAvailExtendedVirtual", ctypes.c_uint64),
    ]


class PDH_FMT_COUNTERVALUE(ctypes.Structure):
    _fields_ = [("CStatus", ctypes.c_uint32), ("doubleValue", ctypes.c_double)]


class PDH_FMT_COUNTERVALUE_ITEM_W(ctypes.Structure):
    _fields_ = [("szName", ctypes.c_wchar_p), ("FmtValue", PDH_FMT_COUNTERVALUE)]


class DISPLAY_DEVICEW(ctypes.Structure):
    _fields_ = [
        ("cb", ctypes.c_uint32),
        ("DeviceName", ctypes.c_wchar * 32),
        ("DeviceString", ctypes.c_wchar * 128),
        ("StateFlags", ctypes.c_uint32),
        ("DeviceID", ctypes.c_wchar * 128),
        ("DeviceKey", ctypes.c_wchar * 128),
    ]


_DLL_LOCK = threading.Lock()
_KERNEL32: Any = None
_KERNEL32_LOADED = False
_USER32: Any = None
_USER32_LOADED = False
_PDH: Any = None
_PDH_LOADED = False
_MSVCRT: Any = None
_MSVCRT_LOADED = False


def get_kernel32() -> Any:
    """Return a dedicated, thread-safely configured kernel32 WinDLL instance."""
    global _KERNEL32, _KERNEL32_LOADED
    if _KERNEL32_LOADED:
        return _KERNEL32
    with _DLL_LOCK:
        if _KERNEL32_LOADED:
            return _KERNEL32
        if sys.platform == "win32":
            try:
                k32 = ctypes.WinDLL("kernel32", use_last_error=True)
                k32.GetLogicalDrives.argtypes = []
                k32.GetLogicalDrives.restype = ctypes.c_uint32

                k32.GetDriveTypeW.argtypes = [ctypes.c_wchar_p]
                k32.GetDriveTypeW.restype = ctypes.c_uint32

                k32.CreateFileW.argtypes = [
                    ctypes.c_wchar_p,
                    ctypes.c_uint32,
                    ctypes.c_uint32,
                    ctypes.c_void_p,
                    ctypes.c_uint32,
                    ctypes.c_uint32,
                    ctypes.c_void_p,
                ]
                k32.CreateFileW.restype = ctypes.c_void_p

                k32.DeviceIoControl.argtypes = [
                    ctypes.c_void_p,
                    ctypes.c_uint32,
                    ctypes.c_void_p,
                    ctypes.c_uint32,
                    ctypes.c_void_p,
                    ctypes.c_uint32,
                    ctypes.POINTER(ctypes.c_uint32),
                    ctypes.c_void_p,
                ]
                k32.DeviceIoControl.restype = ctypes.c_int

                k32.CloseHandle.argtypes = [ctypes.c_void_p]
                k32.CloseHandle.restype = ctypes.c_int

                k32.GetVolumeInformationW.argtypes = [
                    ctypes.c_wchar_p,
                    ctypes.c_wchar_p,
                    ctypes.c_uint32,
                    ctypes.c_void_p,
                    ctypes.c_void_p,
                    ctypes.c_void_p,
                    ctypes.c_wchar_p,
                    ctypes.c_uint32,
                ]
                k32.GetVolumeInformationW.restype = ctypes.c_int

                k32.GetSystemTimes.argtypes = [
                    ctypes.POINTER(FILETIME),
                    ctypes.POINTER(FILETIME),
                    ctypes.POINTER(FILETIME),
                ]
                k32.GetSystemTimes.restype = ctypes.c_int

                k32.GlobalMemoryStatusEx.argtypes = [ctypes.POINTER(MEMORYSTATUSEX)]
                k32.GlobalMemoryStatusEx.restype = ctypes.c_int

                k32.OpenFileMappingW.argtypes = [ctypes.c_uint32, ctypes.c_int, ctypes.c_wchar_p]
                k32.OpenFileMappingW.restype = ctypes.c_void_p

                k32.MapViewOfFile.argtypes = [
                    ctypes.c_void_p,
                    ctypes.c_uint32,
                    ctypes.c_uint32,
                    ctypes.c_uint32,
                    ctypes.c_size_t,
                ]
                k32.MapViewOfFile.restype = ctypes.c_void_p

                k32.UnmapViewOfFile.argtypes = [ctypes.c_void_p]
                k32.UnmapViewOfFile.restype = ctypes.c_int

                k32.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_wchar_p]
                k32.CreateMutexW.restype = ctypes.c_void_p

                k32.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
                k32.WaitForSingleObject.restype = ctypes.c_uint32

                k32.ReleaseMutex.argtypes = [ctypes.c_void_p]
                k32.ReleaseMutex.restype = ctypes.c_int

                _KERNEL32 = k32
            except (AttributeError, OSError) as exc:
                logger.debug("kernel32.dll unavailable: %s", exc)
        _KERNEL32_LOADED = True
        return _KERNEL32


def get_user32() -> Any:
    """Return a dedicated, thread-safely configured user32 WinDLL instance."""
    global _USER32, _USER32_LOADED
    if _USER32_LOADED:
        return _USER32
    with _DLL_LOCK:
        if _USER32_LOADED:
            return _USER32
        if sys.platform == "win32":
            try:
                u32 = ctypes.WinDLL("user32", use_last_error=True)
                u32.EnumDisplayDevicesW.argtypes = [
                    ctypes.c_wchar_p,
                    ctypes.c_uint32,
                    ctypes.POINTER(DISPLAY_DEVICEW),
                    ctypes.c_uint32,
                ]
                u32.EnumDisplayDevicesW.restype = ctypes.c_int
                _USER32 = u32
            except (AttributeError, OSError) as exc:
                logger.debug("user32.dll unavailable: %s", exc)
        _USER32_LOADED = True
        return _USER32


def get_pdh() -> Any:
    """Return a dedicated, thread-safely configured pdh WinDLL instance."""
    global _PDH, _PDH_LOADED
    if _PDH_LOADED:
        return _PDH
    with _DLL_LOCK:
        if _PDH_LOADED:
            return _PDH
        if sys.platform == "win32":
            try:
                pdh = ctypes.WinDLL("pdh", use_last_error=True)
                pdh.PdhOpenQueryW.argtypes = [
                    ctypes.c_wchar_p,
                    ctypes.c_size_t,
                    ctypes.POINTER(ctypes.c_void_p),
                ]
                pdh.PdhOpenQueryW.restype = ctypes.c_long

                pdh.PdhAddEnglishCounterW.argtypes = [
                    ctypes.c_void_p,
                    ctypes.c_wchar_p,
                    ctypes.c_size_t,
                    ctypes.POINTER(ctypes.c_void_p),
                ]
                pdh.PdhAddEnglishCounterW.restype = ctypes.c_long

                pdh.PdhCollectQueryData.argtypes = [ctypes.c_void_p]
                pdh.PdhCollectQueryData.restype = ctypes.c_long

                pdh.PdhGetFormattedCounterArrayW.argtypes = [
                    ctypes.c_void_p,
                    ctypes.c_uint32,
                    ctypes.POINTER(ctypes.c_uint32),
                    ctypes.POINTER(ctypes.c_uint32),
                    ctypes.c_void_p,
                ]
                pdh.PdhGetFormattedCounterArrayW.restype = ctypes.c_long

                pdh.PdhGetFormattedCounterValue.argtypes = [
                    ctypes.c_void_p,
                    ctypes.c_uint32,
                    ctypes.POINTER(ctypes.c_uint32),
                    ctypes.POINTER(PDH_FMT_COUNTERVALUE),
                ]
                pdh.PdhGetFormattedCounterValue.restype = ctypes.c_long

                pdh.PdhCloseQuery.argtypes = [ctypes.c_void_p]
                pdh.PdhCloseQuery.restype = ctypes.c_long

                _PDH = pdh
            except (AttributeError, OSError) as exc:
                logger.debug("pdh.dll unavailable: %s", exc)
        _PDH_LOADED = True
        return _PDH


def get_msvcrt() -> Any:
    """Return a dedicated, thread-safely configured msvcrt CDLL instance."""
    global _MSVCRT, _MSVCRT_LOADED
    if _MSVCRT_LOADED:
        return _MSVCRT
    with _DLL_LOCK:
        if _MSVCRT_LOADED:
            return _MSVCRT
        if sys.platform == "win32":
            try:
                crt = ctypes.CDLL("msvcrt")
                crt.malloc.argtypes = [ctypes.c_size_t]
                crt.malloc.restype = ctypes.c_void_p
                _MSVCRT = crt
            except (AttributeError, OSError) as exc:
                logger.debug("msvcrt unavailable: %s", exc)
        _MSVCRT_LOADED = True
        return _MSVCRT


def read_shared_mapping(name: str, max_bytes: int) -> bytes | None:
    """Read up to `max_bytes` from a named Win32 shared-memory object."""
    k32 = get_kernel32()
    if k32 is None:
        return None
    mapping = None
    view = None
    try:
        mapping = k32.OpenFileMappingW(0x0004, 0, name)
        if not mapping:
            return None
        view = k32.MapViewOfFile(mapping, 0x0004, 0, 0, max_bytes)
        if not view:
            return None
        return ctypes.string_at(view, max_bytes)
    except WIN32_ERRORS as exc:
        logger.debug("Shared mapping read (%s) failed: %s", name, exc)
        return None
    finally:
        if view:
            try:
                k32.UnmapViewOfFile(view)
            except WIN32_ERRORS as exc:
                logger.debug("UnmapViewOfFile(%s) failed: %s", name, exc)
        if mapping:
            try:
                k32.CloseHandle(mapping)
            except WIN32_ERRORS as exc:
                logger.debug("CloseHandle(%s) failed: %s", name, exc)
