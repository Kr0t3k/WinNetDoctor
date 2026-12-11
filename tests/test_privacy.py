"""Unit tests for IP masking and full-report Privacy Mode redaction."""

from __future__ import annotations

import copy
import getpass
from typing import Any

from winnet.core.privacy import is_private_ip, mask_ip, sanitize_report, sanitize_text


def _sample_report() -> dict[str, Any]:
    current_user = getpass.getuser()
    return {
        "app_version": "3.0.0",
        "generated_at": "2026-12-04 12:00:00",
        "sanitized": False,
        "system": {
            "hostname": "CORP-LAPTOP-99",
            "os": "Windows 11 Pro",
            "cpu_load_pct": 12.0,
            "ram_used_gb": 8.0,
            "ram_total_gb": 16.0,
            "ram_used_pct": 50.0,
            "uptime_hours": 14.2,
            "motherboard": {"manufacturer": "ASUS", "product": "Z790", "version": "1.0", "serial": "MB-SECRET-123"},
            "ram_details": {
                "slots_total": 2,
                "slots_used": 1,
                "max_capacity_gb": 64,
                "total_installed_gb": 16.0,
                "memory_type": "DDR5",
                "configured_speed_mhz": 5600,
                "modules": [{"serial": "RAM-SER-77"}],
            },
            "physical_disks": [{"name": "NVMe SSD", "health": "Healthy", "serial": "DISK-SER-88"}],
            "disks": [],
        },
        "network": {
            "adapter": "Wi-Fi",
            "link_speed": "866 Mbps",
            "local_ip": "192.168.42.19",
            "gateway": "192.168.42.1",
            "gateway_display": "192.168.42.1",
            "mac_address": "AA-BB-CC-DD-EE-FF",
            "dns_servers": ["192.168.42.1", "1.1.1.1"],
            "wifi": {
                "connected": True,
                "ssid": "MyPrivateHomeWiFi",
                "bssid": "11:22:33:44:55:66",
                "signal_pct": 48,
                "band": "5 GHz",
            },
            "isp_info": {
                "isp": "Example Telecom",
                "city": "Bucharest, RO",
                "public_ip": "203.0.113.77",
            },
        },
        "pings": [
            {"label": "Default Gateway", "target": "192.168.42.1", "reachable": True, "loss_pct": 0, "avg_ms": 1.0, "min_ms": 1.0, "max_ms": 1.0, "jitter_ms": 0.0},
            {"label": "Cloudflare", "target": "1.1.1.1", "reachable": True, "loss_pct": 0, "avg_ms": 8.0, "min_ms": 7.0, "max_ms": 9.0, "jitter_ms": 1.0},
        ],
        "dns_benchmark": [
            {"provider": "Current DNS (Local Router)", "detected_provider": "Local Router", "is_current": True, "server": "192.168.42.1", "ok": True, "avg_ms": 12.0, "is_fastest": False},
            {"provider": "Cloudflare", "detected_provider": "Cloudflare", "is_current": False, "server": "1.1.1.1", "ok": True, "avg_ms": 8.0, "is_fastest": True},
        ],
        "port_checks": [],
        "traceroute": [
            {"hop": 1, "ip": "192.168.42.1", "avg_ms": 1.0, "status": "OK"},
            {"hop": 2, "ip": "100.64.10.5", "avg_ms": 4.0, "status": "OK"},
            {"hop": 3, "ip": "1.1.1.1", "avg_ms": 9.0, "status": "OK"},
        ],
        "speed_test": {
            "ok": False,
            "skipped": True,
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
        },
        "processes_events": {
            "top_ram": [
                {"name": "chrome", "exe_path": r"C:\Users\AliceSmith\AppData\Local\Google\Chrome\chrome.exe"},
            ],
            "top_cpu": [
                {"name": "code", "exe_path": rf"C:\Users\{current_user}\AppData\Local\Programs\VSCode\Code.exe"},
            ],
            "event_errors": [
                {
                    "time": "2026-12-04 11:30",
                    "level": "ERROR",
                    "source": "Application Error",
                    "event_id": 1000,
                    "machine": "CORP-LAPTOP-99",
                    "user": f"CORP-LAPTOP-99\\{current_user}",
                    "message": (
                        f"Crash on CORP-LAPTOP-99 by {current_user} at C:\\Users\\AliceSmith\\app.exe "
                        "from 192.168.42.19 / 203.0.113.77 / 2001:db8:85a3::8a2e:370:7334 "
                        "MAC AA:BB:CC:DD:EE:FF on MyPrivateHomeWiFi"
                    ),
                    "full_message": (
                        f"Host CORP-LAPTOP-99 user {current_user} path C:\\Users\\AliceSmith\\app.exe "
                        "ip 192.168.42.19 pub 203.0.113.77 ssid MyPrivateHomeWiFi mac AA-BB-CC-DD-EE-FF"
                    ),
                },
            ],
        },
        "health_score": 90,
        "overall_status": "WARNING",
        "findings": [
            {
                "severity": "WARNING",
                "category": "Wi-Fi",
                "title": "Weak Wi-Fi signal (48%)",
                "detail": "Connected to MyPrivateHomeWiFi on 5 GHz.",
                "action": "Move closer to router.",
                "fixable": False,
                "fix_action": None,
            },
        ],
        "errors": [],
        "ticket_summary": "Host: CORP-LAPTOP-99 | SSID: MyPrivateHomeWiFi",
    }


