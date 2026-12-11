"""Windows Event Log collection (last 48h) and plain-English event analysis."""

from __future__ import annotations

import logging
import re
from typing import Any

from .models import EventAnalysis, ProcessesEvents
from .processes import _resolve_friendly_proc_name
from .shell import run_ps_script_json

logger = logging.getLogger(__name__)


def collect_processes_and_events(hours: int = 48) -> ProcessesEvents:
    """Collect top CPU/RAM process groups and recent System/Application Event Log errors."""
    result: ProcessesEvents = {"top_ram": [], "top_cpu": [], "event_errors": []}
    bounded_hours = max(1, min(int(hours), 720))
    data = run_ps_script_json(
        "collect_processes_events.ps1",
        timeout=18,
        args=["-Hours", str(bounded_hours)],
    )
    if isinstance(data, dict):
        for k in ("top_ram", "top_cpu"):
            val = data.get(k) or []
            plist = val if isinstance(val, list) else [val]
            for proc in plist:
                if isinstance(proc, dict):
                    proc["display_name"] = _resolve_friendly_proc_name(
                        str(proc.get("name", "")),
                        str(proc.get("file_desc", "")),
                        str(proc.get("product_name", "")),
                    )
            result[k] = [p for p in plist if isinstance(p, dict)]
        ev_val = data.get("event_errors") or []
        ev_list = ev_val if isinstance(ev_val, list) else [ev_val]
        result["event_errors"] = [e for e in ev_list if isinstance(e, dict)]
    return result


_EXCEPTION_CODE_MAP: dict[str, str] = {
    "0xc0000005": "Access Violation (invalid memory read/write or pointer dereference)",
    "0xc0000409": "Stack Buffer Overrun / Fast-Fail Security Check",
    "0xc00000fd": "Stack Overflow (infinite recursion or excessive stack allocation)",
    "0xc000001d": "Illegal Instruction (unsupported CPU instruction or corrupted code)",
    "0xc0000374": "Heap Corruption (memory freed twice or overwritten)",
    "0xc0000094": "Integer Divide by Zero",
    "0xc0000006": "In-Page I/O Error (failed to read binary from disk or network share)",
    "0xc0000135": "DLL Not Found (missing dependency library)",
    "0xe0434352": "Unhandled .NET / CLR Managed Exception",
    "0xe06d7363": "Unhandled Microsoft C++ Exception",
    "0x80000003": "Breakpoint / Assertion Triggered",
    "0x80000004": "Single-Step Debugger Exception",
}


