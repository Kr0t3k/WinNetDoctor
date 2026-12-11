"""Unit tests for health scoring, triage rules, fix_action tags, and ticket summary."""

from __future__ import annotations

from typing import Any

from winnet.core.speedtest import skipped_speedtest_result
from winnet.core.triage import build_ticket_summary, evaluate_score_and_triage
from winnet.version import APP_NAME, __version__


def _healthy_report() -> dict[str, Any]:
    return {
        "generated_at": "2026-12-04 12:00:00",
        "system": {
            "hostname": "TEST-PC",
            "os": "Windows 11",
            "cpu_load_pct": 10.0,
            "ram_used_gb": 6.0,
            "ram_total_gb": 16.0,
            "ram_used_pct": 37.5,
            "uptime_hours": 12.0,
            "system_drive": "C:",
            "temp_drive": "C:",
            "temp_size_mb": 40.0,
            "disks": [{"drive": "C:", "total_gb": 500.0, "free_gb": 250.0, "used_pct": 50.0}],
            "physical_disks": [{"name": "NVMe SSD", "health": "Healthy"}],
        },
        "network": {
            "adapter": "Ethernet",
            "link_speed": "1 Gbps",
            "wifi": {"connected": False},
            "isp_info": {"isp": "FiberNet", "city": "Bucharest, RO", "public_ip": "198.51.100.1"},
        },
        "pings": [
            {"label": "Default Gateway", "target": "192.168.1.1", "reachable": True, "loss_pct": 0, "avg_ms": 1.0, "min_ms": 1.0, "max_ms": 1.0, "jitter_ms": 0.2},
            {"label": "Cloudflare", "target": "1.1.1.1", "reachable": True, "loss_pct": 0, "avg_ms": 10.0, "min_ms": 9.0, "max_ms": 11.0, "jitter_ms": 1.0},
        ],
        "dns_benchmark": [
            {"provider": "Current DNS (Cloudflare)", "is_current": True, "server": "1.1.1.1", "ok": True, "avg_ms": 11.0, "is_fastest": True},
            {"provider": "Google DNS", "is_current": False, "server": "8.8.8.8", "ok": True, "avg_ms": 14.0, "is_fastest": False},
        ],
        "port_checks": [{"service": "HTTPS Web (TCP/443)", "target": "google.com:443", "ok": True, "ms": 20.0}],
        "speed_test": skipped_speedtest_result(),
        "processes_events": {"top_ram": [], "top_cpu": [], "event_errors": []},
    }


def test_healthy_machine_and_skipped_speedtest_not_penalized() -> None:
    report = _healthy_report()
    score, status, findings = evaluate_score_and_triage(report)
    assert score == 100
    assert status == "HEALTHY"
    assert len(findings) == 1
    assert findings[0]["severity"] == "OK"
    assert findings[0]["fixable"] is False
    assert findings[0]["fix_action"] is None


def test_system_drive_full_with_and_without_temp_junk() -> None:
    rep_junk = _healthy_report()
    rep_junk["system"]["disks"] = [{"drive": "C:", "total_gb": 250.0, "free_gb": 10.0, "used_pct": 96.0}]
    rep_junk["system"]["temp_size_mb"] = 512.0
    score, status, findings = evaluate_score_and_triage(rep_junk)
    assert status == "CRITICAL"
    assert score == 80
    assert findings[0]["fixable"] is True
    assert findings[0]["fix_action"] == "clear_temp"

    rep_clean = _healthy_report()
    rep_clean["system"]["disks"] = [{"drive": "C:", "total_gb": 250.0, "free_gb": 10.0, "used_pct": 96.0}]
    rep_clean["system"]["temp_size_mb"] = 50.0
    _, _, findings_clean = evaluate_score_and_triage(rep_clean)
    assert findings_clean[0]["fixable"] is False
    assert findings_clean[0]["fix_action"] is None


def test_secondary_data_drive_never_recommends_temp_cleanup() -> None:
    report = _healthy_report()
    report["system"]["temp_size_mb"] = 800.0
    report["system"]["disks"].append({"drive": "D:", "total_gb": 1000.0, "free_gb": 12.0, "used_pct": 98.8})
    score, status, findings = evaluate_score_and_triage(report)
    assert status == "CRITICAL"
    assert score == 85
    assert findings[0]["fixable"] is False
    assert findings[0]["fix_action"] is None
    assert "temp" not in findings[0]["action"].lower()


def test_router_down_vs_isp_down() -> None:
    rep_router = _healthy_report()
    rep_router["pings"] = [
        {"label": "Default Gateway", "target": "192.168.1.1", "reachable": False, "loss_pct": 100, "avg_ms": None, "jitter_ms": None},
        {"label": "Cloudflare", "target": "1.1.1.1", "reachable": False, "loss_pct": 100, "avg_ms": None, "jitter_ms": None},
    ]
    _, status_r, findings_r = evaluate_score_and_triage(rep_router)
    assert status_r == "CRITICAL"
    assert findings_r[0]["category"] == "Network"
    assert findings_r[0]["fixable"] is True
    assert findings_r[0]["fix_action"] == "renew_dhcp"

    rep_isp = _healthy_report()
    rep_isp["pings"] = [
        {"label": "Default Gateway", "target": "192.168.1.1", "reachable": True, "loss_pct": 0, "avg_ms": 1.0, "jitter_ms": 0.1},
        {"label": "Cloudflare", "target": "1.1.1.1", "reachable": False, "loss_pct": 100, "avg_ms": None, "jitter_ms": None},
    ]
    _, status_i, findings_i = evaluate_score_and_triage(rep_isp)
    assert status_i == "CRITICAL"
    assert findings_i[0]["category"] == "Internet / ISP"
    assert findings_i[0]["fixable"] is False
    assert findings_i[0]["fix_action"] is None


