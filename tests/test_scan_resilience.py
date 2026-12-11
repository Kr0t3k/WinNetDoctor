"""Unit tests for scan resilience, opt-in speed test, offline mode, and DNS thread safety."""

from __future__ import annotations

import socket
import urllib.request
from typing import Any

import pytest

from winnet.core import EXTERNAL_HOSTS, dns, network, scan, speedtest
from winnet.core.system import default_system_info
from winnet.version import __version__


def _stub_collectors(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(scan, "collect_system_and_hardware", lambda sanitize=False: default_system_info(sanitize=sanitize))
    monkeypatch.setattr(scan, "collect_processes_and_events", lambda: {"top_ram": [], "top_cpu": [], "event_errors": []})
    monkeypatch.setattr(
        scan,
        "collect_network_and_wifi",
        lambda sanitize=False, external_lookups=True: {
            "adapter": "Ethernet",
            "link_speed": "1 Gbps",
            "mac_address": "00-11-22-33-44-55",
            "local_ip": "192.168.1.50",
            "gateway": "192.168.1.1",
            "gateway_display": "192.168.1.1",
            "dns_servers": ["1.1.1.1"],
            "wifi": {"connected": False},
            "isp_info": {"isp": "Test ISP", "city": "Bucharest, RO", "public_ip": "198.51.100.10"},
        },
    )
    monkeypatch.setattr(
        scan,
        "ping_with_jitter",
        lambda host, label, count=4: {
            "label": label,
            "target": host,
            "reachable": True,
            "loss_pct": 0,
            "avg_ms": 5.0,
            "min_ms": 4.0,
            "max_ms": 6.0,
            "jitter_ms": 0.5,
        },
    )
    monkeypatch.setattr(
        scan,
        "run_dns_benchmark",
        lambda current_dns, sanitize=False, external_lookups=True: [
            {"provider": "Current DNS (Cloudflare)", "detected_provider": "Cloudflare", "is_current": True, "server": "1.1.1.1", "ok": True, "avg_ms": 8.0, "is_fastest": True},
        ],
    )
    monkeypatch.setattr(
        scan,
        "run_port_checks",
        lambda: [{"service": "HTTPS Web (TCP/443)", "target": "google.com:443", "ok": True, "ms": 15.0}],
    )
    monkeypatch.setattr(
        scan,
        "run_mini_traceroute",
        lambda target="1.1.1.1", max_hops=8, sanitize=False: [{"hop": 1, "ip": "192.168.1.1", "avg_ms": 1.0, "status": "OK"}],
    )


def test_failing_collector_does_not_crash_scan(monkeypatch: pytest.MonkeyPatch) -> None:
    _stub_collectors(monkeypatch)

    def broken_events() -> Any:
        raise RuntimeError("event log service unavailable")

    monkeypatch.setattr(scan, "collect_processes_and_events", broken_events)

    report = scan.run_diagnostic_scan(include_speedtest=False)
    assert report["app_version"] == __version__
    assert report["processes_events"] == {"top_ram": [], "top_cpu": [], "event_errors": []}
    assert any(
        err["stage"] == "processes_events" and "event log service unavailable" in err["message"]
        for err in report["errors"]
    )
    assert report["health_score"] >= 0
    assert report["ticket_summary"]


def test_include_speedtest_false_skips_speedtest_and_reports_3_steps(monkeypatch: pytest.MonkeyPatch) -> None:
    _stub_collectors(monkeypatch)

    def forbidden_speedtest(*_args: Any, **_kwargs: Any) -> Any:
        raise AssertionError("Speed test should not run when include_speedtest=False")

    monkeypatch.setattr(scan, "select_best_speedtest_server", forbidden_speedtest)
    monkeypatch.setattr(scan, "run_download_speed", forbidden_speedtest)
    monkeypatch.setattr(scan, "run_upload_speed", forbidden_speedtest)

    progress_events: list[tuple[int, int, str]] = []
    report = scan.run_diagnostic_scan(
        include_speedtest=False,
        progress_cb=lambda n, total, msg: progress_events.append((n, total, msg)),
    )
    assert report["speed_test"]["skipped"] is True
    assert report["speed_test"]["ok"] is False
    assert report["speed_test"]["bytes_down"] == 0
    assert report["speed_test"]["bytes_up"] == 0
    assert [(n, t) for n, t, _ in progress_events] == [(1, 3), (2, 3), (3, 3)]


def test_include_speedtest_true_reports_5_steps_and_bytes(monkeypatch: pytest.MonkeyPatch) -> None:
    _stub_collectors(monkeypatch)
    monkeypatch.setattr(
        scan,
        "select_best_speedtest_server",
        lambda: {
            "mode": "cloudflare",
            "host": "speed.cloudflare.com",
            "port": 443,
            "sponsor": "Cloudflare Edge",
            "location": "Edge OTP",
            "label": "Cloudflare Edge (OTP)",
            "ping_ms": 6.2,
            "jitter_ms": 0.4,
            "download_path": "/__down?bytes=50000000",
            "upload_path": "/__up",
        },
    )
    monkeypatch.setattr(
        scan,
        "run_download_speed",
        lambda server=None, duration=4.5: {"ok": True, "mbps": 320.5, "seconds": 4.5, "bytes": 180_000_000},
    )
    monkeypatch.setattr(
        scan,
        "run_upload_speed",
        lambda server=None, duration=4.5: {"ok": True, "mbps": 150.0, "seconds": 4.5, "bytes": 84_000_000},
    )

    progress_events: list[tuple[int, int, str]] = []
    report = scan.run_diagnostic_scan(
        include_speedtest=True,
        progress_cb=lambda n, total, msg: progress_events.append((n, total, msg)),
    )
    assert report["speed_test"]["skipped"] is False
    assert report["speed_test"]["ok"] is True
    assert report["speed_test"]["bytes_down"] == 180_000_000
    assert report["speed_test"]["bytes_up"] == 84_000_000
    assert [(n, t) for n, t, _ in progress_events] == [(1, 5), (2, 5), (3, 5), (4, 5), (5, 5)]


def test_external_lookups_false_makes_zero_http_requests(monkeypatch: pytest.MonkeyPatch) -> None:
    def forbid_http(*_args: Any, **_kwargs: Any) -> Any:
        raise AssertionError("HTTP requests are forbidden when external_lookups=False")

    monkeypatch.setattr(urllib.request, "urlopen", forbid_http)
    monkeypatch.setattr(network, "run_ps_script_json", lambda *_a, **_kw: {"adapter": "Ethernet", "link_speed": "1 Gbps", "local_ip": "192.168.1.5", "gateway": "192.168.1.1", "dns_servers": ["198.51.100.53"]})
    monkeypatch.setattr(network, "_read_wifi_win32", lambda sanitize=False: {"connected": False})
    monkeypatch.setattr(dns, "_reverse_dns_lookup", lambda ip, timeout=1.5: None)
    monkeypatch.setattr(dns, "_udp_dns_query_ms", lambda server_ip, domain, timeout=2.0: 12.0)

    monkeypatch.setattr(scan, "collect_system_and_hardware", lambda sanitize=False: default_system_info(sanitize=sanitize))
    monkeypatch.setattr(scan, "collect_processes_and_events", lambda: {"top_ram": [], "top_cpu": [], "event_errors": []})
    monkeypatch.setattr(
        scan,
        "ping_with_jitter",
        lambda host, label, count=4: {"label": label, "target": host, "reachable": True, "loss_pct": 0, "avg_ms": 5.0, "min_ms": 5.0, "max_ms": 5.0, "jitter_ms": 0.0},
    )
    monkeypatch.setattr(scan, "run_port_checks", list)
    monkeypatch.setattr(scan, "run_mini_traceroute", lambda *_a, **_kw: [])

    report = scan.run_diagnostic_scan(include_speedtest=False, external_lookups=False)
    assert report["errors"] == []
    assert report["network"]["isp_info"]["public_ip"] == "N/A"
    assert report["dns_benchmark"][0]["detected_provider"] == "Custom ISP"


def test_identify_dns_provider_does_not_mutate_global_socket_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    before = socket.getdefaulttimeout()
    monkeypatch.setattr(dns, "_reverse_dns_lookup", lambda ip, timeout=1.5: "dns.google")
    provider = dns.identify_dns_provider("198.51.100.53", external_lookups=False)
    assert provider == "Google DNS"
    assert socket.getdefaulttimeout() == before


def test_external_hosts_metadata_contract() -> None:
    assert isinstance(EXTERNAL_HOSTS, tuple)
    assert len(EXTERNAL_HOSTS) >= 6
    hosts = {entry["host"] for entry in EXTERNAL_HOSTS}
    assert {"1.1.1.1", "cloudflare.com", "ipinfo.io", "ipwho.is", "www.speedtest.net", "speed.cloudflare.com"}.issubset(
        hosts
    )
    st_entry = next(e for e in EXTERNAL_HOSTS if e["host"] == "www.speedtest.net")
    assert "probes up to 6 nearby Ookla HTTPS nodes" in st_entry["purpose"]
    for entry in EXTERNAL_HOSTS:
        assert set(entry.keys()) == {"host", "purpose", "optional"}
        assert all(isinstance(v, str) and v.strip() for v in entry.values())


def test_dns_ptr_multipart_public_suffix(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(dns, "_reverse_dns_lookup", lambda ip, timeout=1.5: "ns1.bt.co.uk")
    assert dns.identify_dns_provider("198.51.100.53", external_lookups=False) == "BT"

    monkeypatch.setattr(dns, "_reverse_dns_lookup", lambda ip, timeout=1.5: "dns.telstra.com.au")
    assert dns.identify_dns_provider("198.51.100.54", external_lookups=False) == "Telstra"


def test_speedtest_cloudflare_fallback_updates_server_attribution(monkeypatch: pytest.MonkeyPatch) -> None:
    ookla_srv = {
        "mode": "ookla",
        "host": "broken.ookla.example",
        "port": 8080,
        "sponsor": "Broken Ookla",
        "location": "Test City, RO",
        "label": "Broken Ookla — Test City, RO",
        "ping_ms": 5.0,
        "jitter_ms": 0.3,
        "download_path": "/download",
        "upload_path": "/upload",
    }
    cf_srv = {
        "mode": "cloudflare",
        "host": "speed.cloudflare.com",
        "port": 443,
        "sponsor": "Cloudflare Edge",
        "location": "Edge OTP",
        "label": "Cloudflare Edge (OTP)",
        "ping_ms": 7.5,
        "jitter_ms": 0.4,
        "download_path": "/__down?bytes=50000000",
        "upload_path": "/__up",
    }
    upload_servers_seen: list[str] = []

    monkeypatch.setattr(speedtest, "select_best_speedtest_server", lambda: ookla_srv)
    monkeypatch.setattr(speedtest, "_probe_cloudflare_edge", lambda _ctx: cf_srv)
    monkeypatch.setattr(
        speedtest,
        "_run_multistream_download",
        lambda srv, **_kw: (
            {"ok": False, "mbps": None, "seconds": 2.0, "bytes": 0}
            if srv["mode"] == "ookla"
            else {"ok": True, "mbps": 250.0, "seconds": 4.5, "bytes": 140_000_000}
        ),
    )

    def fake_upload(srv: dict[str, Any], **_kw: Any) -> dict[str, Any]:
        upload_servers_seen.append(srv["mode"])
        return {"ok": True, "mbps": 95.0, "seconds": 4.5, "bytes": 53_000_000}

    monkeypatch.setattr(speedtest, "_run_multistream_upload", fake_upload)
    monkeypatch.setattr(speedtest.time, "sleep", lambda _s: None)

    res = speedtest.run_full_speedtest(duration=1.0)
    assert res["ok"] is True
    assert res["engine"] == "Cloudflare Anycast"
    assert res["server_sponsor"] == "Cloudflare Edge"
    assert res["server_label"] == "Cloudflare Edge (OTP)"
    assert upload_servers_seen == ["cloudflare"]


def test_recalculate_triage_and_refresh_storage_avoid_unneeded_temp_walk(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _stub_collectors(monkeypatch)
    report = scan.run_diagnostic_scan(include_speedtest=False)

    def forbid_temp_walk() -> Any:
        raise AssertionError("get_temp_folder_stats should not be called")

    monkeypatch.setattr(scan, "get_temp_folder_stats", forbid_temp_walk)

    report["speed_test"] = {
        "ok": True,
        "skipped": False,
        "download_mbps": 5.0,
        "upload_mbps": 2.0,
        "ping_ms": 15.0,
        "jitter_ms": 1.0,
        "server_label": "Cloudflare Edge",
        "server_sponsor": "Cloudflare Edge",
        "server_location": "Edge OTP",
        "engine": "Cloudflare Anycast",
        "seconds": 9.0,
        "bytes_down": 3_000_000,
        "bytes_up": 1_000_000,
    }
    scan.recalculate_triage(report)
    assert any(f["category"] == "Internet Speed" for f in report["findings"])
    assert "Down: 5.0 Mbps" in report["ticket_summary"]

    scan.refresh_storage_and_triage(report, temp_just_cleaned=True, temp_size_mb=14.2)
    assert report["system"]["temp_size_mb"] == 14.2
    assert report["system"]["temp_just_cleaned"] is True
