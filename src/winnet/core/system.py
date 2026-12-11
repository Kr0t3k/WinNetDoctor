"""System, hardware, storage, and S.M.A.R.T. inventory."""

from __future__ import annotations

import logging
import os
import platform
import shutil
import socket
import stat
import sys
from pathlib import Path
from typing import Any

from .models import DiskHealthReason, DiskInfo, SystemInfo
from .privacy import REDACTED_HOSTNAME, has_real_serial
from .sensors.disks import discover_physical_disks_fast, get_fixed_drive_letters, read_disk_temp_c
from .shell import run_ps_script_json

logger = logging.getLogger(__name__)

_FILE_ATTRIBUTE_REPARSE_POINT = 0x400

_SMBIOS_MEM_TYPE = {
    20: "DDR",
    21: "DDR2",
    22: "DDR2 FB-DIMM",
    24: "DDR3",
    26: "DDR4",
    27: "LPDDR",
    28: "LPDDR2",
    29: "LPDDR3",
    30: "LPDDR4",
    34: "DDR5",
    35: "LPDDR5",
}

_FORM_FACTOR_MAP = {
    8: "DIMM (Desktop)",
    12: "SO-DIMM (Laptop)",
    13: "Micro-DIMM",
    15: "FB-DIMM",
}

_SYSTEM_PROCESS_NAMES = {
    "system": "Windows Kernel & System",
    "idle": "System Idle Process",
    "memory compression": "Windows Memory Compression",
    "registry": "Windows Registry Manager",
    "msmpeng": "Windows Defender Antivirus",
    "mpdefendercoreservice": "Windows Defender Core Service",
    "nissrv": "Windows Defender Network Inspection",
    "dwm": "Desktop Window Manager (UI)",
    "csrss": "Windows Client Server Runtime",
    "lsass": "Windows Security Authority (LSASS)",
    "services": "Windows Services Controller",
    "svchost": "Windows Service Host",
    "wininit": "Windows Start-Up Application",
    "winlogon": "Windows Logon Manager",
    "smss": "Windows Session Manager",
    "spoolsv": "Windows Print Spooler",
    "audiodg": "Windows Audio Device Graph",
    "searchindexer": "Windows Search Indexer",
    "explorer": "Windows File Explorer",
    "taskmgr": "Windows Task Manager",
    "runtimebroker": "Windows Runtime Broker",
    "shellexperiencehost": "Windows Shell Experience",
    "startmenuexperiencehost": "Windows Start Menu",
    "textinputhost": "Windows Text Input",
    "fontdrvhost": "Windows Font Driver Host",
    "ctfmon": "Windows Input Loader",
    "conhost": "Console Window Host",
    "wmiprvse": "WMI Provider Host",
}

_CHASSIS_MAP = {
    3: "Desktop",
    4: "Low Profile Desktop",
    6: "Mini Tower",
    7: "Tower",
    8: "Portable",
    9: "Laptop",
    10: "Notebook",
    13: "All-in-One",
    14: "Sub-Notebook",
    30: "Tablet",
    31: "Convertible",
    32: "Detachable",
}