class TestMaskIp:
    def test_ipv4(self) -> None:
        assert mask_ip("192.168.1.42") == "192.168.1.xxx"
        assert mask_ip(" 10.0.5.99 ") == "10.0.5.xxx"

    def test_ipv6_compressed_and_full(self) -> None:
        assert mask_ip("2001:db8:85a3::8a2e:370:7334") == "2001:db8:85a3:xxxx:xxxx:xxxx:xxxx:xxxx"
        assert mask_ip("fe80::1a2b:3c4d%12") == "fe80:0:0:xxxx:xxxx:xxxx:xxxx:xxxx"

    def test_invalid_and_empty(self) -> None:
        assert mask_ip(None) == "N/A"
        assert mask_ip("") == "N/A"
        assert mask_ip("   ") == "N/A"
        assert mask_ip("not-an-ip") == "masked"


class TestSanitizeReport:
    def test_redacts_all_identifying_data_without_mutating_original(self) -> None:
        original = _sample_report()
        snapshot = copy.deepcopy(original)
        current_user = getpass.getuser()

        redacted = sanitize_report(original)

        # Original dict must remain completely untouched.
        assert original == snapshot
        assert original["sanitized"] is False

        assert redacted["sanitized"] is True
        assert redacted["system"]["hostname"] == "WORKSTATION-MASKED"
        assert redacted["system"]["motherboard"]["serial"] == "MASKED"
        assert redacted["system"]["ram_details"]["modules"][0]["serial"] == "MASKED"
        assert redacted["system"]["physical_disks"][0]["serial"] == "MASKED"

        net = redacted["network"]
        assert net["local_ip"] == "192.168.42.xxx"
        assert net["gateway"] == "192.168.42.xxx"
        assert net["gateway_display"] == "192.168.42.xxx"
        assert net["mac_address"] == "XX:XX:XX:XX:XX:XX"
        assert net["isp_info"]["public_ip"] == "203.0.113.xxx"
        assert net["dns_servers"] == ["192.168.42.xxx", "1.1.1.1"]
        assert net["wifi"]["ssid"] == "<redacted-ssid>"
        assert net["wifi"]["bssid"] == "XX:XX:XX:XX:XX:XX"

        assert redacted["pings"][0]["target"] == "192.168.42.xxx"
        assert redacted["pings"][1]["target"] == "1.1.1.1"
        assert redacted["dns_benchmark"][0]["server"] == "192.168.42.xxx"
        assert redacted["dns_benchmark"][1]["server"] == "1.1.1.1"

        assert redacted["traceroute"][0]["ip"] == "192.168.42.xxx"
        assert redacted["traceroute"][1]["ip"] == "100.64.10.xxx"
        assert redacted["traceroute"][2]["ip"] == "1.1.1.1"

        assert redacted["processes_events"]["top_ram"][0]["exe_path"] == r"C:\Users\<user>\AppData\Local\Google\Chrome\chrome.exe"
        assert redacted["processes_events"]["top_cpu"][0]["exe_path"] == r"C:\Users\<user>\AppData\Local\Programs\VSCode\Code.exe"

        ev = redacted["processes_events"]["event_errors"][0]
        assert ev["machine"] == "WORKSTATION-MASKED"
        for field in (ev["message"], ev["full_message"], redacted["ticket_summary"]):
            assert "CORP-LAPTOP-99" not in field
            assert "192.168.42.19" not in field
            assert "203.0.113.77" not in field
            assert "MyPrivateHomeWiFi" not in field
            assert "AliceSmith" not in field
            assert "AA:BB:CC:DD:EE:FF" not in field
            assert "AA-BB-CC-DD-EE-FF" not in field
            assert "8a2e:370:7334" not in field
            if len(current_user) >= 2 and current_user.lower() not in ("system", "user"):
                assert current_user not in field

        assert "MyPrivateHomeWiFi" not in redacted["findings"][0]["detail"]
        assert "<redacted-ssid>" in redacted["findings"][0]["detail"]
        assert "WORKSTATION-MASKED" in redacted["ticket_summary"]

    def test_sanitize_is_idempotent(self) -> None:
        first = sanitize_report(_sample_report())
        second = sanitize_report(first)
        assert second["network"]["local_ip"] == "192.168.42.xxx"
        assert second["network"]["isp_info"]["public_ip"] == "203.0.113.xxx"
        assert second["system"]["hostname"] == "WORKSTATION-MASKED"

    def test_preserves_placeholder_serials_consistently(self) -> None:
        rep = _sample_report()
        rep["system"]["motherboard"]["serial"] = "N/A"
        rep["system"]["ram_details"]["modules"] = [
            {"serial": "N/A"},
            {"serial": "Unknown"},
            {"serial": ""},
            {"serial": "REAL-RAM-99"},
        ]
        rep["system"]["physical_disks"] = [
            {"name": "SSD 1", "health": "Healthy", "serial": "N/A"},
            {"name": "SSD 2", "health": "Healthy", "serial": "Unknown"},
            {"name": "SSD 3", "health": "Healthy", "serial": ""},
            {"name": "SSD 4", "health": "Healthy", "serial": "REAL-DISK-42"},
        ]
        redacted = sanitize_report(rep)
        assert redacted["system"]["motherboard"]["serial"] == "N/A"
        assert [m["serial"] for m in redacted["system"]["ram_details"]["modules"]] == [
            "N/A",
            "Unknown",
            "",
            "MASKED",
        ]
        assert [d["serial"] for d in redacted["system"]["physical_disks"]] == [
            "N/A",
            "Unknown",
            "",
            "MASKED",
        ]


