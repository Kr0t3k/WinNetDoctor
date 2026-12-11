"""Headless PySide6 smoke tests for WinNetDoctorWindow, Privacy Mode, shortcuts, events, and style hygiene."""

from __future__ import annotations

import ctypes
import os
import re
import sys
from pathlib import Path
from typing import Any

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QMessageBox, QPlainTextEdit

from winnet.core import build_ticket_summary
from winnet.ui.main_window import WinNetDoctorWindow
from winnet.ui.pages.network import NetworkPage
from winnet.ui.pages.overview import OverviewPage
from winnet.ui.pages.settings import SettingsPage
from winnet.ui.settings import AppSettings, save_settings
from winnet.ui.theme import build_palette
from winnet.ui.widgets import FluentScrollBar


@pytest.fixture(scope="module")
def qapp() -> QApplication:
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    assert isinstance(app, QApplication)
    return app


def _sample_report() -> dict[str, Any]:
    report: dict[str, Any] = {
        "app_version": "3.0.0",
        "generated_at": "2026-12-04 13:40:00",
        "sanitized": False,
        "errors": [
            {"stage": "smart_reliability", "message": "Access denied reading extended NVMe counters (non-admin)."}
        ],
        "system": {
            "hostname": "CORP-LAPTOP-99",
            "os": "Microsoft Windows 11 Pro",
            "architecture": "AMD64",
            "cpu_name": "AMD Ryzen 7 7840U",
            "cpu_manufacturer": "AuthenticAMD",
            "cpu_caption": "AMD64 Family 25 Model 116",
            "cpu_socket": "FP8",
            "cpu_cores": 16,
            "cpu_physical_cores": 8,
            "cpu_logical_processors": 16,
            "cpu_max_clock_mhz": 3300,
            "cpu_current_clock_mhz": 2950,
            "cpu_l2_kb": 8192,
            "cpu_l3_kb": 16384,
            "cpu_address_width": 64,
            "cpu_virtualization": True,
            "cpu_load_pct": 14.5,
            "ram_total_gb": 32.0,
            "ram_used_gb": 13.8,
            "ram_used_pct": 43.1,
            "uptime_hours": 54.2,
            "startup_apps_count": 7,
            "system_drive": "C:",
            "temp_drive": "C:",
            "temp_size_mb": 420.0,
            "computer_model": "ThinkPad T14 Gen 4",
            "chassis_type": "Laptop",
            "motherboard": {
                "manufacturer": "LENOVO",
                "product": "21K3CTO1WW",
                "version": "SDK0T76463",
                "serial": "SN-MOBO-12345",
            },
            "bios": {
                "manufacturer": "LENOVO",
                "version": "R2FET58W (1.38)",
                "release_date": "2026-08-12",
                "firmware_type": "UEFI",
                "secure_boot": "Enabled",
            },
            "os_details": {
                "display_version": "24H2",
                "build": "26100",
                "version": "10.0.26100",
                "os_arch": "64-bit",
                "install_date": "2025-05-10",
                "last_boot": "2026-12-02 07:30:00",
                "system_dir": r"C:\Windows",
                "startup_names": ["OneDrive", "SecurityHealth", "Teams"],
            },
            "gpus": [
                {
                    "name": "AMD Radeon 780M Graphics",
                    "vendor": "AMD",
                    "processor": "Radeon 780M",
                    "vram_gb": 4.0,
                    "driver_version": "32.0.12011.1036",
                    "driver_date": "2026-09-01",
                    "resolution": "2560x1600",
                    "refresh_hz": 120,
                    "bits_per_pixel": 32,
                    "dac_type": "Internal DAC",
                    "status": "OK",
                }
            ],
            "ram_details": {
                "total_installed_gb": 32,
                "memory_type": "LPDDR5X",
                "configured_speed_mhz": 6400,
                "slots_used": 2,
                "slots_total": 2,
                "max_capacity_gb": 64,
                "modules": [
                    {
                        "slot_index": 1,
                        "capacity_gb": 16,
                        "manufacturer": "SK Hynix",
                        "part_number": "H58G66BK8BX067",
                        "form_factor": "Row of chips",
                        "memory_type": "LPDDR5X",
                        "speed_mhz": 6400,
                        "configured_speed_mhz": 6400,
                        "voltage": "1.10 V",
                        "data_width": "64-bit",
                        "device_locator": "Channel A",
                        "bank_label": "BANK 0",
                        "serial": "RAM-SER-001",
                    }
                ],
            },
            "battery": {
                "present": True,
                "charge_pct": 86,
                "status": "Plugged in, charging",
                "power_plan": "Balanced",
                "name": "5B11K38950",
                "design_mwh": 52500,
                "full_charge_mwh": 49800,
                "wear_pct": 5.1,
                "design_voltage_mv": 15440,
                "est_runtime_min": 0,
            },
            "disks": [
                {"drive": "C:", "total_gb": 476.0, "free_gb": 184.5, "used_pct": 61.2},
                {"drive": "D:", "total_gb": 931.5, "free_gb": 512.0, "used_pct": 45.0},
            ],
            "physical_disks": [
                {
                    "name": "Samsung PM9A1 NVMe 512GB",
                    "media": "SSD",
                    "bus_type": "NVMe",
                    "size_gb": 476.9,
                    "health": "Healthy",
                    "operational_status": "OK",
                    "firmware": "GXA7801Q",
                    "partitions": 3,
                    "serial": "DISK-SER-999",
                    "spindle_rpm": 0,
                    "health_reasons": [
                        {
                            "state": "OK",
                            "title": "Windows Storage Health: Healthy",
                            "detail": "No predictive failure flags reported.",
                        }
                    ],
                }
            ],
        },
        "processes_events": {
            "top_ram": [
                {"name": "chrome", "display_name": "Google Chrome", "pid": 4120, "proc_count": 14, "ram_mb": 1420.5, "cpu_s": 120.2, "exe_path": ""},
                {"name": "Code", "display_name": "Visual Studio Code", "pid": 5201, "proc_count": 8, "ram_mb": 980.0, "cpu_s": 88.4, "exe_path": ""},
            ],
            "top_cpu": [
                {"name": "chrome", "display_name": "Google Chrome", "pid": 4120, "proc_count": 14, "ram_mb": 1420.5, "cpu_s": 120.2, "exe_path": ""},
                {"name": "MsMpEng", "display_name": "Windows Defender", "pid": 3102, "proc_count": 1, "ram_mb": 260.0, "cpu_s": 96.0, "exe_path": ""},
            ],
            "event_errors": [
                {
                    "time": "2026-12-04 12:15",
                    "time_full": "2026-12-04 12:15:08",
                    "log": "System",
                    "level": "CRITICAL",
                    "source": "Microsoft-Windows-Kernel-Power",
                    "event_id": 41,
                    "record_id": 10042,
                    "task": "(63)",
                    "opcode": "Info",
                    "process_id": 4,
                    "thread_id": 8,
                    "user": r"CORP\jdoe",
                    "machine": "CORP-LAPTOP-99",
                    "message": "The system has rebooted without cleanly shutting down first.",
                    "full_message": "The system has rebooted without cleanly shutting down first. User C:\\Users\\jdoe\\AppData.",
                },
                {
                    "time": "2026-12-04 11:02",
                    "time_full": "2026-12-04 11:02:19",
                    "log": "System",
                    "level": "ERROR",
                    "source": "Microsoft-Windows-DNS-Client",
                    "event_id": 1014,
                    "record_id": 10019,
                    "task": "None",
                    "opcode": "Info",
                    "process_id": 1244,
                    "thread_id": 3020,
                    "user": "NT AUTHORITY\\NETWORK SERVICE",
                    "machine": "CORP-LAPTOP-99",
                    "message": "Name resolution for the name api.internal.corp timed out.",
                    "full_message": "Name resolution for the name api.internal.corp timed out after none of the configured DNS servers responded.",
                },
            ],
        },
        "network": {
            "adapter": "Wi-Fi 6E AX210",
            "link_speed": "1201 Mbps",
            "local_ip": "192.168.42.77",
            "gateway_display": "192.168.42.1",
            "dns_servers": ["192.168.42.1"],
            "wifi": {
                "connected": True,
                "ssid": "OfficeCorp-5G",
                "band": "5 GHz",
                "channel": 36,
                "signal_pct": 88,
                "rx_mbps": 1201,
                "tx_mbps": 1201,
                "radio_type": "802.11ax (Wi-Fi 6)",
            },
            "isp_info": {
                "isp": "Example Fiber Telecom",
                "city": "Bucharest, RO",
                "public_ip": "203.0.113.55",
            },
        },
        "pings": [
            {"label": "Default Gateway", "target": "192.168.42.1", "reachable": True, "avg_ms": 1.4, "min_ms": 1.1, "max_ms": 2.0, "jitter_ms": 0.3, "loss_pct": 0.0},
            {"label": "Cloudflare (ISP Routing)", "target": "1.1.1.1", "reachable": True, "avg_ms": 8.2, "min_ms": 7.5, "max_ms": 9.1, "jitter_ms": 0.6, "loss_pct": 0.0},
            {"label": "Google (Public Web)", "target": "google.com", "reachable": True, "avg_ms": 11.4, "min_ms": 10.6, "max_ms": 12.2, "jitter_ms": 0.7, "loss_pct": 0.0},
        ],
        "dns_benchmark": [
            {"provider": "Current DNS (Router)", "server": "192.168.42.1", "ok": True, "avg_ms": 28.4, "is_current": True, "is_fastest": False},
            {"provider": "Cloudflare", "server": "1.1.1.1", "ok": True, "avg_ms": 9.2, "is_current": False, "is_fastest": True},
            {"provider": "Google", "server": "8.8.8.8", "ok": True, "avg_ms": 13.5, "is_current": False, "is_fastest": False},
            {"provider": "Quad9", "server": "9.9.9.9", "ok": True, "avg_ms": 18.1, "is_current": False, "is_fastest": False},
        ],
        "port_checks": [
            {"service": "DNS (TCP/53)", "target": "1.1.1.1:53", "ok": True, "ms": 8.5},
            {"service": "HTTPS (443)", "target": "google.com:443", "ok": True, "ms": 14.2},
            {"service": "GitHub", "target": "github.com:443", "ok": True, "ms": 24.6},
            {"service": "Teams", "target": "teams.microsoft.com:443", "ok": True, "ms": 19.3},
        ],
        "traceroute": [
            {"hop": 1, "ip": "192.168.42.1", "avg_ms": 1.3},
            {"hop": 2, "ip": "10.20.0.1", "avg_ms": 4.8},
            {"hop": 3, "ip": "1.1.1.1", "avg_ms": 8.4},
        ],
        "speed_test": {
            "ok": True,
            "skipped": False,
            "download_mbps": 482.5,
            "upload_mbps": 245.2,
            "ping_ms": 7.8,
            "jitter_ms": 0.9,
            "server_label": "Example Fiber — Bucharest, RO",
            "server_sponsor": "Example Fiber",
            "server_location": "Bucharest, RO",
            "engine": "Speedtest Global",
            "seconds": 9.8,
            "bytes_down": 84_000_000,
            "bytes_up": 42_000_000,
        },
        "health_score": 88,
        "overall_status": "WARNING",
        "findings": [
            {
                "severity": "WARNING",
                "category": "DNS",
                "title": "Faster DNS resolver available",
                "detail": "Cloudflare (1.1.1.1) responded in 9.2 ms vs 28.4 ms for your active DNS.",
                "action": "Switch DNS to Cloudflare 1.1.1.1 in Windows Network Settings.",
                "fixable": False,
                "fix_action": None,
            }
        ],
    }
    report["ticket_summary"] = build_ticket_summary(report)
    return report