def _build_disk_health_explanation(pd: dict[str, Any]) -> list[DiskHealthReason]:
    """Build plain-English explanations describing why a physical disk is Healthy or Warning."""
    reasons: list[DiskHealthReason] = []
    health = str(pd.get("health") or "Unknown")
    op_stat = str(pd.get("operational_status") or "Unknown")
    wmi_stat = str(pd.get("wmi_status") or "")
    media = str(pd.get("media") or "Unknown")
    bus = str(pd.get("bus_type") or "Unknown")
    rel = pd.get("reliability") if isinstance(pd.get("reliability"), dict) else None

    if health.lower() == "healthy":
        reasons.append({
            "state": "OK",
            "title": "Windows Storage Health Check: Passed (Healthy)",
            "detail": "Windows continuously monitors the drive controller and has detected zero critical hardware faults or imminent failure warnings.",
        })
    elif health.lower() == "warning":
        reasons.append({
            "state": "WARNING",
            "title": f"Windows Storage Health Warning ({health})",
            "detail": "Windows detected early signs of degradation or intermittent errors. Back up important data soon.",
        })
    else:
        reasons.append({
            "state": "CRITICAL",
            "title": f"Drive Health Alert ({health})",
            "detail": "Windows reported an unhealthy drive state. Back up critical files immediately and plan a replacement.",
        })

    if "ok" in op_stat.lower():
        reasons.append({
            "state": "OK",
            "title": f"Operational Status: {op_stat}",
            "detail": "The disk is online, responding normally to read/write commands, and has no degraded or lost storage regions.",
        })
    elif op_stat and op_stat.lower() != "unknown":
        reasons.append({
            "state": "WARNING",
            "title": f"Operational Status: {op_stat}",
            "detail": "The drive reported a non-standard operational state. Monitor performance and check Windows Event Log for disk errors.",
        })

    if wmi_stat:
        is_wmi_ok = wmi_stat.lower() == "ok"
        reasons.append({
            "state": "OK" if is_wmi_ok else "WARNING",
            "title": f"Hardware Device Self-Test: {wmi_stat}",
            "detail": (
                "Windows Hardware Manager confirms the physical drive initialized cleanly with no reported I/O controller errors."
                if is_wmi_ok
                else f"Windows Hardware Manager reported status '{wmi_stat}' for this drive."
            ),
        })

    media_u = media.upper()
    bus_u = bus.upper()
    if "SSD" in media_u or "NVME" in bus_u:
        reasons.append({
            "state": "INFO",
            "title": f"Storage Technology: {bus} {media}" if bus_u not in ("UNKNOWN", "") else f"Storage Technology: {media}",
            "detail": "Solid-state flash storage has no moving mechanical parts, offering faster access latency and higher shock resistance than mechanical hard drives.",
        })
    elif "HDD" in media_u:
        reasons.append({
            "state": "INFO",
            "title": f"Storage Technology: {bus} HDD",
            "detail": "Mechanical hard disk drive with spinning platters. Keep backups current and avoid sudden shocks while powered on.",
        })

    if rel:
        temp = rel.get("temperature_c")
        wear = rel.get("wear_pct")
        r_err = rel.get("read_errors_uncorrected")
        w_err = rel.get("write_errors_uncorrected")
        poh = rel.get("power_on_hours")
        if temp is not None:
            t_state = "OK" if temp < 55 else ("WARNING" if temp < 70 else "CRITICAL")
            reasons.append({
                "state": t_state,
                "title": f"Drive Temperature: {temp} °C",
                "detail": (
                    "Within safe operating range (under 55 °C)."
                    if t_state == "OK"
                    else "Drive temperature is elevated — ensure laptop vents or PC case airflow are unobstructed."
                ),
            })
        if wear is not None:
            w_state = "OK" if wear < 75 else ("WARNING" if wear < 90 else "CRITICAL")
            reasons.append({
                "state": w_state,
                "title": f"SSD Flash Wear Level: {wear}% used ({max(0, 100 - wear)}% life remaining)",
                "detail": (
                    "Flash memory cells have substantial write endurance remaining."
                    if w_state == "OK"
                    else "Flash endurance is getting low — plan a drive upgrade in the near future."
                ),
            })
        if r_err is not None or w_err is not None:
            tot_err = int(r_err or 0) + int(w_err or 0)
            reasons.append({
                "state": "OK" if tot_err == 0 else "WARNING",
                "title": f"Uncorrected Read / Write Errors: {tot_err}",
                "detail": (
                    "Zero unreadable or corrupted sectors reported by the drive controller."
                    if tot_err == 0
                    else f"Drive logged {tot_err} uncorrected error(s) — back up your data and monitor closely."
                ),
            })
        if poh is not None and poh > 0:
            days = round(poh / 24.0, 1)
            reasons.append({
                "state": "INFO",
                "title": f"Power-On Time: {poh:,} hours (~{days} days)",
                "detail": "Total cumulative time this drive has been powered on since manufacture.",
            })
    else:
        if health.lower() == "healthy":
            detail = (
                "Low-level temperature and flash wear counters require Administrator privileges on Windows. "
                "All standard Windows health and operational checks passed."
            )
        else:
            detail = "Extended S.M.A.R.T. reliability counters are unavailable for this drive."
        reasons.append({
            "state": "INFO",
            "title": "Deep S.M.A.R.T. Sensors (Temp / Wear): Standard User Mode",
            "detail": detail,
        })

    return reasons


