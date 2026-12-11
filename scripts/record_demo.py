"""Record a clean, PII-free ~22-second README demo GIF (docs/demo.gif) headlessly using Pillow."""

from __future__ import annotations

import os
import sys
import tempfile
from io import BytesIO
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]


def _build_synthetic_demo_report() -> dict[str, Any]:
    """Build a 100% synthetic, PII-free demo report using RFC 5737 documentation IPs."""
    raw: dict[str, Any] = {
        "schema_version": 2,
        "app_version": "3.0.0",
        "generated_at": "2026-12-11 10:15:42",
        "sanitized": False,
        "system": {
            "hostname": "DEV-WORKSTATION",
            "os": "Windows 11 Pro 24H2 (Build 26100)",
            "architecture": "64-bit",
            "computer_model": "ASUS ROG STRIX Z790-E GAMING",
            "motherboard": {
                "manufacturer": "ASUS",
                "product": "ROG STRIX Z790-E GAMING",
                "version": "Rev 1.xx",
                "serial": "DEMO-MB-01",
            },
            "bios": {
                "manufacturer": "American Megatrends Inc.",
                "version": "2503",
                "release_date": "2026-08-20",
                "firmware_type": "UEFI",
                "secure_boot": "Enabled",
            },
            "os_details": {
                "display_version": "24H2",
                "build": "26100",
                "version": "10.0.26100",
                "install_date": "2025-03-14",
                "last_boot": "2026-12-10 08:22:10",
                "system_dir": r"C:\Windows\System32",
                "os_arch": "64-bit",
                "startup_names": ["Windows Security", "OneDrive", "NVIDIA App", "Docker Desktop"],
            },
            "uptime_hours": 25.9,
            "startup_apps_count": 4,
            "cpu_name": "Intel(R) Core(TM) i7-13700K CPU @ 3.40GHz",
            "cpu_cores": 24,
            "cpu_physical_cores": 16,
            "cpu_logical_processors": 24,
            "cpu_max_clock_mhz": 5400,
            "cpu_l2_kb": 24576,
            "cpu_l3_kb": 30720,
            "cpu_socket": "LGA1700",
            "cpu_load_pct": 18.4,
            "cpu_virtualization": True,
            "ram_total_gb": 32.0,
            "ram_used_gb": 11.8,
            "ram_used_pct": 36.9,
            "ram_details": {
                "slots_total": 4,
                "slots_used": 2,
                "max_capacity_gb": 128,
                "total_installed_gb": 32.0,
                "memory_type": "DDR5",
                "configured_speed_mhz": 5600,
                "modules": [],
            },
            "gpus": [
                {
                    "name": "NVIDIA GeForce RTX 4070",
                    "vendor": "NVIDIA",
                    "vram_gb": 12.0,
                    "driver_version": "566.36",
                    "driver_date": "2026-11-18",
                    "resolution": "2560 x 1440",
                    "refresh_hz": 165,
                    "bits_per_pixel": 32,
                    "dac_type": "Integrated RAMDAC",
                    "video_mode": "2560 x 1440 x 32-bit",
                    "pnp_id": "PCI\\VEN_10DE&DEV_2786",
                    "status": "OK",
                    "processor": "NVIDIA GeForce RTX 4070",
                }
            ],
            "battery": {"present": False, "status": "AC Power (Desktop)", "power_plan": "Balanced"},
            "system_drive": "C:",
            "temp_drive": "C:",
            "temp_size_mb": 1420.5,
            "disks": [
                {"drive": "C:", "total_gb": 256.0, "free_gb": 38.4, "used_pct": 85.0},
                {"drive": "D:", "total_gb": 1863.0, "free_gb": 1180.0, "used_pct": 36.7},
            ],
            "physical_disks": [
                {
                    "name": "Samsung SSD 990 PRO 1TB",
                    "media": "SSD",
                    "bus_type": "NVMe",
                    "size_gb": 931.5,
                    "health": "Healthy",
                    "operational_status": "OK",
                    "wmi_status": "OK",
                    "spindle_rpm": 0,
                    "partitions": 3,
                    "serial": "DEMO-SSD-01",
                    "firmware": "4B2QJXD7",
                    "reliability": {"temperature_c": 38, "wear_pct": 2},
                }
            ],
        },
        "network": {
            "adapter": "Intel(R) Ethernet Controller I226-V",
            "link_speed": "2.5 Gbps",
            "local_ip": "192.168.10.42",
            "gateway": "192.168.10.1",
            "gateway_display": "192.168.10.1",
            "mac_address": "00:1A:2B:3C:4D:5E",
            "dns_servers": ["192.168.10.1", "1.1.1.1"],
            "wifi": {"connected": False},
            "isp_info": {
                "public_ip": "198.51.100.42",
                "isp": "FiberNet Communications",
                "city": "London, GB",
            },
        },
        "pings": [
            {"label": "Default Gateway", "target": "192.168.10.1", "reachable": True, "loss_pct": 0, "avg_ms": 0.6, "min_ms": 0.4, "max_ms": 0.9, "jitter_ms": 0.2},
            {"label": "Cloudflare DNS", "target": "1.1.1.1", "reachable": True, "loss_pct": 0, "avg_ms": 8.4, "min_ms": 7.9, "max_ms": 9.1, "jitter_ms": 0.4},
            {"label": "Google DNS", "target": "8.8.8.8", "reachable": True, "loss_pct": 0, "avg_ms": 12.7, "min_ms": 11.8, "max_ms": 13.5, "jitter_ms": 0.6},
            {"label": "Google HTTPS", "target": "google.com", "reachable": True, "loss_pct": 0, "avg_ms": 13.2, "min_ms": 12.4, "max_ms": 14.1, "jitter_ms": 0.5},
        ],
        "dns_benchmark": [
            {"provider": "Cloudflare", "detected_provider": "Cloudflare", "is_current": False, "server": "1.1.1.1", "avg_ms": 8.1, "ok": True, "is_fastest": True},
            {"provider": "Google Public", "detected_provider": "Google Public DNS", "is_current": False, "server": "8.8.8.8", "avg_ms": 12.6, "ok": True, "is_fastest": False},
            {"provider": "Current Router DNS", "detected_provider": "Local Gateway", "is_current": True, "server": "192.168.10.1", "avg_ms": 14.2, "ok": True, "is_fastest": False},
        ],
        "ports": [
            {"service": "DNS (TCP/53)", "target": "1.1.1.1:53", "ok": True, "ms": 9.1},
            {"service": "HTTPS Web (TCP/443)", "target": "google.com:443", "ok": True, "ms": 14.8},
        ],
        "traceroute": [
            {"hop": 1, "ip": "192.168.10.1", "avg_ms": 0.5, "status": "OK"},
            {"hop": 2, "ip": "100.64.12.1", "avg_ms": 3.4, "status": "OK"},
            {"hop": 3, "ip": "198.51.100.1", "avg_ms": 6.1, "status": "OK"},
            {"hop": 4, "ip": "1.1.1.1", "avg_ms": 8.4, "status": "OK"},
        ],
        "speed_test": {
            "ok": True,
            "skipped": False,
            "download_mbps": 486.4,
            "upload_mbps": 412.8,
            "ping_ms": 8.9,
            "jitter_ms": 0.4,
            "server_label": "Cloudflare Edge (London, GB)",
            "server_sponsor": "Cloudflare Edge",
            "server_location": "London, GB",
            "engine": "Cloudflare HTTPS",
            "seconds": 9.4,
            "bytes_down": 280_000_000,
            "bytes_up": 140_000_000,
        },
        "processes_events": {"top_ram": [], "top_cpu": [], "event_errors": []},
        "errors": [],
    }
    from winnet.core import recalculate_triage

    recalculate_triage(raw)
    return raw


