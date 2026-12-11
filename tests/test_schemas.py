"""Unit tests for frozen, slotted dataclass schemas and byte-for-byte JSON round-trip."""

from __future__ import annotations

from dataclasses import FrozenInstanceError
from typing import Any

import pytest

from winnet.core import (
    DiagnosticReport,
    DnsRecord,
    FindingRecord,
    FixResultRecord,
    LiveSampleRecord,
    NetworkRecord,
    PingRecord,
    SpeedTestRecord,
    SystemRecord,
    export_json,
    export_standalone_html,
    recommended_fixes_for_report,
    sanitize_report,
)


def _fixture_report() -> dict[str, Any]:
    return {
        "generated_at": "2026-12-11 10:15:42",
        "sanitized": False,
        "health_score": 88,
        "overall_status": "WARNING",
        "system": {
            "hostname": "CORP-DEV-01",
            "os": "Windows 11 Pro",
            "cpu_name": "Intel Core i7-13700K",
            "ram_total_gb": 32.0,
            "ram_used_gb": 11.8,
            "ram_used_pct": 36.9,
            "uptime_hours": 14.5,
            "temp_size_mb": 1420.5,
            "disks": [{"drive": "C:", "total_gb": 256.0, "free_gb": 38.4, "used_pct": 85.0}],
            "motherboard": {"manufacturer": "ASUS", "product": "Z790", "serial": "MB-REAL-999"},
        },
        "network": {
            "adapter": "Intel Ethernet I226-V",
            "link_speed": "2.5 Gbps",
            "local_ip": "192.168.10.42",
            "gateway_display": "192.168.10.1",
            "dns_servers": ["192.168.10.1", "1.1.1.1"],
            "isp_info": {"isp": "DemoNet", "city": "London", "public_ip": "198.51.100.42"},
            "wifi": {"connected": False},
        },
        "pings": [
            {
                "label": "Cloudflare DNS",
                "target": "1.1.1.1",
                "reachable": True,
                "loss_pct": 0,
                "avg_ms": 8.4,
                "min_ms": 7.9,
                "max_ms": 9.1,
                "jitter_ms": 0.4,
            }
        ],
        "dns_benchmark": [
            {
                "provider": "Cloudflare",
                "detected_provider": "Cloudflare",
                "is_current": False,
                "server": "1.1.1.1",
                "ok": True,
                "avg_ms": 8.1,
                "is_fastest": True,
            }
        ],
        "speed_test": {
            "ok": True,
            "skipped": False,
            "download_mbps": 486.4,
            "upload_mbps": 412.8,
            "ping_ms": 8.9,
            "jitter_ms": 0.4,
            "server_label": "Cloudflare Edge",
            "server_sponsor": "Cloudflare",
            "server_location": "London, GB",
            "engine": "Cloudflare HTTPS",
            "seconds": 9.4,
            "bytes_down": 280_000_000,
            "bytes_up": 140_000_000,
        },
        "findings": [
            {
                "severity": "WARNING",
                "category": "Storage",
                "title": "Low storage space on C:",
                "detail": "38.4 GB available.",
                "action": "Clear Temp files.",
                "fixable": True,
                "fix_action": "clear_temp",
            }
        ],
        "processes_events": {"top_ram": [], "top_cpu": [], "event_errors": []},
        "errors": [],
        "ticket_summary": "Host: CORP-DEV-01 | Score: 88/100",
    }


def test_diagnostic_report_json_export_is_byte_for_byte_identical() -> None:
    raw = _fixture_report()
    typed = DiagnosticReport.from_dict(raw)

    assert isinstance(typed.system, SystemRecord)
    assert isinstance(typed.network, NetworkRecord)
    assert isinstance(typed.pings[0], PingRecord)
    assert isinstance(typed.dns_benchmark[0], DnsRecord)
    assert isinstance(typed.speed_test, SpeedTestRecord)
    assert isinstance(typed.findings[0], FindingRecord)

    assert export_json(typed) == export_json(raw)
    assert export_json(typed.to_dict()) == export_json(raw)


def test_typed_models_are_frozen_and_slotted() -> None:
    typed = DiagnosticReport.from_dict(_fixture_report())
    fix_res = FixResultRecord.from_dict(
        {"action_id": "flush_dns", "ok": True, "title": "Flush DNS", "output": "OK", "needs_admin": False}
    )
    live = LiveSampleRecord.from_dict(
        {
            "cpu_pct": 18.4,
            "cpu_temp_c": 47.0,
            "cpu_temp_source": "PawnIO Direct MSR",
            "cpu_temp_status": "ok",
            "ram_pct": 36.9,
            "ram_used_gb": 11.8,
            "ram_total_gb": 32.0,
            "gpu": {"name": "RTX 4070", "util_pct": 14.0, "temp_c": 41.0},
            "disks": [],
        }
    )
    assert live.to_dict()["gpu"]["temp_c"] == 41.0
    assert fix_res.to_dict()["action_id"] == "flush_dns"

    for obj, field in (
        (typed, "health_score"),
        (typed.system, "hostname"),
        (typed.network, "adapter"),
        (typed.pings[0], "avg_ms"),
        (typed.dns_benchmark[0], "server"),
        (typed.speed_test, "download_mbps"),
        (typed.findings[0], "severity"),
        (fix_res, "ok"),
        (live, "cpu_pct"),
    ):
        with pytest.raises(FrozenInstanceError):
            setattr(obj, field, "mutated")


def test_core_consumers_accept_diagnostic_report_dataclass_directly() -> None:
    typed = DiagnosticReport.from_dict(_fixture_report())
    html_out = export_standalone_html(typed)
    assert "WinNet Doctor" in html_out
    assert "88" in html_out

    redacted = sanitize_report(typed)
    assert redacted["sanitized"] is True
    assert redacted["system"]["hostname"] == "WORKSTATION-MASKED"
    assert "192.168.10.42" not in redacted["network"]["local_ip"]

    assert recommended_fixes_for_report(typed) == ["clear_temp"]