def test_window_smoke_pages_theme_privacy_and_events(qapp: QApplication, tmp_path: Path) -> None:
    """Exercise all 6 pages, Light/Dark switching, Privacy Mode redaction, shortcuts, and event filtering."""
    win = WinNetDoctorWindow(
        auto_scan=False,
        start_live_monitor=False,
        settings_path=tmp_path / "settings.json",
        accent_hex="#0067c0",
    )
    try:
        report = _sample_report()
        win.set_report(report)
        win.show()
        qapp.processEvents()

        # Verify all 6 pages switch cleanly and update contextual title
        expected_titles = ("Overview", "Network", "Hardware", "Events", "Fixes", "Settings")
        for idx, title in enumerate(expected_titles):
            win.switch_page(idx)
            qapp.processEvents()
            assert win.pages.currentIndex() == idx
            assert win.lbl_page_title.text() == title
            assert win.nav_buttons[idx].property("active") is True

        # Switch themes live (Light -> Dark) without losing displayed data
        win.apply_theme("light", persist=True)
        qapp.processEvents()
        assert win.palette.name == "light"
        assert "1 issue needs attention" in win.page_overview.lbl_verdict.text()

        win.apply_theme("dark", persist=True)
        qapp.processEvents()
        assert win.palette.name == "dark"

        # Before Privacy Mode, real hostname/IP/SSID are visible
        assert "CORP-LAPTOP-99" in win.page_overview.lbl_host_meta.text()
        assert "CORP-LAPTOP-99" in win.page_overview.txt_ticket.toPlainText()
        assert "OfficeCorp-5G" in win.page_network.lbl_conn_sub.text()
        assert "203.0.113.55" in win.page_network.lbl_isp_sub.text()

        # Toggle Privacy Mode ON (instant, zero rescan) -> sensitive identifiers vanish everywhere
        win.set_privacy_mode(True)
        qapp.processEvents()
        assert win.btn_privacy.isChecked() is True
        assert win.btn_status_privacy.text() == "Privacy: ON"
        assert "CORP-LAPTOP-99" not in win.page_overview.lbl_host_meta.text()
        assert "CORP-LAPTOP-99" not in win.page_overview.txt_ticket.toPlainText()
        assert "OfficeCorp-5G" not in win.page_network.lbl_conn_sub.text()
        assert "203.0.113.55" not in win.page_network.lbl_isp_sub.text()
        assert "192.168.42.77" not in win.page_overview.txt_ticket.toPlainText()

        # Toggle Privacy Mode OFF -> raw values restored immediately
        win.toggle_privacy_mode()
        qapp.processEvents()
        assert win.btn_privacy.isChecked() is False
        assert "CORP-LAPTOP-99" in win.page_overview.lbl_host_meta.text()

        # Events page filter chips and search box
        win.switch_page(3)
        qapp.processEvents()
        assert win.page_events.tbl_events.rowCount() == 2

        win.page_events.set_severity_filter("CRITICAL")
        qapp.processEvents()
        assert win.page_events.tbl_events.rowCount() == 1
        assert win.page_events.tbl_events.item(0, 3).text() == "41"

        win.page_events.set_severity_filter("ALL")
        win.page_events.search_input.setText("1014")
        qapp.processEvents()
        assert win.page_events.tbl_events.rowCount() == 1
        assert "DNS" in win.page_events.tbl_events.item(0, 2).text()

        win.page_events.search_input.setText("nonexistent-event-xyz")
        qapp.processEvents()
        assert win.page_events.tbl_events.rowCount() == 0

        # Keyboard shortcuts registered
        shortcut_texts = win.shortcut_sequences
        for key in ("Ctrl+R", "Ctrl+T", "Ctrl+E", "Ctrl+Shift+E", "Ctrl+Shift+C", "Ctrl+P", "Ctrl+1", "Ctrl+6", "F1"):
            assert key in shortcut_texts

        # Warnings badge visible for partial scan errors
        assert win.btn_status_warnings.isVisible() is True
    finally:
        win.close()
        qapp.processEvents()


