"""Network page: Connection hero, animated arc speedometer, latency/jitter, DNS bars, route timeline, adapter & ports."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QProgressBar,
    QPushButton,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from winnet.ui.icons import svg_icon, svg_pixmap
from winnet.ui.theme import ThemePalette
from winnet.ui.widgets import (
    BadgeLabel,
    DnsBenchmarkWidget,
    InfoBar,
    RouteTimelineWidget,
    SignalBarsWidget,
    SpeedometerWidget,
    fit_table_no_scroll,
    format_bytes_mb,
    make_card,
    make_divider,
    make_table,
    repolish,
    status_table_item,
    wrap_scroll,
)


class NetworkPage(QWidget):
    """Complete network diagnostics view with opt-in speed test, DNS benchmark, and route path."""

    speedtest_requested = Signal()

    def __init__(
        self,
        palette: ThemePalette,
        respect_animations_fn: Callable[[], bool],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._palette = palette
        self._is_wifi = False
        self._is_offline = False
        self._dns_verdict_bar: InfoBar | None = None

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        content = QWidget()
        lay = QVBoxLayout(content)
        lay.setContentsMargins(24, 18, 24, 24)
        lay.setSpacing(16)

        # ---- 1. Connection Hero Card ----
        conn_card, conn_lay = make_card()
        conn_row = QHBoxLayout()
        conn_row.setSpacing(18)

        left_conn = QHBoxLayout()
        left_conn.setSpacing(12)
        self._conn_icon_lbl = QLabel()
        self._conn_icon_lbl.setFixedSize(28, 28)
        left_conn.addWidget(self._conn_icon_lbl, 0, Qt.AlignmentFlag.AlignVCenter)

        self.signal_bars = SignalBarsWidget(palette)
        left_conn.addWidget(self.signal_bars, 0, Qt.AlignmentFlag.AlignVCenter)

        wifi_col = QVBoxLayout()
        wifi_col.setSpacing(2)
        self.lbl_conn_title = QLabel("Detecting active network...")
        self.lbl_conn_title.setObjectName("CardTitle")
        self.lbl_conn_sub = QLabel("Waiting for scan results")
        self.lbl_conn_sub.setObjectName("MutedText")
        self.lbl_conn_sub.setWordWrap(True)
        wifi_col.addWidget(self.lbl_conn_title)
        wifi_col.addWidget(self.lbl_conn_sub)
        left_conn.addLayout(wifi_col, 1)
        conn_row.addLayout(left_conn, 1)

        conn_row.addWidget(make_divider(vertical=True))

        isp_col = QVBoxLayout()
        isp_col.setSpacing(2)
        self.lbl_isp_title = QLabel("ISP / Operator: Detecting...")
        self.lbl_isp_title.setObjectName("CardTitle")
        self.lbl_isp_sub = QLabel("Location & Public IP: --")
        self.lbl_isp_sub.setObjectName("MutedText")
        self.lbl_isp_sub.setWordWrap(True)
        isp_col.addWidget(self.lbl_isp_title)
        isp_col.addWidget(self.lbl_isp_sub)
        conn_row.addLayout(isp_col, 1)

        conn_lay.addLayout(conn_row)
        lay.addWidget(conn_card)

        # ---- 2. Speed Test Card (Animated 240° Arc Speedometer + Stage Metrics) ----
        sp_card, sp_lay = make_card()
        sp_hdr = QHBoxLayout()
        sp_hdr.setSpacing(10)
        sp_tcol = QVBoxLayout()
        sp_tcol.setSpacing(2)
        sp_title = QLabel("Internet Speed Test")
        sp_title.setObjectName("CardTitle")
        self.lbl_st_note = QLabel("Opt-in test — transfers ~50–500 MB depending on connection speed")
        self.lbl_st_note.setObjectName("CaptionText")
        sp_tcol.addWidget(sp_title)
        sp_tcol.addWidget(self.lbl_st_note)
        sp_hdr.addLayout(sp_tcol, 1)

        self.badge_server = BadgeLabel("Auto server", variant="neutral")
        sp_hdr.addWidget(self.badge_server, 0, Qt.AlignmentFlag.AlignVCenter)

        self.btn_run_speed = QPushButton("Run Speed Test")
        self.btn_run_speed.setObjectName("PrimaryBtn")
        self.btn_run_speed.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_run_speed.setIconSize(QSize(15, 15))
        self.btn_run_speed.clicked.connect(self.speedtest_requested.emit)
        sp_hdr.addWidget(self.btn_run_speed, 0, Qt.AlignmentFlag.AlignVCenter)
        sp_lay.addLayout(sp_hdr)

        sp_body = QHBoxLayout()
        sp_body.setSpacing(20)
        self.speedometer = SpeedometerWidget(palette, respect_animations_fn)
        sp_body.addWidget(self.speedometer, 0, Qt.AlignmentFlag.AlignVCenter)

        metrics_col = QVBoxLayout()
        metrics_col.setSpacing(10)

        boxes_row = QHBoxLayout()
        boxes_row.setSpacing(10)
        self.box_dl, self.lbl_dl_val, self.lbl_dl_sub = self._make_metric_box("DOWNLOAD")
        self.box_ul, self.lbl_ul_val, self.lbl_ul_sub = self._make_metric_box("UPLOAD")
        self.box_pg, self.lbl_pg_val, self.lbl_pg_sub = self._make_metric_box("PING & JITTER")
        boxes_row.addWidget(self.box_dl, 1)
        boxes_row.addWidget(self.box_ul, 1)
        boxes_row.addWidget(self.box_pg, 1)
        metrics_col.addLayout(boxes_row)

        meta_row = QHBoxLayout()
        meta_row.setSpacing(12)
        self.lbl_st_data = QLabel("Not run yet — click Run Speed Test to measure throughput.")
        self.lbl_st_data.setObjectName("MutedText")
        self.lbl_st_data.setWordWrap(True)
        meta_row.addWidget(self.lbl_st_data, 1)
        metrics_col.addLayout(meta_row)

        self.st_prog_wrap = QWidget()
        st_p_lay = QVBoxLayout(self.st_prog_wrap)
        st_p_lay.setContentsMargins(0, 2, 0, 0)
        st_p_lay.setSpacing(5)
        self.lbl_st_stage = QLabel("Ready")
        self.lbl_st_stage.setObjectName("AccentText")
        self.st_prog_bar = QProgressBar()
        self.st_prog_bar.setRange(0, 100)
        self.st_prog_bar.setTextVisible(False)
        st_p_lay.addWidget(self.lbl_st_stage)
        st_p_lay.addWidget(self.st_prog_bar)
        self.st_prog_wrap.setVisible(False)
        metrics_col.addWidget(self.st_prog_wrap)

        sp_body.addLayout(metrics_col, 1)
        sp_lay.addLayout(sp_body)
        lay.addWidget(sp_card)

        # ---- 3. Latency & Jitter Table ----
        ping_card, ping_lay = make_card(
            "Latency & Jitter (Gateway vs. Internet Isolation)",
            "Compares local router latency against Cloudflare and Google to isolate Wi-Fi vs. ISP issues.",
        )
        self.tbl_pings = make_table(["Target", "Host", "Avg", "Min / Max", "Jitter", "Loss", "Status"])
        self.tbl_pings.horizontalHeader().setStretchLastSection(False)
        self.tbl_pings.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.tbl_pings.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.tbl_pings.horizontalHeader().setSectionResizeMode(6, QHeaderView.ResizeMode.ResizeToContents)
        ping_lay.addWidget(self.tbl_pings)
        lay.addWidget(ping_card)

        # ---- 4. DNS Benchmark Card ----
        dns_card, self._dns_lay = make_card(
            "DNS Resolver Benchmark",
            "Measures how fast your active DNS resolves domains compared to Cloudflare, Google, and Quad9.",
        )
        self._dns_verdict_slot = QVBoxLayout()
        self._dns_verdict_slot.setContentsMargins(0, 0, 0, 0)
        self._dns_lay.addLayout(self._dns_verdict_slot)
        self.dns_widget = DnsBenchmarkWidget(palette)
        self._dns_lay.addWidget(self.dns_widget)
        lay.addWidget(dns_card)

        # ---- 5. Route Path (Vertical Hop-by-Hop Timeline) ----
        route_card, route_lay = make_card(
            "Route Path (Mini-Traceroute to 1.1.1.1)",
            "Hop 1 is your local router; hops 2–3 are typically your ISP network; later hops are internet backbone.",
        )
        self.route_timeline = RouteTimelineWidget(palette)
        route_lay.addWidget(self.route_timeline)
        lay.addWidget(route_card)

        # ---- 6. Adapter Details & Outbound TCP Ports ----
        bottom_row = QHBoxLayout()
        bottom_row.setSpacing(14)

        ad_card, ad_lay = make_card("Active Network Adapter")
        self.tbl_adapter = make_table(["Property", "Value"])
        self.tbl_adapter.setWordWrap(True)
        ad_lay.addWidget(self.tbl_adapter)
        ad_lay.addStretch(1)

        pt_card, pt_lay = make_card("Outbound TCP Ports")
        self.tbl_ports = make_table(["Service", "Endpoint", "Latency", "Status"])
        self.tbl_ports.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        pt_lay.addWidget(self.tbl_ports)
        pt_lay.addStretch(1)

        bottom_row.addWidget(ad_card, 1)
        bottom_row.addWidget(pt_card, 1)
        lay.addLayout(bottom_row)
        lay.addStretch(1)

        outer.addWidget(wrap_scroll(content))
        self.apply_theme(palette)

    def _make_metric_box(self, label: str) -> tuple[QFrame, QLabel, QLabel]:
        box = QFrame()
        box.setObjectName("MetricBox")
        box.setProperty("data-active", False)
        bl = QVBoxLayout(box)
        bl.setContentsMargins(14, 11, 14, 11)
        bl.setSpacing(3)
        tl = QLabel(label)
        tl.setObjectName("KpiLabel")
        vl = QLabel("--")
        vl.setObjectName("KpiValue")
        sl = QLabel("Not measured")
        sl.setObjectName("CaptionText")
        sl.setWordWrap(True)
        bl.addWidget(tl)
        bl.addWidget(vl)
        bl.addWidget(sl)
        return box, vl, sl

    def _set_active_box(self, key: str | None) -> None:
        for name, box in (("dl", self.box_dl), ("ul", self.box_ul), ("pg", self.box_pg)):
            box.setProperty("data-active", key == name)
            repolish(box)

    def apply_theme(self, palette: ThemePalette) -> None:
        self._palette = palette
        self.signal_bars.apply_theme(palette)
        self.speedometer.apply_theme(palette)
        self.dns_widget.apply_theme(palette)
        self.route_timeline.apply_theme(palette)
        if self._dns_verdict_bar is not None:
            self._dns_verdict_bar.apply_theme(palette)
        conn_col = palette.text_muted if self._is_offline else palette.accent_text
        self._conn_icon_lbl.setPixmap(svg_pixmap("wifi" if self._is_wifi else "ethernet", conn_col, size=22))
        self.btn_run_speed.setIcon(svg_icon("speed", palette.accent_fg, size=15))

    def refit_tables(self) -> None:
        fit_table_no_scroll(self.tbl_pings)
        fit_table_no_scroll(self.tbl_adapter)
        fit_table_no_scroll(self.tbl_ports)

    # ---- Speedtest Stage Callbacks ----

    def set_speed_busy(self, busy: bool) -> None:
        self.btn_run_speed.setEnabled(not busy)

    def set_speedtest_running(self, running: bool) -> None:
        self.btn_run_speed.setEnabled(not running)
        self.btn_run_speed.setText("Testing..." if running else "Run Speed Test")
        if running:
            self.st_prog_wrap.setVisible(True)
            self.st_prog_bar.setValue(6)
            self.lbl_st_stage.setText("Step 1/3 · Selecting nearest server & measuring ping...")
            self.lbl_dl_val.setText("--")
            self.lbl_ul_val.setText("--")
            self.lbl_pg_val.setText("--")
            self.lbl_dl_sub.setText("Waiting for ping...")
            self.lbl_ul_sub.setText("Waiting for download...")
            self.lbl_pg_sub.setText("Measuring latency...")
            self.speedometer.set_stage("ping")
            self._set_active_box("pg")

    def on_speedtest_stage(self, stage: str, data: dict[str, Any]) -> None:
        pct = int(data.get("pct") or 0)
        if pct:
            self.st_prog_bar.setValue(pct)

        if stage == "ping":
            self._set_active_box("pg")
            self.lbl_st_stage.setText("Step 1/3 · Selecting nearest server & measuring ping...")
            self.speedometer.set_stage("ping")
        elif stage == "ping_done":
            pg = data.get("ping_ms")
            jt = data.get("jitter_ms")
            srv_lbl = data.get("server_label")
            srv_loc = data.get("server_location") or ""
            if srv_lbl:
                self.badge_server.setText(str(srv_lbl))
                self.badge_server.set_variant("accent")
            self.lbl_pg_val.setText(f"{pg} ms" if pg is not None else "N/A")
            jt_txt = f"Jitter {jt} ms" if jt is not None else "Latency measured"
            self.lbl_pg_sub.setText(f"{jt_txt} · {srv_loc}" if srv_loc else jt_txt)
            self.speedometer.set_stage("ping", ping_ms=pg)
        elif stage == "download":
            self._set_active_box("dl")
            mbps = float(data.get("mbps") or 0.0)
            sponsor = data.get("server_sponsor") or "Auto server"
            self.lbl_dl_val.setText(f"{mbps:.1f} Mbps")
            self.lbl_dl_sub.setText(f"Multi-stream · {sponsor}")
            self.lbl_st_stage.setText("Step 2/3 · Measuring multi-stream download throughput...")
            self.speedometer.set_stage("download", mbps=mbps)
        elif stage == "download_done":
            dl = data.get("download_mbps")
            sponsor = data.get("server_sponsor") or "Auto server"
            self.lbl_dl_val.setText(f"{dl} Mbps" if dl is not None else "N/A")
            self.lbl_dl_sub.setText(f"Multi-stream · {sponsor}" if dl is not None else "Unreachable")
        elif stage == "transition":
            self._set_active_box(None)
            self.lbl_ul_sub.setText("Preparing upload streams...")
            self.lbl_st_stage.setText("Download complete — switching to upload...")
            self.speedometer.set_stage("transition")
        elif stage == "upload":
            self._set_active_box("ul")
            mbps = float(data.get("mbps") or 0.0)
            sponsor = data.get("server_sponsor") or "Auto server"
            self.lbl_ul_val.setText(f"{mbps:.1f} Mbps" if mbps > 0 else "...")
            self.lbl_ul_sub.setText(f"Multi-stream · {sponsor}")
            self.lbl_st_stage.setText("Step 3/3 · Measuring multi-stream upload throughput...")
            self.speedometer.set_stage("upload", mbps=mbps)

    def on_speedtest_finished(self, spd: dict[str, Any]) -> None:
        self._set_active_box(None)
        self.btn_run_speed.setEnabled(True)
        self.btn_run_speed.setText("Run Speed Test")
        self.st_prog_bar.setValue(100)
        self.lbl_st_stage.setText("Speed test complete")
        self.update_speed_card(spd)

    def hide_speed_progress(self) -> None:
        self.st_prog_wrap.setVisible(False)

    def update_speed_card(self, spd: dict[str, Any]) -> None:
        dl = spd.get("download_mbps")
        ul = spd.get("upload_mbps")
        pg = spd.get("ping_ms")
        jt = spd.get("jitter_ms")
        skipped = bool(spd.get("skipped")) and dl is None and ul is None

        if skipped:
            self.badge_server.setText("Opt-in test")
            self.badge_server.set_variant("neutral")
            self.lbl_dl_val.setText("--")
            self.lbl_dl_sub.setText("Not run yet")
            self.lbl_ul_val.setText("--")
            self.lbl_ul_sub.setText("Not run yet")
            self.lbl_pg_val.setText(f"{pg} ms" if pg is not None else "--")
            self.lbl_pg_sub.setText(f"Jitter {jt} ms" if jt is not None else "Measured on run")
            self.lbl_st_data.setText("Speed test is skipped during standard scans to save bandwidth. Click Run Speed Test to measure.")
            self.speedometer.set_idle(None, caption="Ready to test")
            return

        srv_lbl = str(spd.get("server_label") or "Auto Server")
        srv_sp = str(spd.get("server_sponsor") or "Auto Server")
        srv_loc = str(spd.get("server_location") or "")
        self.badge_server.setText(srv_lbl)
        self.badge_server.set_variant("accent" if spd.get("ok") else "warning")

        self.lbl_dl_val.setText(f"{dl} Mbps" if dl is not None else "N/A")
        self.lbl_dl_sub.setText(f"Multi-stream · {srv_sp}" if dl is not None else "Unavailable")
        self.lbl_ul_val.setText(f"{ul} Mbps" if ul is not None else "N/A")
        self.lbl_ul_sub.setText(f"Multi-stream · {srv_sp}" if ul is not None else "Unavailable")
        self.lbl_pg_val.setText(f"{pg} ms" if pg is not None else "N/A")
        jt_txt = f"Jitter {jt} ms" if jt is not None else "Server latency"
        self.lbl_pg_sub.setText(f"{jt_txt} · {srv_loc}" if srv_loc else jt_txt)

        b_down = spd.get("bytes_down")
        b_up = spd.get("bytes_up")
        secs = spd.get("seconds")
        engine = spd.get("engine") or ""
        parts = []
        if b_down is not None or b_up is not None:
            parts.append(f"Downloaded {format_bytes_mb(b_down)} · Uploaded {format_bytes_mb(b_up)}")
        if secs:
            parts.append(f"Duration {secs}s")
        if engine:
            parts.append(str(engine))
        self.lbl_st_data.setText(" · ".join(parts) if parts else f"Server: {srv_lbl}")
        self.speedometer.set_stage("done", mbps=dl if isinstance(dl, (int, float)) else None)

    # ---- Report Population ----

    def update_report(self, report: dict[str, Any], *, external_lookups_enabled: bool = True) -> None:
        net = report.get("network") or {}
        wifi = net.get("wifi") or {}
        isp = net.get("isp_info") or {}
        spd = report.get("speed_test") or {}

        # Connection hero
        adapter_raw = str(net.get("adapter") or "").strip()
        link_raw = str(net.get("link_speed") or "").strip()
        self._is_wifi = bool(wifi.get("connected"))
        self._is_offline = (
            not self._is_wifi
            and adapter_raw.lower() in ("", "unknown")
            and link_raw.lower() in ("", "n/a")
        )
        conn_col = self._palette.text_muted if self._is_offline else self._palette.accent_text
        self._conn_icon_lbl.setPixmap(
            svg_pixmap("wifi" if self._is_wifi else "ethernet", conn_col, size=22)
        )
        if self._is_wifi:
            sig = wifi.get("signal_pct")
            self.signal_bars.set_signal(sig, wired=False)
            self.lbl_conn_title.setText(f"Wi-Fi · {sig}% ({wifi.get('band') or 'Wireless'})")
            ch = f"Ch {wifi['channel']}" if wifi.get("channel") else ""
            rx = f"{wifi['rx_mbps']} Mbps" if wifi.get("rx_mbps") else ""
            radio = str(wifi.get("radio_type") or "")
            meta = " · ".join(x for x in (f"SSID: {wifi.get('ssid') or 'Unknown'}", ch, radio, rx) if x)
            self.lbl_conn_sub.setText(meta)
        elif self._is_offline:
            self.signal_bars.set_signal(0, wired=False)
            self.lbl_conn_title.setText("No active network connection")
            self.lbl_conn_sub.setText("Check your Ethernet cable, Wi-Fi adapter, or Airplane Mode.")
        else:
            self.signal_bars.set_signal(100, wired=True)
            self.lbl_conn_title.setText(f"Wired Ethernet ({link_raw or 'Connected'})")
            self.lbl_conn_sub.setText(
                f"Adapter: {adapter_raw or 'Unknown'} · Local IP: {net.get('local_ip') or 'N/A'}"
            )

        isp_name = str(isp.get("isp") or "").strip()
        isp_low = isp_name.lower()
        lookups_off = (
            not external_lookups_enabled
            or bool(isp.get("disabled"))
            or "external lookups off" in isp_low
            or isp_low.startswith("skipped")
        )
        if lookups_off:
            self.lbl_isp_title.setText("External lookups disabled")
            self.lbl_isp_sub.setText("Enable external lookups in Settings to query ISP and public IP.")
        else:
            self.lbl_isp_title.setText(f"ISP / Operator: {isp_name or 'Unknown ISP'}")
            city = isp.get("city") or "Location N/A"
            pub = isp.get("public_ip") or "N/A"
            self.lbl_isp_sub.setText(f"{city} · Public IP: {pub}")

        # Speed card
        self.update_speed_card(spd)

        # Pings table
        pings = report.get("pings") or []
        any_inet = any(x.get("reachable") for x in pings if x.get("label") != "Default Gateway")
        self.tbl_pings.setRowCount(len(pings))
        for i, p in enumerate(pings):
            gw_blk = p.get("label") == "Default Gateway" and not p.get("reachable") and any_inet
            if gw_blk:
                st_kind, st_txt = "OK", "ICMP Blocked"
            elif p.get("reachable") and p.get("loss_pct", 0) == 0:
                st_kind, st_txt = "OK", "OK"
            elif p.get("reachable"):
                st_kind, st_txt = "WARNING", "Loss"
            else:
                st_kind, st_txt = "CRITICAL", "Timeout"

            self.tbl_pings.setItem(i, 0, QTableWidgetItem(str(p.get("label") or "")))
            self.tbl_pings.setItem(i, 1, QTableWidgetItem(str(p.get("target") or "")))
            self.tbl_pings.setItem(
                i, 2, QTableWidgetItem(f"{p['avg_ms']} ms" if p.get("avg_ms") is not None else "Timeout")
            )
            self.tbl_pings.setItem(
                i,
                3,
                QTableWidgetItem(
                    f"{p['min_ms']} / {p['max_ms']} ms" if p.get("min_ms") is not None else "--"
                ),
            )
            self.tbl_pings.setItem(
                i, 4, QTableWidgetItem(f"{p['jitter_ms']} ms" if p.get("jitter_ms") is not None else "--")
            )
            self.tbl_pings.setItem(i, 5, QTableWidgetItem(f"{p.get('loss_pct', 0)}%"))
            self.tbl_pings.setItem(i, 6, status_table_item(st_txt, st_kind, self._palette))
        fit_table_no_scroll(self.tbl_pings)

        # DNS verdict & horizontal bars
        dns_b = report.get("dns_benchmark") or []
        self.update_dns_verdict(dns_b)
        self.dns_widget.set_results(dns_b)

        # Route timeline
        self.route_timeline.set_hops(report.get("traceroute") or [], isp_name="" if lookups_off else (isp_name or "ISP"))

        # Adapter details
        ad_rows: list[tuple[str, str]] = [
            ("Active Adapter", adapter_raw or "Unknown"),
            ("Link Speed", link_raw or "N/A"),
            ("Local IPv4", str(net.get("local_ip") or "N/A")),
            ("Default Gateway", str(net.get("gateway_display") or "N/A")),
            ("Configured DNS", ", ".join(net.get("dns_servers") or []) or "N/A"),
            ("ISP / Operator", "Disabled (external lookups off)" if lookups_off else (isp_name or "Unknown")),
        ]
        if self._is_wifi:
            ad_rows.extend(
                [
                    ("Wi-Fi SSID", str(wifi.get("ssid") or "Unknown")),
                    (
                        "Signal & Channel",
                        f"{wifi.get('signal_pct')}% ({wifi.get('band')}, Ch {wifi.get('channel')})",
                    ),
                ]
            )
        self.tbl_adapter.setRowCount(len(ad_rows))
        for i, (k, v) in enumerate(ad_rows):
            self.tbl_adapter.setItem(i, 0, QTableWidgetItem(k))
            self.tbl_adapter.setItem(i, 1, QTableWidgetItem(v))
        fit_table_no_scroll(self.tbl_adapter)

        # Outbound ports
        ports = report.get("port_checks") or []
        self.tbl_ports.setRowCount(len(ports))
        for i, p in enumerate(ports):
            ok = bool(p.get("ok"))
            self.tbl_ports.setItem(i, 0, QTableWidgetItem(str(p.get("service") or "")))
            self.tbl_ports.setItem(i, 1, QTableWidgetItem(str(p.get("target") or "")))
            self.tbl_ports.setItem(i, 2, QTableWidgetItem(f"{p.get('ms', '--')} ms"))
            self.tbl_ports.setItem(
                i, 3, status_table_item("Open" if ok else "Blocked", "OPEN" if ok else "BLOCKED", self._palette)
            )
        fit_table_no_scroll(self.tbl_ports)

    @property
    def dns_verdict_bar(self) -> InfoBar | None:
        return self._dns_verdict_bar

    def update_dns_verdict(self, dns_b: list[dict[str, Any]]) -> None:
        while self._dns_verdict_slot.count():
            it = self._dns_verdict_slot.takeAt(0)
            w = it.widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()
        self._dns_verdict_bar = None

        fast_dns = next((d for d in dns_b if d.get("is_fastest")), None)
        cur_dns = next(
            (d for d in dns_b if d.get("is_current") or str(d.get("provider", "")).startswith("Current DNS")),
            None,
        )
        cur_det = (cur_dns.get("detected_provider") or cur_dns["provider"]) if cur_dns else "Current DNS"

        if cur_dns and not cur_dns.get("ok"):
            sev = "CRITICAL"
            title = "Active DNS server is not responding"
            srv = str(cur_dns.get("server") or "configured resolver")
            detail = (
                f"{cur_det} ({srv}) timed out. Check your network/router connection or switch DNS to "
                "1.1.1.1 (Cloudflare) or 8.8.8.8 (Google)."
            )
        elif (
            fast_dns
            and cur_dns
            and cur_dns.get("ok")
            and cur_dns.get("avg_ms") is not None
            and fast_dns.get("avg_ms") is not None
            and fast_dns is not cur_dns
            and float(cur_dns["avg_ms"]) > float(fast_dns["avg_ms"])
        ):
            diff = round(float(cur_dns["avg_ms"]) - float(fast_dns["avg_ms"]), 1)
            ratio = round(float(cur_dns["avg_ms"]) / max(1.0, float(fast_dns["avg_ms"])), 1)
            if float(cur_dns["avg_ms"]) <= 25.0 and diff < 25.0:
                sev = "OK"
                title = f"Active DNS ({cur_det}) is already fast at {cur_dns['avg_ms']} ms"
                detail = f"{fast_dns['provider']} ({fast_dns['server']}) measured slightly lower at {fast_dns['avg_ms']} ms."
            else:
                sev = "INFO"
                title = f"Faster DNS available: {fast_dns['provider']} ({fast_dns['server']})"
                detail = (
                    f"Responded in {fast_dns['avg_ms']} ms — {ratio}x faster ({diff} ms quicker) than "
                    f"{cur_det} ({cur_dns['avg_ms']} ms)."
                )
        elif fast_dns:
            if cur_dns is None:
                sev = "OK"
                title = "Fastest tested public resolver"
                detail = f"{fast_dns['provider']} ({fast_dns['server']}) responded in {fast_dns['avg_ms']} ms."
            else:
                fast_lbl = cur_det if fast_dns is cur_dns else fast_dns["provider"]
                sev = "OK"
                title = "Active DNS is the fastest tested resolver"
                detail = f"{fast_lbl} ({fast_dns['server']}) responded in {fast_dns['avg_ms']} ms."
        else:
            sev = "CRITICAL"
            title = "DNS servers did not respond"
            detail = "Try Flush DNS on the Fixes page or check your network connection."

        bar = InfoBar(sev, title, detail, self._palette)
        self._dns_verdict_bar = bar
        self._dns_verdict_slot.addWidget(bar)
