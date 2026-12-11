"""Windows PDH GPU Engine utilization sampler and primary display adapter discovery."""

from __future__ import annotations

import ctypes
import logging
import re
from collections.abc import Iterable
from typing import Any

from ._win32 import DISPLAY_DEVICEW, PDH_FMT_COUNTERVALUE_ITEM_W, WIN32_ERRORS, get_pdh, get_user32

logger = logging.getLogger(__name__)

_PDH_LUID_RE = re.compile(r"luid_0x[0-9A-Fa-f]+_0x[0-9A-Fa-f]+", re.IGNORECASE)


def aggregate_pdh_gpu_util(items: Iterable[tuple[str, float]]) -> float:
    """Aggregate PDH GPU Engine utilization per GPU LUID and engine, returning highest GPU LUID %."""
    by_luid: dict[str, dict[str, float]] = {}
    for name, value in items:
        if not name:
            continue
        luid_m = _PDH_LUID_RE.search(name)
        luid = luid_m.group(0).lower() if luid_m else "default"
        eng_idx = name.find("engtype_")
        eng = name[eng_idx + 8 :] if eng_idx != -1 else "Other"
        eng_map = by_luid.setdefault(luid, {})
        eng_map[eng] = eng_map.get(eng, 0.0) + max(0.0, float(value))
    if not by_luid:
        return 0.0
    best_gpu = max(max(eng_map.values()) for eng_map in by_luid.values() if eng_map)
    return max(0.0, min(100.0, round(best_gpu, 1)))


def get_primary_gpu_name_fast() -> str:
    """Query the primary display adapter name via Win32 EnumDisplayDevicesW."""
    u32 = get_user32()
    if u32 is None:
        return "Graphics Processor"
    try:
        dd = DISPLAY_DEVICEW()
        dd.cb = ctypes.sizeof(DISPLAY_DEVICEW)
        fallback = ""
        for i in range(16):
            if not u32.EnumDisplayDevicesW(None, i, ctypes.byref(dd), 0):
                break
            flags = dd.StateFlags
            name = (dd.DeviceString or "").strip()
            if not name or (flags & 0x00000008):  # Skip mirroring drivers
                continue
            if flags & 0x00000004:  # DISPLAY_DEVICE_PRIMARY_DEVICE
                return name
            if (flags & 0x00000001) and not fallback:  # DISPLAY_DEVICE_ATTACHED_TO_DESKTOP
                fallback = name
        if fallback:
            return fallback
    except WIN32_ERRORS as exc:
        logger.debug("EnumDisplayDevicesW failed: %s", exc)
    return "Graphics Processor"


class PdhGpuUtilSensor:
    """Reads Windows PDH '\\GPU Engine(*)\\Utilization Percentage' counters."""

    def __init__(self) -> None:
        self._pdh: Any = None
        self._pdh_q = ctypes.c_void_p()
        self._pdh_c = ctypes.c_void_p()
        self._pdh_ok = False
        pdh = get_pdh()
        if pdh is None:
            return
        pdh_opened = False
        try:
            if pdh.PdhOpenQueryW(None, 0, ctypes.byref(self._pdh_q)) == 0:
                pdh_opened = True
                rc = pdh.PdhAddEnglishCounterW(
                    self._pdh_q,
                    r"\GPU Engine(*)\Utilization Percentage",
                    0,
                    ctypes.byref(self._pdh_c),
                )
                if rc == 0:
                    pdh.PdhCollectQueryData(self._pdh_q)
                    self._pdh = pdh
                    self._pdh_ok = True
        except WIN32_ERRORS as exc:
            logger.debug("PDH GPU counter setup failed: %s", exc)
        finally:
            if pdh_opened and not self._pdh_ok:
                try:
                    pdh.PdhCloseQuery(self._pdh_q)
                except WIN32_ERRORS as exc:
                    logger.debug("PdhCloseQuery cleanup after failed counter setup failed: %s", exc)
                self._pdh_q = ctypes.c_void_p()

    def sample(self) -> float | None:
        if not self._pdh_ok or not self._pdh:
            return None
        try:
            if self._pdh.PdhCollectQueryData(self._pdh_q) != 0:
                return None
            buf_size = ctypes.c_uint32(0)
            item_count = ctypes.c_uint32(0)
            self._pdh.PdhGetFormattedCounterArrayW(
                self._pdh_c, 0x00000200, ctypes.byref(buf_size), ctypes.byref(item_count), None
            )
            if buf_size.value == 0:
                return 0.0
            buf = ctypes.create_string_buffer(buf_size.value)
            rc = self._pdh.PdhGetFormattedCounterArrayW(
                self._pdh_c, 0x00000200, ctypes.byref(buf_size), ctypes.byref(item_count), buf
            )
            if rc != 0:
                return None
            items = ctypes.cast(buf, ctypes.POINTER(PDH_FMT_COUNTERVALUE_ITEM_W))
            samples = [
                (items[j].szName, items[j].FmtValue.doubleValue)
                for j in range(item_count.value)
                if items[j].FmtValue.CStatus == 0 and items[j].szName
            ]
            return aggregate_pdh_gpu_util(samples)
        except WIN32_ERRORS as exc:
            logger.debug("PDH GPU utilization sample failed: %s", exc)
            return None

    def close(self) -> None:
        if self._pdh_ok and self._pdh:
            try:
                self._pdh.PdhCloseQuery(self._pdh_q)
            except WIN32_ERRORS as exc:
                logger.debug("PdhCloseQuery (GPU) failed: %s", exc)
            self._pdh_ok = False
            self._pdh_q = ctypes.c_void_p()
