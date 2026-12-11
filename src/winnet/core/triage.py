"""Health score calculation (0-100), prioritized findings, and ticket summary builder."""

from __future__ import annotations

import os
from collections.abc import Mapping
from typing import Any

from ..version import APP_NAME, __version__
from .models import Finding


def evaluate_score_and_triage(report: Mapping[str, Any]) -> tuple[int, str, list[Finding]]:
    """Compute the 0-100 health score, overall status, and prioritized findings."""
    score = 100
    findings: list[Finding] = []

    def add(
        sev: str,
        cat: str,
        title: str,
        detail: str,
        action: str,
        penalty: int = 0,
        fix_action: str | None = None,
    ) -> None:
        nonlocal score
        score = max(0, score - penalty)
        findings.append({
            "severity": sev,
            "category": cat,
            "title": title,
            "detail": detail,
            "action": action,
            "fixable": fix_action is not None,
            "fix_action": fix_action,
        })

    sys_i = report.get("system") or {}
    net_c = report.get("network") or {}
    pings = report.get("pings") or []
    dns_b = report.get("dns_benchmark") or []
    ports = report.get("port_checks") or []
    speed = report.get("speed_test") or {}
    ev_errs = (report.get("processes_events") or {}).get("event_errors") or []

    sys_drive = str(sys_i.get("system_drive") or os.environ.get("SYSTEMDRIVE") or "C:").strip().upper()
    temp_drive = str(sys_i.get("temp_drive") or sys_drive).strip().upper()
    temp_mb = float(sys_i.get("temp_size_mb") or 0.0)
    temp_just_cleaned = bool(sys_i.get("temp_just_cleaned", False))
    temp_has_junk = (not temp_just_cleaned) and (temp_mb >= 200.0)
    clean_note = (
        "Windows Temp was just cleaned (remaining files are currently in use or recent)."
        if temp_just_cleaned
        else f"Windows Temp is already small (~{temp_mb:.0f} MB)."
    )

    for d in sys_i.get("disks") or []:
        drv = str(d["drive"]).strip().upper()
        free_pct = round(100.0 - float(d["used_pct"]), 1)
        free_gb = float(d.get("free_gb", 0.0))
        is_windows_or_temp = drv in (sys_drive, temp_drive)

        if is_windows_or_temp:
            # Only offer Temp cleanup on the OS/Temp drive when %TEMP% holds >= 200 MB.
            if free_pct < 10 or free_gb < 15.0:
                if temp_has_junk:
                    add(
                        "CRITICAL",
                        "Storage",
                        f"System drive {drv} is almost full",
                        f"Only {free_gb} GB ({free_pct}%) free space left out of {d['total_gb']} GB.",
                        f"Clear stale Windows Temp files (~{temp_mb:.0f} MB) in Safe Fixes and uninstall large unused applications.",
                        20,
                        fix_action="clear_temp",
                    )
                else:
                    add(
                        "CRITICAL",
                        "Storage",
                        f"System drive {drv} is almost full",
                        f"Only {free_gb} GB ({free_pct}%) free space left out of {d['total_gb']} GB.",
                        f"{clean_note} Free space by uninstalling large unused apps, emptying Recycle Bin, or moving files to another drive.",
                        20,
                    )
            elif free_pct < 20 and free_gb < 45.0:
                if temp_has_junk:
                    add(
                        "WARNING",
                        "Storage",
                        f"Low storage space on {drv} (Windows Drive)",
                        f"{free_gb} GB ({free_pct}%) available out of {d['total_gb']} GB.",
                        f"Clear stale Windows Temp files (~{temp_mb:.0f} MB) in Safe Fixes to leave headroom for updates and paging.",
                        8,
                        fix_action="clear_temp",
                    )
                else:
                    add(
                        "WARNING",
                        "Storage",
                        f"Low storage space on {drv} (Windows Drive)",
                        f"{free_gb} GB ({free_pct}%) available out of {d['total_gb']} GB.",
                        f"{clean_note} Free space by uninstalling unused apps, emptying Recycle Bin, or moving downloads/media to another drive.",
                        8,
                    )
        else:
            # Secondary/data volumes do not host %TEMP%; use thresholds suited for larger drives.
            if free_pct < 8 and free_gb < 20.0:
                add(
                    "CRITICAL",
                    "Storage",
                    f"Data drive {drv} is almost full",
                    f"Only {free_gb} GB ({free_pct}%) free space left out of {d['total_gb']} GB.",
                    f"Remove large unused games, media, or archive files on {drv}, or empty the Recycle Bin.",
                    15,
                )
            elif free_pct < 15 and free_gb < 50.0:
                add(
                    "WARNING",
                    "Storage",
                    f"Low storage space on {drv}",
                    f"{free_gb} GB ({free_pct}%) available out of {d['total_gb']} GB.",
                    f"Consider archiving or removing large unused files on {drv} when convenient.",
                    6,
                )

    for pd in sys_i.get("physical_disks") or []:
        if pd.get("health") and str(pd["health"]).lower() != "healthy":
            add(
                "CRITICAL",
                "Hardware",
                f"Storage drive health warning ({pd['name']})",
                f"Windows reported physical disk health status as '{pd['health']}'.",
                "Back up important files immediately and inspect S.M.A.R.T. metrics or replace the drive.",
                25,
            )

    ram_pct = float(sys_i.get("ram_used_pct") or 0.0)
    if ram_pct >= 90:
        add(
            "CRITICAL",
            "Memory",
            f"Memory is nearly full ({ram_pct}%)",
            f"Using {sys_i.get('ram_used_gb', 0.0)} GB out of {sys_i.get('ram_total_gb', 0.0)} GB RAM.",
            "Close heavy processes listed under Top RAM Processes to prevent paging stalls.",
            18,
        )
    elif ram_pct >= 82:
        add(
            "WARNING",
            "Memory",
            f"High memory usage ({ram_pct}%)",
            f"Using {sys_i.get('ram_used_gb', 0.0)} GB out of {sys_i.get('ram_total_gb', 0.0)} GB RAM.",
            "Close unused browser tabs or background applications if the PC feels sluggish.",
            8,
        )

    uptime_h = float(sys_i.get("uptime_hours") or 0.0)
    if uptime_h > 168:
        add(
            "WARNING",
            "System",
            f"PC has not been restarted in {int(uptime_h // 24)} days",
            f"Total uptime: {uptime_h} hours.",
            "Restart Windows soon to apply pending updates and clear accumulated background memory.",
            5,
        )

    wifi = net_c.get("wifi") or {}
    if wifi.get("connected") and wifi.get("signal_pct") is not None and int(wifi["signal_pct"]) < 55:
        add(
            "WARNING",
            "Wi-Fi",
            f"Weak Wi-Fi signal ({wifi['signal_pct']}%)",
            f"Connected to {wifi.get('ssid')} on {wifi.get('band')}.",
            "Move closer to the access point, switch to 5 GHz/6 GHz if nearby, or use wired Ethernet.",
            10,
        )

    gw_ping = next((p for p in pings if p.get("label") == "Default Gateway"), None)
    inet_pings = [p for p in pings if p.get("label") != "Default Gateway"]
    any_inet_ok = any(p.get("reachable") for p in inet_pings)

    if gw_ping is None and not any_inet_ok:
        add(
            "CRITICAL",
            "Network",
            "No network connection detected",
            "No active default gateway was found and external internet hosts could not be reached.",
            "Connect to Wi-Fi, plug in an Ethernet cable, or disable Airplane Mode to restore network access.",
            35,
            fix_action=None,
        )
    elif gw_ping:
        if not gw_ping.get("reachable") and not any_inet_ok:
            add(
                "CRITICAL",
                "Network",
                "No connection to your router or internet",
                "Both the default gateway and external internet hosts failed to respond to ping.",
                "Check the Wi-Fi connection or Ethernet cable, restart the router, or renew your DHCP lease in Safe Fixes.",
                35,
                fix_action="renew_dhcp",
            )
        elif gw_ping.get("reachable") and int(gw_ping.get("loss_pct") or 0) >= 15:
            add(
                "CRITICAL",
                "Wi-Fi / Router",
                f"Unstable local router link ({gw_ping['loss_pct']}% packet loss)",
                "Packets are dropping between this PC and the local gateway before reaching the ISP.",
                "Check for Wi-Fi interference, inspect the Ethernet cable, restart the router, or test on wired Ethernet.",
                22,
            )

    if any_inet_ok:
        lossy = [p for p in inet_pings if int(p.get("loss_pct") or 0) > 0]
        jittery = [p for p in inet_pings if p.get("jitter_ms") is not None and float(p["jitter_ms"]) > 30]
        if lossy:
            add(
                "WARNING",
                "Internet",
                "Internet packet loss detected",
                "Some packets were lost reaching "
                + ", ".join(f"{p['target']} ({p['loss_pct']}%)" for p in lossy)
                + ".",
                "Inspect the Traceroute hops to see where loss begins, or pause bandwidth-heavy transfers.",
                12,
            )
        if jittery:
            add(
                "WARNING",
                "Video Calls",
                "Unstable ping for video calls (High Jitter)",
                "Latency fluctuates noticeably ("
                + ", ".join(f"{p['jitter_ms']} ms jitter" for p in jittery)
                + ").",
                "Voice and video calls may stutter. Pause active uploads or switch from Wi-Fi to wired Ethernet.",
                8,
            )
    elif gw_ping and gw_ping.get("reachable"):
        add(
            "CRITICAL",
            "Internet / ISP",
            "Router is reachable, but internet is down",
            "This PC can reach the local default gateway, but external internet hosts did not respond.",
            "Check ISP modem/ONT status lights, restart the modem, or contact your internet service provider.",
            35,
        )

    cur_dns = next(
        (d for d in dns_b if d.get("is_current") or str(d.get("provider", "")).startswith("Current DNS")),
        None,
    )
    fast_dns = next((d for d in dns_b if d.get("is_fastest")), None)
    if cur_dns and cur_dns.get("ok") and fast_dns and fast_dns is not cur_dns:
        cur_ms = float(cur_dns.get("avg_ms") or 0.0)
        fast_ms = float(fast_dns.get("avg_ms") or 0.0)
        diff = round(cur_ms - fast_ms, 1)
        if cur_ms > 100 and diff >= 25:
            # Flushing local cache does not speed up an upstream DNS server; recommend switching servers.
            add(
                "WARNING",
                "DNS Speed",
                f"Faster DNS available ({fast_dns['provider']} is {diff} ms quicker)",
                f"Current DNS: {cur_ms} ms vs. {fast_dns['provider']} ({fast_dns['server']}): {fast_ms} ms.",
                (
                    f"Change your DNS server to {fast_dns['server']} ({fast_dns['provider']}) in "
                    "Windows Network Adapter settings (Settings -> Network & internet -> DNS server assignment)."
                ),
                6,
                fix_action=None,
            )
    elif cur_dns and not cur_dns.get("ok"):
        add(
            "CRITICAL",
            "DNS",
            "Current DNS server is not responding",
            f"DNS server {cur_dns['server']} timed out on UDP port 53.",
            (
                "Check your router or network connection, or switch DNS to 1.1.1.1 (Cloudflare) "
                "or 8.8.8.8 (Google) in Windows Network settings."
            ),
            20,
            fix_action=None,
        )

    blocked = [p for p in ports if not p.get("ok")]
    if blocked and any_inet_ok:
        add(
            "WARNING",
            "Firewall",
            "Some outbound web/app ports appear blocked",
            "Could not connect to: " + ", ".join(p["service"] for p in blocked) + ".",
            "Check Windows Firewall, antivirus web shield, corporate proxy, or active VPN rules.",
            10,
        )

    if (
        not speed.get("skipped")
        and speed.get("ok")
        and speed.get("download_mbps") is not None
        and float(speed["download_mbps"]) < 15
    ):
        add(
            "WARNING",
            "Internet Speed",
            f"Slow download speed ({speed['download_mbps']} Mbps)",
            "Measured throughput may cause buffering during HD video streaming or large downloads.",
            "Check whether Windows Update, cloud sync, or another device is saturating the link, or test over Ethernet.",
            8,
        )

    crit_evs = [e for e in ev_errs if e.get("level") == "CRITICAL"]
    if crit_evs:
        add(
            "WARNING",
            "Windows Health",
            f"{len(crit_evs)} critical Windows error(s) in last 48h",
            f"Latest event: {crit_evs[0]['source']} (ID {crit_evs[0]['event_id']}).",
            "Open the Event Log tab to review recent crashes or unexpected shutdowns.",
            8,
        )

    if not findings:
        add(
            "OK",
            "All Good",
            "Everything looks healthy",
            "System resources, local network link, DNS, and internet connectivity all passed checks.",
            "No action needed right now.",
            0,
        )

    status = (
        "CRITICAL"
        if (score < 60 or any(f["severity"] == "CRITICAL" for f in findings))
        else ("WARNING" if (score < 85 or any(f["severity"] == "WARNING" for f in findings)) else "HEALTHY")
    )
    return score, status, findings


