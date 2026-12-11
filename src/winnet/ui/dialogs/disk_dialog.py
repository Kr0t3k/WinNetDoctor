"""Plain-English Physical Disk S.M.A.R.T. health explanation dialog."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from winnet.ui.theme import ThemePalette, apply_windows_titlebar_theme, build_qss
from winnet.ui.widgets import InfoBar, attach_fluent_scrolling, make_card, wrap_scroll


class DiskHealthDialog(QDialog):
    """Fluent modal explaining in plain English why a physical disk is Healthy, Warning, or Unhealthy."""

    def __init__(
        self,
        pd: dict[str, Any],
        palette: ThemePalette,
        respect_animations_fn: Callable[[], bool],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        dname = str(pd.get("name") or "Physical Disk")
        health = str(pd.get("health") or "Unknown")
        self.setWindowTitle(f"Physical Disk Health — {dname}")
        self.setMinimumSize(640, 460)
        self.resize(720, 540)
        self.setStyleSheet(build_qss(palette))

        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 18, 20, 16)
        lay.setSpacing(14)

        h_low = health.lower()
        if h_low == "healthy":
            sev = "OK"
            verdict = "Healthy — Drive passed Windows health checks"
        elif h_low == "warning":
            sev = "WARNING"
            verdict = f"{health} — Attention recommended"
        else:
            sev = "CRITICAL"
            verdict = f"{health} — Immediate backup advised"

        bus = str(pd.get("bus_type") or "")
        media = str(pd.get("media") or "Disk")
        bus_m = f"{bus} {media}".strip() if bus and bus.lower() != "unknown" else media
        sub = f"{dname} · {bus_m} · {pd.get('size_gb', 0)} GB · Firmware: {pd.get('firmware', 'N/A')}"
        lay.addWidget(InfoBar(sev, verdict, sub, palette))

        sc_inner = QWidget()
        sc_lay = QVBoxLayout(sc_inner)
        sc_lay.setContentsMargins(0, 0, 4, 0)
        sc_lay.setSpacing(12)

        sec_lbl = QLabel("Health Breakdown")
        sec_lbl.setObjectName("CardTitle")
        sc_lay.addWidget(sec_lbl)

        reasons = pd.get("health_reasons") or []
        if reasons:
            for r in reasons:
                r_state = str(r.get("state") or "INFO").upper()
                r_title = str(r.get("title") or "Health Check")
                r_detail = str(r.get("detail") or "")
                sc_lay.addWidget(InfoBar(r_state, r_title, r_detail, palette))
        else:
            empty = QLabel("No detailed S.M.A.R.T. reason items were returned by Windows Storage Management.")
            empty.setObjectName("MutedText")
            empty.setWordWrap(True)
            sc_lay.addWidget(empty)

        spec_card, spec_lay = make_card("Drive Hardware Specifications")
        spec_grid = QGridLayout()
        spec_grid.setHorizontalSpacing(18)
        spec_grid.setVerticalSpacing(7)
        spindle = int(pd.get("spindle_rpm") or 0)
        specs = [
            ("Model / Friendly Name", dname),
            ("Media Type", media),
            ("Bus / Interface", bus or "N/A"),
            ("Capacity", f"{pd.get('size_gb', 0)} GB"),
            ("Health Status", health),
            ("Operational Status", str(pd.get("operational_status") or "N/A")),
            ("Firmware Version", str(pd.get("firmware") or "N/A")),
            ("Partitions", str(pd.get("partitions") or "N/A")),
            ("Serial Number", str(pd.get("serial") or "N/A")),
            ("Spindle Speed", "Solid-State (0 RPM)" if spindle == 0 else f"{spindle} RPM"),
        ]
        for idx_s, (k_txt, v_txt) in enumerate(specs):
            ri = idx_s // 2
            ci = (idx_s % 2) * 2
            kl = QLabel(f"{k_txt}:")
            kl.setObjectName("MutedText")
            vl = QLabel(v_txt)
            vl.setObjectName("SubTitle")
            vl.setWordWrap(True)
            vl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            spec_grid.addWidget(kl, ri, ci, Qt.AlignmentFlag.AlignTop)
            spec_grid.addWidget(vl, ri, ci + 1, Qt.AlignmentFlag.AlignTop)
        spec_grid.setColumnStretch(1, 1)
        spec_grid.setColumnStretch(3, 1)
        spec_lay.addLayout(spec_grid)
        sc_lay.addWidget(spec_card)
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
