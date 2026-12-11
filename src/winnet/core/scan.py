"""Full diagnostic scan orchestrator with per-stage error resilience."""

from __future__ import annotations

import datetime as dt
import http.client
import logging
import subprocess
import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from typing import Any, TypeVar

from ..version import __version__
from .connectivity import ping_with_jitter, run_mini_traceroute, run_port_checks
from .dns import run_dns_benchmark
from .events import collect_processes_and_events
from .models import NetworkInfo, PingResult, ProcessesEvents, Report, ScanError, SpeedTestResult
from .network import collect_network_and_wifi
from .privacy import sanitize_report
from .speedtest import (
    run_download_speed,
    run_upload_speed,
    select_best_speedtest_server,
    skipped_speedtest_result,
)
from .system import _collect_logical_disks, collect_system_and_hardware, default_system_info, get_temp_folder_stats
from .triage import build_ticket_summary, evaluate_score_and_triage

logger = logging.getLogger(__name__)

ProgressCallback = Callable[[int, int, str], None]
_T = TypeVar("_T")

_COLLECTOR_ERRORS = (
    OSError,
    RuntimeError,
    ValueError,
    TypeError,
    KeyError,
    AttributeError,
    LookupError,
    ArithmeticError,
    subprocess.SubprocessError,
    http.client.HTTPException,
)


def _default_network_info() -> NetworkInfo:
    return {
        "adapter": "Unknown",
        "link_speed": "N/A",
        "mac_address": "",
        "local_ip": "N/A",
        "gateway": None,
        "gateway_display": "N/A",
        "dns_servers": [],
        "wifi": {"connected": False},
        "isp_info": {"isp": "Unknown ISP", "city": "", "public_ip": "N/A"},
    }


def _default_processes_events() -> ProcessesEvents:
    return {"top_ram": [], "top_cpu": [], "event_errors": []}


def _default_ping(target: str, label: str) -> PingResult:
    return {
        "label": label,
        "target": target,
        "reachable": False,
        "loss_pct": 100,
        "avg_ms": None,
        "min_ms": None,
        "max_ms": None,
        "jitter_ms": None,
    }


def _default_failed_speedtest() -> SpeedTestResult:
    return {
        "ok": False,
        "skipped": False,
        "download_mbps": None,
        "upload_mbps": None,
        "ping_ms": None,
        "jitter_ms": None,
        "server_label": "",
        "server_sponsor": "",
        "server_location": "",
        "engine": "",
        "seconds": 0.0,
        "bytes_down": 0,
        "bytes_up": 0,
    }