def build_ticket_summary(report: Mapping[str, Any]) -> str:
    """Build a compact plain-text summary suitable for IT support tickets."""
    sys_i = report.get("system") or {}
    net_c = report.get("network") or {}
    speed_test = report.get("speed_test") or {}
    dns_bench = report.get("dns_benchmark") or []
    findings = report.get("findings") or []

    score = report.get("health_score", 0)
    status = report.get("overall_status", "UNKNOWN")
    generated_at = report.get("generated_at", "")

    if speed_test.get("skipped"):
        speed_part = "Speed test: Skipped"
    else:
        dl_s = f"{speed_test['download_mbps']} Mbps" if speed_test.get("download_mbps") is not None else "N/A"
        ul_s = f"{speed_test['upload_mbps']} Mbps" if speed_test.get("upload_mbps") is not None else "N/A"
        srv_lbl = speed_test.get("server_label") or "N/A"
        speed_part = f"Server: {srv_lbl} | Down: {dl_s} / Up: {ul_s}"

    isp_info = net_c.get("isp_info") or {}
    isp_name = isp_info.get("isp") or "Unknown ISP"
    best_dns = next(
        (
            f"{d['provider']} ({d['avg_ms']}ms)"
            for d in dns_bench
            if d.get("is_fastest") and d.get("avg_ms") is not None
        ),
        "N/A",
    )
    cur_dns = next(
        (
            f"{d['avg_ms']}ms"
            for d in dns_bench
            if (d.get("is_current") or str(d.get("provider", "")).startswith("Current DNS"))
            and d.get("ok")
            and d.get("avg_ms") is not None
        ),
        "N/A",
    )
    alerts = "; ".join(f"[{f['severity']}] {f['title']}" for f in findings) or "None"
    return "\n".join([
        f"[{APP_NAME} v{__version__}] Score: {score}/100 ({status}) | Host: {sys_i.get('hostname', 'Unknown')} | {generated_at}",
        (
            f"System: {sys_i.get('os', 'Unknown')} | CPU: {sys_i.get('cpu_load_pct', 0.0)}% | "
            f"RAM: {sys_i.get('ram_used_gb', 0.0)}/{sys_i.get('ram_total_gb', 0.0)} GB "
            f"({sys_i.get('ram_used_pct', 0.0)}%) | Uptime: {sys_i.get('uptime_hours', 0.0)}h"
        ),
        (
            f"Network: {net_c.get('adapter', 'Unknown')} ({net_c.get('link_speed', 'N/A')}) | "
            f"ISP: {isp_name} | {speed_part} | DNS: {cur_dns} (Fastest: {best_dns})"
        ),
        f"Alerts: {alerts}",
    ])