def analyze_windows_event(ev: dict[str, Any]) -> EventAnalysis:
    """Decode a Windows Event Log entry into structured fields, causes, and recommended actions."""
    eid = int(ev.get("event_id") or 0)
    src = str(ev.get("source") or "Unknown Source")
    src_l = src.lower()
    log_name = str(ev.get("log") or "System")
    level = str(ev.get("level") or "ERROR").upper()
    full_msg = str(ev.get("full_message") or ev.get("message") or "").strip()

    parsed_fields: list[tuple[str, str]] = []
    headline = f"{src} — Event ID {eid}"
    article = "an" if level[:1] in "AEIOU" else "a"
    summary = (
        f"Windows logged {article} {level} event from '{src}' in the {log_name} log. "
        "Review the raw message below for component details and context."
    )
    causes: list[str] = [
        "A software bug, outdated driver, or unexpected service interruption.",
        "Temporary system resource contention, permissions issue, or corrupted configuration file.",
    ]
    actions: list[str] = [
        "Check whether this event repeats frequently or was a single isolated occurrence.",
        "Update the related application or Windows driver if the issue recurs.",
        "Copy the event details if you need to search the exact error or attach it to an IT ticket.",
    ]

    # Event ID 1000: Application Error (Crash)
    if eid == 1000 and ("application error" in src_l or "faulting application" in full_msg.lower()):
        app_m = re.search(r"Faulting application name:\s*([^,\r\n]+)(?:,\s*version:\s*([^,\r\n]+))?", full_msg, re.I)
        mod_m = re.search(r"Faulting module name:\s*([^,\r\n]+)(?:,\s*version:\s*([^,\r\n]+))?", full_msg, re.I)
        exc_m = re.search(r"Exception code:\s*(0x[0-9a-fA-F]+)", full_msg, re.I)
        off_m = re.search(r"Fault offset:\s*(0x[0-9a-fA-F]+)", full_msg, re.I)
        pid_m = re.search(r"Faulting process id:\s*(0x[0-9a-fA-F]+|\d+)", full_msg, re.I)
        ap_m = re.search(r"Faulting application path:\s*([^\r\n]+)", full_msg, re.I)
        mp_m = re.search(r"Faulting module path:\s*([^\r\n]+)", full_msg, re.I)
        rep_m = re.search(r"Report Id:\s*([^\r\n]+)", full_msg, re.I)

        app_name = app_m.group(1).strip() if app_m else ""
        app_ver = app_m.group(2).strip() if (app_m and app_m.group(2)) else ""
        mod_name = mod_m.group(1).strip() if mod_m else ""
        mod_ver = mod_m.group(2).strip() if (mod_m and mod_m.group(2)) else ""
        exc_code = exc_m.group(1).lower() if exc_m else ""
        exc_desc = _EXCEPTION_CODE_MAP.get(exc_code, "")

        if app_name:
            headline = f"Application Crash — {app_name}"
            parsed_fields.append(("Faulting Application", f"{app_name}" + (f" (v{app_ver})" if app_ver else "")))
        else:
            headline = "Application Crash (Event ID 1000)"
        if mod_name:
            parsed_fields.append(("Faulting Module", f"{mod_name}" + (f" (v{mod_ver})" if mod_ver else "")))
        if exc_code:
            parsed_fields.append(("Exception Code", f"{exc_code} — {exc_desc}" if exc_desc else exc_code))
        if off_m:
            parsed_fields.append(("Fault Offset", off_m.group(1).strip()))
        if pid_m:
            raw_p = pid_m.group(1).strip()
            try:
                dec_p = int(raw_p, 16) if raw_p.lower().startswith("0x") else int(raw_p)
                parsed_fields.append(("Faulting Process ID", f"{dec_p} ({raw_p})"))
            except ValueError as exc:
                logger.debug("Could not parse faulting PID %r: %s", raw_p, exc)
                parsed_fields.append(("Faulting Process ID", raw_p))
        if ap_m:
            parsed_fields.append(("Application Path", ap_m.group(1).strip()))
        if mp_m:
            parsed_fields.append(("Module Path", mp_m.group(1).strip()))
        if rep_m:
            parsed_fields.append(("Windows Report ID", rep_m.group(1).strip()))

        who = app_name or "An application"
        where = f" inside module '{mod_name}'" if mod_name else ""
        why = f" due to {exc_desc.lower()}" if exc_desc else " due to an unhandled runtime error"
        summary = f"{who} terminated unexpectedly{where}{why}. This affects only that specific program and does not indicate Windows OS corruption."
        causes = [
            f"Software bug, unhandled exception, or abrupt thread termination inside {app_name or 'the application'}.",
            f"Corrupted, outdated, or incompatible runtime/plugin DLL ({mod_name or 'shared library'}).",
            "Conflicts with overlays (GPU/Discord/antivirus hooks) or corrupted user cache files.",
        ]
        actions = [
            f"Update or reinstall {app_name or 'the affected application'} if this crash happens repeatedly.",
            "If it occurred only once while closing the app, it is harmless and requires no OS repair.",
            "Temporarily disable overlays or inspect the application's crash log if it crashes during active use.",
        ]

    # Event ID 1002: Application Hang
    elif eid == 1002 and "application hang" in src_l:
        pm = re.search(r"program\s+([^\s,]+)", full_msg, re.I)
        pname = pm.group(1).strip() if pm else ""
        headline = f"Application Freeze / Hang — {pname}" if pname else "Application Freeze / Hang (Event ID 1002)"
        if pname:
            parsed_fields.append(("Frozen Program", pname))
        summary = (
            f"{pname or 'An application'} stopped responding to Windows UI messages and had to be closed or waited on."
        )
        causes = [
            "The program's main UI thread blocked on slow disk I/O, network timeout, or a deadlock.",
            "High CPU/RAM pressure or a stalled GPU/audio driver call.",
        ]
        actions = [
            "Check if a specific action inside the app triggers the freeze.",
            "Update the application and GPU/storage drivers if freezes happen frequently.",
        ]

    # Event ID 41: Kernel-Power
    elif eid == 41 and "kernel-power" in src_l:
        headline = "Unexpected Shutdown / Power Loss (Kernel-Power 41)"
        summary = (
            "Windows detected that the PC rebooted without shutting down cleanly first. "
            "This event is logged on startup after a sudden power loss, hard reset, or system crash (BSOD)."
        )
        causes = [
            "Power outage, loose power cable, or holding down the physical power/reset button.",
            "Blue Screen (BSOD) caused by a faulty driver, unstable CPU/RAM overclock (XMP), or overheating.",
            "Aging or underpowered PSU tripping under GPU/CPU load spikes.",
        ]
        actions = [
            "Check if an Event ID 1001 (BugCheck) appears adjacent to this event to identify a BSOD driver.",
            "Monitor CPU/GPU temperatures under load and verify power cables are firmly seated.",
            "If this happens under heavy load, test with stock BIOS/RAM settings and update chipset and GPU drivers.",
        ]

    # Event ID 6008: Unexpected Shutdown
    elif eid == 6008 and "eventlog" in src_l:
        headline = "Previous System Shutdown Was Unexpected (Event 6008)"
        summary = (
            "Windows recorded that the previous session ended abruptly without a normal shutdown sequence. "
            "Usually paired with Kernel-Power Event 41."
        )
        causes = [
            "Sudden power cut, forced hard reset, or system freeze/BSOD.",
        ]
        actions = [
            "Check adjacent events around the exact timestamp mentioned inside the raw message.",
            "If you forced a power-off after a freeze, inspect GPU/driver logs just before that time.",
        ]

    # Event ID 1001: BugCheck / BSOD
    elif eid == 1001 and ("bugcheck" in src_l or "wer" in src_l or "windows error reporting" in src_l):
        bc_m = re.search(r"0x[0-9a-fA-F]{8}", full_msg)
        dmp_m = re.search(r"([A-Za-z]:\\[^\r\n]+\.dmp)", full_msg, re.I)
        if bc_m:
            parsed_fields.append(("BugCheck / Stop Code", bc_m.group(0)))
        if dmp_m:
            parsed_fields.append(("Crash Dump File", dmp_m.group(1).strip()))
        headline = "System Crash / BugCheck Report (Event 1001)"
        summary = (
            "Windows generated a crash report (or BSOD minidump) after a kernel stop error or critical application crash."
        )
        causes = [
            "Faulty kernel-mode driver (GPU, network, storage, or anti-cheat driver).",
            "Unstable RAM/CPU overclock or failing memory module.",
        ]
        actions = [
            "Update GPU, network, and motherboard chipset drivers to the latest stable versions.",
            "Run Windows Memory Diagnostic or inspect the .dmp file in WinDbg if BSODs repeat.",
        ]

    # Event ID 1014: DNS Client Events
    elif eid == 1014 and "dns" in src_l:
        dom_m = re.search(r"for the name\s+([^\s]+)", full_msg, re.I)
        if dom_m:
            parsed_fields.append(("Unresolved Domain", dom_m.group(1).strip()))
        headline = "DNS Name Resolution Timeout (Event 1014)"
        summary = (
            "Windows failed to receive a timely reply from the configured DNS server while resolving a domain name."
        )
        causes = [
            "Brief Wi-Fi/Ethernet drop, router reboot, or slow ISP DNS server.",
            "VPN tunnel reconnecting or firewall blocking outbound UDP port 53.",
        ]
        actions = [
            "Compare your current DNS against Cloudflare (1.1.1.1) or Google (8.8.8.8) in the Network tab.",
            "Run Flush DNS Resolver Cache in Safe Fixes if websites fail to resolve.",
        ]

    # Storage / Disk Errors (7, 11, 51, 55, 129, 153)
    elif any(k in src_l for k in ("disk", "storahci", "stornvme", "ntfs", "volmgr")) and eid in (7, 11, 51, 55, 129, 153):
        headline = f"Storage Drive / Controller I/O Error ({src} #{eid})"
        summary = (
            "Windows encountered a disk read/write retry, controller timeout, or file-system error while communicating with a storage drive."
        )
        causes = [
            "Loose or degraded SATA data/power cable or M.2 slot contact issue.",
            "Failing SSD/HDD sectors, overheating drive, or outdated storage controller driver.",
            "NTFS file system inconsistency after an unexpected shutdown.",
        ]
        actions = [
            "Back up important data immediately if this error repeats.",
            "Check Physical Disk Health and live disk temperatures in WinNet Doctor.",
            "Reseat SATA cables and run 'chkdsk /scan' from an elevated Command Prompt.",
        ]

    # GPU Display Driver Reset (4101)
    elif eid == 4101 and ("display" in src_l or "amdkmdag" in src_l or "nvlddmkm" in src_l or "igfx" in src_l):
        headline = "GPU Display Driver Stopped Responding & Recovered (TDR 4101)"
        summary = (
            "The graphics driver froze for more than 2 seconds, so Windows Timeout Detection & Recovery (TDR) reset the GPU to avoid a full crash."
        )
        causes = [
            "Corrupted or buggy GPU driver version, or unstable GPU overclock/undervolt.",
            "GPU overheating or insufficient power delivery under sudden load.",
        ]
        actions = [
            "Perform a clean reinstall of your GPU drivers (AMD Adrenalin / NVIDIA / Intel).",
            "Watch GPU temperatures on the Dashboard and reset any GPU overclocking profiles to stock.",
        ]

    # Service Control Manager (7000, 7001, 7009, 7023, 7024, 7031, 7034)
    elif "service control manager" in src_l and eid in (7000, 7001, 7009, 7023, 7024, 7031, 7034):
        svc_m = re.search(r"The\s+(.+?)\s+service", full_msg)
        if svc_m:
            parsed_fields.append(("Affected Service", svc_m.group(1).strip()))
        headline = f"Windows Service Failure — {svc_m.group(1).strip()}" if svc_m else f"Windows Service Error (Event {eid})"
        summary = "A Windows background service failed to start, timed out, or terminated unexpectedly."
        causes = [
            "A dependent service was not running, or the service executable/config is missing after an uninstall.",
            "Third-party software service crashed or timed out during startup.",
        ]
        actions = [
            "If the service belongs to a third-party app you still use, repair or reinstall that app.",
            "Run 'sfc /scannow' in an elevated Command Prompt if it is a core Windows service.",
        ]

    # DistributedCOM (10016 / 10010)
    elif "distributedcom" in src_l and eid in (10016, 10010):
        headline = f"Windows DCOM Background Noise (Event {eid}) — Usually Harmless"
        summary = (
            "A standard Windows COM component logged a permission check or activation timeout. "
            "Microsoft documents Event 10016 as benign by design on Windows 10/11."
        )
        causes = [
            "Normal Windows background app/component permission boundary check.",
        ]
        actions = [
            "Safe to ignore unless paired with a visible feature failure.",
            "Do not manually edit Registry DCOM ACLs to silence Event 10016.",
        ]

    # WHEA-Logger Hardware Errors (18, 19)
    elif "whea-logger" in src_l:
        headline = f"Hardware Machine Check Warning/Error (WHEA #{eid})"
        summary = "The CPU, memory controller, or PCIe bus reported a hardware-level error to Windows."
        causes = [
            "Unstable CPU/RAM overclock, insufficient Vcore voltage, or aggressive XMP profile.",
            "Overheating processor, outdated motherboard BIOS, or failing PCIe/RAM hardware.",
        ]
        actions = [
            "Reset BIOS overclock/undervolt settings to defaults and update motherboard BIOS.",
            "Check CPU/GPU temperatures and reseat RAM modules.",
        ]

    return {
        "headline": headline,
        "summary": summary,
        "causes": causes,
        "actions": actions,
        "parsed_fields": parsed_fields,
    }