def test_zero_hardcoded_hex_colors_in_pages_widgets_dialogs() -> None:
    """Pages, custom widgets, and dialogs must derive all colors from ThemePalette (no hex literals)."""
    ui_root = Path(__file__).resolve().parents[2] / "src" / "winnet" / "ui"
    hex_re = re.compile(r"#[0-9a-fA-F]{6}\b|#[0-9a-fA-F]{3}\b")
    violations: list[str] = []

    for sub in ("pages", "widgets", "dialogs"):
        for py_file in (ui_root / sub).rglob("*.py"):
            text = py_file.read_text(encoding="utf-8")
            for lineno, line in enumerate(text.splitlines(), 1):
                if hex_re.search(line):
                    violations.append(f"{py_file.name}:{lineno}: {line.strip()}")

    assert not violations, "Hard-coded hex colors found:\n" + "\n".join(violations)


def test_accessibility_no_focus_policy_never_disabled_and_no_emoji_icons() -> None:
    """UI code must preserve keyboard focus (no Qt.NoFocus) and use SVG icons (no legacy pictographs)."""
    ui_root = Path(__file__).resolve().parents[2] / "src" / "winnet" / "ui"
    forbidden = ("NoFocus", "☀", "☾", "━━▶", "★")
    violations: list[str] = []

    for py_file in ui_root.rglob("*.py"):
        text = py_file.read_text(encoding="utf-8")
        for lineno, line in enumerate(text.splitlines(), 1):
            for token in forbidden:
                if token in line:
                    violations.append(f"{py_file.relative_to(ui_root)}:{lineno}: found {token!r}")

    assert not violations, "Accessibility/icon hygiene violations:\n" + "\n".join(violations)


def test_network_dns_verdict_active_timeout_is_critical(qapp: QApplication) -> None:
    """When active DNS fails while a public resolver succeeds, verdict must be CRITICAL (never green OK)."""
    palette = build_palette("dark", accent_hex="#0067c0")
    page = NetworkPage(palette, lambda: False)
    try:
        dns_results = [
            {"provider": "Current DNS (Router)", "server": "192.168.1.1", "ok": False, "avg_ms": None, "is_current": True, "is_fastest": False},
            {"provider": "Cloudflare", "server": "1.1.1.1", "ok": True, "avg_ms": 11.2, "is_current": False, "is_fastest": True},
        ]
        page.update_dns_verdict(dns_results)
        assert page.dns_verdict_bar is not None
        assert page.dns_verdict_bar.property("data-severity") == "CRITICAL"
        assert "not responding" in page.dns_verdict_bar.lbl_title.text().lower()

        # When no active DNS entry is present, do not claim "Active DNS is the fastest tested resolver".
        public_only = [
            {"provider": "Cloudflare", "server": "1.1.1.1", "ok": True, "avg_ms": 10.4, "is_current": False, "is_fastest": True},
        ]
        page.update_dns_verdict(public_only)
        assert page.dns_verdict_bar is not None
        assert page.dns_verdict_bar.property("data-severity") == "OK"
        assert "Fastest tested public resolver" in page.dns_verdict_bar.lbl_title.text()
        assert "Active DNS" not in page.dns_verdict_bar.lbl_title.text()
    finally:
        page.close()


def test_network_offline_display_and_external_lookups_off(qapp: QApplication) -> None:
    """Offline state must show 'No active network connection' with 0 signal bars, not 'Wired Ethernet (N/A)'."""
    palette = build_palette("dark", accent_hex="#0067c0")
    page = NetworkPage(palette, lambda: False)
    try:
        offline_report = _sample_report()
        offline_report["network"] = {
            "adapter": "Unknown",
            "link_speed": "N/A",
            "local_ip": "N/A",
            "gateway_display": "N/A",
            "dns_servers": [],
            "wifi": {"connected": False},
            "isp_info": {"isp": "Skipped (external lookups off)", "city": "", "public_ip": "N/A"},
        }
        page.update_report(offline_report, external_lookups_enabled=False)
        qapp.processEvents()

        assert page.lbl_conn_title.text() == "No active network connection"
        assert "Wired Ethernet" not in page.lbl_conn_title.text()
        assert page.signal_bars.filled_bars == 0
        assert page.lbl_isp_title.text() == "External lookups disabled"
        # Adapter table and Route timeline suppress stale / skipped ISP strings consistently.
        isp_row_val = page.tbl_adapter.item(5, 1).text()
        assert "Disabled" in isp_row_val
        timeline_texts = [lbl.text() for lbl in page.route_timeline.findChildren(type(page.lbl_conn_title))]
        assert any(t == "ISP Network" for t in timeline_texts)
        assert not any("Skipped" in t for t in timeline_texts)
    finally:
        page.close()


def test_settings_page_masks_log_path_in_privacy_mode(qapp: QApplication) -> None:
    """SettingsPage.set_privacy_mode must hide the Windows username in lbl_log_path and restore it when off."""
    palette = build_palette("dark", accent_hex="#0067c0")
    fake_path = Path(r"C:\Users\alice.smith\AppData\Local\WinNetDoctor\logs\winnet.log")
    page = SettingsPage(palette, AppSettings(), [], log_path=fake_path)
    try:
        assert "alice.smith" in page.lbl_log_path.text()
        page.set_privacy_mode(True)
        assert "alice.smith" not in page.lbl_log_path.text()
        assert "<user>" in page.lbl_log_path.text() or "%LOCALAPPDATA%" in page.lbl_log_path.text()

        page.set_privacy_mode(False)
        assert str(fake_path) == page.lbl_log_path.text()
    finally:
        page.close()


def test_proc_refresh_done_respects_privacy_mode(qapp: QApplication, tmp_path: Path) -> None:
    """Refreshing processes while Privacy Mode is ON must never leak raw usernames in table tooltips."""
    win = WinNetDoctorWindow(
        auto_scan=False,
        start_live_monitor=False,
        settings_path=tmp_path / "settings.json",
        accent_hex="#0067c0",
    )
    try:
        win.set_report(_sample_report())
        win.set_privacy_mode(True)
        qapp.processEvents()

        raw_procs = {
            "top_ram": [
                {
                    "name": "Code",
                    "display_name": "Visual Studio Code",
                    "pid": 9001,
                    "proc_count": 3,
                    "ram_mb": 720.0,
                    "cpu_s": 44.0,
                    "exe_path": r"C:\Users\secretuser\AppData\Local\Programs\Microsoft VS Code\Code.exe",
                }
            ],
            "top_cpu": [],
        }
        win.handle_process_refresh("ram", raw_procs)
        qapp.processEvents()

        item = win.page_hardware.tbl_ram.item(0, 0)
        assert item is not None
        assert "secretuser" not in item.toolTip()
        assert "<user>" in item.toolTip()
    finally:
        win.close()
        qapp.processEvents()