def _grab_pil(win: Any, target_width: int = 1120) -> Any:
    from PIL import Image
    from PySide6.QtCore import QBuffer, QIODevice

    pixmap = win.grab()
    buf = QBuffer()
    buf.open(QIODevice.OpenModeFlag.WriteOnly)
    pixmap.save(buf, "PNG")
    raw_bytes = bytes(buf.data())
    buf.close()

    img = Image.open(BytesIO(raw_bytes)).convert("RGB")
    if img.width > target_width:
        ratio = target_width / float(img.width)
        img = img.resize((target_width, round(img.height * ratio)), Image.Resampling.LANCZOS)
    return img


def _push_live_tick(win: Any, step: int) -> None:
    cpu = 16.0 + (step % 7) * 1.4
    gpu = 11.0 + (step % 5) * 1.2
    win.page_overview.update_live_sample(
        {
            "cpu_pct": round(cpu, 1),
            "cpu_temp_c": 47.0,
            "cpu_temp_source": "PawnIO Direct MSR",
            "cpu_temp_status": "ok",
            "ram_pct": 36.9,
            "ram_used_gb": 11.8,
            "ram_total_gb": 32.0,
            "gpu": {"name": "NVIDIA GeForce RTX 4070", "util_pct": round(gpu, 1), "temp_c": 41.0},
            "disks": [
                {
                    "index": 0,
                    "title": "DISK 0",
                    "short_tag": "C: (System)",
                    "model": "Samsung SSD 990 PRO 1TB",
                    "bus": "NVMe",
                    "letters": ["C:"],
                    "active_pct": 4.2,
                    "total_mbs": 14.2,
                    "read_mbs": 9.6,
                    "write_mbs": 4.6,
                    "free_gb": 38.4,
                    "total_gb": 256.0,
                    "used_pct": 85.0,
                    "temp_c": 38.0,
                    "warn_temp_c": 70.0,
                },
                {
                    "index": 1,
                    "title": "DISK 1",
                    "short_tag": "D: (Storage)",
                    "model": "WD_BLACK SN850X 2000GB",
                    "bus": "NVMe",
                    "letters": ["D:"],
                    "active_pct": 1.1,
                    "total_mbs": 2.4,
                    "read_mbs": 1.8,
                    "write_mbs": 0.6,
                    "free_gb": 1180.0,
                    "total_gb": 1863.0,
                    "used_pct": 36.7,
                    "temp_c": 36.0,
                    "warn_temp_c": 70.0,
                },
            ],
        }
    )


