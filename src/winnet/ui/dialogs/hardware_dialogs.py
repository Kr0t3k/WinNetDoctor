"""Fluent modal detail dialogs for CPU, GPU, RAM, Motherboard/BIOS, OS, Power, and scan warnings."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from winnet.ui.icons import svg_pixmap
from winnet.ui.theme import ThemePalette, apply_windows_titlebar_theme, build_qss
from winnet.ui.widgets import (
    BadgeLabel,
    InfoBar,
    attach_fluent_scrolling,
    format_uptime,
    make_card,
    wrap_scroll,
)


def _add_kv_grid(layout: QVBoxLayout, pairs: list[tuple[str, str]]) -> None:
    grid = QGridLayout()
    grid.setHorizontalSpacing(18)
    grid.setVerticalSpacing(7)
    for idx, (key_txt, val_txt) in enumerate(pairs):
        row = idx // 2
        col = (idx % 2) * 2
        kl = QLabel(f"{key_txt}:")
        kl.setObjectName("MutedText")
        vl = QLabel(str(val_txt or "N/A"))
        vl.setObjectName("SubTitle")
        vl.setWordWrap(True)
        vl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        grid.addWidget(kl, row, col, Qt.AlignmentFlag.AlignTop)
        grid.addWidget(vl, row, col + 1, Qt.AlignmentFlag.AlignTop)
    grid.setColumnStretch(1, 1)
    grid.setColumnStretch(3, 1)
    layout.addLayout(grid)


class HardwareDetailsDialog(QDialog):
    """Reusable Fluent specifications dialog for hardware subsystems."""

    def __init__(
        self,
        window_title: str,
        headline: str,
        subtitle: str,
        icon_name: str,
        sections: list[dict[str, Any]],
        palette: ThemePalette,
        respect_animations_fn: Callable[[], bool],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(window_title)
        self.setMinimumSize(620, 420)
        self.resize(700, 500)
        self.setStyleSheet(build_qss(palette))

        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 18, 20, 16)
        lay.setSpacing(14)

        banner, b_lay = make_card()
        b_row = QHBoxLayout()
        b_row.setSpacing(12)
        ico_lbl = QLabel()
        ico_lbl.setFixedSize(28, 28)
        ico_lbl.setPixmap(svg_pixmap(icon_name, palette.accent_text, size=24))
        b_row.addWidget(ico_lbl, 0, Qt.AlignmentFlag.AlignTop)

        text_col = QVBoxLayout()
        text_col.setSpacing(3)
        h_lbl = QLabel(headline)
        h_lbl.setObjectName("HeroHeadline")
        h_lbl.setWordWrap(True)
        s_lbl = QLabel(subtitle)
        s_lbl.setObjectName("MutedText")
        s_lbl.setWordWrap(True)
        text_col.addWidget(h_lbl)
        text_col.addWidget(s_lbl)
        b_row.addLayout(text_col, 1)
        b_lay.addLayout(b_row)
        lay.addWidget(banner)

        sc_inner = QWidget()
        sc_lay = QVBoxLayout(sc_inner)
        sc_lay.setContentsMargins(0, 0, 4, 0)
        sc_lay.setSpacing(12)

        for sec in sections:
            card, c_lay = make_card(sec.get("title"), sec.get("subtitle"))
            pairs = sec.get("pairs") or []
            if pairs:
                _add_kv_grid(c_lay, pairs)
            note = sec.get("note")
            if note:
                nl = QLabel(str(note))
                nl.setObjectName("BodyText")
                nl.setWordWrap(True)
                nl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
                c_lay.addWidget(nl)
            sc_lay.addWidget(card)

        sc_lay.addStretch(1)
        lay.addWidget(wrap_scroll(sc_inner), 1)

        foot = QHBoxLayout()
        foot.addStretch(1)
        btn_close = QPushButton("Close")
        btn_close.setObjectName("SecondaryBtn")
        btn_close.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_close.setDefault(True)
        btn_close.clicked.connect(self.accept)
        foot.addWidget(btn_close)
        lay.addLayout(foot)

        attach_fluent_scrolling(self, palette, respect_animations_fn)
        apply_windows_titlebar_theme(int(self.winId()), palette.is_dark)


class RamDetailsDialog(QDialog):
    """Fluent modal dialog showing installed RAM DIMM modules and channel metadata."""

    def __init__(
        self,
        ram_details: dict[str, Any],
        ram_used_gb: float,
        ram_total_gb: float,
        palette: ThemePalette,
        respect_animations_fn: Callable[[], bool],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Memory (RAM) — Installed Modules")
        self.setMinimumSize(640, 440)
        self.resize(710, 520)
        self.setStyleSheet(build_qss(palette))

        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 18, 20, 16)
        lay.setSpacing(14)

        total_inst = ram_details.get("total_installed_gb") or ram_total_gb
        mtype = ram_details.get("memory_type") or "RAM"
        spd = ram_details.get("configured_speed_mhz") or 0
        slots_used = ram_details.get("slots_used") or 0
        slots_tot = ram_details.get("slots_total") or slots_used
        max_gb = ram_details.get("max_capacity_gb") or 0
        channel_lbl = "Dual / Multi-Channel" if slots_used >= 2 else ("Single-Channel" if slots_used == 1 else "N/A")

        banner, b_lay = make_card()
        b_row = QHBoxLayout()
        b_row.setSpacing(12)
        ico = QLabel()
        ico.setFixedSize(28, 28)
        ico.setPixmap(svg_pixmap("ram", palette.accent_text, size=24))
        b_row.addWidget(ico, 0, Qt.AlignmentFlag.AlignTop)

        text_col = QVBoxLayout()
        text_col.setSpacing(3)
        spd_txt = f" @ {spd} MT/s" if spd else ""
        t_lbl = QLabel(f"{total_inst:g} GB {mtype}{spd_txt}")
        t_lbl.setObjectName("HeroHeadline")
        max_txt = f" · Max Supported: {max_gb} GB" if max_gb else ""
        s_lbl = QLabel(
            f"Slots Used: {slots_used} of {slots_tot} · Mode: {channel_lbl}{max_txt}"
            f" · In Use: {ram_used_gb:.1f} / {ram_total_gb:.1f} GB"
        )
        s_lbl.setObjectName("MutedText")
        s_lbl.setWordWrap(True)
        text_col.addWidget(t_lbl)
        text_col.addWidget(s_lbl)
        b_row.addLayout(text_col, 1)
        b_lay.addLayout(b_row)
        lay.addWidget(banner)

        sc_inner = QWidget()
        sc_lay = QVBoxLayout(sc_inner)
        sc_lay.setContentsMargins(0, 0, 4, 0)
        sc_lay.setSpacing(10)

        modules = ram_details.get("modules") or []
        if not modules:
            empty = QLabel("No physical memory module details were exposed by SMBIOS (common on virtual machines).")
            empty.setObjectName("MutedText")
            empty.setWordWrap(True)
            sc_lay.addWidget(empty)
        else:
            for mod in modules:
                cap_g = mod.get("capacity_gb", 0)
                mfg = str(mod.get("manufacturer") or "Unknown")
                loc = str(mod.get("device_locator") or f"Slot {mod.get('slot_index', 1)}")
                bank = str(mod.get("bank_label") or "")
                loc_full = f"{loc} ({bank})" if bank and bank.lower() not in loc.lower() else loc

                card = QFrame()
                card.setObjectName("Card")
                ml = QVBoxLayout(card)
                ml.setContentsMargins(16, 14, 16, 14)
                ml.setSpacing(8)

                hdr = QHBoxLayout()
                hdr.setSpacing(8)
                title = QLabel(f"Slot #{mod.get('slot_index', 1)}: {cap_g:g} GB {mod.get('memory_type', 'RAM')} — {mfg}")
                title.setObjectName("CardTitle")
                title.setWordWrap(True)
                hdr.addWidget(title, 1)
                hdr.addWidget(BadgeLabel(loc_full, variant="accent"))
                ml.addLayout(hdr)

                rated = f"{mod.get('speed_mhz')} MT/s" if mod.get("speed_mhz") else "N/A"
                active = f"{mod.get('configured_speed_mhz')} MT/s" if mod.get("configured_speed_mhz") else rated
                pairs = [
                    ("Manufacturer", mfg),
                    ("Part Number", str(mod.get("part_number") or "N/A")),
                    ("Form Factor", str(mod.get("form_factor") or "N/A")),
                    ("Memory Type", str(mod.get("memory_type") or "N/A")),
                    ("Running Speed", active),
                    ("Rated Max Speed", rated),
                    ("Voltage", str(mod.get("voltage") or "N/A")),
                    ("Bus Width / ECC", str(mod.get("data_width") or "N/A")),
                    ("Serial Number", str(mod.get("serial") or "N/A")),
                ]
                _add_kv_grid(ml, pairs)
                sc_lay.addWidget(card)

        sc_lay.addStretch(1)
        lay.addWidget(wrap_scroll(sc_inner), 1)

        foot = QHBoxLayout()
        foot.addStretch(1)
        btn_close = QPushButton("Close")
        btn_close.setObjectName("SecondaryBtn")
        btn_close.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_close.setDefault(True)
        btn_close.clicked.connect(self.accept)
        foot.addWidget(btn_close)
        lay.addLayout(foot)

        attach_fluent_scrolling(self, palette, respect_animations_fn)
        apply_windows_titlebar_theme(int(self.winId()), palette.is_dark)


class ScanWarningsDialog(QDialog):
    """Compact modal listing non-fatal partial scan errors collected in report['errors']."""

    def __init__(
        self,
        errors: list[dict[str, Any]],
        palette: ThemePalette,
        respect_animations_fn: Callable[[], bool],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Scan Warnings")
        self.setMinimumSize(520, 320)
        self.resize(600, 380)
        self.setStyleSheet(build_qss(palette))

        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 18, 20, 16)
        lay.setSpacing(12)

        hdr = QLabel(f"Partial Scan Warnings ({len(errors)})")
        hdr.setObjectName("HeroHeadline")
        lay.addWidget(hdr)

        sub = QLabel("One or more diagnostic stages reported non-fatal errors. Other results remain valid.")
        sub.setObjectName("MutedText")
        sub.setWordWrap(True)
        lay.addWidget(sub)

        sc_inner = QWidget()
        sc_lay = QVBoxLayout(sc_inner)
        sc_lay.setContentsMargins(0, 0, 4, 0)
        sc_lay.setSpacing(8)
        for err in errors:
            stage = str(err.get("stage") or "scan")
            msg = str(err.get("message") or "Unknown error")
            sc_lay.addWidget(InfoBar("WARNING", stage, msg, palette))
        sc_lay.addStretch(1)
        lay.addWidget(wrap_scroll(sc_inner), 1)

        foot = QHBoxLayout()
        foot.addStretch(1)
        btn_close = QPushButton("Close")
        btn_close.setObjectName("SecondaryBtn")
        btn_close.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_close.setDefault(True)
        btn_close.clicked.connect(self.accept)
        foot.addWidget(btn_close)
        lay.addLayout(foot)

        attach_fluent_scrolling(self, palette, respect_animations_fn)
        apply_windows_titlebar_theme(int(self.winId()), palette.is_dark)


# ---------------------------------------------------------------------------
# Convenience Builders for Each Hardware Category
# ---------------------------------------------------------------------------


def open_cpu_dialog(
    report: dict[str, Any],
    last_live: dict[str, Any],
    palette: ThemePalette,
    respect_animations_fn: Callable[[], bool],
    parent: QWidget | None = None,
) -> HardwareDetailsDialog:
    sys_i = report.get("system", {})
    p_cores = sys_i.get("cpu_physical_cores") or 0
    l_cores = sys_i.get("cpu_logical_processors") or sys_i.get("cpu_cores") or 0
    max_clk = int(sys_i.get("cpu_max_clock_mhz") or 0)
    cur_clk = int(sys_i.get("cpu_current_clock_mhz") or 0)
    l2_kb = int(sys_i.get("cpu_l2_kb") or 0)
    l3_kb = int(sys_i.get("cpu_l3_kb") or 0)
    virt = sys_i.get("cpu_virtualization")
    virt_s = "Enabled (BIOS/UEFI)" if virt is True else ("Disabled" if virt is False else "N/A")
    live_cpu = last_live.get("cpu_pct", sys_i.get("cpu_load_pct", 0.0))

    sections = [
        {
            "title": "Processor Architecture & Clock",
            "pairs": [
                ("Model Name", sys_i.get("cpu_name") or "Unknown CPU"),
                ("Manufacturer", sys_i.get("cpu_manufacturer") or "Unknown"),
                ("Family / Stepping", sys_i.get("cpu_caption") or "N/A"),
                ("Socket", sys_i.get("cpu_socket") or "N/A"),
                ("Physical Cores", str(p_cores or "N/A")),
                ("Logical Threads", str(l_cores or "N/A")),
                ("Base / Max Clock", f"{max_clk / 1000:.2f} GHz ({max_clk} MHz)" if max_clk else "N/A"),
                ("Current Clock", f"{cur_clk / 1000:.2f} GHz ({cur_clk} MHz)" if cur_clk else "N/A"),
            ],
        },
        {
            "title": "Cache, Virtualization & Runtime",
            "pairs": [
                ("L2 Cache", f"{l2_kb / 1024:g} MB ({l2_kb:,} KB)" if l2_kb else "N/A"),
                ("L3 Cache", f"{l3_kb / 1024:g} MB ({l3_kb:,} KB)" if l3_kb else "N/A"),
                ("Architecture", f"{sys_i.get('architecture', 'x64')} ({sys_i.get('cpu_address_width', 64)}-bit)"),
                ("Hardware Virtualization", virt_s),
                ("Live CPU Load", f"{float(live_cpu):.1f}%"),
                ("System Uptime", format_uptime(sys_i.get("uptime_hours", 0.0))),
            ],
        },
    ]
    return HardwareDetailsDialog(
        window_title="Processor (CPU) — Specifications",
        headline=str(sys_i.get("cpu_name") or "Processor"),
        subtitle=f"{p_cores} Physical Cores · {l_cores} Threads · Socket {sys_i.get('cpu_socket') or 'N/A'}",
        icon_name="hardware",
        sections=sections,
        palette=palette,
        respect_animations_fn=respect_animations_fn,
        parent=parent,
    )


def open_gpu_dialog(
    report: dict[str, Any],
    last_live: dict[str, Any],
    palette: ThemePalette,
    respect_animations_fn: Callable[[], bool],
    parent: QWidget | None = None,
) -> HardwareDetailsDialog:
    sys_i = report.get("system", {})
    gpus = sys_i.get("gpus") or []
    live_gpu = last_live.get("gpu") or {}
    live_u = live_gpu.get("util_pct")
    live_t = live_gpu.get("temp_c")

    sections: list[dict[str, Any]] = []
    if not gpus:
        sections.append({"title": "Graphics Adapter", "note": "No dedicated GPU details were reported by Windows WMI."})
    else:
        for idx, g in enumerate(gpus, 1):
            res = g.get("resolution") or "N/A"
            hz = f" @ {g['refresh_hz']} Hz" if g.get("refresh_hz") else ""
            bpp = f"{g['bits_per_pixel']}-bit color" if g.get("bits_per_pixel") else "N/A"
            pairs = [
                ("Adapter Name", g.get("name") or "Display Adapter"),
                ("Vendor", g.get("vendor") or "Unknown"),
                ("Video Processor", g.get("processor") or "N/A"),
                ("Dedicated VRAM", f"{g['vram_gb']:g} GB" if g.get("vram_gb") else "Shared / N/A"),
                ("Driver Version", g.get("driver_version") or "N/A"),
                ("Driver Date", g.get("driver_date") or "N/A"),
                ("Display Mode", f"{res}{hz}"),
                ("Color Depth", bpp),
                ("Adapter DAC Type", g.get("dac_type") or "N/A"),
                ("Device Status", g.get("status") or "OK"),
            ]
            if idx == 1:
                if live_u is not None:
                    pairs.append(("Live Utilization", f"{float(live_u):.1f}%"))
                if live_t is not None:
                    pairs.append(("Live Temperature", f"{float(live_t):.0f} °C"))
            if g.get("pnp_id"):
                pairs.append(("PNP Hardware ID", str(g["pnp_id"])))
            sections.append(
                {
                    "title": f"GPU #{idx}: {g.get('name', 'Display Adapter')}",
                    "subtitle": str(g.get("vendor") or "Graphics"),
                    "pairs": pairs,
                }
            )

    g0 = gpus[0] if gpus else {}
    sub_parts = []
    if g0.get("vram_gb"):
        sub_parts.append(f"{g0['vram_gb']:g} GB Dedicated VRAM")
    if g0.get("resolution"):
        sub_parts.append(f"{g0['resolution']}" + (f" @ {g0['refresh_hz']} Hz" if g0.get("refresh_hz") else ""))
    if live_t is not None:
        sub_parts.append(f"Live Temp: {float(live_t):.0f}°C")

    return HardwareDetailsDialog(
        window_title="Graphics (GPU) — Specifications",
        headline=str(g0.get("name") or "Graphics Adapter"),
        subtitle=" · ".join(sub_parts) or "Display & driver telemetry",
        icon_name="gpu",
        sections=sections,
        palette=palette,
        respect_animations_fn=respect_animations_fn,
        parent=parent,
    )


def open_ram_dialog(
    report: dict[str, Any],
    palette: ThemePalette,
    respect_animations_fn: Callable[[], bool],
    parent: QWidget | None = None,
) -> RamDetailsDialog:
    sys_i = report.get("system", {})
    return RamDetailsDialog(
        sys_i.get("ram_details", {}),
        float(sys_i.get("ram_used_gb", 0.0)),
        float(sys_i.get("ram_total_gb", 0.0)),
        palette,
        respect_animations_fn,
        parent,
    )


def open_mobo_dialog(
    report: dict[str, Any],
    palette: ThemePalette,
    respect_animations_fn: Callable[[], bool],
    parent: QWidget | None = None,
) -> HardwareDetailsDialog:
    sys_i = report.get("system", {})
    mb = sys_i.get("motherboard") or {}
    bios = sys_i.get("bios") or {}
    mb_mfg = str(mb.get("manufacturer") or "Unknown").replace("COMPUTER INC.", "").strip()
    mb_prod = str(mb.get("product") or "Unknown")

    sections = [
        {
            "title": "Motherboard & System Platform",
            "pairs": [
                ("Manufacturer", mb.get("manufacturer") or "Unknown"),
                ("Product / Model", mb_prod),
                ("Board Revision", mb.get("version") or "N/A"),
                ("Serial Number", mb.get("serial") or "N/A"),
                ("System Model", sys_i.get("computer_model") or "N/A"),
                ("Chassis Form Factor", sys_i.get("chassis_type") or "PC"),
            ],
        },
        {
            "title": "BIOS / UEFI Firmware & Security",
            "pairs": [
                ("BIOS Vendor", bios.get("manufacturer") or "Unknown"),
                ("BIOS / SMBIOS Version", bios.get("version") or "Unknown"),
                ("Release Date", bios.get("release_date") or "N/A"),
                ("Firmware Boot Mode", bios.get("firmware_type") or "N/A"),
                ("Secure Boot", bios.get("secure_boot") or "N/A"),
            ],
        },
    ]
    return HardwareDetailsDialog(
        window_title="Motherboard & BIOS — Specifications",
        headline=f"{mb_mfg} {mb_prod}".strip(),
        subtitle=(
            f"BIOS {bios.get('version') or 'Unknown'} · Boot Mode: {bios.get('firmware_type') or 'N/A'}"
            f" · Secure Boot: {bios.get('secure_boot') or 'N/A'}"
        ),
        icon_name="motherboard",
        sections=sections,
        palette=palette,
        respect_animations_fn=respect_animations_fn,
        parent=parent,
    )


def open_os_dialog(
    report: dict[str, Any],
    palette: ThemePalette,
    respect_animations_fn: Callable[[], bool],
    parent: QWidget | None = None,
) -> HardwareDetailsDialog:
    sys_i = report.get("system", {})
    osd = sys_i.get("os_details") or {}
    disp_v = osd.get("display_version") or ""
    build_s = osd.get("build") or "N/A"
    startup_names = osd.get("startup_names") or []

    sections = [
        {
            "title": "Windows Installation & Build",
            "pairs": [
                ("Edition", sys_i.get("os") or "Windows"),
                ("Feature Version", disp_v or "N/A"),
                ("OS Build", build_s),
                ("Kernel Version", osd.get("version") or "N/A"),
                ("Architecture", f"{osd.get('os_arch') or '64-bit'} ({sys_i.get('architecture') or 'AMD64'})"),
                ("Computer Name", sys_i.get("hostname") or "N/A"),
                ("Install Date", osd.get("install_date") or "N/A"),
                ("Last Boot Time", osd.get("last_boot") or "N/A"),
                ("Current Uptime", format_uptime(sys_i.get("uptime_hours", 0.0))),
                ("Windows Directory", osd.get("system_dir") or r"C:\Windows"),
            ],
        },
        {
            "title": f"Startup Applications ({sys_i.get('startup_apps_count', 0)} detected)",
            "note": (
                " · ".join(str(x) for x in startup_names)
                if startup_names
                else "No startup entries reported by Win32_StartupCommand."
            ),
        },
    ]
    sub_ver = f"Version {disp_v} · " if disp_v else ""
    return HardwareDetailsDialog(
        window_title="Operating System — Specifications",
        headline=str(sys_i.get("os") or "Microsoft Windows"),
        subtitle=f"{sub_ver}Build {build_s} · Uptime: {format_uptime(sys_i.get('uptime_hours', 0.0))}",
        icon_name="os_window",
        sections=sections,
        palette=palette,
        respect_animations_fn=respect_animations_fn,
        parent=parent,
    )


def open_power_dialog(
    report: dict[str, Any],
    palette: ThemePalette,
    respect_animations_fn: Callable[[], bool],
    parent: QWidget | None = None,
) -> HardwareDetailsDialog:
    sys_i = report.get("system", {})
    bat = sys_i.get("battery") or {}
    plan = str(bat.get("power_plan") or "Unknown / Standard")

    if bat.get("present"):
        des = bat.get("design_mwh")
        full = bat.get("full_charge_mwh")
        wear = bat.get("wear_pct")
        rt = bat.get("est_runtime_min")
        volt = bat.get("design_voltage_mv")
        pairs = [
            ("Power Source", str(bat.get("status") or "Battery")),
            ("Active Power Plan", plan),
            ("Battery Name", str(bat.get("name") or "Internal Battery")),
            ("Current Charge", f"{bat.get('charge_pct')}%"),
            ("Design Capacity", f"{des:,} mWh" if des else "N/A"),
            ("Full Charged Capacity", f"{full:,} mWh" if full else "N/A"),
            (
                "Estimated Battery Wear",
                f"{wear}% ({max(0, round(100 - wear, 1))}% health)" if wear is not None else "N/A",
            ),
            ("Design Voltage", f"{volt / 1000:.2f} V" if volt else "N/A"),
            ("Estimated Runtime", f"{rt // 60}h {rt % 60}m" if rt else "Plugged In / Calculating"),
        ]
        headline = f"Battery {bat.get('charge_pct')}% · {bat.get('status')}"
        subtitle = f"Active Power Plan: {plan}" + (f" · Wear: {wear}%" if wear is not None else "")
    else:
        pairs = [
            ("Power Source", "AC Mains Power (Desktop)"),
            ("Active Windows Power Plan", plan),
            ("Internal Battery", "Not Present"),
            ("Chassis Form Factor", sys_i.get("chassis_type") or "Desktop"),
            ("System Uptime", format_uptime(sys_i.get("uptime_hours", 0.0))),
        ]
        headline = "AC Power (Desktop)"
        subtitle = f"Active Windows Power Plan: {plan} · No internal battery detected"

    return HardwareDetailsDialog(
        window_title="Power & Battery — Specifications",
        headline=headline,
        subtitle=subtitle,
        icon_name="battery",
        sections=[{"title": "Power Configuration & Health", "pairs": pairs}],
        palette=palette,
        respect_animations_fn=respect_animations_fn,
        parent=parent,
    )
