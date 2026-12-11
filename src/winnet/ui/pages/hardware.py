"""Hardware page: 6 interactive spec cards, storage donut & S.M.A.R.T. table, and top RAM/CPU processes."""

from __future__ import annotations

import os
from collections.abc import Callable
from typing import Any

from PySide6.QtCore import QFileInfo, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QIcon
from PySide6.QtWidgets import (
    QFileIconProvider,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from winnet.ui.dialogs import (
    DiskHealthDialog,
    open_cpu_dialog,
    open_gpu_dialog,
    open_mobo_dialog,
    open_os_dialog,
    open_power_dialog,
    open_ram_dialog,
)
from winnet.ui.icons import svg_icon
from winnet.ui.theme import ThemePalette
from winnet.ui.widgets import (
    BadgeLabel,
    InteractiveCard,
    StorageDonutWidget,
    fit_table_no_scroll,
    format_cpu_time,
    format_ram_mb,
    format_uptime,
    install_row_hover_cursor,
    make_card,
    make_table,
    repolish,
    status_table_item,
    wrap_scroll,
)


class HardwarePage(QWidget):
    """System hardware overview, logical storage donut, physical disk S.M.A.R.T., and top processes."""

    proc_refresh_requested = Signal(str)

    def __init__(
        self,
        palette: ThemePalette,
        respect_animations_fn: Callable[[], bool],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._palette = palette
        self._respect_animations_fn = respect_animations_fn
        self._report: dict[str, Any] | None = None
        self._last_live: dict[str, Any] = {}
        self._disks_cache: list[dict[str, Any]] = []
        self._active_disk_idx = 0
        self._disk_buttons: list[QPushButton] = []

        self._icon_provider = QFileIconProvider()
        self._native_icon_cache: dict[tuple[str, str], QIcon] = {}
        self._raw_exe_paths: dict[tuple[str, str], str] = {}
        self._fallback_icon_cache: dict[str, QIcon] = {}
        self._font_proc_name = QFont("Segoe UI Variable Text", 9.5, QFont.Weight.DemiBold)
        self._font_proc_metric = QFont("Segoe UI Variable Text", 9.5, QFont.Weight.Bold)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        content = QWidget()
        lay = QVBoxLayout(content)
        lay.setContentsMargins(24, 18, 24, 24)
        lay.setSpacing(16)

        # ---- 1. 6 Interactive Hardware Spec Cards (2x3 Grid) ----
        hw_card, hw_lay = make_card(
            "System & Hardware Specifications",
            "Double-click any component card to inspect full specifications and firmware details.",
        )
        hw_grid = QGridLayout()
        hw_grid.setSpacing(12)

        self.card_cpu = InteractiveCard("hardware", "Processor (CPU)", palette)
        self.card_gpu = InteractiveCard("gpu", "Graphics (GPU)", palette)
        self.card_ram = InteractiveCard("ram", "Memory (RAM)", palette)
        self.card_mobo = InteractiveCard("motherboard", "Motherboard & BIOS", palette)
        self.card_os = InteractiveCard("os_window", "Operating System", palette)
        self.card_pwr = InteractiveCard("battery", "Power & Battery", palette)

        self._hw_cards = (
            self.card_cpu,
            self.card_gpu,
            self.card_ram,
            self.card_mobo,
            self.card_os,
            self.card_pwr,
        )

        self.card_cpu.activated.connect(self._open_cpu)
        self.card_gpu.activated.connect(self._open_gpu)
        self.card_ram.activated.connect(self._open_ram)
        self.card_mobo.activated.connect(self._open_mobo)
        self.card_os.activated.connect(self._open_os)
        self.card_pwr.activated.connect(self._open_power)

        hw_grid.addWidget(self.card_cpu, 0, 0)
        hw_grid.addWidget(self.card_gpu, 0, 1)
        hw_grid.addWidget(self.card_ram, 0, 2)
        hw_grid.addWidget(self.card_mobo, 1, 0)
        hw_grid.addWidget(self.card_os, 1, 1)
        hw_grid.addWidget(self.card_pwr, 1, 2)
        for col in range(3):
            hw_grid.setColumnStretch(col, 1)
        hw_lay.addLayout(hw_grid)
        lay.addWidget(hw_card)

        # ---- 2. Storage Row: Logical Volume Donut + Physical Disks (S.M.A.R.T.) ----
        storage_row = QHBoxLayout()
        storage_row.setSpacing(14)

        vol_card, vol_lay = make_card()
        vol_hdr = QHBoxLayout()
        vol_title = QLabel("Logical Storage Volumes")
        vol_title.setObjectName("CardTitle")
        vol_hdr.addWidget(vol_title)
        vol_hdr.addStretch(1)
        self._disk_pills_lay = QHBoxLayout()
        self._disk_pills_lay.setSpacing(6)
        vol_hdr.addLayout(self._disk_pills_lay)
        vol_lay.addLayout(vol_hdr)

        donut_row = QHBoxLayout()
        donut_row.setSpacing(20)
        self.storage_donut = StorageDonutWidget(palette)
        donut_row.addWidget(self.storage_donut, 0, Qt.AlignmentFlag.AlignVCenter)

        leg_col = QVBoxLayout()
        leg_col.setSpacing(6)
        leg_col.setAlignment(Qt.AlignmentFlag.AlignVCenter)
        drv_hdr = QHBoxLayout()
        drv_hdr.setSpacing(8)
        self.lbl_drive_name = QLabel("Drive --")
        self.lbl_drive_name.setObjectName("CardTitle")
        self.badge_drive_status = BadgeLabel("--", variant="neutral")
        drv_hdr.addWidget(self.lbl_drive_name)
        drv_hdr.addWidget(self.badge_drive_status)
        drv_hdr.addStretch(1)
        leg_col.addLayout(drv_hdr)

        self.lbl_drive_used = QLabel("Used: --")
        self.lbl_drive_used.setObjectName("BodyText")
        self.lbl_drive_free = QLabel("Free: --")
        self.lbl_drive_free.setObjectName("BodyText")
        self.lbl_drive_total = QLabel("Total capacity: --")
        self.lbl_drive_total.setObjectName("MutedText")
        leg_col.addWidget(self.lbl_drive_used)
        leg_col.addWidget(self.lbl_drive_free)
        leg_col.addWidget(self.lbl_drive_total)
        donut_row.addLayout(leg_col, 1)
        vol_lay.addLayout(donut_row, 1)

        smart_card, smart_lay = make_card()
        sh_hdr = QHBoxLayout()
        s_title = QLabel("Physical Disks (S.M.A.R.T.)")
        s_title.setObjectName("CardTitle")
        s_hint = QLabel("Double-click a drive for health breakdown")
        s_hint.setObjectName("CaptionText")
        sh_hdr.addWidget(s_title)
        sh_hdr.addStretch(1)
        sh_hdr.addWidget(s_hint)
        smart_lay.addLayout(sh_hdr)

        self.tbl_smart = make_table(["Device", "Type", "Size", "Health"])
        self.tbl_smart.horizontalHeader().setStretchLastSection(False)
        self.tbl_smart.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.tbl_smart.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.tbl_smart.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        install_row_hover_cursor(self.tbl_smart)
        self.tbl_smart.setToolTip("Double-click a drive to inspect its plain-English S.M.A.R.T. health breakdown")
        self.tbl_smart.cellDoubleClicked.connect(self._open_disk_health)
        smart_lay.addWidget(self.tbl_smart)
        smart_lay.addStretch(1)

        storage_row.addWidget(vol_card, 1)
        storage_row.addWidget(smart_card, 1)
        lay.addLayout(storage_row)

        # ---- 3. Top Processes (Top 5 RAM & Top 5 CPU with Native App Icons) ----
        proc_row = QHBoxLayout()
        proc_row.setSpacing(14)

        ram_card, ram_lay = make_card()
        r_hdr = QHBoxLayout()
        r_title = QLabel("Top 5 Memory (RAM) Applications")
        r_title.setObjectName("CardTitle")
        self.btn_refresh_ram = QPushButton()
        self.btn_refresh_ram.setObjectName("IconBtn")
        self.btn_refresh_ram.setFixedSize(28, 28)
        self.btn_refresh_ram.setIconSize(QSize(15, 15))
        self.btn_refresh_ram.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_refresh_ram.setToolTip("Refresh Top 5 RAM processes")
        self.btn_refresh_ram.setAccessibleName("Refresh Top 5 RAM processes")
        self.btn_refresh_ram.clicked.connect(lambda: self.proc_refresh_requested.emit("ram"))
        r_hdr.addWidget(r_title)
        r_hdr.addStretch(1)
        r_hdr.addWidget(self.btn_refresh_ram)
        ram_lay.addLayout(r_hdr)

        self.tbl_ram = make_table(["Application", "RAM", "CPU Time"])
        self.tbl_ram.horizontalHeader().setStretchLastSection(False)
        self.tbl_ram.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.tbl_ram.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.tbl_ram.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.tbl_ram.setIconSize(QSize(20, 20))
        self.tbl_ram.setFixedHeight(214)
        ram_lay.addWidget(self.tbl_ram)

        cpu_card, cpu_lay = make_card()
        c_hdr = QHBoxLayout()
        c_title = QLabel("Top 5 Processor (CPU) Applications")
        c_title.setObjectName("CardTitle")
        self.btn_refresh_cpu = QPushButton()
        self.btn_refresh_cpu.setObjectName("IconBtn")
        self.btn_refresh_cpu.setFixedSize(28, 28)
        self.btn_refresh_cpu.setIconSize(QSize(15, 15))
        self.btn_refresh_cpu.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_refresh_cpu.setToolTip("Refresh Top 5 CPU processes")
        self.btn_refresh_cpu.setAccessibleName("Refresh Top 5 CPU processes")
        self.btn_refresh_cpu.clicked.connect(lambda: self.proc_refresh_requested.emit("cpu"))
        c_hdr.addWidget(c_title)
        c_hdr.addStretch(1)
        c_hdr.addWidget(self.btn_refresh_cpu)
        cpu_lay.addLayout(c_hdr)

        self.tbl_cpu = make_table(["Application", "CPU Time", "RAM"])
        self.tbl_cpu.horizontalHeader().setStretchLastSection(False)
        self.tbl_cpu.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.tbl_cpu.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.tbl_cpu.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.tbl_cpu.setIconSize(QSize(20, 20))
        self.tbl_cpu.setFixedHeight(214)
        cpu_lay.addWidget(self.tbl_cpu)

        proc_row.addWidget(ram_card, 1)
        proc_row.addWidget(cpu_card, 1)
        lay.addLayout(proc_row)
        lay.addStretch(1)

        outer.addWidget(wrap_scroll(content))
        self.apply_theme(palette)

    def apply_theme(self, palette: ThemePalette) -> None:
        self._palette = palette
        self._fallback_icon_cache.clear()
        for card in self._hw_cards:
            card.apply_theme(palette)
        self.storage_donut.apply_theme(palette)
        refresh_ico = svg_icon("refresh", palette.text_secondary, size=15)
        self.btn_refresh_ram.setIcon(refresh_ico)
        self.btn_refresh_cpu.setIcon(refresh_ico)
        if self._report is not None:
            self._recolor_tables()

    def set_last_live_sample(self, sample: dict[str, Any]) -> None:
        self._last_live = sample

    def set_proc_refreshing(self, kind: str, running: bool) -> None:
        btn = self.btn_refresh_ram if kind == "ram" else self.btn_refresh_cpu
        btn.setEnabled(not running)

    def update_processes(self, kind: str, plist: list[dict[str, Any]]) -> None:
        if kind == "ram":
            self._populate_process_table(self.tbl_ram, plist, is_ram_first=True)
        else:
            self._populate_process_table(self.tbl_cpu, plist, is_ram_first=False)

    def update_report(self, report: dict[str, Any]) -> None:
        self._report = report
        sys_i = report.get("system") or {}

        # CPU tile
        p_cores = sys_i.get("cpu_physical_cores") or 0
        l_cores = sys_i.get("cpu_logical_processors") or sys_i.get("cpu_cores") or 0
        l2_mb = round(float(sys_i.get("cpu_l2_kb") or 0) / 1024, 1)
        l3_mb = round(float(sys_i.get("cpu_l3_kb") or 0) / 1024, 1)
        cpu_parts = [f"{p_cores} Cores / {l_cores} Threads" if p_cores else f"{l_cores} Logical Cores"]
        if l3_mb > 0:
            cpu_parts.append(f"L3 {l3_mb:g} MB" + (f" · L2 {l2_mb:g} MB" if l2_mb > 0 else ""))
        if sys_i.get("cpu_socket"):
            cpu_parts.append(f"Socket {sys_i['cpu_socket']}")
        self.card_cpu.set_content(str(sys_i.get("cpu_name") or "Unknown CPU"), " · ".join(cpu_parts))

        # GPU tile
        gpus = sys_i.get("gpus") or []
        if gpus:
            g0 = gpus[0]
            title = (
                " + ".join(str(g.get("name", "GPU")) for g in gpus[:2])
                if len(gpus) > 1
                else str(g0.get("name") or "Display Adapter")
            )
            g_parts = []
            if g0.get("vram_gb"):
                g_parts.append(f"{g0['vram_gb']:g} GB VRAM")
            if g0.get("resolution"):
                hz = f" @ {g0['refresh_hz']} Hz" if g0.get("refresh_hz") else ""
                g_parts.append(f"{g0['resolution']}{hz}")
            if g0.get("driver_version") and g0["driver_version"] != "N/A":
                g_parts.append(f"Driver {g0['driver_version']}")
            self.card_gpu.set_content(title, " · ".join(g_parts) or "Status: OK")
        else:
            self.card_gpu.set_content("Standard Display Adapter", "No dedicated GPU telemetry returned")

        # RAM tile
        ram_d = sys_i.get("ram_details") or {}
        ram_tot = ram_d.get("total_installed_gb") or round(float(sys_i.get("ram_total_gb") or 0.0), 1)
        ram_type = ram_d.get("memory_type") or "RAM"
        ram_spd = ram_d.get("configured_speed_mhz") or 0
        ram_mods = ram_d.get("modules") or []
        brands = sorted(
            {
                str(m.get("manufacturer", ""))
                for m in ram_mods
                if m.get("manufacturer") and m.get("manufacturer") != "Unknown"
            }
        )
        ram_sub = [f"{ram_d.get('slots_used', len(ram_mods))}/{ram_d.get('slots_total', len(ram_mods))} slots"]
        if brands:
            ram_sub.append(", ".join(brands))
        if ram_d.get("max_capacity_gb"):
            ram_sub.append(f"Max {ram_d['max_capacity_gb']} GB")
        self.card_ram.set_content(
            f"{ram_tot:g} GB {ram_type}" + (f" · {ram_spd} MT/s" if ram_spd else ""),
            " · ".join(ram_sub),
        )

        # Motherboard & BIOS tile
        mb = sys_i.get("motherboard") or {}
        bios = sys_i.get("bios") or {}
        mb_mfg = str(mb.get("manufacturer") or "").replace("COMPUTER INC.", "").strip()
        mb_prod = str(mb.get("product") or "Unknown")
        bios_v = str(bios.get("version") or "Unknown")
        bios_dt = f" ({bios['release_date']})" if bios.get("release_date") else ""
        model_s = str(sys_i.get("computer_model") or "").strip()
        generic_models = ("system product name", "to be filled by o.e.m.", "default string", "system manufacturer")
        mb_sub = f"BIOS {bios_v}{bios_dt}"
        if (
            model_s
            and not any(g in model_s.lower() for g in generic_models)
            and model_s.lower() not in f"{mb_mfg} {mb_prod}".lower()
        ):
            mb_sub += f" · {model_s}"
        self.card_mobo.set_content(f"{mb_mfg} {mb_prod}".strip() or "Motherboard", mb_sub)

        # OS tile
        self.card_os.set_content(
            str(sys_i.get("os") or "Windows"),
            f"{sys_i.get('architecture', '64-bit')} · Uptime {format_uptime(sys_i.get('uptime_hours', 0.0))}"
            f" · {sys_i.get('startup_apps_count', 0)} Startup Apps",
        )

        # Power & Battery tile
        bat = sys_i.get("battery") or {}
        if bat.get("present"):
            wear = bat.get("wear_pct")
            wear_txt = f"Battery wear: {wear}%" if wear is not None else "Battery health normal"
            self.card_pwr.set_content(f"{bat.get('charge_pct')}% · {bat.get('status')}", wear_txt)
        else:
            self.card_pwr.set_content(
                "AC Power (Desktop)",
                str(bat.get("power_plan") or bat.get("status") or "No internal battery detected"),
            )

        # Logical disks selector & donut
        disks = sys_i.get("disks") or []
        self._disks_cache = list(disks)
        while self._disk_pills_lay.count():
            it = self._disk_pills_lay.takeAt(0)
            w = it.widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()
        self._disk_buttons = []
        if len(disks) > 1:
            for idx, d in enumerate(disks):
                pb = QPushButton(str(d.get("drive") or f"Disk {idx}"))
                pb.setObjectName("ChipBtn")
                pb.setCursor(Qt.CursorShape.PointingHandCursor)
                pb.clicked.connect(lambda _=False, di=idx: self._select_drive(di))
                self._disk_pills_lay.addWidget(pb)
                self._disk_buttons.append(pb)
        if disks:
            self._select_drive(min(self._active_disk_idx, len(disks) - 1))
        else:
            self.storage_donut.set_usage(None)

        # Physical disks S.M.A.R.T. table
        pds = sys_i.get("physical_disks") or []
        self.tbl_smart.setRowCount(len(pds))
        for i, pd in enumerate(pds):
            health_s = str(pd.get("health") or "Unknown")
            h_low = health_s.lower()
            kind = "OK" if h_low == "healthy" else ("WARNING" if h_low == "warning" else "CRITICAL")
            bus = str(pd.get("bus_type") or "")
            media = str(pd.get("media") or "Disk")
            disk_type = f"{bus} {media}".strip() if bus and bus.lower() not in ("unknown", media.lower()) else media
            dev_item = QTableWidgetItem(str(pd.get("name") or "Physical Disk"))
            dev_item.setToolTip("Double-click to inspect health breakdown and drive specifications")
            self.tbl_smart.setItem(i, 0, dev_item)
            self.tbl_smart.setItem(i, 1, QTableWidgetItem(disk_type))
            self.tbl_smart.setItem(i, 2, QTableWidgetItem(f"{pd.get('size_gb', 0)} GB"))
            self.tbl_smart.setItem(i, 3, status_table_item(health_s, kind, self._palette))
        fit_table_no_scroll(self.tbl_smart)

        # Top 5 RAM & Top 5 CPU
        pe = report.get("processes_events") or {}
        self._populate_process_table(self.tbl_ram, pe.get("top_ram") or [], is_ram_first=True)
        self._populate_process_table(self.tbl_cpu, pe.get("top_cpu") or [], is_ram_first=False)

    def _recolor_tables(self) -> None:
        if self._report is None:
            return
        pe = self._report.get("processes_events") or {}
        self._populate_process_table(self.tbl_ram, pe.get("top_ram") or [], is_ram_first=True)
        self._populate_process_table(self.tbl_cpu, pe.get("top_cpu") or [], is_ram_first=False)
        pds = self._report.get("system", {}).get("physical_disks") or []
        for i, pd in enumerate(pds):
            if i < self.tbl_smart.rowCount():
                health_s = str(pd.get("health") or "Unknown")
                h_low = health_s.lower()
                kind = "OK" if h_low == "healthy" else ("WARNING" if h_low == "warning" else "CRITICAL")
                self.tbl_smart.setItem(i, 3, status_table_item(health_s, kind, self._palette))

    def _select_drive(self, idx: int) -> None:
        if not (0 <= idx < len(self._disks_cache)):
            return
        self._active_disk_idx = idx
        d = self._disks_cache[idx]
        used_pct = float(d.get("used_pct") or 0.0)
        free_pct = round(max(0.0, 100.0 - used_pct), 1)
        total_gb = float(d.get("total_gb") or 0.0)
        free_gb = float(d.get("free_gb") or 0.0)
        used_gb = round(max(0.0, total_gb - free_gb), 1)

        self.storage_donut.set_usage(used_pct)
        self.lbl_drive_name.setText(f"Drive {d.get('drive', '--')}")
        if used_pct >= 90:
            self.badge_drive_status.setText("Critical")
            self.badge_drive_status.set_variant("danger")
        elif used_pct >= 80:
            self.badge_drive_status.setText("Low space")
            self.badge_drive_status.set_variant("warning")
        else:
            self.badge_drive_status.setText("Healthy")
            self.badge_drive_status.set_variant("ok")

        self.lbl_drive_used.setText(f"Used: {used_gb:.1f} GB ({used_pct:.1f}%)")
        self.lbl_drive_free.setText(f"Free: {free_gb:.1f} GB ({free_pct:.1f}%)")
        self.lbl_drive_total.setText(f"Total capacity: {total_gb:.1f} GB")

        for b_i, btn in enumerate(self._disk_buttons):
            btn.setProperty("active", b_i == idx)
            repolish(btn)

    @staticmethod
    def _proc_icon_key(raw_name: str, disp_name: str) -> tuple[str, str]:
        rn = (raw_name or "").strip().lower()
        dn = (disp_name or raw_name or "").strip().lower()
        return (rn, dn)

    def has_cached_icon(self, raw_name: str, disp_name: str = "") -> bool:
        """Return True if a native process icon is cached for the given process name."""
        return self._proc_icon_key(raw_name, disp_name) in self._native_icon_cache

    @staticmethod
    def _bake_app_icon(raw_icon: QIcon) -> QIcon:
        """Rasterize a shell QFileIconProvider icon into lightweight 1x/2x pixmaps for fast table scrolling."""
        baked = QIcon()
        for px in (20, 40):
            pm = raw_icon.pixmap(QSize(px, px))
            if not pm.isNull():
                baked.addPixmap(pm)
        return baked if not baked.isNull() else raw_icon

    def cache_raw_process_icons(self, plist: list[dict[str, Any]]) -> None:
        """Pre-populate native app icons from unsanitized process exe_paths before Privacy Mode masks them."""
        for proc in plist or []:
            if not isinstance(proc, dict):
                continue
            raw_name = str(proc.get("name") or "")
            disp_name = str(proc.get("display_name") or raw_name)
            exe_path = str(proc.get("exe_path") or "").strip()
            if not exe_path or not os.path.exists(exe_path):
                continue
            key = self._proc_icon_key(raw_name, disp_name)
            self._raw_exe_paths[key] = exe_path
            if key not in self._native_icon_cache:
                icon = self._icon_provider.icon(QFileInfo(exe_path))
                if not icon.isNull():
                    self._native_icon_cache[key] = self._bake_app_icon(icon)

    def cache_raw_report_icons(self, raw_report: dict[str, Any]) -> None:
        """Pre-populate native app icons from RAM and CPU process lists in an unsanitized report."""
        pe = raw_report.get("processes_events") or {}
        self.cache_raw_process_icons(pe.get("top_ram") or [])
        self.cache_raw_process_icons(pe.get("top_cpu") or [])

    def _get_app_icon(self, exe_path: str, raw_name: str, disp_name: str = "") -> QIcon:
        proc_key = self._proc_icon_key(raw_name, disp_name)
        if proc_key in self._native_icon_cache:
            return self._native_icon_cache[proc_key]

        candidate_path = (
            exe_path if (exe_path and os.path.exists(exe_path)) else self._raw_exe_paths.get(proc_key, "")
        )
        if candidate_path and os.path.exists(candidate_path):
            icon = self._icon_provider.icon(QFileInfo(candidate_path))
            if not icon.isNull():
                baked = self._bake_app_icon(icon)
                self._native_icon_cache[proc_key] = baked
                return baked

        rn = raw_name.lower()
        sys_root = os.environ.get("SYSTEMROOT", r"C:\Windows")
        if rn in ("msmpeng", "mpdefendercoreservice", "nissrv"):
            sec_exe = os.path.join(sys_root, "System32", "SecurityHealthSystray.exe")
            if os.path.exists(sec_exe):
                icon = self._icon_provider.icon(QFileInfo(sec_exe))
                if not icon.isNull():
                    baked = self._bake_app_icon(icon)
                    self._native_icon_cache[proc_key] = baked
                    return baked
            fb_key = "defender_svg"
            if fb_key not in self._fallback_icon_cache:
                self._fallback_icon_cache[fb_key] = svg_icon("shield_check", self._palette.success_text, size=18)
            return self._fallback_icon_cache[fb_key]
        if rn == "explorer":
            exp_exe = os.path.join(sys_root, "explorer.exe")
            if os.path.exists(exp_exe):
                icon = self._icon_provider.icon(QFileInfo(exp_exe))
                if not icon.isNull():
                    baked = self._bake_app_icon(icon)
                    self._native_icon_cache[proc_key] = baked
                    return baked

        fb_key = "app_fallback_svg"
        if fb_key not in self._fallback_icon_cache:
            self._fallback_icon_cache[fb_key] = svg_icon("app_fallback", self._palette.accent_text, size=18)
        return self._fallback_icon_cache[fb_key]

    def _populate_process_table(
        self,
        tbl: QTableWidget,
        plist: list[dict[str, Any]],
        *,
        is_ram_first: bool,
    ) -> None:
        tbl.setRowCount(len(plist))
        for i, p in enumerate(plist):
            tbl.setRowHeight(i, 35)
            raw_name = str(p.get("name") or "Process")
            disp_name = str(p.get("display_name") or raw_name)
            exe_path = str(p.get("exe_path") or "")
            p_count = int(p.get("proc_count") or 1)

            app_item = QTableWidgetItem(self._get_app_icon(exe_path, raw_name, disp_name), disp_name)
            app_item.setFont(self._font_proc_name)
            tip_lines = [f"Application: {disp_name}", f"Process: {raw_name}.exe (Lead PID: {p.get('pid', '--')})"]
            if p_count > 1:
                tip_lines.append(f"Grouped instances: {p_count} processes")
            if exe_path:
                tip_lines.append(f"Path: {exe_path}")
            app_item.setToolTip("\n".join(tip_lines))

            ram_item = QTableWidgetItem(format_ram_mb(p.get("ram_mb", 0.0)))
            ram_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            cpu_item = QTableWidgetItem(format_cpu_time(p.get("cpu_s", 0.0)))
            cpu_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

            if is_ram_first:
                ram_item.setForeground(QColor(self._palette.chart_ram))
                ram_item.setFont(self._font_proc_metric)
                tbl.setItem(i, 0, app_item)
                tbl.setItem(i, 1, ram_item)
                tbl.setItem(i, 2, cpu_item)
            else:
                cpu_item.setForeground(QColor(self._palette.accent_text))
                cpu_item.setFont(self._font_proc_metric)
                tbl.setItem(i, 0, app_item)
                tbl.setItem(i, 1, cpu_item)
                tbl.setItem(i, 2, ram_item)

    # ---- Modal Detail Openers ----

    def _open_cpu(self) -> None:
        if self._report:
            open_cpu_dialog(self._report, self._last_live, self._palette, self._respect_animations_fn, self).exec()

    def _open_gpu(self) -> None:
        if self._report:
            open_gpu_dialog(self._report, self._last_live, self._palette, self._respect_animations_fn, self).exec()

    def _open_ram(self) -> None:
        if self._report:
            open_ram_dialog(self._report, self._palette, self._respect_animations_fn, self).exec()

    def _open_mobo(self) -> None:
        if self._report:
            open_mobo_dialog(self._report, self._palette, self._respect_animations_fn, self).exec()

    def _open_os(self) -> None:
        if self._report:
            open_os_dialog(self._report, self._palette, self._respect_animations_fn, self).exec()

    def _open_power(self) -> None:
        if self._report:
            open_power_dialog(self._report, self._palette, self._respect_animations_fn, self).exec()

    def _open_disk_health(self, row: int, _col: int) -> None:
        if not self._report:
            return
        pds = self._report.get("system", {}).get("physical_disks") or []
        if 0 <= row < len(pds):
            DiskHealthDialog(pds[row], self._palette, self._respect_animations_fn, self).exec()