def is_reparse_or_symlink(path: Path, st: os.stat_result | None = None) -> bool:
    """Return True if path is a symlink, Windows junction, or NTFS reparse point."""
    if st is None:
        try:
            st = os.lstat(path)
        except OSError:
            return False
    if stat.S_ISLNK(st.st_mode):
        return True
    attrs = getattr(st, "st_file_attributes", None)
    if attrs is not None:
        return bool(attrs & _FILE_ATTRIBUTE_REPARSE_POINT)
    return bool(hasattr(os.path, "isjunction") and os.path.isjunction(path))


def _measure_dir_bytes(directory: Path, own_mei_norm: str | None) -> int:
    total = 0
    try:
        with os.scandir(directory) as it:
            entries = list(it)
    except OSError as exc:
        logger.debug("Could not scan directory %s: %s", directory, exc)
        return 0
    for entry in entries:
        p = Path(entry.path)
        try:
            st = os.lstat(p)
        except OSError as exc:
            logger.debug("Could not stat %s: %s", p, exc)
            continue
        if is_reparse_or_symlink(p, st):
            continue
        if own_mei_norm is not None:
            try:
                if os.path.normcase(str(p.resolve())) == own_mei_norm:
                    continue
            except OSError as exc:
                logger.debug("Could not resolve %s for _MEIPASS comparison: %s", p, exc)
        if stat.S_ISREG(st.st_mode):
            total += st.st_size
        elif stat.S_ISDIR(st.st_mode):
            total += _measure_dir_bytes(p, own_mei_norm)
    return total


def get_temp_folder_stats() -> dict[str, Any]:
    """Measure cleanable user %TEMP% size (excluding _MEIPASS and links) and identify system/temp drives."""
    from .fixes import resolve_safe_temp_dir

    sys_drive = (os.environ.get("SYSTEMDRIVE") or "C:").strip().upper()
    if len(sys_drive) == 1:
        sys_drive += ":"

    temp_dir = resolve_safe_temp_dir()
    temp_drive = (temp_dir.drive if temp_dir else sys_drive).strip().upper() or sys_drive

    # Exclude our own PyInstaller extraction directory so runtime files are never counted as temp junk.
    own_mei_norm: str | None = None
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        try:
            own_mei_norm = os.path.normcase(str(Path(meipass).resolve()))
        except OSError as exc:
            logger.debug("Could not resolve _MEIPASS path: %s", exc)

    total_bytes = _measure_dir_bytes(temp_dir, own_mei_norm) if temp_dir is not None else 0
    return {
        "system_drive": sys_drive,
        "temp_drive": temp_drive,
        "temp_size_mb": round(total_bytes / (1024 * 1024), 1),
    }


def _collect_logical_disks() -> list[DiskInfo]:
    disks: list[DiskInfo] = []
    for drv_letter in get_fixed_drive_letters():
        drv = f"{drv_letter}\\"
        if os.path.exists(drv):
            try:
                u = shutil.disk_usage(drv)
                if u.total > 0:
                    disks.append({
                        "drive": drv_letter,
                        "total_gb": round(u.total / (1024**3), 1),
                        "free_gb": round(u.free / (1024**3), 1),
                        "used_pct": round((u.used / u.total) * 100, 1),
                    })
            except OSError as exc:
                logger.debug("Could not read logical disk usage for %s: %s", drv, exc)
    return disks