def record_demo(output_path: Path | None = None) -> Path:
    """Capture frames across Scan -> Overview -> Fixes -> Network -> Privacy Mode and save GIF."""
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    os.environ["QT_QPA_FONTDIR"] = r"C:\Windows\Fonts"
    src_str = str(ROOT / "src")
    if src_str not in sys.path:
        sys.path.insert(0, src_str)

    from PIL import Image
    from PySide6.QtGui import QFont
    from PySide6.QtWidgets import QApplication

    from winnet.ui.main_window import WinNetDoctorWindow
    from winnet.ui.pages.overview import OverviewPage
    from winnet.ui.widgets import attach_fluent_scrolling

    out = output_path or (ROOT / "docs" / "demo.gif")
    out.parent.mkdir(parents=True, exist_ok=True)

    app = QApplication.instance() or QApplication([])
    assert isinstance(app, QApplication)
    app.setFont(QFont("Segoe UI", 9))

    disks_meta = [
        {"index": 0, "title": "DISK 0", "model": "Samsung SSD 990 PRO 1TB", "bus": "NVMe", "short_tag": "C: (System)"},
        {"index": 1, "title": "DISK 1", "model": "WD_BLACK SN850X 2000GB", "bus": "NVMe", "short_tag": "D: (Storage)"},
    ]

    frames: list[Any] = []
    durations: list[int] = []

    def snap(ms: int) -> None:
        for _ in range(4):
            app.processEvents()
        frames.append(_grab_pil(win))
        durations.append(ms)

    with tempfile.TemporaryDirectory() as td:
        win = WinNetDoctorWindow(
            auto_scan=False,
            start_live_monitor=False,
            settings_path=Path(td) / "settings.json",
            accent_hex="#0067c0",
        )
        win.settings.respect_animations = False

        idx_ov = win.pages.indexOf(win.page_overview)
        old_ov = win.page_overview
        win.page_overview = OverviewPage(win.palette, disks_meta, win._respect_animations)
        win.pages.removeWidget(old_ov)
        old_ov.deleteLater()
        win.pages.insertWidget(idx_ov, win.page_overview)
        win._fluent_scrollbars.extend(
            attach_fluent_scrolling(win.page_overview, win.palette, respect_animations_fn=win._respect_animations)
        )
        win.presenter._page_overview = win.page_overview  # keep presenter pointing to demo overview
        win.apply_theme("dark", persist=False)
        win.set_privacy_mode(False)
        win.resize(1220, 760)
        win.show()

        for s in range(10):
            _push_live_tick(win, s)

        # Act 1: Run Scan progress (~3.6s)
        win.presenter.on_scan_started()
        snap(500)
        stages = [
            (1, 5, "Collecting hardware & storage inventory..."),
            (2, 5, "Analyzing active network adapter & Wi-Fi..."),
            (3, 5, "Running latency, jitter & DNS benchmark..."),
            (4, 5, "Scanning Windows Event Log (48h)..."),
            (5, 5, "Computing health score & recommendations..."),
        ]
        for step, total, msg in stages:
            win.presenter.on_scan_progress(step, total, msg)
            _push_live_tick(win, 10 + step)
            snap(580)

        # Act 2: Overview Health Ring animating 0 -> 92 (~4.4s)
        raw = _build_synthetic_demo_report()
        win.presenter.set_scan_busy(False)
        win.load_report(raw)
        ring = win.page_overview.health_ring
        ring._anim.stop()
        for val in (18, 42, 68, 84, 92):
            ring.set_display_score(float(val))
            snap(110)
        snap(2400)

        # Act 3: Deep-link Fix now -> Fixes page running Clear Temp (~6.0s)
        win.switch_page(4)
        win.page_fixes.focus_fix("clear_temp")
        snap(1400)

        win.page_fixes.set_running(True, "clear_temp")
        win.page_fixes.log_fix_started("clear_temp")
        snap(900)

        win.handle_fix_result(
            {
                "action_id": "clear_temp",
                "ok": True,
                "title": "Clear User Temp Files",
                "output": (
                    r"Cleaned C:\Users\DemoUser\AppData\Local\Temp"
                    "\nRemoved 348 stale files (older than 24h) · Freed 1,408.5 MB (skipped 6 in-use files)."
                ),
                "needs_admin": False,
                "duration_s": 0.6,
                "remaining_temp_mb": 12.0,
            }
        )
        # Scroll to show the console output at the bottom, then show updated badge
        win.page_fixes.scroll_area.verticalScrollBar().setValue(
            win.page_fixes.scroll_area.verticalScrollBar().maximum()
        )
        snap(2600)

        # Act 4: Network page with Speedometer (~3.0s)
        win.switch_page(1)
        gauge = win.page_network.speedometer
        gauge._anim.setCurrentTime(gauge._anim.duration())
        gauge._anim.stop()
        gauge.update()
        win.page_network.refit_tables()
        snap(2600)

        # Act 5: Privacy Mode OFF -> ON live masking (~5.5s)
        win.switch_page(0)
        ring.set_display_score(float((win.current_report() or {}).get("health_score", 92)))
        snap(1300)

        win.set_privacy_mode(True)
        ring.set_display_score(float((win.current_report() or {}).get("health_score", 92)))
        snap(2000)

        win.switch_page(1)
        win.page_network.refit_tables()
        snap(2200)

        win.close()

    # Quantize frames with an optimized 256-color palette for crisp Fluent UI and small GIF size
    pal_frames = [
        f.quantize(colors=192, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE) for f in frames
    ]
    pal_frames[0].save(
        out,
        save_all=True,
        append_images=pal_frames[1:],
        duration=durations,
        loop=0,
        optimize=True,
    )
    total_s = sum(durations) / 1000.0
    size_mb = out.stat().st_size / (1024 * 1024)
    print(f"Saved {out} ({len(frames)} frames, {total_s:.1f}s, {size_mb:.2f} MB)")
    return out


if __name__ == "__main__":
    record_demo()