def run_diagnostic_scan(
    sanitize: bool = False,
    progress_cb: ProgressCallback | None = None,
    include_speedtest: bool = False,
    external_lookups: bool = True,
) -> Report:
    """Run all diagnostic stages, isolate collector failures, and assemble a complete report."""
    total_steps = 5 if include_speedtest else 3
    errors: list[ScanError] = []
    errors_lock = threading.Lock()

    def step(n: int, msg: str) -> None:
        if progress_cb:
            progress_cb(n, total_steps, msg)

    def safe_collect(
        stage: str,
        default_factory: Callable[[], _T],
        fn: Callable[..., _T],
        *args: Any,
        **kwargs: Any,
    ) -> _T:
        try:
            return fn(*args, **kwargs)
        except _COLLECTOR_ERRORS as exc:
            logger.warning("Diagnostic stage '%s' failed: %s", stage, exc, exc_info=True)
            with errors_lock:
                errors.append({"stage": stage, "message": str(exc) or type(exc).__name__})
            return default_factory()

    # Collect raw values during the scan; if sanitize=True, sanitize_report scrubs the full
    # report at the end so real hostnames/IPs/SSIDs are also redacted from event logs and alerts.
    step(1, "Scanning hardware, processes, Windows Event Log, and active network...")
    with ThreadPoolExecutor(max_workers=3) as pool:
        f_sys = pool.submit(
            safe_collect,
            "system",
            lambda: default_system_info(sanitize=False),
            collect_system_and_hardware,
            False,
        )
        f_pev = pool.submit(
            safe_collect,
            "processes_events",
            _default_processes_events,
            collect_processes_and_events,
        )
        f_net = pool.submit(
            safe_collect,
            "network",
            _default_network_info,
            collect_network_and_wifi,
            False,
            external_lookups,
        )
        sys_info = f_sys.result()
        proc_ev = f_pev.result()
        net_cfg = f_net.result()

    step(2, "Testing ping, jitter, DNS benchmark, outbound ports, and route path...")
    gateway = net_cfg.get("gateway")
    dns_servers = list(net_cfg.get("dns_servers") or [])
    with ThreadPoolExecutor(max_workers=6) as pool:
        gw_fut = (
            pool.submit(
                safe_collect,
                "ping_gateway",
                lambda: _default_ping(str(gateway), "Default Gateway"),
                ping_with_jitter,
                str(gateway),
                "Default Gateway",
                4,
            )
            if gateway
            else None
        )
        cf_fut = pool.submit(
            safe_collect,
            "ping_cloudflare",
            lambda: _default_ping("1.1.1.1", "Cloudflare (ISP Routing)"),
            ping_with_jitter,
            "1.1.1.1",
            "Cloudflare (ISP Routing)",
            4,
        )
        gg_fut = pool.submit(
            safe_collect,
            "ping_google",
            lambda: _default_ping("google.com", "Google (Public Web)"),
            ping_with_jitter,
            "google.com",
            "Google (Public Web)",
            4,
        )
        dns_fut = pool.submit(
            safe_collect,
            "dns_benchmark",
            list,
            run_dns_benchmark,
            dns_servers,
            False,
            external_lookups,
        )
        prt_fut = pool.submit(safe_collect, "port_checks", list, run_port_checks)
        tr_fut = pool.submit(safe_collect, "traceroute", list, run_mini_traceroute, "1.1.1.1", 8, False)

        pings: list[PingResult] = []
        if gw_fut is not None:
            pings.append(gw_fut.result())
        cf_res = cf_fut.result()
        gg_res = gg_fut.result()
        pings.append(cf_res)
        pings.append(gg_res)
        dns_bench = dns_fut.result()
        port_checks = prt_fut.result()
        traceroute = tr_fut.result()

    if include_speedtest:
        step(3, "Selecting test server and measuring download speed...")
        srv = safe_collect("speedtest_server", lambda: None, select_best_speedtest_server)
        if srv is not None:
            dl_res = safe_collect(
                "speedtest_download",
                lambda: {"ok": False, "mbps": None, "seconds": 0.0, "bytes": 0},
                run_download_speed,
                srv,
                4.5,
            )
            dl_srv = dl_res.get("server")
            if isinstance(dl_srv, dict):
                srv = dl_srv
            step(4, f"Measuring upload speed ({srv['sponsor']})...")
            ul_res = safe_collect(
                "speedtest_upload",
                lambda: {"ok": False, "mbps": None, "seconds": 0.0, "bytes": 0},
                run_upload_speed,
                srv,
                4.5,
            )
            ul_srv = ul_res.get("server")
            if isinstance(ul_srv, dict) and (ul_res.get("ok") or not dl_res.get("ok")):
                srv = ul_srv

            best_ping_ms = srv.get("ping_ms")
            best_jitter_ms = srv.get("jitter_ms")
            if best_ping_ms is None:
                best_ping_ms = cf_res["avg_ms"] if cf_res["avg_ms"] is not None else gg_res["avg_ms"]
                best_jitter_ms = cf_res["jitter_ms"] if cf_res["avg_ms"] is not None else gg_res["jitter_ms"]
            if best_ping_ms is None:
                ok_port = next((p for p in port_checks if p["ok"]), None)
                if ok_port:
                    best_ping_ms = ok_port["ms"]
                    best_jitter_ms = 0.0

            speed_test: SpeedTestResult = {
                "ok": bool(dl_res["ok"] or ul_res["ok"]),
                "skipped": False,
                "download_mbps": dl_res["mbps"],
                "upload_mbps": ul_res["mbps"],
                "ping_ms": best_ping_ms,
                "jitter_ms": best_jitter_ms,
                "server_label": srv["label"],
                "server_sponsor": srv["sponsor"],
                "server_location": srv["location"],
                "engine": "Speedtest Global" if srv.get("mode") == "ookla" else "Cloudflare Anycast",
                "seconds": round(float(dl_res["seconds"]) + float(ul_res["seconds"]), 1),
                "bytes_down": int(dl_res.get("bytes", 0)),
                "bytes_up": int(ul_res.get("bytes", 0)),
            }
        else:
            step(4, "Speed test server unavailable; skipping upload stage...")
            speed_test = _default_failed_speedtest()
        step(5, "Calculating health score and recommendations...")
    else:
        speed_test = skipped_speedtest_result()
        step(3, "Calculating health score and recommendations...")

    public_network: NetworkInfo = {
        k: v for k, v in net_cfg.items() if k != "gateway"
    }  # type: ignore[assignment]

    report: Report = {
        "app_version": __version__,
        "generated_at": dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "sanitized": False,
        "system": sys_info,
        "processes_events": proc_ev,
        "network": public_network,
        "pings": pings,
        "dns_benchmark": dns_bench,
        "port_checks": port_checks,
        "traceroute": traceroute,
        "speed_test": speed_test,
        "health_score": 0,
        "overall_status": "UNKNOWN",
        "findings": [],
        "errors": errors,
        "ticket_summary": "",
    }

    recalculate_triage(report)

    if sanitize:
        return sanitize_report(report)  # type: ignore[return-value]
    return report


def recalculate_triage(report: dict[str, Any]) -> dict[str, Any]:
    """Recalculate health score, findings, and ticket summary in-place without touching storage."""
    score, status, findings = evaluate_score_and_triage(report)
    report["health_score"] = score
    report["overall_status"] = status
    report["findings"] = findings
    report["ticket_summary"] = build_ticket_summary(report)
    return report


def refresh_storage_and_triage(
    report: dict[str, Any],
    temp_just_cleaned: bool = False,
    temp_size_mb: float | None = None,
) -> dict[str, Any]:
    """Re-measure logical disk space (and optionally %TEMP% size) and recalculate score, alerts, and summary."""
    sys_i = report.get("system")
    if isinstance(sys_i, dict):
        if temp_size_mb is not None:
            sys_i["temp_size_mb"] = round(float(temp_size_mb), 1)
        else:
            tstats = get_temp_folder_stats()
            sys_i["system_drive"] = tstats["system_drive"]
            sys_i["temp_drive"] = tstats["temp_drive"]
            sys_i["temp_size_mb"] = tstats["temp_size_mb"]
        if temp_just_cleaned:
            sys_i["temp_just_cleaned"] = True
        sys_i["disks"] = _collect_logical_disks()

    return recalculate_triage(report)