def test_scan_and_speedtest_mutual_exclusion(qapp: QApplication, tmp_path: Path) -> None:
    """Running scan blocks start_speedtest (and disables its button), and running speed test blocks start_scan."""

    class _FakeRunningWorker:
        def isRunning(self) -> bool:
            return True

    win = WinNetDoctorWindow(
        auto_scan=False,
        start_live_monitor=False,
        settings_path=tmp_path / "settings.json",
        accent_hex="#0067c0",
    )
    try:
        # 1. Active scan blocks speed test
        win.scan_controller.scan_worker = _FakeRunningWorker()  # type: ignore[assignment]
        win.start_speedtest()
        assert win.scan_controller.speed_worker is None
        win.start_speedtest_from_command_bar()
        assert win.scan_controller.speed_worker is None
        assert win.pages.currentIndex() == 0

        # 2. Active speed test blocks scan
        win.scan_controller.scan_worker = None
        win.scan_controller.speed_worker = _FakeRunningWorker()  # type: ignore[assignment]
        win.start_scan()
        assert win.scan_controller.scan_worker is None
    finally:
        win.scan_controller.scan_worker = None
        win.scan_controller.speed_worker = None
        win.close()
        qapp.processEvents()


def test_events_page_preserves_selection_across_privacy_and_theme_refresh(qapp: QApplication, tmp_path: Path) -> None:
    """Selecting a non-first event row must survive Privacy Mode and theme refreshes, with FluentScrollBar on raw_box."""
    win = WinNetDoctorWindow(
        auto_scan=False,
        start_live_monitor=False,
        settings_path=tmp_path / "settings.json",
        accent_hex="#0067c0",
    )
    try:
        win.set_report(_sample_report())
        win.switch_page(3)
        qapp.processEvents()

        # Select second row (Event ID 1014, record_id 10019)
        win.page_events.tbl_events.setCurrentCell(1, 0)
        win.page_events.tbl_events.selectRow(1)
        qapp.processEvents()
        assert win.page_events.selected_event is not None
        assert win.page_events.selected_event["event_id"] == 1014

        # Toggle Privacy Mode -> same event stays selected
        win.set_privacy_mode(True)
        qapp.processEvents()
        assert win.page_events.tbl_events.currentRow() == 1
        assert win.page_events.selected_event is not None
        assert win.page_events.selected_event["event_id"] == 1014

        # Switch Theme -> same event stays selected
        win.apply_theme("light", persist=False)
        qapp.processEvents()
        assert win.page_events.tbl_events.currentRow() == 1
        assert win.page_events.selected_event is not None
        assert win.page_events.selected_event["event_id"] == 1014

        # Dynamic raw_box QPlainTextEdit has FluentScrollBar attached
        raw_boxes = win.page_events.inspector_container.findChildren(QPlainTextEdit)
        assert raw_boxes
        assert isinstance(raw_boxes[0].verticalScrollBar(), FluentScrollBar)
    finally:
        win.close()
        qapp.processEvents()


