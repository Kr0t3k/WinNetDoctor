"""Ping / jitter, mini-traceroute, pure output parsers, and outbound TCP port checks."""

from __future__ import annotations

import ipaddress
import logging
import re
import socket
import time
from typing import Any

from .models import PingResult, PortCheck, TracerouteHop
from .privacy import mask_ip
from .shell import resolve_system32_exe, run_cmd

logger = logging.getLogger(__name__)

_TTL_LATENCY_RE = re.compile(r"([=<])\s*(\d+(?:[.,]\d+)?)\s*(?:ms|мс)\b", re.IGNORECASE)
_LOCALIZED_TIME_RE = re.compile(
    r"(?:time|timp|zeit|temps|tiempo|durata|czas|süre)\s*([=<])\s*(\d+(?:[.,]\d+)?)\s*ms\b",
    re.IGNORECASE,
)
_TRACERT_HOP_RE = re.compile(r"^\s*(\d+)\s+(.+)$")
_TRACERT_RTT_RE = re.compile(r"(<)?(\d+(?:[.,]\d+)?)\s*ms\b", re.IGNORECASE)
_IPV4_RE = re.compile(r"(\d{1,3}(?:\.\d{1,3}){3})")


def parse_ping_output(out: str, returncode: int = 0) -> dict[str, Any]:
    """Parse Windows ping output across locales into latency, jitter, and loss metrics."""
    res: dict[str, Any] = {
        "reachable": False,
        "loss_pct": 100,
        "min_ms": None,
        "avg_ms": None,
        "max_ms": None,
        "jitter_ms": None,
    }
    if not out:
        return res

    loss_m = re.search(r"\([^)]*?(\d+)\s*%", out)
    if loss_m:
        res["loss_pct"] = int(loss_m.group(1))

    # Reply lines across Windows locales contain a TTL token and a millisecond token.
    times: list[float] = []
    for line in out.splitlines():
        if "TTL" in line.upper():
            match = _TTL_LATENCY_RE.search(line)
            if match:
                val = 0.5 if match.group(1) == "<" else float(match.group(2).replace(",", "."))
                times.append(val)

    if not times:
        for match in _LOCALIZED_TIME_RE.finditer(out):
            val = 0.5 if match.group(1) == "<" else float(match.group(2).replace(",", "."))
            times.append(val)

    if times:
        res["reachable"] = True
        if not loss_m:
            res["loss_pct"] = 0
        res["min_ms"] = round(min(times), 1)
        res["max_ms"] = round(max(times), 1)
        res["avg_ms"] = round(sum(times) / len(times), 1)
        if len(times) >= 2:
            diffs = [abs(times[i] - times[i - 1]) for i in range(1, len(times))]
            res["jitter_ms"] = round(sum(diffs) / len(diffs), 1)
        else:
            res["jitter_ms"] = 0.0
    elif returncode == 0 and res["loss_pct"] < 100:
        res["reachable"] = True

    return res


def ping_with_jitter(host: str, label: str, count: int = 4) -> PingResult:
    """Ping a target host and compute min/avg/max latency, jitter, and packet loss."""
    code, out = run_cmd([resolve_system32_exe("ping.exe"), "-n", str(count), "-w", "1400", host], timeout=12)
    parsed = parse_ping_output(out, returncode=code)
    return {
        "label": label,
        "target": host,
        "reachable": parsed["reachable"],
        "loss_pct": parsed["loss_pct"],
        "avg_ms": parsed["avg_ms"],
        "min_ms": parsed["min_ms"],
        "max_ms": parsed["max_ms"],
        "jitter_ms": parsed["jitter_ms"],
    }


def _extract_hop_ip(rest: str) -> str:
    ip_m = _IPV4_RE.search(rest)
    if ip_m:
        candidate = ip_m.group(1)
        try:
            ipaddress.ip_address(candidate)
            return candidate
        except ValueError:
            pass
    for token in reversed(rest.split()):
        cleaned = token.strip("[](),")
        if ":" in cleaned:
            try:
                ipaddress.ip_address(cleaned)
                return cleaned
            except ValueError:
                continue
    return "*"


def parse_tracert_output(out: str, sanitize: bool = False) -> list[TracerouteHop]:
    """Parse Windows tracert -d output into structured hop entries."""
    hops: list[TracerouteHop] = []
    if not out:
        return hops
    for line in out.splitlines():
        match = _TRACERT_HOP_RE.match(line)
        if not match:
            continue
        hop_num = int(match.group(1))
        rest = match.group(2).strip()
        raw_ip = _extract_hop_ip(rest)
        rtts = [
            0.5 if rm.group(1) == "<" else float(rm.group(2).replace(",", "."))
            for rm in _TRACERT_RTT_RE.finditer(rest)
        ]
        disp_ip = mask_ip(raw_ip) if (sanitize and hop_num <= 2 and raw_ip != "*") else raw_ip
        avg_ms = round(sum(rtts) / len(rtts), 1) if rtts else None
        hops.append({
            "hop": hop_num,
            "ip": disp_ip,
            "avg_ms": avg_ms,
            "status": "OK" if avg_ms is not None else "TIMEOUT",
        })
    return hops


def run_mini_traceroute(target: str = "1.1.1.1", max_hops: int = 8, sanitize: bool = False) -> list[TracerouteHop]:
    """Run a bounded numeric traceroute (first N hops) to the target host."""
    _, out = run_cmd(
        [resolve_system32_exe("tracert.exe"), "-d", "-h", str(max_hops), "-w", "800", target],
        timeout=22,
    )
    return parse_tracert_output(out, sanitize=sanitize)


def run_port_checks() -> list[PortCheck]:
    """Verify outbound TCP connectivity to core DNS and HTTPS endpoints."""
    checks = [
        ("1.1.1.1", 53, "DNS (TCP/53)"),
        ("google.com", 443, "HTTPS Web (TCP/443)"),
        ("github.com", 443, "GitHub HTTPS (TCP/443)"),
        ("teams.microsoft.com", 443, "MS Teams (TCP/443)"),
    ]
    results: list[PortCheck] = []
    for host, port, svc in checks:
        t0 = time.perf_counter()
        try:
            with socket.create_connection((host, port), timeout=3):
                elapsed = round((time.perf_counter() - t0) * 1000, 1)
                results.append({"service": svc, "target": f"{host}:{port}", "ok": True, "ms": elapsed})
        except OSError as exc:
            elapsed = round((time.perf_counter() - t0) * 1000, 1)
            logger.debug("Outbound TCP check failed for %s:%s (%s): %s", host, port, svc, exc)
            results.append({"service": svc, "target": f"{host}:{port}", "ok": False, "ms": elapsed})
    return results
