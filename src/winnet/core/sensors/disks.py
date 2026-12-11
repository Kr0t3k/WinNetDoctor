"""Physical disk discovery, live I/O performance, free space, and NVMe/SATA temperature IOCTLs."""

from __future__ import annotations

import ctypes
import logging
import os
import shutil
import struct
from typing import Any

from ..models import LiveDiskSample
from ._win32 import INVALID_HANDLE_VALUE, WIN32_ERRORS, get_kernel32

logger = logging.getLogger(__name__)

_BUS_TYPE_MAP = {
    1: "SCSI",
    2: "ATAPI",
    3: "ATA",
    7: "USB",
    8: "RAID",
    10: "SAS",
    11: "SATA",
    12: "SD",
    13: "MMC",
    14: "Virtual",
    17: "NVMe",
    18: "SCM",
}


def get_fixed_drive_letters() -> list[str]:
    """Return fixed Windows logical drive letters (A:-Z:), e.g. ['C:', 'D:']."""
    drives: list[str] = []
    k32 = get_kernel32()
    if k32 is not None:
        try:
            mask = k32.GetLogicalDrives()
            for i in range(26):
                if mask & (1 << i):
                    ltr = chr(65 + i)
                    if k32.GetDriveTypeW(f"{ltr}:\\") == 3:  # DRIVE_FIXED
                        drives.append(f"{ltr}:")
        except WIN32_ERRORS as exc:
            logger.debug("GetLogicalDrives failed, falling back to path scan: %s", exc)
    if not drives:
        for ltr in "CDEFGHIJKLMNOPQRSTUVWXYZ":
            if os.path.exists(f"{ltr}:\\"):
                drives.append(f"{ltr}:")
    return drives


def discover_physical_disks_fast() -> list[dict[str, Any]]:
    """Enumerate PhysicalDrive0..15 with model, bus type, drive letters, and volume labels via Win32 IOCTLs."""
    k32 = get_kernel32()
    if k32 is None:
        return []

    ioctl_storage_query = 0x002D1400
    ioctl_vol_extents = 0x00560000

    # Map each fixed logical volume to its physical disk number and label.
    disk_vols: dict[int, list[tuple[str, str]]] = {}
    for drv in get_fixed_drive_letters():
        ltr = drv[0]
        vol_name = ctypes.create_unicode_buffer(261)
        try:
            k32.GetVolumeInformationW(f"{ltr}:\\", vol_name, 261, None, None, None, None, 0)
        except WIN32_ERRORS as exc:
            logger.debug("GetVolumeInformationW failed for %s:\\: %s", ltr, exc)
        h = k32.CreateFileW(f"\\\\.\\{ltr}:", 0, 3, None, 3, 0, None)
        if h and h != INVALID_HANDLE_VALUE:
            try:
                buf = ctypes.create_string_buffer(256)
                ret = ctypes.c_uint32(0)
                if k32.DeviceIoControl(h, ioctl_vol_extents, None, 0, buf, 256, ctypes.byref(ret), None):
                    num_ext = struct.unpack_from("<I", buf.raw, 0)[0]
                    if num_ext >= 1:
                        dnum = struct.unpack_from("<I", buf.raw, 8)[0]
                        disk_vols.setdefault(dnum, []).append((f"{ltr}:", vol_name.value.strip()))
            except WIN32_ERRORS as exc:
                logger.debug("Volume extents IOCTL failed for %s:: %s", ltr, exc)
            finally:
                k32.CloseHandle(h)

    disks: list[dict[str, Any]] = []
    for idx in range(16):
        h = k32.CreateFileW(f"\\\\.\\PhysicalDrive{idx}", 0, 3, None, 3, 0, None)
        if not h or h == INVALID_HANDLE_VALUE:
            continue
        model = f"Physical Drive {idx}"
        bus = ""
        try:
            in_buf = struct.pack("<II4B", 0, 0, 0, 0, 0, 0)  # StorageDeviceProperty
            out_buf = ctypes.create_string_buffer(1024)
            ret = ctypes.c_uint32(0)
            if k32.DeviceIoControl(h, ioctl_storage_query, in_buf, len(in_buf), out_buf, 1024, ctypes.byref(ret), None):
                raw = out_buf.raw[: ret.value]
                if len(raw) >= 36:
                    ven_off, prod_off, _rev_off, _ser_off, bus_code = struct.unpack_from("<IIIIB", raw, 12)
                    bus = _BUS_TYPE_MAP.get(bus_code, "")

                    def _cstr(off: int, data: bytes = raw) -> str:
                        if 0 < off < len(data):
                            end = data.find(b"\x00", off)
                            if end == -1:
                                end = len(data)
                            return data[off:end].decode("ascii", errors="ignore").strip()
                        return ""

                    ven = _cstr(ven_off)
                    prod = _cstr(prod_off)
                    if ven and prod and ven.lower() not in prod.lower():
                        model = f"{ven} {prod}".strip()
                    elif prod:
                        model = prod
        except WIN32_ERRORS as exc:
            logger.debug("Storage property IOCTL failed for PhysicalDrive%s: %s", idx, exc)
        finally:
            k32.CloseHandle(h)

        vols = disk_vols.get(idx, [])
        letters = [v[0] for v in vols]
        tag_parts = [f"{ltr} ({lbl})" if lbl else ltr for ltr, lbl in vols]
        short_tag = ", ".join(tag_parts) if tag_parts else (bus or "No Drive Letter")
        disks.append({
            "index": idx,
            "title": f"DISK {idx}",
            "short_tag": short_tag,
            "model": model,
            "bus": bus,
            "letters": letters,
            "volumes": vols,
        })

    return disks


