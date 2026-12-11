"""Windows native PDH ACPI Thermal Zone temperature source with static BIOS stub filtering."""

from __future__ import annotations

import ctypes
import logging
from typing import Any

from ._win32 import PDH_FMT_COUNTERVALUE_ITEM_W, WIN32_ERRORS, get_pdh

logger = logging.getLogger(__name__)

_CPU_ZONE_HINTS = ("cpu", "pkg", "package", "core", "soc", "proc", "tctl", "tdie")
_ACPI_BIOS_STUB_RAW = frozenset({301.0, 303.0, 3010.0, 3030.0})


def parse_pdh_thermal_samples(
    samples: list[tuple[str, float]],
    *,
    high_precision: bool,
) -> float | None:
    """Convert Windows PDH Thermal Zone Kelvin readings to Celsius, rejecting known BIOS static stubs."""
    preferred: list[float] = []
    fallback: list[float] = []
    fallback_raw: list[float] = []
    for name, raw_val in samples:
        if high_precision and raw_val > 2000.0:
            temp_c = (raw_val / 10.0) - 273.15
        elif 200.0 < raw_val < 500.0:
            temp_c = raw_val - 273.15
        else:
            continue
        if not (10.0 <= temp_c <= 125.0):
            continue
        low = name.lower()
        if any(hint in low for hint in _CPU_ZONE_HINTS):
            preferred.append(temp_c)
        else:
            fallback.append(temp_c)
            fallback_raw.append(round(raw_val, 1))
    if preferred:
        return round(max(preferred), 1)
    # Intel reference desktop BIOSes (e.g. ASUS H310/Z370/Z390) hardcode TZ00=3010 dK (27.85 C)
    # and TZ01=3030 dK (29.85 C) as static ACPI stubs that never reflect CPU die temperature.
    if fallback and len(fallback_raw) >= 2 and set(fallback_raw).issubset(_ACPI_BIOS_STUB_RAW):
        return None
    return round(max(fallback), 1) if fallback else None


class AcpiThermalZoneSource:
    """Reads Windows PDH Thermal Zone counters as a zero-privilege fallback temperature source."""

    def __init__(self) -> None:
        self._pdh: Any = None
        self._pdh_q = ctypes.c_void_p()
        self._pdh_c = ctypes.c_void_p()
        self._pdh_ok = False
        self._pdh_high_prec = False

        pdh = get_pdh()
        if pdh is None:
            return
        for path, high_prec in (
            (r"\Thermal Zone Information(*)\High Precision Temperature", True),
            (r"\Thermal Zone Information(*)\Temperature", False),
        ):
            query = ctypes.c_void_p()
            counter = ctypes.c_void_p()
            opened = False
            try:
                if pdh.PdhOpenQueryW(None, 0, ctypes.byref(query)) == 0:
                    opened = True
                    if pdh.PdhAddEnglishCounterW(query, path, 0, ctypes.byref(counter)) == 0:
                        pdh.PdhCollectQueryData(query)
                        self._pdh = pdh
                        self._pdh_q = query
                        self._pdh_c = counter
                        self._pdh_ok = True
                        self._pdh_high_prec = high_prec
                        break
            except WIN32_ERRORS as exc:
                logger.debug("PDH thermal zone init (%s) unavailable: %s", path, exc)
            finally:
                if opened and not self._pdh_ok:
                    try:
                        pdh.PdhCloseQuery(query)
                    except WIN32_ERRORS as exc:
                        logger.debug("PdhCloseQuery (thermal) cleanup failed: %s", exc)

    @property
    def name(self) -> str:
        return "Windows ACPI Thermal Zone"

    def read(self) -> float | None:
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
                return None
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
            return parse_pdh_thermal_samples(samples, high_precision=self._pdh_high_prec)
        except WIN32_ERRORS as exc:
            logger.debug("PDH thermal zone sample failed: %s", exc)
            return None

    def close(self) -> None:
        if self._pdh_ok and self._pdh:
            try:
                self._pdh.PdhCloseQuery(self._pdh_q)
            except WIN32_ERRORS as exc:
                logger.debug("PdhCloseQuery (CPU thermal) failed: %s", exc)
            self._pdh_ok = False
            self._pdh_q = ctypes.c_void_p()
            self._pdh_c = ctypes.c_void_p()