def default_system_info(sanitize: bool = False) -> SystemInfo:
    """Return a safe default SystemInfo skeleton for fallback or error recovery."""
    temp_stats = get_temp_folder_stats()
    return {
        "hostname": REDACTED_HOSTNAME if sanitize else socket.gethostname(),
        "os": f"{platform.system()} {platform.release()}",
        "architecture": platform.machine(),
        "computer_model": "Windows PC",
        "motherboard": {"manufacturer": "Unknown", "product": "Unknown", "version": ""},
        "bios": {"manufacturer": "", "version": "Unknown", "release_date": ""},
        "cpu_cores": os.cpu_count() or 0,
        "cpu_physical_cores": 0,
        "cpu_logical_processors": os.cpu_count() or 0,
        "cpu_name": "Unknown CPU",
        "cpu_max_clock_mhz": 0,
        "cpu_l2_kb": 0,
        "cpu_l3_kb": 0,
        "cpu_socket": "",
        "cpu_load_pct": 0.0,
        "gpus": [],
        "ram_total_gb": 0.0,
        "ram_used_gb": 0.0,
        "ram_used_pct": 0.0,
        "ram_details": {
            "slots_total": 0,
            "slots_used": 0,
            "max_capacity_gb": 0,
            "total_installed_gb": 0.0,
            "memory_type": "RAM",
            "configured_speed_mhz": 0,
            "modules": [],
        },
        "uptime_hours": 0.0,
        "startup_apps_count": 0,
        "system_drive": temp_stats["system_drive"],
        "temp_drive": temp_stats["temp_drive"],
        "temp_size_mb": temp_stats["temp_size_mb"],
        "disks": _collect_logical_disks(),
        "physical_disks": [],
        "battery": {"present": False, "status": "Desktop / AC Power (No Battery)"},
    }