def read_disk_perf(disk_index: int) -> tuple[int, int, int, int] | None:
    """Read (BytesRead, BytesWritten, IdleTime, QueryTime) via IOCTL_DISK_PERFORMANCE."""
    k32 = get_kernel32()
    if k32 is None:
        return None
    h = k32.CreateFileW(f"\\\\.\\PhysicalDrive{disk_index}", 0, 3, None, 3, 0, None)
    if not h or h == INVALID_HANDLE_VALUE:
        return None
    try:
        buf = ctypes.create_string_buffer(256)
        ret = ctypes.c_uint32(0)
        if k32.DeviceIoControl(h, 0x00070020, None, 0, buf, 256, ctypes.byref(ret), None) and ret.value >= 64:
            vals = struct.unpack_from("<5q4Iq", buf.raw, 0)
            return vals[0], vals[1], vals[4], vals[9]  # BytesRead, BytesWritten, IdleTime, QueryTime
    except WIN32_ERRORS as exc:
        logger.debug("IOCTL_DISK_PERFORMANCE failed for PhysicalDrive%s: %s", disk_index, exc)
    finally:
        k32.CloseHandle(h)
    return None


def read_disk_temp_c(disk_index: int) -> tuple[float | None, float | None]:
    """Read physical disk temperature (C) and warning threshold via StorageDeviceTemperatureProperty."""
    k32 = get_kernel32()
    if k32 is None:
        return None, None
    h = k32.CreateFileW(f"\\\\.\\PhysicalDrive{disk_index}", 0, 3, None, 3, 0, None)
    if not h or h == INVALID_HANDLE_VALUE:
        return None, None
    try:
        for prop_id in (52, 51):  # StorageDeviceTemperatureProperty, fallback AdapterTemperature
            in_buf = struct.pack("<II4B", prop_id, 0, 0, 0, 0, 0)
            out_buf = ctypes.create_string_buffer(512)
            ret = ctypes.c_uint32(0)
            if (
                k32.DeviceIoControl(h, 0x002D1400, in_buf, len(in_buf), out_buf, 512, ctypes.byref(ret), None)
                and ret.value >= 40
            ):
                raw = out_buf.raw[: ret.value]
                _ver, _sz = struct.unpack_from("<II", raw, 0)
                _crit, warn_t, info_cnt = struct.unpack_from("<hhH", raw, 8)
                if info_cnt >= 1:
                    _t_idx, temp_c, over_t, _under_t = struct.unpack_from("<Hhhh", raw, 24)
                    if 5 <= temp_c <= 120:
                        w_lim = (
                            float(warn_t)
                            if 30 <= warn_t <= 110
                            else (float(over_t) if 30 <= over_t <= 110 else None)
                        )
                        return float(temp_c), w_lim
    except WIN32_ERRORS as exc:
        logger.debug("Storage temperature IOCTL failed for PhysicalDrive%s: %s", disk_index, exc)
    finally:
        k32.CloseHandle(h)
    return None, None