def test_high_jitter_and_critical_events() -> None:
    report = _healthy_report()
    report["pings"][1]["jitter_ms"] = 48.5
    report["processes_events"]["event_errors"] = [
        {"level": "CRITICAL", "source": "Kernel-Power", "event_id": 41},
    ]
    score, status, findings = evaluate_score_and_triage(report)
    assert status == "WARNING"
    assert score == 84
    cats = {f["category"] for f in findings}
    assert "Video Calls" in cats
    assert "Windows Health" in cats
    assert all(f["fix_action"] is None for f in findings)


def test_slow_dns_not_fixable_and_no_flush_recommendation() -> None:
    report = _healthy_report()
    report["dns_benchmark"] = [
        {"provider": "Current DNS (ISP)", "is_current": True, "server": "198.51.100.53", "ok": True, "avg_ms": 145.0, "is_fastest": False},
        {"provider": "Cloudflare", "is_current": False, "server": "1.1.1.1", "ok": True, "avg_ms": 12.0, "is_fastest": True},
    ]
    score, status, findings = evaluate_score_and_triage(report)
    assert status == "WARNING"
    assert score == 94
    dns_f = findings[0]
    assert dns_f["category"] == "DNS Speed"
    assert dns_f["fixable"] is False
    assert dns_f["fix_action"] is None
    assert "flush" not in dns_f["action"].lower()
    assert "network" in dns_f["action"].lower()


def test_unresponsive_dns_is_not_fixable_with_flush_dns() -> None:
    report = _healthy_report()
    report["dns_benchmark"][0]["ok"] = False
    report["dns_benchmark"][0]["avg_ms"] = None
    _, status, findings = evaluate_score_and_triage(report)
    assert status == "CRITICAL"
    assert findings[0]["category"] == "DNS"
    assert findings[0]["fixable"] is False
    assert findings[0]["fix_action"] is None
    assert "flush" not in findings[0]["action"].lower()
    assert "1.1.1.1" in findings[0]["action"]
    assert "8.8.8.8" in findings[0]["action"]


def test_offline_pc_without_gateway_is_critical_and_suppresses_firewall_warning() -> None:
    report = _healthy_report()
    report["pings"] = [
        {"label": "Cloudflare (ISP Routing)", "target": "1.1.1.1", "reachable": False, "loss_pct": 100, "avg_ms": None, "jitter_ms": None},
        {"label": "Google (Public Web)", "target": "google.com", "reachable": False, "loss_pct": 100, "avg_ms": None, "jitter_ms": None},
    ]
    report["port_checks"] = [
        {"service": "DNS (TCP/53)", "target": "1.1.1.1:53", "ok": False, "ms": 3000.0},
        {"service": "HTTPS Web (TCP/443)", "target": "google.com:443", "ok": False, "ms": 3000.0},
    ]
    report["dns_benchmark"] = []

    score, status, findings = evaluate_score_and_triage(report)
    assert status == "CRITICAL"
    assert score <= 65
    assert any(
        f["severity"] == "CRITICAL" and f["title"] == "No network connection detected"
        for f in findings
    )
    assert not any(f["category"] == "Firewall" for f in findings)


def test_build_ticket_summary_formats_skipped_and_completed_speedtest() -> None:
    report = _healthy_report()
    score, status, findings = evaluate_score_and_triage(report)
    report["health_score"] = score
    report["overall_status"] = status
    report["findings"] = findings

    summary_skipped = build_ticket_summary(report)
    assert f"[{APP_NAME} v{__version__}]" in summary_skipped
    assert "Score: 100/100 (HEALTHY)" in summary_skipped
    assert "Speed test: Skipped" in summary_skipped
    assert "Host: TEST-PC" in summary_skipped

    report["speed_test"] = {
        "ok": True,
        "skipped": False,
        "download_mbps": 450.2,
        "upload_mbps": 210.5,
        "ping_ms": 5.1,
        "jitter_ms": 0.4,
        "server_label": "Cloudflare Edge (OTP)",
        "server_sponsor": "Cloudflare Edge",
        "server_location": "Edge OTP",
        "engine": "Cloudflare Anycast",
        "seconds": 9.0,
        "bytes_down": 100_000_000,
        "bytes_up": 50_000_000,
    }
    summary_full = build_ticket_summary(report)
    assert "Down: 450.2 Mbps / Up: 210.5 Mbps" in summary_full
    assert "Server: Cloudflare Edge (OTP)" in summary_full