def collect_system_and_hardware(sanitize: bool = False) -> SystemInfo:
    """Collect OS, CPU, GPU, RAM, storage, battery, and BIOS inventory."""
    info = default_system_info(sanitize=sanitize)
    data = run_ps_script_json("collect_system.ps1", timeout=18)

    if isinstance(data, dict):
        if data.get("os_caption"):
            info["os"] = data["os_caption"]
        if isinstance(data.get("os_details"), dict):
            info["os_details"] = data["os_details"]
        if data.get("computer_model"):
            info["computer_model"] = data["computer_model"]
        info["chassis_type"] = _CHASSIS_MAP.get(int(data.get("chassis_code") or 0), "PC")
        if isinstance(data.get("motherboard"), dict):
            mb_d = dict(data["motherboard"])
            if sanitize and has_real_serial(mb_d.get("serial")):
                mb_d["serial"] = "MASKED"
            info["motherboard"] = mb_d  # type: ignore[typeddict-item]
        if isinstance(data.get("bios"), dict):
            info["bios"] = data["bios"]

        info["cpu_name"] = data.get("cpu_name") or info["cpu_name"]
        info["cpu_manufacturer"] = data.get("cpu_manufacturer") or "Unknown"
        info["cpu_caption"] = data.get("cpu_caption") or ""
        info["cpu_current_clock_mhz"] = int(data.get("cpu_current_clock_mhz") or 0)
        info["cpu_virtualization"] = data.get("cpu_virtualization")
        info["cpu_address_width"] = int(data.get("cpu_address_width") or 64)
        info["cpu_physical_cores"] = int(data.get("cpu_physical_cores") or 0)
        info["cpu_logical_processors"] = int(data.get("cpu_logical_processors") or info["cpu_cores"])
        info["cpu_max_clock_mhz"] = int(data.get("cpu_max_clock_mhz") or 0)
        info["cpu_l2_kb"] = int(data.get("cpu_l2_kb") or 0)
        info["cpu_l3_kb"] = int(data.get("cpu_l3_kb") or 0)
        info["cpu_socket"] = data.get("cpu_socket") or ""
        info["cpu_load_pct"] = float(data.get("cpu_load", 0.0) or 0.0)

        raw_gpus = data.get("gpus") or []
        info["gpus"] = raw_gpus if isinstance(raw_gpus, list) else [raw_gpus]

        info["ram_total_gb"] = float(data.get("ram_total_gb", 0.0) or 0.0)
        info["ram_used_gb"] = float(data.get("ram_used_gb", 0.0) or 0.0)
        info["ram_used_pct"] = float(data.get("ram_used_pct", 0.0) or 0.0)
        info["uptime_hours"] = float(data.get("uptime_hours", 0.0) or 0.0)
        info["startup_apps_count"] = int(data.get("startup_count", 0) or 0)

        raw_mods = data.get("ram_modules") or []
        if not isinstance(raw_mods, list):
            raw_mods = [raw_mods]
        parsed_mods = []
        for idx, m in enumerate(raw_mods, 1):
            if not isinstance(m, dict):
                continue
            smbios_code = int(m.get("smbios_type") or 0)
            ff_code = int(m.get("form_factor") or 0)
            dw = int(m.get("data_width") or 0)
            tw = int(m.get("total_width") or 0)
            ecc = "ECC" if (dw > 0 and tw > dw) else "Non-ECC"
            volt_mv = int(m.get("voltage_mv") or 0)
            volt_str = f"{volt_mv / 1000:.2f} V" if volt_mv > 0 else "N/A"
            serial_val = m.get("serial") or ""
            if sanitize and has_real_serial(serial_val):
                serial_val = "MASKED"
            parsed_mods.append({
                "slot_index": idx,
                "device_locator": m.get("device_locator") or f"Slot {idx}",
                "bank_label": m.get("bank_label") or "",
                "manufacturer": m.get("manufacturer") or "Unknown",
                "part_number": m.get("part_number") or "N/A",
                "serial": serial_val or "N/A",
                "capacity_gb": float(m.get("capacity_gb") or 0),
                "memory_type": _SMBIOS_MEM_TYPE.get(smbios_code, f"DDR (Type {smbios_code})" if smbios_code else "RAM"),
                "form_factor": _FORM_FACTOR_MAP.get(ff_code, "DIMM"),
                "speed_mhz": int(m.get("speed_mhz") or 0),
                "configured_speed_mhz": int(m.get("configured_speed_mhz") or m.get("speed_mhz") or 0),
                "voltage": volt_str,
                "data_width": f"{dw}-bit ({ecc})" if dw > 0 else "N/A",
            })

        total_inst = round(sum(x["capacity_gb"] for x in parsed_mods), 1)
        mem_types = sorted({x["memory_type"] for x in parsed_mods if x["memory_type"]})
        cfg_speeds = [x["configured_speed_mhz"] for x in parsed_mods if x["configured_speed_mhz"] > 0]
        info["ram_details"] = {
            "slots_total": max(int(data.get("ram_slots_total") or 0), len(parsed_mods)),
            "slots_used": len(parsed_mods),
            "max_capacity_gb": int(data.get("ram_max_gb") or 0),
            "total_installed_gb": total_inst or round(info["ram_total_gb"], 1),
            "memory_type": " / ".join(mem_types) if mem_types else "RAM",
            "configured_speed_mhz": min(cfg_speeds) if cfg_speeds else 0,
            "modules": parsed_mods,
        }

        pd_raw = data.get("physical_disks") or []
        pd_list = pd_raw if isinstance(pd_raw, list) else [pd_raw]
        fast_disks = discover_physical_disks_fast()
        fast_by_index = {fd["index"]: fd for fd in fast_disks}
        used_fast_indices: set[int] = set()
        enriched_pds = []
        for pd in pd_list:
            if not isinstance(pd, dict):
                continue
            if sanitize and has_real_serial(pd.get("serial")):
                pd["serial"] = "MASKED"
            # Populate physical drive temperature without Administrator privileges via Win32 IOCTL.
            rel = pd.get("reliability") if isinstance(pd.get("reliability"), dict) else None
            if not rel or rel.get("temperature_c") is None:
                match_idx: int | None = None
                raw_id = pd.get("index") if pd.get("index") is not None else pd.get("device_id")
                if raw_id is not None and str(raw_id).strip().isdigit():
                    cand_idx = int(str(raw_id).strip())
                    if cand_idx in fast_by_index and cand_idx not in used_fast_indices:
                        match_idx = cand_idx
                if match_idx is None:
                    p_nm = str(pd.get("name") or "").strip().lower()
                    if p_nm:
                        for fd in fast_disks:
                            if fd["index"] in used_fast_indices:
                                continue
                            fd_model = str(fd.get("model") or "").strip().lower()
                            if fd_model and (fd_model == p_nm or p_nm in fd_model or fd_model in p_nm):
                                match_idx = fd["index"]
                                break
                if match_idx is not None:
                    used_fast_indices.add(match_idx)
                    d_tc, _ = read_disk_temp_c(match_idx)
                    if d_tc is not None:
                        if rel is None:
                            rel = {}
                        rel["temperature_c"] = round(d_tc)
                        pd["reliability"] = rel
            pd["health_reasons"] = _build_disk_health_explanation(pd)
            enriched_pds.append(pd)
        info["physical_disks"] = enriched_pds

        if isinstance(data.get("battery"), dict):
            info["battery"] = data["battery"]

    return info
