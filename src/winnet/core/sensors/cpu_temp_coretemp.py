"""Core Temp shared-memory CPU temperature source ('CoreTempMappingObject')."""

from __future__ import annotations

import struct

from ._win32 import read_shared_mapping

CORETEMP_MIN_BYTES = 2686


def parse_coretemp_buffer(raw: bytes) -> float | None:
    """Extract peak CPU core temperature (C) from Core Temp's documented shared-memory block."""
    if len(raw) < CORETEMP_MIN_BYTES:
        return None
    core_cnt, cpu_cnt = struct.unpack_from("<II", raw, 1536)
    total_cores = core_cnt * max(1, cpu_cnt)
    if total_cores <= 0 or total_cores > 256:
        return None
    tj_max = struct.unpack_from("<I", raw, 1024)[0]
    uc_fahrenheit, uc_delta = raw[2684], raw[2685]

    temps: list[float] = []
    for idx in range(total_cores):
        val = struct.unpack_from("<f", raw, 1544 + idx * 4)[0]
        if uc_delta:
            if not (50 <= tj_max <= 130):
                continue
            val = float(tj_max) - val
        if uc_fahrenheit:
            val = (val - 32.0) * (5.0 / 9.0)
        if 10.0 <= val <= 125.0:
            temps.append(val)
    return round(max(temps), 1) if temps else None


class CoreTempSource:
    """Reads live CPU core temperatures from Core Temp shared memory when running."""

    @property
    def name(self) -> str:
        return "Core Temp"

    def read(self) -> float | None:
        raw = read_shared_mapping("CoreTempMappingObject", CORETEMP_MIN_BYTES)
        return parse_coretemp_buffer(raw) if raw else None

    def close(self) -> None:
        return None