def test_overview_leaves_scanning_on_scan_failure_and_matches_system_drive(
    qapp: QApplication, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Initial scan failure must leave SCANNING state clearly; Overview storage KPI must match system_drive."""
    monkeypatch.setattr(QMessageBox, "critical", lambda *_args, **_kwargs: QMessageBox.StandardButton.Ok)

    win = WinNetDoctorWindow(
        auto_scan=False,
        start_live_monitor=False,
        settings_path=tmp_path / "settings.json",
        accent_hex="#0067c0",
    )
    try:
        win.page_overview.set_scanning_state(True)
        assert win.page_overview.health_ring.status == "SCANNING"
        assert "Scanning" in win.page_overview.lbl_verdict.text()

        win.handle_scan_failed("WMI service unavailable")
        qapp.processEvents()
        assert win.page_overview.health_ring.status != "SCANNING"
        assert "Diagnostic scan failed" in win.page_overview.lbl_verdict.text()
        assert "WMI service unavailable" in win.page_overview.lbl_host_meta.text()
        assert win.page_network.btn_run_speed.isEnabled() is True

        # Verify Overview selects matching system_drive (D:) instead of blindly disks[0] (C:)
        report = _sample_report()
        report["system"]["system_drive"] = "D:"
        win.set_report(report)
        qapp.processEvents()
        assert "512.0 GB free" in win.page_overview.kpi_storage.lbl_value.text()
        assert "D:" in win.page_overview.kpi_storage.lbl_sub.text()
    finally:
        win.close()
        qapp.processEvents()


def test_fixes_console_scrubs_in_privacy_mode_and_speedtest_reruns_triage(
    qapp: QApplication, tmp_path: Path
) -> None:
    """Fixes console output scrubs private data under Privacy Mode; speedtest completion refreshes Overview triage."""
    win = WinNetDoctorWindow(
        auto_scan=False,
        start_live_monitor=False,
        settings_path=tmp_path / "settings.json",
        accent_hex="#0067c0",
    )
    try:
        report = _sample_report()
        win.set_report(report)
        win.page_fixes.set_console_text(
            r"Host: CORP-LAPTOP-99 | IPv4: 192.168.42.77 | User: C:\Users\jdoe\AppData\Local\Temp"
        )
        assert "192.168.42.77" in win.page_fixes.txt_console.toPlainText()

        win.set_privacy_mode(True)
        qapp.processEvents()
        scrubbed = win.page_fixes.txt_console.toPlainText()
        assert "192.168.42.77" not in scrubbed
        assert "jdoe" not in scrubbed
        assert "CORP-LAPTOP-99" not in scrubbed

        win.set_privacy_mode(False)
        qapp.processEvents()
        assert "192.168.42.77" in win.page_fixes.txt_console.toPlainText()

        # Speedtest completion updates report, recalculates triage, and refreshes Overview
        win.handle_speedtest_result(
            {
                "ok": True,
                "skipped": False,
                "download_mbps": 910.0,
                "upload_mbps": 450.0,
                "ping_ms": 6.0,
                "jitter_ms": 0.5,
                "server_label": "Fast ISP — Bucharest",
                "server_sponsor": "Fast ISP",
                "server_location": "Bucharest",
                "engine": "Speedtest Global",
                "seconds": 8.0,
                "bytes_down": 100_000_000,
                "bytes_up": 50_000_000,
            }
        )
        qapp.processEvents()
        assert "910 / 450 Mbps" in win.page_overview.kpi_speed.lbl_value.text()
        assert win.btn_run_scan.isEnabled() is True
    finally:
        win.close()
        qapp.processEvents()


def test_overview_page_direct_set_scan_error(qapp: QApplication) -> None:
    """OverviewPage.set_scan_error leaves SCANNING cleanly when invoked directly."""
    palette = build_palette("light", accent_hex="#0067c0")
    page = OverviewPage(palette, [], lambda: False)
    try:
        page.set_scanning_state(True)
        assert page.health_ring.status == "SCANNING"
        page.set_scan_error("Network collector crashed")
        assert page.health_ring.status == "FAILED"
        assert page.lbl_verdict.text() == "Diagnostic scan failed"
        assert "Network collector crashed" in page.lbl_host_meta.text()
    finally:
        page.close()


def test_mainwindow_privacy_startup_redacts_settings_log_path_and_preserves_native_icons(
    qapp: QApplication, tmp_path: Path
) -> None:
    """Startup with privacy_mode=True masks Settings log path immediately; native app icons survive Privacy Mode."""
    cfg_path = tmp_path / "settings.json"
    save_settings(AppSettings(privacy_mode=True), cfg_path)
    fake_log = Path(r"C:\Users\bob.jones\AppData\Local\WinNetDoctor\logs\winnet.log")

    win = WinNetDoctorWindow(
        auto_scan=False,
        start_live_monitor=False,
        settings_path=cfg_path,
        accent_hex="#0067c0",
        log_path=fake_log,
    )
    try:
        assert "bob.jones" not in win.page_settings.lbl_log_path.text()

        # Verify HardwarePage caches native icon from raw exe_path before Privacy Mode scrubs exe_path
        report = _sample_report()
        real_exe = sys.executable
        report["processes_events"]["top_ram"][0]["exe_path"] = real_exe
        win.set_report(report)
        qapp.processEvents()
        assert win.page_hardware.has_cached_icon("chrome", "google chrome")
        # Theme switch must not wipe cached native app icons
        win.apply_theme("light", persist=False)
        qapp.processEvents()
        assert win.page_hardware.has_cached_icon("chrome", "google chrome")
    finally:
        win.close()
        qapp.processEvents()


def test_relaunch_as_admin_sets_64bit_ctypes_and_src_workdir(
    qapp: QApplication, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """relaunch_as_admin uses dedicated WinDLL('shell32'), HINSTANCE restype, and src_root as lpDirectory."""
    if sys.platform != "win32":
        pytest.skip("Windows-only UAC elevation test")

    import ctypes.wintypes as wt

    captured: dict[str, Any] = {}

    class _FakeShellExecuteW:
        argtypes = None
        restype = None

        def __call__(self, hwnd, op, exe, params, directory, show_cmd):
            captured["argtypes"] = self.argtypes
            captured["restype"] = self.restype
            captured["op"] = op
            captured["params"] = params
            captured["directory"] = directory
            return 5  # <= 32 so window does not close

    fake_fn = _FakeShellExecuteW()

    class _FakeWinDLL:
        def __init__(self, name: str) -> None:
            captured["dll_name"] = name
            self.ShellExecuteW = fake_fn

    monkeypatch.setattr(ctypes, "WinDLL", _FakeWinDLL)

    win = WinNetDoctorWindow(
        auto_scan=False,
        start_live_monitor=False,
        settings_path=tmp_path / "settings.json",
        accent_hex="#0067c0",
    )
    try:
        win.relaunch_as_admin()
        assert captured["dll_name"] == "shell32"
        assert captured["restype"] is wt.HINSTANCE
        assert captured["argtypes"] == [wt.HWND, wt.LPCWSTR, wt.LPCWSTR, wt.LPCWSTR, wt.LPCWSTR, ctypes.c_int]
        assert captured["op"] == "runas"
        assert "-m winnet" in captured["params"]
        expected_src = str(Path(__file__).resolve().parents[2] / "src")
        assert Path(captured["directory"]).resolve() == Path(expected_src).resolve()
    finally:
        win.close()
        qapp.processEvents()


def test_overview_cpu_temperature_badge_and_tooltip(qapp: QApplication, tmp_path: Path) -> None:
    """Overview CPU card must display a themed temperature badge and source tooltip."""
    win = WinNetDoctorWindow(
        auto_scan=False,
        start_live_monitor=False,
        settings_path=tmp_path / "settings.json",
        accent_hex="#0067c0",
    )
    try:
        badge = win.page_overview.live_cpu.temp_badge
        assert badge is not None

        win.page_overview.update_live_sample({
            "cpu_pct": 24.5,
            "cpu_temp_c": 48.2,
            "cpu_temp_source": "PawnIO Direct MSR",
            "cpu_temp_status": "ok",
            "ram_pct": 50.0,
            "ram_used_gb": 8.0,
            "ram_total_gb": 16.0,
            "gpu": {"name": "GPU", "util_pct": 5.0, "temp_c": 42.0},
            "disks": [],
        })
        assert badge.text() == "48°C"
        assert badge.property("data-variant") == "ok"
        assert "PawnIO Direct MSR" in badge.toolTip()

        win.page_overview.update_live_sample({
            "cpu_pct": 88.0,
            "cpu_temp_c": 88.0,
            "cpu_temp_source": "Core Temp",
            "cpu_temp_status": "ok",
            "ram_pct": 50.0,
            "ram_used_gb": 8.0,
            "ram_total_gb": 16.0,
            "gpu": {"name": "GPU", "util_pct": 5.0, "temp_c": 42.0},
            "disks": [],
        })
        assert badge.text() == "88°C"
        assert badge.property("data-variant") == "danger"
        assert "Core Temp" in badge.toolTip()

        win.page_overview.update_live_sample({
            "cpu_pct": 10.0,
            "cpu_temp_c": None,
            "cpu_temp_source": "",
            "cpu_temp_status": "needs_admin",
            "ram_pct": 50.0,
            "ram_used_gb": 8.0,
            "ram_total_gb": 16.0,
            "gpu": {"name": "GPU", "util_pct": 5.0, "temp_c": None},
            "disks": [],
        })
        assert badge.text() == "Admin °C"
        assert badge.property("data-variant") == "warning"
        assert "Administrator" in badge.toolTip()

        win.page_overview.update_live_sample({
            "cpu_pct": 10.0,
            "cpu_temp_c": None,
            "cpu_temp_source": "",
            "cpu_temp_status": "driver_missing",
            "ram_pct": 50.0,
            "ram_used_gb": 8.0,
            "ram_total_gb": 16.0,
            "gpu": {"name": "GPU", "util_pct": 5.0, "temp_c": None},
            "disks": [],
        })
        assert badge.text() == "Enable °C"
        assert badge.property("data-variant") == "accent"
        assert "PawnIO" in badge.toolTip()

        # Settings CPU sensor row reflects status cleanly
        win.page_settings.update_cpu_sensor_status("", "driver_missing")
        assert win.page_settings.badge_cpu_sensor.text() == "Driver not installed"
        assert win.page_settings.btn_cpu_sensor_action.text() == "Install PawnIO Driver"
        win.page_settings.update_cpu_sensor_status("", "needs_admin")
        assert win.page_settings.badge_cpu_sensor.text() == "Admin required"
        assert win.page_settings.btn_cpu_sensor_action.text() == "Restart as Administrator"
        win.page_settings.update_cpu_sensor_status("PawnIO Direct MSR", "ok")
        assert win.page_settings.badge_cpu_sensor.text() == "PawnIO Direct MSR"
        assert not win.page_settings.btn_cpu_sensor_action.isVisible()
    finally:
        win.close()
        qapp.processEvents()


def test_hardware_cards_open_on_double_click_not_single_click(qapp: QApplication, tmp_path: Path) -> None:
    """InteractiveCard must activate on double-click (not single-click) to avoid modal-blocked beep/flash."""
    from PySide6.QtCore import QEvent, QPointF, Qt
    from PySide6.QtGui import QKeyEvent, QMouseEvent

    win = WinNetDoctorWindow(
        auto_scan=False,
        start_live_monitor=False,
        settings_path=tmp_path / "settings.json",
        accent_hex="#0067c0",
    )
    try:
        card = win.page_hardware.card_cpu
        card.resize(240, 100)
        fired: list[int] = []
        card.activated.disconnect()
        card.activated.connect(lambda: fired.append(1))

        pos = QPointF(20.0, 20.0)
        rel = QMouseEvent(
            QEvent.Type.MouseButtonRelease,
            pos,
            pos,
            Qt.MouseButton.LeftButton,
            Qt.MouseButton.NoButton,
            Qt.KeyboardModifier.NoModifier,
        )
        card.mouseReleaseEvent(rel)
        assert fired == []

        dbl = QMouseEvent(
            QEvent.Type.MouseButtonDblClick,
            pos,
            pos,
            Qt.MouseButton.LeftButton,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
        )
        card.mouseDoubleClickEvent(dbl)
        assert len(fired) == 1

        # Keyboard activation (Enter) still works
        key = QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Return, Qt.KeyboardModifier.NoModifier)
        card.keyPressEvent(key)
        assert len(fired) == 2
    finally:
        win.close()
        qapp.processEvents()


def test_fixes_page_cards_command_previews_and_category_filters(qapp: QApplication, tmp_path: Path) -> None:
    """All 10 fix cards render command previews and badges; category filter chips accurately filter cards."""
    from winnet.ui.widgets import BadgeLabel

    win = WinNetDoctorWindow(
        auto_scan=False,
        start_live_monitor=False,
        settings_path=tmp_path / "settings.json",
        accent_hex="#0067c0",
    )
    try:
        page = win.page_fixes
        assert len(page.fix_cards) == 10
        assert len(page.command_preview_labels) == 10
        assert page.btn_filter_all.text() == "All (10)"
        assert page.btn_filter_network.text() == "Network (6)"
        assert page.btn_filter_system.text() == "System (4)"
        assert page.lbl_filter_count.text() == "Showing 10 actions"

        # Every card shows a command preview prefixed with '$ '
        for fid, cmd_lbl in page.command_preview_labels.items():
            assert cmd_lbl.text().startswith("$ "), f"{fid} missing '$ ' command preview"
            assert len(cmd_lbl.text()) > 3

        # Verify distinct impact & privilege badges across cards
        all_badge_texts = {b.text() for b in page.findChildren(BadgeLabel)}
        for expected_badge in (
            "No interruption",
            "Brief ~3s disconnect",
            "~2s desktop restart",
            "Reboot required",
            "Requires Admin",
        ):
            assert expected_badge in all_badge_texts

        # Filter to Network -> 6 cards visible
        page.set_category_filter("network")
        qapp.processEvents()
        assert page.active_filter == "network"
        assert page.btn_filter_network.property("active") is True
        assert page.btn_filter_all.property("active") is False
        assert len(page.visible_fix_ids()) == 6
        assert page.lbl_filter_count.text() == "Showing 6 actions"
        assert not page.fix_card("flush_dns").isHidden()
        assert page.fix_card("clear_temp").isHidden()

        # Filter to System -> 4 cards visible
        page.set_category_filter("system")
        qapp.processEvents()
        assert len(page.visible_fix_ids()) == 4
        assert page.lbl_filter_count.text() == "Showing 4 actions"
        assert not page.fix_card("clear_temp").isHidden()
        assert page.fix_card("flush_dns").isHidden()

        # focus_fix on a filtered-out card switches back to All so it becomes visible
        page.focus_fix("flush_dns")
        qapp.processEvents()
        assert page.active_filter == "all"
        assert page.btn_filter_all.property("active") is True
        assert len(page.visible_fix_ids()) == 10
        assert not page.fix_card("flush_dns").isHidden()

        # Filter to Recommended when none are set -> empty state shown
        page.set_category_filter("recommended")
        qapp.processEvents()
        assert len(page.visible_fix_ids()) == 0
        assert page.lbl_filter_count.text() == "Showing 0 actions"
        assert not page.empty_filter_card.isHidden()
    finally:
        win.close()
        qapp.processEvents()


def test_fixes_recommendations_reordering_and_temp_note(qapp: QApplication, tmp_path: Path) -> None:
    """set_recommendations shows Recommended badges, updates chip count, prioritizes cards, and updates %TEMP% note."""
    win = WinNetDoctorWindow(
        auto_scan=False,
        start_live_monitor=False,
        settings_path=tmp_path / "settings.json",
        accent_hex="#0067c0",
    )
    try:
        page = win.page_fixes

        # Direct set_recommendations with temp_mb
        page.set_recommendations(["clear_temp", "restart_explorer"], temp_mb=728.4)
        qapp.processEvents()
        assert page.btn_filter_recommended.text() == "Recommended (2)"
        assert not page.recommended_badge("clear_temp").isHidden()
        assert not page.recommended_badge("restart_explorer").isHidden()
        assert page.recommended_badge("flush_dns").isHidden()
        # Under All, recommended cards are ordered first
        assert page.visible_fix_ids()[:2] == ["clear_temp", "restart_explorer"]
        # Live %TEMP% size note displayed on clear_temp card
        assert page.temp_note_label is not None
        assert not page.temp_note_label.isHidden()
        assert "~728 MB" in page.temp_note_label.text()

        # Filter to Recommended -> only those 2 cards visible
        page.set_category_filter("recommended")
        qapp.processEvents()
        assert page.visible_fix_ids() == ["clear_temp", "restart_explorer"]
        assert page.lbl_filter_count.text() == "Showing 2 actions"

        # Setting a diagnostic report automatically syncs recommendations & temp size from the report
        report = _sample_report()
        win.set_report(report)
        qapp.processEvents()
        # _sample_report() has a WARNING DNS finding -> open_network_settings + quick_recheck
        assert page.btn_filter_recommended.text() == "Recommended (2)"
        assert not page.recommended_badge("open_network_settings").isHidden()
        assert not page.recommended_badge("quick_recheck").isHidden()
        assert page.recommended_badge("clear_temp").isHidden()
        assert "~420 MB" in page.temp_note_label.text()
    finally:
        win.close()
        qapp.processEvents()


def test_fixes_session_console_history_privacy_and_status_badges(
    qapp: QApplication, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Console appends multi-run history, scrubs under Privacy Mode, clears cleanly, and updates last-run badges."""
    info_calls: list[tuple[str, str]] = []
    monkeypatch.setattr(
        QMessageBox,
        "information",
        lambda _parent, title, msg, *_a, **_kw: info_calls.append((title, msg)) or QMessageBox.StandardButton.Ok,
    )

    win = WinNetDoctorWindow(
        auto_scan=False,
        start_live_monitor=False,
        settings_path=tmp_path / "settings.json",
        accent_hex="#0067c0",
    )
    try:
        win.set_report(_sample_report())
        page = win.page_fixes

        # First run
        page.log_fix_started("flush_dns")
        win.handle_fix_result(
            {
                "action_id": "flush_dns",
                "ok": True,
                "title": "Flush DNS Resolver Cache",
                "output": r"Flushed DNS for CORP-LAPTOP-99 (192.168.42.77)",
                "needs_admin": False,
                "duration_s": 0.34,
            }
        )
        # Second run -> appends without erasing first run
        page.log_fix_started("clear_temp")
        win.handle_fix_result(
            {
                "action_id": "clear_temp",
                "ok": True,
                "title": "Clear User Temp Files",
                "output": r"Cleaned C:\Users\jdoe\AppData\Local\Temp",
                "needs_admin": False,
                "duration_s": 1.2,
                "remaining_temp_mb": 12.0,
            }
        )
        qapp.processEvents()

        console_raw = page.txt_console.toPlainText()
        assert "Flush DNS Resolver Cache (0.3s)" in console_raw
        assert "Clear User Temp Files (1.2s)" in console_raw
        assert "192.168.42.77" in console_raw
        assert "jdoe" in console_raw

        # Last-run status badges updated on cards
        assert not page.status_badge("flush_dns").isHidden()
        assert page.status_badge("flush_dns").text() == "OK · 0.3s"
        assert page.status_badge("flush_dns").property("data-variant") == "ok"

        page.record_fix_result("quick_recheck", ok=False)
        assert page.status_badge("quick_recheck").text() == "Failed"
        assert page.status_badge("quick_recheck").property("data-variant") == "danger"

        page.record_fix_result("renew_dhcp", ok=False, needs_admin=True)
        assert page.status_badge("renew_dhcp").text() == "Admin needed"
        assert page.status_badge("renew_dhcp").property("data-variant") == "warning"

        # Reboot required triggers informational reminder
        win.handle_fix_result(
            {
                "action_id": "reset_network_stack",
                "ok": True,
                "title": "Reset Winsock & TCP/IP Stack",
                "output": "Winsock catalog reset successfully.",
                "needs_admin": False,
                "duration_s": 0.8,
                "reboot_required": True,
            }
        )
        assert len(info_calls) == 1
        assert "restart" in info_calls[0][1].lower()

        # Privacy Mode scrubs all session history entries immediately
        win.set_privacy_mode(True)
        qapp.processEvents()
        scrubbed = page.txt_console.toPlainText()
        assert "192.168.42.77" not in scrubbed
        assert "CORP-LAPTOP-99" not in scrubbed
        assert "jdoe" not in scrubbed
        assert "Flush DNS Resolver Cache" in scrubbed
        assert "Clear User Temp Files" in scrubbed

        # Clear wipes session history cleanly
        page.clear_console()
        assert page.txt_console.toPlainText() == "Console cleared."
        assert page.console_entry_count == 0
    finally:
        win.close()
        qapp.processEvents()


def test_trigger_fix_impact_confirmations(
    qapp: QApplication, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """trigger_fix confirms brief_disconnect, brief_shell_restart, and reboot_required when eligible to run."""
    prompts: list[tuple[str, str]] = []
    monkeypatch.setattr(
        QMessageBox,
        "question",
        lambda _parent, title, msg, *_a, **_kw: prompts.append((title, msg)) or QMessageBox.StandardButton.No,
    )

    win = WinNetDoctorWindow(
        auto_scan=False,
        start_live_monitor=False,
        settings_path=tmp_path / "settings.json",
        accent_hex="#0067c0",
        is_admin=True,
    )
    try:
        win.trigger_fix("renew_dhcp", "brief_disconnect")
        win.trigger_fix("restart_explorer", "brief_shell_restart")
        win.trigger_fix("reset_network_stack", "reboot_required")

        assert len(prompts) == 3
        assert "~3 seconds" in prompts[0][1]
        assert "Windows Explorer" in prompts[1][1]
        assert "Winsock" in prompts[2][1]
        assert "restart" in prompts[2][1].lower()
        # Because user clicked No on all three, no FixWorker was launched
        assert win.fix_worker is None
    finally:
        win.close()
        qapp.processEvents()


def test_fixes_qa_regressions(
    qapp: QApplication, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Regression checks for QA findings H4, H5, M2, M3, and M5."""
    launched: list[str] = []
    win = WinNetDoctorWindow(
        auto_scan=False,
        start_live_monitor=False,
        settings_path=tmp_path / "settings.json",
        accent_hex="#0067c0",
        is_admin=False,
        fix_worker_factory=lambda aid, parent=None: launched.append(aid) or type(
            "_NoopWorker",
            (),
            {
                "finished_fix": type("_Sig", (), {"connect": lambda *_a: None})(),
                "finished": type("_Sig", (), {"connect": lambda *_a: None})(),
                "deleteLater": lambda *_a: None,
                "start": lambda *_a: None,
                "isRunning": lambda *_a: False,
            },
        )(),
    )
    try:
        win.resize(1080, 620)
        win.show()
        win.switch_page(win.pages.indexOf(win.page_fixes))
        qapp.processEvents()

        page = win.page_fixes
        page.set_recommendations(["reset_network_stack", "clear_temp"])
        page.record_fix_result("reset_network_stack", ok=True, duration_s=1.25)
        qapp.processEvents()

        # M2: With Recommended + Admin + status badge active, status badge lives in btn_row
        # (not badges_row) and side-by-side cards stay strictly symmetrical at desktop width.
        win.resize(1320, 820)
        qapp.processEvents()
        left_card = page.fix_card("reset_network_stack")
        right_card = page.fix_card("clear_temp")
        assert abs(left_card.width() - right_card.width()) <= 2
        hbar = page.scroll_area.horizontalScrollBar()
        assert hbar.maximum() <= 2

        # M3: Tab focus chain matches visual card order after set_recommendations().
        first_btn = page.fix_button("reset_network_stack")
        second_btn = page.fix_button("clear_temp")
        assert page.btn_filter_system.nextInFocusChain() is first_btn
        assert first_btn.nextInFocusChain() is second_btn

        # H5: focus_fix after narrowing to "network" resets filter to "all" and scrolls target visible.
        page.set_category_filter("network")
        qapp.processEvents()
        page.focus_fix("check_windows_image")
        qapp.processEvents()
        assert page.active_filter == "all"
        target_card = page.fix_card("check_windows_image")
        assert not target_card.isHidden()
        assert page.scroll_area.verticalScrollBar().value() > 0

        # H4: Failed clear_temp must NOT mark temp_just_cleaned=True in the report.
        win.load_report({"system": {"temp_size_mb": 900.0}, "findings": []})
        win.handle_fix_result(
            {
                "action_id": "clear_temp",
                "ok": False,
                "output": "Permission denied",
                "needs_admin": False,
                "duration_s": 0.1,
                "reboot_required": False,
            }
        )
        raw_after = win.current_report(raw=True)
        assert raw_after is not None
        assert not raw_after["system"].get("temp_just_cleaned", False)

        # M5: Non-admin clicking an admin-required impact fix skips the impact confirmation
        # so the user is not double-prompted before UAC elevation.
        prompts: list[str] = []
        monkeypatch.setattr(
            QMessageBox,
            "question",
            lambda _parent, title, _msg, *_a, **_kw: prompts.append(title) or QMessageBox.StandardButton.No,
        )
        win.trigger_fix("renew_dhcp", "brief_disconnect")
        assert prompts == []
        assert launched == ["renew_dhcp"]
    finally:
        win.close()
        qapp.processEvents()


def test_no_stray_toplevel_windows_before_show(qapp: QApplication, tmp_path: Path) -> None:
    """Constructing WinNetDoctorWindow and switching Fixes filters must never flash parentless top-level windows."""
    from PySide6.QtCore import QEvent, QObject
    from PySide6.QtWidgets import QWidget

    stray_shows: list[tuple[str, str]] = []

    class _TopLevelSpy(QObject):
        def eventFilter(self, obj: QObject, ev: QEvent) -> bool:  # type: ignore[override]
            if (
                isinstance(obj, QWidget)
                and obj.isWindow()
                and ev.type() in (QEvent.Type.Show, QEvent.Type.ShowToParent)
            ):
                stray_shows.append((type(obj).__name__, obj.objectName()))
            return False

    spy = _TopLevelSpy()
    qapp.installEventFilter(spy)
    win: WinNetDoctorWindow | None = None
    try:
        win = WinNetDoctorWindow(
            auto_scan=False,
            start_live_monitor=False,
            settings_path=tmp_path / "settings.json",
            accent_hex="#0067c0",
        )
        # Filter transitions before show() must also never detach cards into top-level windows.
        for key in ("recommended", "network", "system", "all"):
            win.page_fixes.set_category_filter(key)
        qapp.processEvents()
        assert stray_shows == []
    finally:
        qapp.removeEventFilter(spy)
        if win is not None:
            win.close()
            qapp.processEvents()


def test_final_qa_polish_regressions(qapp: QApplication, tmp_path: Path) -> None:
    """Regression checks for L3 (BadgeLabel keyboard), L5 (Settings PawnIO reset), L7 (Overview disk label privacy)."""
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QKeyEvent

    from winnet.ui.pages.overview import OverviewPage
    from winnet.ui.theme import build_palette
    from winnet.ui.widgets import BadgeLabel

    # L3: Clickable BadgeLabel is keyboard-focusable and emits clicked on Return/Space.
    badge = BadgeLabel("Enable °C", variant="info")
    clicks: list[int] = []
    badge.clicked.connect(lambda: clicks.append(1))
    badge.set_clickable(True)
    assert badge.focusPolicy() == Qt.FocusPolicy.TabFocus
    ev = QKeyEvent(QKeyEvent.Type.KeyPress, Qt.Key.Key_Return, Qt.KeyboardModifier.NoModifier)
    badge.keyPressEvent(ev)
    assert len(clicks) == 1

    # L7: OverviewPage masks custom disk volume labels in Privacy Mode without rescanning.
    pal = build_palette("dark", accent_hex="#0067c0")
    ov = OverviewPage(
        pal,
        [{"index": 0, "title": "DISK 0", "model": "NVMe SSD", "bus": "NVMe", "short_tag": "D: (PersonalGames)"}],
        lambda: False,
    )
    assert ov.live_disks[0].tag_badge is not None
    assert ov.live_disks[0].tag_badge.text() == "D: (PersonalGames)"
    ov.set_privacy_mode(True)
    assert ov.live_disks[0].tag_badge.text() == "D:"
    assert "PersonalGames" not in ov.live_disks[0].toolTip()
    ov.set_privacy_mode(False)
    assert ov.live_disks[0].tag_badge.text() == "D: (PersonalGames)"

    # L5: SettingsPage restores CPU sensor badge/button when set_pawnio_installing(False) finishes.
    win = WinNetDoctorWindow(
        auto_scan=False,
        start_live_monitor=False,
        settings_path=tmp_path / "settings.json",
        accent_hex="#0067c0",
    )
    try:
        win.page_settings.update_cpu_sensor_status("", "driver_missing")
        win.page_settings.set_pawnio_installing(True)
        assert win.page_settings.badge_cpu_sensor.text() == "Installing..."
        win.page_settings.set_pawnio_installing(False)
        assert win.page_settings.badge_cpu_sensor.text() == "Driver not installed"
        assert win.page_settings.btn_cpu_sensor_action.text() == "Install PawnIO Driver"

        # Speedtest live stage signal relay (str, dict) must drive NetworkPage & Speedometer live
        win.scan_controller.speedtest_started.emit()
        win.scan_controller.speedtest_stage.emit(
            "ping_done",
            {"pct": 20, "ping_ms": 9.4, "jitter_ms": 0.6, "server_label": "Cloudflare Edge", "server_location": "Bucharest"},
        )
        assert win.page_network.lbl_pg_val.text() == "9.4 ms"
        assert win.page_network.st_prog_bar.value() == 20
        win.scan_controller.speedtest_stage.emit(
            "download",
            {"pct": 52, "mbps": 420.5, "server_sponsor": "Cloudflare"},
        )
        assert win.page_network.lbl_dl_val.text() == "420.5 Mbps"
        assert win.page_network.st_prog_bar.value() == 52
        win.scan_controller.speedtest_stage.emit(
            "upload",
            {"pct": 84, "mbps": 310.2, "server_sponsor": "Cloudflare"},
        )
        assert win.page_network.lbl_ul_val.text() == "310.2 Mbps"
        assert win.page_network.st_prog_bar.value() == 84
    finally:
        win.close()
        qapp.processEvents()


def test_uniform_smooth_scrolling_across_all_pages(qapp: QApplication, tmp_path: Path) -> None:
    """All scrollable pages share FluentScrollBar + snappy display-paced smooth scrolling without tail stalls."""
    import time

    from PySide6.QtCore import QPoint, QPointF, Qt
    from PySide6.QtGui import QWheelEvent
    from PySide6.QtWidgets import QScrollArea

    win = WinNetDoctorWindow(
        auto_scan=False,
        start_live_monitor=False,
        settings_path=tmp_path / "settings.json",
        accent_hex="#0067c0",
    )
    try:
        win.resize(1200, 740)
        win.load_report(_sample_report())
        win.show()
        qapp.processEvents()

        # Inner tables on HardwarePage never hijack vertical wheel scrolling.
        for tbl in (win.page_hardware.tbl_smart, win.page_hardware.tbl_ram, win.page_hardware.tbl_cpu):
            assert tbl.verticalScrollBarPolicy() == Qt.ScrollBarPolicy.ScrollBarAlwaysOff

        # Every page's primary QScrollArea uses FluentScrollBar with opaque painting and settles crisply.
        for idx in (0, 1, 2, 4, 5):
            win.switch_page(idx)
            qapp.processEvents()
            page = win.pages.currentWidget()
            scroll_areas = page.findChildren(QScrollArea)
            assert scroll_areas, f"Page {idx} missing QScrollArea"
            sa = scroll_areas[0]
            sb = sa.verticalScrollBar()
            assert isinstance(sb, FluentScrollBar)
            assert sb.testAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)

            if sb.maximum() <= 0:
                continue

            sb.setValue(0)
            qapp.processEvents()
            expected = min(sb.maximum(), 140)
            ev = QWheelEvent(
                QPointF(200, 200),
                QPointF(200, 200),
                QPoint(0, 0),
                QPoint(0, -120),
                Qt.MouseButton.NoButton,
                Qt.KeyboardModifier.NoModifier,
                Qt.ScrollPhase.NoScrollPhase,
                False,
            )
            qapp.sendEvent(sa.viewport(), ev)
            deadline = time.perf_counter() + 0.55
            while time.perf_counter() < deadline and sb.value() < expected:
                qapp.processEvents()
                time.sleep(0.002)
            assert sb.value() == expected, f"Page {idx} did not settle cleanly ({sb.value()} != {expected})"
    finally:
        win.close()
        qapp.processEvents()


def test_ui_tests_do_not_access_private_window_or_page_internals() -> None:
    """Guard: tests/ui/ must exercise public APIs and never reach into private win._* or page._* internals."""
    import ast

    ui_tests_dir = Path(__file__).resolve().parent
    violations: list[str] = []
    for py_file in sorted(ui_tests_dir.glob("*.py")):
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Attribute):
                continue
            if not node.attr.startswith("_") or node.attr.startswith("__"):
                continue
            target_name = ""
            if isinstance(node.value, ast.Name):
                target_name = node.value.id
            elif isinstance(node.value, ast.Attribute):
                target_name = node.value.attr
            if target_name in {"win", "window", "page", "ov"} or target_name.startswith("page_"):
                violations.append(f"{py_file.name}:{node.lineno}: {target_name}.{node.attr}")
    assert not violations, "UI tests accessed private window/page internals:\n" + "\n".join(violations)