class DiskMonitor:
    """Tracks per-disk I/O throughput, active time %, cached free space, and disk temperature."""

    def __init__(self) -> None:
        self.disks_meta: list[dict[str, Any]] = discover_physical_disks_fast()
        self._prev_disk_perf: dict[int, tuple[int, int, int, int]] = {}
        self._disk_space_cache: dict[int, tuple[float, float, float]] = {}
        self._disk_temp_cache: dict[int, tuple[float | None, float | None]] = {}
        for dm in self.disks_meta:
            perf = read_disk_perf(dm["index"])
            if perf is not None:
                self._prev_disk_perf[dm["index"]] = perf
        self.refresh_disk_space()
        self.refresh_disk_temps()

    def refresh_disk_temps(self) -> None:
        """Refresh cached NVMe/SATA temperature readings for every discovered physical disk."""
        for dm in self.disks_meta:
            idx = dm["index"]
            self._disk_temp_cache[idx] = read_disk_temp_c(idx)

    def refresh_disk_space(self) -> None:
        """Refresh cached free/total gigabytes for every discovered physical disk."""
        for dm in self.disks_meta:
            tot_b, free_b = 0, 0
            for ltr in dm.get("letters", []):
                try:
                    u = shutil.disk_usage(f"{ltr}\\")
                    tot_b += u.total
                    free_b += u.free
                except OSError as exc:
                    logger.debug("disk_usage failed for %s\\: %s", ltr, exc)
            if tot_b > 0:
                tot_gb = round(tot_b / (1024**3), 1)
                free_gb = round(free_b / (1024**3), 1)
                used_pct = round(((tot_b - free_b) / tot_b) * 100.0, 1)
                self._disk_space_cache[dm["index"]] = (free_gb, tot_gb, used_pct)
            else:
                self._disk_space_cache[dm["index"]] = (0.0, 0.0, 0.0)

    def sample(self) -> list[LiveDiskSample]:
        """Collect one live I/O + temperature sample for every discovered physical disk."""
        disks_out: list[LiveDiskSample] = []
        for dm in self.disks_meta:
            idx = dm["index"]
            active_pct, total_mbs, read_mbs, write_mbs = 0.0, 0.0, 0.0, 0.0
            cur = read_disk_perf(idx)
            prev = self._prev_disk_perf.get(idx)
            if cur is not None:
                if prev is not None:
                    dt_100ns = cur[3] - prev[3]
                    if dt_100ns > 0:
                        dt_sec = dt_100ns / 1e7
                        d_read = max(0, cur[0] - prev[0])
                        d_write = max(0, cur[1] - prev[1])
                        d_idle = max(0, cur[2] - prev[2])
                        read_mbs = round((d_read / (1024 * 1024)) / dt_sec, 2)
                        write_mbs = round((d_write / (1024 * 1024)) / dt_sec, 2)
                        total_mbs = round(read_mbs + write_mbs, 2)
                        active_pct = max(0.0, min(100.0, round((1.0 - (d_idle / dt_100ns)) * 100.0, 1)))
                self._prev_disk_perf[idx] = cur

            free_gb, tot_gb, used_pct = self._disk_space_cache.get(idx, (0.0, 0.0, 0.0))
            d_temp_c, d_warn_c = self._disk_temp_cache.get(idx, (None, None))
            disks_out.append({
                "index": idx,
                "title": dm["title"],
                "short_tag": dm["short_tag"],
                "model": dm["model"],
                "bus": dm["bus"],
                "letters": dm["letters"],
                "active_pct": active_pct,
                "total_mbs": total_mbs,
                "read_mbs": read_mbs,
                "write_mbs": write_mbs,
                "free_gb": free_gb,
                "total_gb": tot_gb,
                "used_pct": used_pct,
                "temp_c": d_temp_c,
                "warn_temp_c": d_warn_c,
            })
        return disks_out
