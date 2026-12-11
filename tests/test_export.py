"""Unit tests for JSON and standalone HTML report exporters."""

from __future__ import annotations

import json
from typing import Any

from winnet.core.export import export_json, export_standalone_html
from winnet.version import APP_NAME, __version__


def _xss_report(*, sanitized: bool = False) -> dict[str, Any]:
    payload = "<script>alert(1)</script>"
    return {
        "app_version": __version__,
        "generated_at": "2026-12-04 12:00:00",
        "sanitized": sanitized,
        "health_score": 82,
        "overall_status": "WARNING",
        "system": {
            "hostname": f"PC-{payload}",
            "os": "Windows 11",
            "cpu_name": "Ryzen 7",
            "cpu_load_pct": 14.0,
            "ram_used_gb": 8.0,
            "ram_total_gb": 32.0,
            "ram_used_pct": 25.0,
            "uptime_hours": 5.5,
            "disks": [{"drive": "C:", "free_gb": 120.0, "total_gb": 500.0, "used_pct": 76.0}],
        },
        "network": {
            "adapter": "Ethernet",
            "link_speed": "1 Gbps",
            "isp_info": {"isp": "Test ISP", "city": "Bucharest, RO", "public_ip": "198.51.100.xxx"},
        },
        "speed_test": {
            "ok": False,
            "skipped": True,
            "download_mbps": None,
            "upload_mbps": None,
            "ping_ms": None,
            "jitter_ms": None,
            "bytes_down": 0,
            "bytes_up": 0,
        },
        "pings": [{"label": "Cloudflare", "target": "1.1.1.1", "avg_ms": 9.0, "jitter_ms": 0.5, "loss_pct": 0}],
        "dns_benchmark": [{"provider": "Cloudflare", "server": "1.1.1.1", "ok": True, "avg_ms": 8.0, "is_fastest": True}],
        "port_checks": [{"service": "HTTPS Web (TCP/443)", "target": "google.com:443", "ok": True, "ms": 15.0}],
        "traceroute": [{"hop": 1, "ip": "192.168.1.xxx", "avg_ms": 1.0, "status": "OK"}],
        "processes_events": {
            "top_ram": [],
            "top_cpu": [],
            "event_errors": [
                {
                    "time": "2026-12-04 11:00",
                    "level": "ERROR",
                    "source": f"App-{payload}",
                    "event_id": 1000,
                    "message": f"Crash detail {payload}",
                },
            ],
        },
        "findings": [
            {
                "severity": "WARNING",
                "category": "Test",
                "title": f"Finding {payload}",
                "detail": f"Detail {payload}",
                "action": f"Action {payload}",
                "fixable": False,
                "fix_action": None,
            },
        ],
        "errors": [],
        "ticket_summary": f"Summary {payload}",
    }


def test_export_json_has_version_and_schema() -> None:
    report = _xss_report(sanitized=True)
    raw = export_json(report)
    parsed = json.loads(raw)
    assert parsed["app_version"] == __version__
    assert parsed["schema_version"] == 2
    assert parsed["sanitized"] is True
    assert parsed["health_score"] == 82


def test_export_html_escapes_script_tags_and_includes_sections() -> None:
    html_out = export_standalone_html(_xss_report(sanitized=False))
    assert "<script>" not in html_out
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html_out
    assert f"{APP_NAME} v{__version__}" in html_out
    assert "Privacy Mode: ON" not in html_out
    for section in (
        "System Overview",
        "Health Alerts",
        "Speed &amp; Connectivity",
        "DNS Benchmark",
        "Outbound Ports",
        "Mini-Traceroute",
        "Recent Windows Event Log Errors",
        "Ticket-Ready Summary",
    ):
        assert section in html_out


def test_export_html_shows_privacy_mode_badge_when_sanitized() -> None:
    html_out = export_standalone_html(_xss_report(sanitized=True))
    assert "Privacy Mode: ON" in html_out
    assert "<script>" not in html_out


def test_export_html_renders_partial_scan_warnings_and_event_cap() -> None:
    rep = _xss_report(sanitized=False)
    rep["findings"] = []
    rep["errors"] = [
        {"stage": "network", "message": "Adapter query timed out <script>bad()</script>"},
    ]
    rep["processes_events"]["event_errors"] = [
        {
            "time": f"2026-12-04 11:{i:02d}",
            "level": "ERROR",
            "source": "AppCrash",
            "event_id": 1000 + i,
            "message": f"Event #{i}",
        }
        for i in range(20)
    ]
    html_out = export_standalone_html(rep)
    assert "<script>" not in html_out
    assert "Partial Scan Warnings" in html_out
    assert "Adapter query timed out &lt;script&gt;bad()&lt;/script&gt;" in html_out
    assert "No health findings reported." in html_out
    assert "Showing 15 of 20 events" in html_out
    assert "Event #14" in html_out
    assert "Event #15" not in html_out
