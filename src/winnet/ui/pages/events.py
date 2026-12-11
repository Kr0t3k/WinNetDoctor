"""Events page: Master-detail split view with live filter chips, search, and plain-English Event Inspector."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QSplitter,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from winnet.core import analyze_windows_event
from winnet.ui.icons import svg_icon, svg_pixmap
from winnet.ui.theme import ThemePalette
from winnet.ui.widgets import (
    FluentScrollBar,
    InfoBar,
    attach_fluent_scrolling,
    install_row_hover_cursor,
    make_card,
    make_table,
    repolish,
    status_table_item,
    wrap_scroll,
)


class EventsPage(QWidget):
    """Master-detail Windows Event Log viewer (last 48h) with live analysis inspector."""

    def __init__(
        self,
        palette: ThemePalette,
        respect_animations_fn: Callable[[], bool] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._palette = palette
        self._respect_animations_fn = respect_animations_fn or (lambda: True)
        self._all_events: list[dict[str, Any]] = []
        self._filtered_events: list[dict[str, Any]] = []
        self._severity_filter: str = "ALL"
        self._selected_event: dict[str, Any] | None = None
        self._copy_text: str = ""
        self._inspector_bars: list[InfoBar] = []
        self._inspector_scrollbars: list[FluentScrollBar] = []

        outer = QVBoxLayout(self)
        outer.setContentsMargins(24, 18, 24, 20)
        outer.setSpacing(12)

        # ---- Top Filter & Search Strip ----
        toolbar = QHBoxLayout()
        toolbar.setSpacing(8)

        self.btn_filter_all = self._make_chip("All", "ALL", active=True)
        self.btn_filter_crit = self._make_chip("Critical", "CRITICAL", active=False)
        self.btn_filter_err = self._make_chip("Error", "ERROR", active=False)
        self._filter_buttons = (self.btn_filter_all, self.btn_filter_crit, self.btn_filter_err)
        for b in self._filter_buttons:
            toolbar.addWidget(b)

        toolbar.addSpacing(8)

        search_wrap = QFrame()
        search_wrap.setObjectName("SubSurface")
        sw_lay = QHBoxLayout(search_wrap)
        sw_lay.setContentsMargins(8, 2, 6, 2)
        sw_lay.setSpacing(6)
        self._search_icon_lbl = QLabel()
        self._search_icon_lbl.setFixedSize(16, 16)
        sw_lay.addWidget(self._search_icon_lbl)

        self.search_input = QLineEdit()
        self.search_input.setObjectName("SearchInput")
        self.search_input.setPlaceholderText("Filter by source, event ID, log, or message...")
        self.search_input.setClearButtonEnabled(True)
        self.search_input.setFrame(False)
        self.search_input.setAccessibleName("Filter Windows events")
        self.search_input.textChanged.connect(self._apply_filters)
        sw_lay.addWidget(self.search_input, 1)
        toolbar.addWidget(search_wrap, 1)

        self.lbl_count = QLabel("0 events")
        self.lbl_count.setObjectName("CaptionText")
        toolbar.addWidget(self.lbl_count)
        outer.addLayout(toolbar)

        # ---- Master-Detail Splitter ----
        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        self.splitter.setChildrenCollapsible(False)

        # Left Pane: Event List Table
        left_card, left_lay = make_card()
        left_lay.setContentsMargins(12, 12, 12, 12)
        left_lay.setSpacing(8)
        self.tbl_events = make_table(["Level", "Time", "Source", "ID"])
        self.tbl_events.horizontalHeader().setStretchLastSection(False)
        self.tbl_events.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.tbl_events.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.tbl_events.setWordWrap(False)
        install_row_hover_cursor(self.tbl_events)
        self.tbl_events.currentCellChanged.connect(self._on_row_selected)
        left_lay.addWidget(self.tbl_events, 1)
        self.splitter.addWidget(left_card)

        # Right Pane: Live Event Inspector
        right_card, right_lay = make_card()
        right_lay.setContentsMargins(16, 14, 16, 14)
        right_lay.setSpacing(10)

        insp_hdr = QHBoxLayout()
        insp_title = QLabel("Event Inspector")
        insp_title.setObjectName("CardTitle")
        self.btn_copy_event = QPushButton("Copy Details")
        self.btn_copy_event.setObjectName("SecondaryBtn")
        self.btn_copy_event.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_copy_event.setIconSize(QSize(14, 14))
        self.btn_copy_event.setEnabled(False)
        self.btn_copy_event.clicked.connect(self._copy_details)
        insp_hdr.addWidget(insp_title)
        insp_hdr.addStretch(1)
        insp_hdr.addWidget(self.btn_copy_event)
        right_lay.addLayout(insp_hdr)

        self._insp_container = QWidget()
        self._insp_lay = QVBoxLayout(self._insp_container)
        self._insp_lay.setContentsMargins(0, 0, 6, 0)
        self._insp_lay.setSpacing(12)
        self._show_empty_inspector("Select an event on the left to inspect its plain-English diagnosis and raw message.")

        insp_scroll = wrap_scroll(self._insp_container)
        insp_scroll.setObjectName("CardScroll")
        insp_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        right_lay.addWidget(insp_scroll, 1)
        self.splitter.addWidget(right_card)

        self.splitter.setStretchFactor(0, 5)
        self.splitter.setStretchFactor(1, 6)
        self.splitter.setSizes([450, 510])

        self._copy_reset_timer = QTimer(self)
        self._copy_reset_timer.setSingleShot(True)
        self._copy_reset_timer.setInterval(1600)
        self._copy_reset_timer.timeout.connect(lambda: self.btn_copy_event.setText("Copy Details"))

        outer.addWidget(self.splitter, 1)
        self.apply_theme(palette)

    def _make_chip(self, label: str, key: str, *, active: bool) -> QPushButton:
        btn = QPushButton(label)
        btn.setObjectName("ChipBtn")
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.setProperty("active", active)
        btn.clicked.connect(lambda _=False, k=key: self.set_severity_filter(k))
        return btn

    @property
    def selected_event(self) -> dict[str, Any] | None:
        return self._selected_event

    @property
    def inspector_container(self) -> QWidget:
        return self._insp_container

    def apply_theme(self, palette: ThemePalette) -> None:
        self._palette = palette
        self._search_icon_lbl.setPixmap(svg_pixmap("search", palette.text_muted, size=14))
        self.btn_copy_event.setIcon(svg_icon("copy", palette.text_primary, size=14))
        for bar in self._inspector_bars:
            bar.apply_theme(palette)
        for sb in self._inspector_scrollbars:
            sb.apply_theme(palette)
        # Re-tint severity column cells
        for row, ev in enumerate(self._filtered_events):
            if row < self.tbl_events.rowCount():
                lvl = str(ev.get("level") or "ERROR").upper()
                self.tbl_events.setItem(row, 0, status_table_item(lvl, lvl, palette))

    def set_severity_filter(self, severity: str) -> None:
        self._severity_filter = severity.upper()
        mapping = {
            "ALL": self.btn_filter_all,
            "CRITICAL": self.btn_filter_crit,
            "ERROR": self.btn_filter_err,
        }
        for key, btn in mapping.items():
            btn.setProperty("active", key == self._severity_filter)
            repolish(btn)
        self._apply_filters()

    def update_report(self, report: dict[str, Any]) -> None:
        evs = report.get("processes_events", {}).get("event_errors") or []
        self._all_events = list(evs)
        crit_n = sum(1 for e in self._all_events if str(e.get("level", "")).upper() == "CRITICAL")
        err_n = sum(1 for e in self._all_events if str(e.get("level", "")).upper() == "ERROR")
        self.btn_filter_all.setText(f"All ({len(self._all_events)})")
        self.btn_filter_crit.setText(f"Critical ({crit_n})")
        self.btn_filter_err.setText(f"Error ({err_n})")
        self._apply_filters()

    @staticmethod
    def _event_key(ev: dict[str, Any] | None) -> tuple[Any, str, Any] | None:
        if not ev:
            return None
        return (ev.get("record_id"), str(ev.get("time") or ""), ev.get("event_id"))

    def _apply_filters(self) -> None:
        prev_key = self._event_key(self._selected_event)
        query = self.search_input.text().strip().lower()
        sev = self._severity_filter

        filtered: list[dict[str, Any]] = []
        for ev in self._all_events:
            level = str(ev.get("level") or "ERROR").upper()
            if sev != "ALL" and level != sev:
                continue
            if query:
                haystack = " ".join(
                    [
                        str(ev.get("source") or ""),
                        str(ev.get("event_id") or ""),
                        str(ev.get("log") or ""),
                        str(ev.get("message") or ""),
                        str(ev.get("full_message") or ""),
                    ]
                ).lower()
                if query not in haystack:
                    continue
            filtered.append(ev)

        self._filtered_events = filtered
        self.lbl_count.setText(f"{len(filtered)} of {len(self._all_events)} events")

        self.tbl_events.blockSignals(True)
        self.tbl_events.setRowCount(len(filtered))
        for i, ev in enumerate(filtered):
            lvl = str(ev.get("level") or "ERROR").upper()
            self.tbl_events.setItem(i, 0, status_table_item(lvl, lvl, self._palette))
            raw_time = str(ev.get("time") or "")
            short_time = raw_time[5:] if len(raw_time) >= 16 and raw_time[4] == "-" else raw_time
            time_item = QTableWidgetItem(short_time)
            time_item.setToolTip(str(ev.get("time_full") or raw_time))
            self.tbl_events.setItem(i, 1, time_item)
            src_txt = str(ev.get("source") or "")
            src_item = QTableWidgetItem(src_txt)
            src_item.setToolTip(src_txt)
            self.tbl_events.setItem(i, 2, src_item)
            id_item = QTableWidgetItem(str(ev.get("event_id") or ""))
            id_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.tbl_events.setItem(i, 3, id_item)

        target_row = 0
        if filtered and prev_key is not None:
            for idx, ev in enumerate(filtered):
                if self._event_key(ev) == prev_key:
                    target_row = idx
                    break
        if filtered:
            self.tbl_events.setCurrentCell(target_row, 0)
            self.tbl_events.selectRow(target_row)
        self.tbl_events.blockSignals(False)

        if filtered:
            self._render_inspector(filtered[target_row])
        else:
            self._selected_event = None
            self.btn_copy_event.setEnabled(False)
            if not self._all_events:
                self._show_empty_inspector("No critical or error events recorded in the last 48 hours.")
            else:
                self._show_empty_inspector("No events match the current filter or search query.")

    def _on_row_selected(self, row: int, _col: int, _prev_row: int, _prev_col: int) -> None:
        if 0 <= row < len(self._filtered_events):
            self._render_inspector(self._filtered_events[row])

    def _clear_inspector(self) -> None:
        self._inspector_bars.clear()
        self._inspector_scrollbars.clear()
        while self._insp_lay.count():
            it = self._insp_lay.takeAt(0)
            w = it.widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()

    def _show_empty_inspector(self, message: str) -> None:
        self._clear_inspector()
        lbl = QLabel(message)
        lbl.setObjectName("MutedText")
        lbl.setWordWrap(True)
        self._insp_lay.addWidget(lbl)
        self._insp_lay.addStretch(1)

    def _render_inspector(self, ev: dict[str, Any]) -> None:
        self._clear_inspector()
        self._selected_event = ev

        eid = ev.get("event_id", "N/A")
        src = str(ev.get("source") or "Unknown Source")
        level = str(ev.get("level") or "ERROR").upper()
        log_name = str(ev.get("log") or "System")
        time_full = str(ev.get("time_full") or ev.get("time") or "N/A")
        full_msg = str(ev.get("full_message") or ev.get("message") or "No message details available.")
        analysis = analyze_windows_event(ev)

        sev = "CRITICAL" if level in ("CRITICAL", "ERROR") else "WARNING"
        banner = InfoBar(
            sev,
            str(analysis.get("headline") or f"{src} (Event ID {eid})"),
            f"{level} · {log_name} Log · Source: {src} · Event ID: {eid} · {time_full}",
            self._palette,
        )
        self._inspector_bars.append(banner)
        self._insp_lay.addWidget(banner)

        # Plain-English analysis
        exp_card, exp_lay = make_card("Diagnosis & Recommended Steps", object_name="SubSurface")
        sum_lbl = QLabel(str(analysis.get("summary") or ""))
        sum_lbl.setObjectName("BodyText")
        sum_lbl.setWordWrap(True)
        sum_lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        exp_lay.addWidget(sum_lbl)

        causes = analysis.get("causes") or []
        if causes:
            c_hdr = QLabel("LIKELY CAUSES")
            c_hdr.setObjectName("KpiLabel")
            exp_lay.addWidget(c_hdr)
            for c_txt in causes:
                cl = QLabel(f"· {c_txt}")
                cl.setObjectName("MutedText")
                cl.setWordWrap(True)
                cl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
                exp_lay.addWidget(cl)

        actions = analysis.get("actions") or []
        if actions:
            a_hdr = QLabel("RECOMMENDED STEPS")
            a_hdr.setObjectName("KpiLabel")
            exp_lay.addWidget(a_hdr)
            for a_txt in actions:
                al = QLabel(f"· {a_txt}")
                al.setObjectName("AccentText")
                al.setWordWrap(True)
                al.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
                exp_lay.addWidget(al)
        self._insp_lay.addWidget(exp_card)

        # Parsed fields when present
        parsed = analysis.get("parsed_fields") or []
        if parsed:
            p_card, p_lay = make_card("Extracted Crash / Event Specifics", object_name="SubSurface")
            p_grid = QGridLayout()
            p_grid.setHorizontalSpacing(14)
            p_grid.setVerticalSpacing(5)
            for ri, (k_txt, v_txt) in enumerate(parsed):
                kl = QLabel(f"{k_txt}:")
                kl.setObjectName("MutedText")
                vl = QLabel(str(v_txt))
                vl.setObjectName("SubTitle")
                vl.setWordWrap(True)
                vl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
                p_grid.addWidget(kl, ri, 0, Qt.AlignmentFlag.AlignTop)
                p_grid.addWidget(vl, ri, 1, Qt.AlignmentFlag.AlignTop)
            p_grid.setColumnStretch(1, 1)
            p_lay.addLayout(p_grid)
            self._insp_lay.addWidget(p_card)

        # Event metadata
        meta_card, meta_lay = make_card("Windows Event Metadata", object_name="SubSurface")
        pid_val = int(ev.get("process_id") or 0)
        tid_val = int(ev.get("thread_id") or 0)
        pid_str = f"PID {pid_val} / TID {tid_val}" if pid_val > 0 else "N/A"
        rec_id = int(ev.get("record_id") or 0)
        meta_pairs = [
            ("Record ID", str(rec_id) if rec_id > 0 else "N/A"),
            ("Task Category", str(ev.get("task") or "None")),
            ("Opcode", str(ev.get("opcode") or "Info")),
            ("Process / Thread", pid_str),
            ("User Account", str(ev.get("user") or "N/A")),
            ("Computer", str(ev.get("machine") or "Local PC")),
        ]
        m_grid = QGridLayout()
        m_grid.setHorizontalSpacing(14)
        m_grid.setVerticalSpacing(5)
        for ri, (k_txt, v_txt) in enumerate(meta_pairs):
            kl = QLabel(f"{k_txt}:")
            kl.setObjectName("MutedText")
            vl = QLabel(v_txt)
            vl.setObjectName("SubTitle")
            vl.setWordWrap(True)
            vl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            m_grid.addWidget(kl, ri, 0, Qt.AlignmentFlag.AlignTop)
            m_grid.addWidget(vl, ri, 1, Qt.AlignmentFlag.AlignTop)
        m_grid.setColumnStretch(1, 1)
        meta_lay.addLayout(m_grid)
        self._insp_lay.addWidget(meta_card)

        # Raw Windows message
        raw_card, raw_lay = make_card("Raw Windows Message", object_name="SubSurface")
        raw_box = QPlainTextEdit()
        raw_box.setReadOnly(True)
        raw_box.setPlainText(full_msg)
        raw_box.setMinimumHeight(130)
        raw_box.setMaximumHeight(220)
        raw_lay.addWidget(raw_box)
        self._inspector_scrollbars.extend(
            attach_fluent_scrolling(raw_card, self._palette, respect_animations_fn=self._respect_animations_fn)
        )
        self._insp_lay.addWidget(raw_card)
        self._insp_lay.addStretch(1)

        # Build copy payload
        copy_lines = [
            f"Event: {analysis.get('headline', '')}",
            f"Time: {time_full} | Level: {level} | Log: {log_name} | Source: {src} | Event ID: {eid}",
        ]
        if rec_id > 0:
            copy_lines.append(f"Record ID: {rec_id}")
        if parsed:
            copy_lines.append("")
            for pk, pv in parsed:
                copy_lines.append(f"{pk}: {pv}")
        copy_lines.extend(["", "Full Message:", full_msg])
        self._copy_text = "\n".join(copy_lines)
        self.btn_copy_event.setEnabled(True)

    def _copy_details(self) -> None:
        if not self._copy_text:
            return
        cb = QApplication.clipboard()
        if cb is not None:
            cb.setText(self._copy_text)
        self.btn_copy_event.setText("Copied")
        self._copy_reset_timer.start()