class TestSanitizeTextAndEdgeCases:
    def test_username_with_spaces_in_path_does_not_leak(self) -> None:
        raw = r"Faulting application path: C:\Users\John Doe\AppData\Local\app.exe"
        redacted = sanitize_text(raw)
        assert "John" not in redacted
        assert "Doe" not in redacted
        assert r"C:\Users\<user>\AppData\Local\app.exe" in redacted

    def test_user_path_without_trailing_slash_does_not_swallow_next_drive(self) -> None:
        raw = r"Profile C:\Users\Alice failed to open C:\Windows\System32\cmd.exe"
        redacted = sanitize_text(raw)
        assert "Alice" not in redacted
        assert redacted == r"Profile C:\Users\<user> failed to open C:\Windows\System32\cmd.exe"

    def test_cpp_winrt_double_colon_identifiers_untouched(self) -> None:
        raw = (
            "Unhandled std::bad_alloc inside Windows::UI::Xaml::Controls::TextBox "
            "and Foo::Bar (bare :: token) from fe80::1a2b:3c4d"
        )
        redacted = sanitize_text(raw)
        assert "std::bad_alloc" in redacted
        assert "Windows::UI::Xaml::Controls::TextBox" in redacted
        assert "Foo::Bar" in redacted
        assert "(bare :: token)" in redacted
        assert "1a2b:3c4d" not in redacted
        assert "fe80:0:0:xxxx:xxxx:xxxx:xxxx:xxxx" in redacted

    def test_redacts_windows_domain_and_machine_sids(self) -> None:
        raw = "Access denied for SID S-1-5-21-3623811015-3361044348-30300820-1013 during login."
        redacted = sanitize_text(raw)
        assert "3623811015" not in redacted
        assert "S-1-5-21-xxx-xxx-xxx-xxx" in redacted

    def test_cgnat_is_private_and_masked(self) -> None:
        assert is_private_ip("100.64.0.1") is True
        assert is_private_ip("100.127.255.254") is True
        assert is_private_ip("100.63.255.254") is False
        assert is_private_ip("100.128.0.1") is False
        redacted = sanitize_text("Carrier gateway 100.64.10.5 and 192.168.1.42")
        assert "100.64.10.5" not in redacted
        assert "100.64.10.xxx" in redacted
        assert "192.168.1.xxx" in redacted

    def test_sanitize_text_redacts_extra_tokens_ips_and_macs(self) -> None:
        raw = (
            "Public IP 203.0.113.55 MAC AA-BB-CC-DD-EE-FF on MySecretCorpWiFi "
            r"at C:\Users\Jane Smith\Temp\run.log"
        )
        redacted = sanitize_text(raw, extra_tokens=("203.0.113.55", "MySecretCorpWiFi"))
        assert "203.0.113.55" not in redacted
        assert "203.0.113.xxx" in redacted
        assert "AA-BB-CC-DD-EE-FF" not in redacted
        assert "XX:XX:XX:XX:XX:XX" in redacted
        assert "MySecretCorpWiFi" not in redacted
        assert "Jane" not in redacted

    def test_sanitize_text_redacts_ipconfig_dns_suffixes_without_eating_empty_lines(self) -> None:
        raw = (
            "Windows IP Configuration\n"
            "   Primary Dns Suffix  . . . . . . . : corp.contoso.local\n"
            "   Connection-specific DNS Suffix  . : home.isp.net\n"
            "   DNS Suffix Search List. . . . . . : corp.contoso.local\n"
            "Ethernet adapter Local:\n"
            "   Connection-specific DNS Suffix  . : \n"
            "   IPv4 Address. . . . . . . . . . . : 192.168.1.50\n"
        )
        redacted = sanitize_text(raw)
        assert "corp.contoso.local" not in redacted
        assert "home.isp.net" not in redacted
        assert redacted.count("<redacted-domain>") == 3
        assert "IPv4 Address" in redacted
        assert "192.168.1.xxx" in redacted

    def test_sanitize_report_scrubs_startup_names_and_hardware_serials_in_freetext(self) -> None:
        rep = _sample_report()
        rep["system"]["os_details"] = {
            "startup_names": [
                r"CustomSync (C:\Users\Jane Marie Doe\AppData\Local\CustomSync\sync.exe)",
                "Windows Security",
            ]
        }
        rep["system"]["motherboard"]["serial"] = "MB-SN-99887766"
        rep["system"]["ram_details"]["modules"][0]["serial"] = "RAM-SN-11223344"
        rep["system"]["physical_disks"][0]["serial"] = "SSD-SN-55667788"
        rep["processes_events"]["event_errors"][0]["message"] = (
            "Storage error on SSD-SN-55667788 with board MB-SN-99887766 and DIMM RAM-SN-11223344"
        )
        rep["processes_events"]["event_errors"][0]["full_message"] = (
            "Full trace: SSD-SN-55667788 / MB-SN-99887766 / RAM-SN-11223344"
        )
        redacted = sanitize_report(rep)
        startup = redacted["system"]["os_details"]["startup_names"]
        assert "Jane" not in startup[0]
        assert "Marie" not in startup[0]
        assert r"C:\Users\<user>\AppData\Local\CustomSync\sync.exe" in startup[0]
        assert startup[1] == "Windows Security"

        ev = redacted["processes_events"]["event_errors"][0]
        for token in ("MB-SN-99887766", "RAM-SN-11223344", "SSD-SN-55667788"):
            assert token not in ev["message"]
            assert token not in ev["full_message"]
            assert token not in redacted["ticket_summary"]
        assert "Smith" not in redacted
