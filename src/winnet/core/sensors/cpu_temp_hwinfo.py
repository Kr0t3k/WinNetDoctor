"""HWiNFO64 shared-memory CPU temperature source ('Global\\HWiNFO_SENS_SM2')."""

from __future__ import annotations

import ctypes
import logging
import struct

from ._win32 import WIN32_ERRORS, get_kernel32

logger = logging.getLogger(__name__)

HWINFO_SIGNATURE = 0x53695748  # 'HWiS' in little-endian
HWINFO_HEADER_FMT = "<IIIqIIIIII"
HWINFO_HEADER_SIZE = struct.calcsize(HWINFO_HEADER_FMT)
_HWINFO_MAX_MAP_BYTES = 4 * 1024 * 1024


def parse_hwinfo_buffer(raw: bytes) -> float | None:
    """Extract CPU package/die temperature (C) from HWiNFO64 shared memory (Global\\HWiNFO_SENS_SM2)."""
    if len(raw) < HWINFO_HEADER_SIZE:
        return None
    (
        sig,
        _ver,
        _rev,
        _poll,
        sens_off,
        sens_sz,
        sens_cnt,
        ent_off,
        ent_sz,
        ent_cnt,
    ) = struct.unpack_from(HWINFO_HEADER_FMT, raw, 0)
    if sig != HWINFO_SIGNATURE or ent_sz < 292 or sens_sz < 264:
        return None
    if sens_cnt > 512 or ent_cnt > 4096:
        return None

    sensors: list[str] = []
    for i in range(sens_cnt):
        off = sens_off + i * sens_sz
        if off + 264 > len(raw):
            break
        orig = raw[off + 8 : off + 136].split(b"\x00", 1)[0].decode("latin-1", errors="ignore").lower()
        user = raw[off + 136 : off + 264].split(b"\x00", 1)[0].decode("latin-1", errors="ignore").lower()
        sensors.append(user or orig)

    pkg_temps: list[float] = []
    core_temps: list[float] = []
    for i in range(ent_cnt):
        off = ent_off + i * ent_sz
        if off + 292 > len(raw):
            break
        t_reading, sens_idx, _read_id = struct.unpack_from("<III", raw, off)
        if t_reading != 1:  # SENSOR_TYPE_TEMP
            continue
        lbl_orig = raw[off + 12 : off + 140].split(b"\x00", 1)[0].decode("latin-1", errors="ignore").lower()
        lbl_user = raw[off + 140 : off + 268].split(b"\x00", 1)[0].decode("latin-1", errors="ignore").lower()
        label = lbl_user or lbl_orig
        val = struct.unpack_from("<d", raw, off + 284)[0]
        if not (10.0 <= val <= 125.0):
            continue
        sens_name = sensors[sens_idx] if sens_idx < len(sensors) else ""
        is_cpu_sensor = any(k in sens_name for k in ("cpu", "intel", "amd", "ryzen", "core", "dts"))
        if any(k in label for k in ("cpu package", "tctl/tdie", "cpu (tctl", "cpu die", "core max", "core temperatures")):
            pkg_temps.append(val)
        elif is_cpu_sensor and any(k in label for k in ("core 0", "core #0", "cpu", "tctl", "tdie", "package")):
            core_temps.append(val)

    chosen = pkg_temps or core_temps
    return round(max(chosen), 1) if chosen else None


class HwInfoSource:
    """Reads live CPU package temperature from HWiNFO64 shared memory when enabled."""

    @property
    def name(self) -> str:
        return "HWiNFO64"

    def read(self) -> float | None:
        k32 = get_kernel32()
        if k32 is None:
            return None
        mapping = None
        hdr_view = None
        full_view = None
        try:
            mapping = k32.OpenFileMappingW(0x0004, 0, "Global\\HWiNFO_SENS_SM2")
            if not mapping:
                return None
            hdr_view = k32.MapViewOfFile(mapping, 0x0004, 0, 0, HWINFO_HEADER_SIZE)
            if not hdr_view:
                return None
            hdr_raw = ctypes.string_at(hdr_view, HWINFO_HEADER_SIZE)
            sig, _v, _r, _p, s_off, s_sz, s_cnt, e_off, e_sz, e_cnt = struct.unpack_from(
                HWINFO_HEADER_FMT, hdr_raw, 0
            )
            if sig != HWINFO_SIGNATURE:
                return None
            total_sz = max(s_off + s_sz * s_cnt, e_off + e_sz * e_cnt, HWINFO_HEADER_SIZE)
            if total_sz <= HWINFO_HEADER_SIZE or total_sz > _HWINFO_MAX_MAP_BYTES:
                return None
            full_view = k32.MapViewOfFile(mapping, 0x0004, 0, 0, total_sz)
            if not full_view:
                return None
            return parse_hwinfo_buffer(ctypes.string_at(full_view, total_sz))
        except WIN32_ERRORS as exc:
            logger.debug("HWiNFO64 shared memory read failed: %s", exc)
            return None
        finally:
            for v in (full_view, hdr_view):
                if v:
                    try:
                        k32.UnmapViewOfFile(v)
                    except WIN32_ERRORS as exc:
                        logger.debug("UnmapViewOfFile(HWiNFO) failed: %s", exc)
            if mapping:
                try:
                    k32.CloseHandle(mapping)
                except WIN32_ERRORS as exc:
                    logger.debug("CloseHandle(HWiNFO) failed: %s", exc)

    def close(self) -> None:
        return None
