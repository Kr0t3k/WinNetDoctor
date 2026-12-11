"""Overview page: Health Ring hero, actionable Fluent InfoBars, live telemetry, and ticket summary."""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import Any

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from winnet.ui.icons import svg_icon
from winnet.ui.theme import ThemePalette
from winnet.ui.widgets import (
    HealthRingWidget,
    InfoBar,
    KpiTile,
    TelemetryCard,
    format_uptime,
    make_card,
    wrap_scroll,
)


class OverviewPage(QWidget):
    """Dashboard overview showing health score, findings, live telemetry graphs, and ticket summary."""

    fix_requested = Signal(str)
    copy_summary_requested = Signal()
    warnings_requested = Signal()
    cpu_sensor_action_requested = Signal(str)  # "install" | "elevate"

    def __init__(
        self,
        palette: ThemePalette,
        disks_meta: list[dict[str, Any]],
        respect_animations_fn: Callable[[], bool],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._palette = palette
        self._respect_animations_fn = respect_animations_fn
        self._cpu_label_short = ""
        self._gpu_label_short = ""
        self._cpu_sensor_action = ""
        self._info_bars: list[InfoBar] = []

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        content = QWidget()
        lay = QVBoxLayout(content)
        lay.setContentsMargins(24, 18, 24, 24)
        lay.setSpacing(16)

        # ---- 1. Hero Card (Health Ring + Plain-Language Verdict + 2x2 Summary KPIs) ----
        hero = QFrame()
        hero.setObjectName("HeroCard")
        hero_lay = QHBoxLayout(hero)
        hero_lay.setContentsMargins(22, 18, 22, 18)
        hero_lay.setSpacing(22)

        ring_col = QVBoxLayout()
        ring_col.setAlignment(Qt.AlignmentFlag.AlignCenter)
        ring_col.setSpacing(6)
        self.health_ring = HealthRingWidget(palette, respect_animations_fn)
        ring_caption = QLabel("Health Score")
        ring_caption.setObjectName("CaptionText")
        ring_caption.setAlignment(Qt.AlignmentFlag.AlignCenter)
        ring_col.addWidget(self.health_ring, 0, Qt.AlignmentFlag.AlignCenter)
        ring_col.addWidget(ring_caption)
        hero_lay.addLayout(ring_col)

        right_col = QVBoxLayout()
        right_col.setSpacing(12)

        head_col = QVBoxLayout()
        head_col.setSpacing(3)
        self.lbl_verdict = QLabel("Ready to run diagnostics")
        self.lbl_verdict.setObjectName("HeroHeadline")
        self.lbl_verdict.setWordWrap(True)
        self.lbl_host_meta = QLabel("Run a scan to inspect hardware, network, DNS, and Windows events.")
        self.lbl_host_meta.setObjectName("MutedText")
        self.lbl_host_meta.setWordWrap(True)
        head_col.addWidget(self.lbl_verdict)
        head_col.addWidget(self.lbl_host_meta)
        right_col.addLayout(head_col)

        kpi_grid = QGridLayout()
        kpi_grid.setSpacing(10)
        self.kpi_ram = KpiTile("Memory", "--", "Awaiting scan")
        self.kpi_storage = KpiTile("Storage", "--", "Awaiting scan")
        self.kpi_conn = KpiTile("Connection", "--", "Awaiting scan")
        self.kpi_speed = KpiTile("Speed", "--", "Optional test")
        kpi_grid.addWidget(self.kpi_ram, 0, 0)
        kpi_grid.addWidget(self.kpi_storage, 0, 1)
        kpi_grid.addWidget(self.kpi_conn, 1, 0)
        kpi_grid.addWidget(self.kpi_speed, 1, 1)
        kpi_grid.setColumnStretch(0, 1)
        kpi_grid.setColumnStretch(1, 1)
        right_col.addLayout(kpi_grid)
        hero_lay.addLayout(right_col, 1)
        lay.addWidget(hero)

        # ---- 2. Actionable Issues (Fluent InfoBar Cards) ----
        issues_card, self._issues_lay = make_card("Health Findings & Recommendations")
        self._issues_placeholder = QLabel("Recommendations and detected issues will appear here after scanning.")
        self._issues_placeholder.setObjectName("MutedText")
        self._issues_lay.addWidget(self._issues_placeholder)
        lay.addWidget(issues_card)

        # ---- 3. Live Telemetry Grid ----
        telem_hdr = QHBoxLayout()
        telem_title = QLabel("Live System Telemetry")
        telem_title.setObjectName("SectionTitle")
        telem_sub = QLabel("Real-time 1-second sampling")
        telem_sub.setObjectName("CaptionText")
        telem_hdr.addWidget(telem_title)
        telem_hdr.addStretch(1)
        telem_hdr.addWidget(telem_sub)
        lay.addLayout(telem_hdr)

        compute_row = QHBoxLayout()
        compute_row.setSpacing(12)
        self.live_cpu = TelemetryCard("CPU", "chart_cpu", palette, show_temp_badge=True)
        self.live_cpu.temp_badge_clicked.connect(self._on_cpu_temp_badge_clicked)
        self.live_ram = TelemetryCard("RAM", "chart_ram", palette)
        self.live_gpu = TelemetryCard("GPU", "chart_gpu", palette, show_temp_badge=True)
        compute_row.addWidget(self.live_cpu, 1)
        compute_row.addWidget(self.live_ram, 1)
        compute_row.addWidget(self.live_gpu, 1)
        lay.addLayout(compute_row)

        self.live_disks: dict[int, TelemetryCard] = {}
        self._disk_meta: dict[int, dict[str, Any]] = {}
        disk_grid = QGridLayout()
        disk_grid.setSpacing(12)
        if disks_meta:
            cols = 2 if len(disks_meta) in (2, 4) else min(len(disks_meta), 3)
            for pos, dm in enumerate(disks_meta):
                idx = int(dm.get("index", pos))
                raw_tag = str(dm.get("short_tag") or "")
                card = TelemetryCard(
                    str(dm.get("title") or f"DISK {idx}"),
                    "chart_disk",
                    palette,
                    tag_text=raw_tag,
                    show_temp_badge=True,
                )
                model = str(dm.get("model") or f"Physical Drive {idx}")
                card.lbl_sub.setText(model)
                card.setToolTip(
                    f"{dm.get('title', f'DISK {idx}')} — {model} ({dm.get('bus') or 'Fixed Disk'})\n"
                    f"Volumes: {raw_tag or 'N/A'}"
                )
                self.live_disks[idx] = card
                self._disk_meta[idx] = dict(dm)
                disk_grid.addWidget(card, pos // cols, pos % cols)
            for c in range(cols):
                disk_grid.setColumnStretch(c, 1)
        else:
            fallback = TelemetryCard("DISK 0", "chart_disk", palette, tag_text="C:", show_temp_badge=True)
            self.live_disks[0] = fallback
            self._disk_meta[0] = {"title": "DISK 0", "model": "Physical Drive 0", "bus": "Fixed Disk", "short_tag": "C:"}
            disk_grid.addWidget(fallback, 0, 0)
        lay.addLayout(disk_grid)

        # ---- 4. Ticket-Ready Summary Card ----
        tk_card, tk_lay = make_card()
        tk_hdr = QHBoxLayout()
        tk_title_col = QVBoxLayout()
        tk_title_col.setSpacing(2)
        tk_title = QLabel("Ticket-Ready Summary")
        tk_title.setObjectName("CardTitle")
        tk_sub = QLabel("Formatted for Jira, Slack, or ServiceNow — updates live with Privacy Mode")
        tk_sub.setObjectName("CaptionText")
        tk_title_col.addWidget(tk_title)
        tk_title_col.addWidget(tk_sub)

        self.btn_copy_ticket = QPushButton("Copy")
        self.btn_copy_ticket.setObjectName("SecondaryBtn")
        self.btn_copy_ticket.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_copy_ticket.setIconSize(QSize(14, 14))
        self.btn_copy_ticket.clicked.connect(self.copy_summary_requested.emit)

        tk_hdr.addLayout(tk_title_col, 1)
        tk_hdr.addWidget(self.btn_copy_ticket)
        tk_lay.addLayout(tk_hdr)

        self.txt_ticket = QPlainTextEdit("Run a diagnostic scan to generate a ticket-ready summary.")
        self.txt_ticket.setReadOnly(True)
        self.txt_ticket.setFixedHeight(108)
        tk_lay.addWidget(self.txt_ticket)
        lay.addWidget(tk_card)
        lay.addStretch(1)

        outer.addWidget(wrap_scroll(content))
        self.apply_theme(palette)

    def apply_theme(self, palette: ThemePalette) -> None:
        self._palette = palette
        self.health_ring.apply_theme(palette)
        self.live_cpu.apply_theme(palette)
        self.live_ram.apply_theme(palette)
        self.live_gpu.apply_theme(palette)
        for card in self.live_disks.values():
            card.apply_theme(palette)
        for bar in self._info_bars:
            bar.apply_theme(palette)
        self.btn_copy_ticket.setIcon(svg_icon("copy", palette.text_primary, size=14))

    def set_privacy_mode(self, enabled: bool) -> None:
        """Mask custom disk volume labels (e.g. 'D: (Personal)') while Privacy Mode is active."""
        for idx, card in self.live_disks.items():
            dm = self._disk_meta.get(idx) or {}
            raw_tag = str(dm.get("short_tag") or "")
            # Strip parenthesized volume labels while preserving drive letters (e.g. "D: (Games)" -> "D:")
            display_tag = (
                re.sub(r"\s*\([^)]*\)", "", raw_tag).strip() or raw_tag
                if enabled and raw_tag
                else raw_tag
            )
            if card.tag_badge is not None:
                card.tag_badge.setText(display_tag)
            model = str(dm.get("model") or f"Physical Drive {idx}")
            card.setToolTip(
                f"{dm.get('title', f'DISK {idx}')} — {model} ({dm.get('bus') or 'Fixed Disk'})\n"
                f"Volumes: {display_tag or 'N/A'}"
            )

    def set_scanning_state(self, active: bool) -> None:
        if active and self.lbl_verdict.text() in ("Ready to run diagnostics", "Diagnostic scan failed"):
            self.lbl_verdict.setText("Scanning your system...")
            self.health_ring.set_score(None, "SCANNING")

    def set_scan_error(self, message: str) -> None:
        if self.health_ring._score is None:
            self.lbl_verdict.setText("Diagnostic scan failed")
            detail = (message or "An unexpected error occurred during the diagnostic scan.").strip()
            self.lbl_host_meta.setText(detail)
            self.health_ring.set_score(None, "FAILED")

    def _on_cpu_temp_badge_clicked(self) -> None:
        if self._cpu_sensor_action:
            self.cpu_sensor_action_requested.emit(self._cpu_sensor_action)

    def update_live_sample(self, sample: dict[str, Any]) -> None:
        cpu_pct = float(sample.get("cpu_pct", 0.0))
        cpu_temp_c = sample.get("cpu_temp_c")
        cpu_temp_src = str(sample.get("cpu_temp_source") or "").strip()
        cpu_temp_status = str(sample.get("cpu_temp_status") or "").strip()
        self.live_cpu.push_sample(
            cpu_pct,
            f"{cpu_pct:.1f}%",
            self._cpu_label_short or "Real-time processor load",
        )
        placeholder_text = "N/A °C"
        placeholder_variant = "neutral"
        clickable = False
        self._cpu_sensor_action = ""
        if cpu_temp_c is not None:
            if cpu_temp_src in ("PawnIO Direct MSR", "PawnIO AMD SMN"):
                cpu_tip = (
                    f"CPU die temperature: {cpu_temp_c:.1f} °C\n"
                    f"Source: {cpu_temp_src} (standalone hardware sensor)"
                )
            elif cpu_temp_src:
                cpu_tip = f"CPU temperature: {cpu_temp_c:.1f} °C\nSource: {cpu_temp_src}"
            else:
                cpu_tip = f"CPU temperature: {cpu_temp_c:.1f} °C"
        elif cpu_temp_status == "needs_admin":
            placeholder_text = "Admin °C"
            placeholder_variant = "warning"
            clickable = True
            self._cpu_sensor_action = "elevate"
            cpu_tip = (
                "PawnIO driver detected — click to restart WinNet Doctor as Administrator "
                "and enable standalone live CPU die temperature."
            )
        elif cpu_temp_status == "driver_missing":
            placeholder_text = "Enable °C"
            placeholder_variant = "accent"
            clickable = True
            self._cpu_sensor_action = "install"
            cpu_tip = (
                "Windows blocks direct user-mode CPU die sensors on this motherboard.\n"
                "Click to install the official Microsoft WHQL-signed PawnIO driver (SHA-256 verified) "
                "for standalone CPU temperature without Core Temp or HWiNFO64."
            )
        else:
            cpu_tip = "CPU temperature sensor unavailable on this system."
        self.live_cpu.set_temperature(
            cpu_temp_c,
            warn_at=70.0,
            crit_at=85.0,
            tooltip=cpu_tip,
            placeholder_text=placeholder_text,
            placeholder_variant=placeholder_variant,
            clickable=clickable,
        )

        ram_pct = float(sample.get("ram_pct", 0.0))
        ram_used = sample.get("ram_used_gb", 0.0)
        ram_tot = sample.get("ram_total_gb", 0.0)
        self.live_ram.push_sample(
            ram_pct,
            f"{ram_pct:.1f}%",
            f"{ram_used} / {ram_tot} GB in use",
        )

        gpu = sample.get("gpu") or {}
        g_util = float(gpu.get("util_pct", 0.0))
        g_name = str(gpu.get("name") or "Graphics Processor")
        self.live_gpu.push_sample(g_util, f"{g_util:.1f}%", self._gpu_label_short or g_name)
        self.live_gpu.set_temperature(gpu.get("temp_c"), warn_at=65.0, crit_at=80.0)

        for d in sample.get("disks") or []:
            idx = int(d.get("index", 0))
            card = self.live_disks.get(idx)
            if card is None:
                continue
            active_pct = float(d.get("active_pct", 0.0))
            total_mbs = float(d.get("total_mbs", 0.0))
            model_s = str(d.get("model") or f"Physical Drive {idx}")
            if float(d.get("total_gb") or 0) > 0:
                sub = f"{model_s} · {d['free_gb']} GB free / {d['total_gb']} GB ({d['used_pct']}%)"
            else:
                sub = f"{model_s} · R: {d.get('read_mbs', 0.0):.1f} · W: {d.get('write_mbs', 0.0):.1f} MB/s"
            card.push_sample(active_pct, f"{active_pct:.0f}% · {total_mbs:.1f} MB/s", sub)
            warn_lim = float(d.get("warn_temp_c") or 65.0)
            card.set_temperature(d.get("temp_c"), warn_at=min(52.0, warn_lim - 12.0), crit_at=warn_lim)

    def update_report(self, report: dict[str, Any]) -> None:
        sys_i = report.get("system", {})
        net = report.get("network", {})
        spd = report.get("speed_test", {})
        wifi = net.get("wifi") or {}
        isp = net.get("isp_info") or {}
        findings = report.get("findings") or []

        # Enrich live telemetry hardware labels
        cpu_short = str(sys_i.get("cpu_name") or "").replace("(R)", "").replace("(TM)", "").strip()
        if cpu_short and cpu_short != "Unknown CPU":
            self._cpu_label_short = cpu_short
            self.live_cpu.lbl_sub.setText(cpu_short)

        gpus = sys_i.get("gpus") or []
        if gpus:
            g0 = gpus[0]
            g_str = str(g0.get("name") or "GPU")
            if g0.get("vram_gb"):
                g_str += f" · {g0['vram_gb']} GB VRAM"
            self._gpu_label_short = g_str
            self.live_gpu.lbl_sub.setText(g_str)

        # Health ring & plain-language verdict
        score = report.get("health_score")
        status = str(report.get("overall_status") or "HEALTHY").upper()
        self.health_ring.set_score(score, status)

        crit_n = sum(1 for f in findings if str(f.get("severity", "")).upper() == "CRITICAL")
        warn_n = sum(1 for f in findings if str(f.get("severity", "")).upper() == "WARNING")
        if crit_n > 0:
            self.lbl_verdict.setText("Immediate attention recommended")
        elif warn_n == 1:
            self.lbl_verdict.setText("1 issue needs attention")
        elif warn_n > 1:
            self.lbl_verdict.setText(f"{warn_n} issues need attention")
        else:
            self.lbl_verdict.setText("Your PC looks healthy")

        hostname = str(sys_i.get("hostname") or "Local PC")
        os_name = str(sys_i.get("os") or "Windows")
        uptime_s = format_uptime(sys_i.get("uptime_hours", 0.0))
        self.lbl_host_meta.setText(f"{hostname} · {os_name} · Uptime {uptime_s}")

        # Quick summary KPIs
        ram_used = float(sys_i.get("ram_used_gb") or 0.0)
        ram_tot = float(sys_i.get("ram_total_gb") or 0.0)
        ram_pct = float(sys_i.get("ram_used_pct") or 0.0)
        self.kpi_ram.set_data(f"{ram_pct:.0f}%", f"{ram_used:.1f} / {ram_tot:.1f} GB in use")

        disks = sys_i.get("disks") or []
        if disks:
            target_drv = str(sys_i.get("system_drive") or "C:").strip().rstrip("\\/").upper()
            sys_d = next(
                (
                    d
                    for d in disks
                    if str(d.get("drive") or "").strip().rstrip("\\/").upper() == target_drv
                ),
                disks[0],
            )
            drv_count = f" · {len(disks)} volumes" if len(disks) > 1 else ""
            self.kpi_storage.set_data(
                f"{sys_d.get('free_gb', 0)} GB free",
                f"{sys_d.get('drive', 'C:')} {sys_d.get('used_pct', 0)}% used{drv_count}",
            )
        else:
            self.kpi_storage.set_data("--", "No drives reported")

        isp_name = str(isp.get("isp") or "").strip()
        isp_low = isp_name.lower()
        isp_display = (
            ""
            if (
                not isp_name
                or bool(isp.get("disabled"))
                or isp_low.startswith(("skipped", "unknown"))
                or "external lookups off" in isp_low
            )
            else isp_name
        )
        adapter_raw = str(net.get("adapter") or "").strip()
        link_raw = str(net.get("link_speed") or "").strip()
        is_offline = (
            not wifi.get("connected")
            and adapter_raw.lower() in ("", "unknown")
            and link_raw.lower() in ("", "n/a")
        )
        if wifi.get("connected"):
            wifi_base = f"{wifi.get('ssid') or 'Wireless'} ({wifi.get('band') or 'Wi-Fi'})"
            self.kpi_conn.set_data(
                f"Wi-Fi · {wifi.get('signal_pct', '--')}%",
                f"{wifi_base} · {isp_display}" if isp_display else wifi_base,
            )
        elif is_offline:
            self.kpi_conn.set_data("Offline", "No active network connection")
        else:
            eth_base = adapter_raw or "Ethernet"
            self.kpi_conn.set_data(
                link_raw or "Ethernet",
                f"{eth_base} · {isp_display}" if isp_display else eth_base,
            )

        self.update_speed_summary(spd)

        # Actionable issues InfoBars
        self._clear_info_bars()
        for f in findings:
            sev = str(f.get("severity") or "INFO").upper()
            fix_action = f.get("fix_action")
            if not fix_action and f.get("fixable"):
                fix_action = "__open_fixes__"

            on_fix = (lambda _=False, aid=str(fix_action): self.fix_requested.emit(aid)) if fix_action else None
            bar = InfoBar(
                sev,
                str(f.get("title") or "Diagnostic Note"),
                str(f.get("detail") or ""),
                self._palette,
                category=str(f.get("category") or ""),
                action_text=str(f.get("action") or ""),
                button_text="Fix now" if fix_action else "",
                on_action=on_fix,
            )
            self._info_bars.append(bar)
            self._issues_lay.addWidget(bar)

        errors = report.get("errors") or []
        if errors:
            stages = ", ".join(str(e.get("stage") or "scan") for e in errors[:4])
            if len(errors) > 4:
                stages += f" (+{len(errors) - 4} more)"
            err_bar = InfoBar(
                "WARNING",
                f"{len(errors)} partial scan warning{'s' if len(errors) != 1 else ''}",
                f"Some collectors returned partial data ({stages}). Other results remain valid.",
                self._palette,
                button_text="Inspect",
                on_action=self.warnings_requested.emit,
            )
            self._info_bars.append(err_bar)
            self._issues_lay.addWidget(err_bar)

        self.txt_ticket.setPlainText(str(report.get("ticket_summary") or ""))

    def update_speed_summary(self, spd: dict[str, Any]) -> None:
        dl = spd.get("download_mbps")
        ul = spd.get("upload_mbps")
        if spd.get("skipped") or (dl is None and ul is None):
            self.kpi_speed.set_data("Not tested", "Run Speed Test on Network page")
            return
        dl_s = f"{dl:.0f}" if isinstance(dl, (int, float)) else "--"
        ul_s = f"{ul:.0f}" if isinstance(ul, (int, float)) else "--"
        pg = spd.get("ping_ms")
        pg_s = f"Ping {pg} ms" if pg is not None else "Speed measured"
        srv = spd.get("server_sponsor") or ""
        self.kpi_speed.set_data(f"{dl_s} / {ul_s} Mbps", f"{pg_s} · {srv}" if srv else pg_s)

    def _clear_info_bars(self) -> None:
        self._info_bars.clear()
        while self._issues_lay.count() > 1:
            it = self._issues_lay.takeAt(1)
            w = it.widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()
