"""Fixes page: Filterable Fluent remediation cards, recommendations, elevation helper, and session console."""

from __future__ import annotations

import datetime as dt
import itertools
from collections.abc import Mapping, Sequence
from typing import Any

from PySide6.QtCore import QSize, Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from winnet.core import sanitize_text
from winnet.ui.icons import svg_icon, svg_pixmap
from winnet.ui.theme import ThemePalette
from winnet.ui.widgets import BadgeLabel, make_card, repolish, wrap_scroll

_UNSET: Any = object()
_CONSOLE_SEPARATOR = "─" * 56
_DEFAULT_CONSOLE_PLACEHOLDER = "Ready. Select any remediation action above to view live output."


def _impact_badge_spec(impact: str) -> tuple[str, str]:
    """Map a fix impact identifier to its human label and BadgeLabel variant."""
    mapping = {
        "none": ("No interruption", "ok"),
        "brief_disconnect": ("Brief ~3s disconnect", "warning"),
        "brief_shell_restart": ("~2s desktop restart", "warning"),
        "reboot_required": ("Reboot required", "danger"),
    }
    return mapping.get((impact or "none").strip().lower(), ("No interruption", "ok"))


def _format_temp_note(temp_mb: float | None) -> str:
    """Format the live %TEMP% size note for the clear_temp card."""
    if temp_mb is None or temp_mb < 1.0:
        return ""
    if temp_mb >= 1024.0:
        return f"Estimated %TEMP% size: ~{temp_mb / 1024.0:.2f} GB ({temp_mb:.0f} MB)"
    return f"Estimated %TEMP% size: ~{temp_mb:.0f} MB"


class FixesPage(QWidget):
    """Safe one-click remediations grid with category filters, recommendations, and session console."""

    fix_triggered = Signal(str, str)  # (action_id, impact)
    elevate_requested = Signal()

    def __init__(
        self,
        palette: ThemePalette,
        fixes: Sequence[Mapping[str, Any]],
        is_admin: bool,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._palette = palette
        self._is_admin = is_admin
        self._active_category: str = "all"
        self._recommended_order: list[str] = []
        self._recommended_ids: set[str] = set()
        self._temp_size_mb: float | None = None

        self._fix_order: list[str] = []
        self._fix_meta: dict[str, dict[str, Any]] = {}
        self._fix_cards: dict[str, QFrame] = {}
        self._fix_buttons: dict[str, QPushButton] = {}
        self._fix_rec_badges: dict[str, BadgeLabel] = {}
        self._fix_status_badges: dict[str, BadgeLabel] = {}
        self._fix_cmd_labels: dict[str, QLabel] = {}
        self._visible_fids: list[str] = []
        self._lbl_temp_note: QLabel | None = None

        self._privacy_mode = False
        self._extra_privacy_tokens: tuple[str, ...] = ()
        self._raw_log_entries: list[str] = []
        self._empty_console_msg: str = _DEFAULT_CONSOLE_PLACEHOLDER

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        self._content = QWidget()
        lay = QVBoxLayout(self._content)
        lay.setContentsMargins(24, 18, 24, 24)
        lay.setSpacing(16)

        # ---- Header Note & Privilege Banner ----
        hdr_card, hdr_lay = make_card()
        hdr_row = QHBoxLayout()
        hdr_row.setSpacing(12)

        self._shield_lbl = QLabel()
        self._shield_lbl.setFixedSize(22, 22)
        hdr_row.addWidget(self._shield_lbl, 0, Qt.AlignmentFlag.AlignTop)

        txt_col = QVBoxLayout()
        txt_col.setSpacing(2)
        title = QLabel("Safe, Non-Destructive Remediations")
        title.setObjectName("CardTitle")
        title.setWordWrap(True)
        desc = QLabel(
            "All actions below use standard Windows maintenance utilities and never modify personal files or registry hives."
        )
        desc.setObjectName("MutedText")
        desc.setWordWrap(True)
        txt_col.addWidget(title)
        txt_col.addWidget(desc)
        hdr_row.addLayout(txt_col, 1)

        self.badge_priv = BadgeLabel(
            "Administrator" if is_admin else "Standard user",
            variant="ok" if is_admin else "neutral",
        )
        hdr_row.addWidget(self.badge_priv, 0, Qt.AlignmentFlag.AlignVCenter)

        self.btn_elevate: QPushButton | None = None
        if not is_admin:
            self.btn_elevate = QPushButton("Restart as Administrator")
            self.btn_elevate.setObjectName("SecondaryBtn")
            self.btn_elevate.setCursor(Qt.CursorShape.PointingHandCursor)
            self.btn_elevate.setIconSize(QSize(14, 14))
            self.btn_elevate.setToolTip("Relaunch WinNet Doctor with Windows UAC elevation")
            self.btn_elevate.clicked.connect(self.elevate_requested.emit)
            hdr_row.addWidget(self.btn_elevate, 0, Qt.AlignmentFlag.AlignVCenter)

        hdr_lay.addLayout(hdr_row)
        lay.addWidget(hdr_card)

        # ---- Category Filter Bar ----
        filter_row = QHBoxLayout()
        filter_row.setSpacing(8)

        self.btn_filter_all = self._make_filter_chip("All (0)", "all", active=True)
        self.btn_filter_recommended = self._make_filter_chip("Recommended (0)", "recommended", active=False)
        self.btn_filter_network = self._make_filter_chip("Network (0)", "network", active=False)
        self.btn_filter_system = self._make_filter_chip("System (0)", "system", active=False)
        self._filter_buttons: dict[str, QPushButton] = {
            "all": self.btn_filter_all,
            "recommended": self.btn_filter_recommended,
            "network": self.btn_filter_network,
            "system": self.btn_filter_system,
        }
        for chip in self._filter_buttons.values():
            filter_row.addWidget(chip)

        filter_row.addStretch(1)
        self.lbl_filter_count = QLabel("Showing 0 actions")
        self.lbl_filter_count.setObjectName("CaptionText")
        filter_row.addWidget(self.lbl_filter_count)
        lay.addLayout(filter_row)

        # ---- Dynamic 2-Column Grid of Fix Cards ----
        self._cards_grid = QGridLayout()
        self._cards_grid.setSpacing(12)
        self._cards_grid.setColumnStretch(0, 1)
        self._cards_grid.setColumnStretch(1, 1)

        self._empty_filter_card, empty_lay = make_card(object_name="SubSurface")
        self._empty_filter_card.setParent(self._content)
        self._lbl_empty_filter = QLabel(
            "No specific fixes are currently recommended. Run a diagnostic scan or browse All actions."
        )
        self._lbl_empty_filter.setObjectName("MutedText")
        self._lbl_empty_filter.setWordWrap(True)
        self._lbl_empty_filter.setAlignment(Qt.AlignmentFlag.AlignCenter)
        empty_lay.addWidget(self._lbl_empty_filter)
        self._empty_filter_card.setVisible(False)

        for idx, raw_fx in enumerate(fixes):
            fx = dict(raw_fx)
            fid = str(fx.get("id") or f"fix_{idx}")
            self._fix_order.append(fid)
            self._fix_meta[fid] = fx
            card = self._build_fix_card(fid, fx)
            self._fix_cards[fid] = card

        lay.addLayout(self._cards_grid)

        # ---- Session History Console Output Card ----
        con_card, con_lay = make_card()
        con_hdr = QHBoxLayout()
        con_hdr.setSpacing(8)
        self._term_lbl = QLabel()
        self._term_lbl.setFixedSize(18, 18)
        con_hdr.addWidget(self._term_lbl)
        con_title = QLabel("Remediation Output Console")
        con_title.setObjectName("CardTitle")
        con_hdr.addWidget(con_title)
        con_hdr.addStretch(1)

        self.btn_copy_console = QPushButton("Copy Output")
        self.btn_copy_console.setObjectName("GhostBtn")
        self.btn_copy_console.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_copy_console.setIconSize(QSize(14, 14))
        self.btn_copy_console.setAccessibleName("Copy remediation console output")
        self.btn_copy_console.clicked.connect(self._copy_console)
        con_hdr.addWidget(self.btn_copy_console)

        self.btn_clear_console = QPushButton("Clear")
        self.btn_clear_console.setObjectName("GhostBtn")
        self.btn_clear_console.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_clear_console.setIconSize(QSize(14, 14))
        self.btn_clear_console.setAccessibleName("Clear remediation console output")
        self.btn_clear_console.clicked.connect(self.clear_console)
        con_hdr.addWidget(self.btn_clear_console)
        con_lay.addLayout(con_hdr)

        self.txt_console = QPlainTextEdit(_DEFAULT_CONSOLE_PLACEHOLDER)
        self.txt_console.setObjectName("ConsoleBox")
        self.txt_console.setReadOnly(True)
        self.txt_console.setMinimumHeight(210)
        self.txt_console.setAccessibleName("Remediation output session console")
        con_lay.addWidget(self.txt_console)
        lay.addWidget(con_card)
        lay.addStretch(1)

        self._scroll_area = wrap_scroll(self._content)
        outer.addWidget(self._scroll_area)

        self._copy_reset_timer = QTimer(self)
        self._copy_reset_timer.setSingleShot(True)
        self._copy_reset_timer.setInterval(1500)
        self._copy_reset_timer.timeout.connect(lambda: self.btn_copy_console.setText("Copy Output"))

        self._update_filter_chip_counts()
        self._rebuild_cards_grid()
        self.apply_theme(palette)

    # ------------------------------------------------------------------
    # Card & Filter Construction
    # ------------------------------------------------------------------

    def _make_filter_chip(self, label: str, key: str, *, active: bool) -> QPushButton:
        btn = QPushButton(label)
        btn.setObjectName("FilterChip")
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.setProperty("active", active)
        btn.setAccessibleName(f"Filter fixes: {key}")
        btn.clicked.connect(lambda _=False, k=key: self.set_category_filter(k))
        return btn

    def _build_fix_card(self, fid: str, fx: dict[str, Any]) -> QFrame:
        ftitle = str(fx.get("title") or fid)
        fdesc = str(fx.get("description") or "")
        cmd_preview = str(fx.get("command_preview") or "").strip()
        impact = str(fx.get("impact") or "none")
        req_admin = bool(fx.get("requires_admin"))

        card, c_lay = make_card()
        card.setParent(self._content)
        c_lay.setSpacing(8)

        # Title + dynamic Recommended badge
        top_row = QHBoxLayout()
        top_row.setSpacing(8)
        tl = QLabel(ftitle)
        tl.setObjectName("CardTitle")
        tl.setWordWrap(True)
        top_row.addWidget(tl, 1)

        rec_badge = BadgeLabel("Recommended", variant="accent")
        rec_badge.setVisible(False)
        top_row.addWidget(rec_badge, 0, Qt.AlignmentFlag.AlignTop)
        self._fix_rec_badges[fid] = rec_badge
        c_lay.addLayout(top_row)

        # Description
        dl = QLabel(fdesc)
        dl.setObjectName("BodyText")
        dl.setWordWrap(True)
        c_lay.addWidget(dl)

        # Optional live %TEMP% size note for clear_temp
        if fid == "clear_temp":
            temp_note = QLabel("")
            temp_note.setObjectName("CaptionText")
            temp_note.setWordWrap(True)
            temp_note.setVisible(False)
            c_lay.addWidget(temp_note)
            self._lbl_temp_note = temp_note

        # Command preview strip
        if cmd_preview:
            cmd_strip = QFrame()
            cmd_strip.setObjectName("SubSurface")
            cmd_lay = QHBoxLayout(cmd_strip)
            cmd_lay.setContentsMargins(10, 5, 10, 5)
            cmd_lay.setSpacing(6)
            cmd_lbl = QLabel(f"$ {cmd_preview}")
            cmd_lbl.setObjectName("MonoLabel")
            cmd_lbl.setWordWrap(True)
            cmd_lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            cmd_lay.addWidget(cmd_lbl, 1)
            c_lay.addWidget(cmd_strip)
            self._fix_cmd_labels[fid] = cmd_lbl

        # Badges row: Impact + Privilege (capped at 2 badges for symmetrical 50/50 columns at 940px)
        badges_row = QHBoxLayout()
        badges_row.setSpacing(6)
        imp_text, imp_variant = _impact_badge_spec(impact)
        badges_row.addWidget(BadgeLabel(imp_text, variant=imp_variant))
        if req_admin:
            badges_row.addWidget(BadgeLabel("Requires Admin", variant="info"))
        badges_row.addStretch(1)
        c_lay.addLayout(badges_row)

        c_lay.addStretch(1)

        # Run button row + Last-run status badge
        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)
        btn = QPushButton("Run")
        btn.setObjectName("SoftAccentBtn")
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.setIconSize(QSize(14, 14))
        btn.setAccessibleName(f"Run {ftitle}")
        btn.clicked.connect(lambda _=False, a=fid, imp=impact: self.fix_triggered.emit(a, imp))
        btn_row.addWidget(btn)
        status_badge = BadgeLabel("", variant="neutral")
        status_badge.setVisible(False)
        btn_row.addWidget(status_badge, 0, Qt.AlignmentFlag.AlignVCenter)
        self._fix_status_badges[fid] = status_badge
        btn_row.addStretch(1)
        c_lay.addLayout(btn_row)

        self._fix_buttons[fid] = btn
        return card

    def _fix_category(self, fid: str) -> str:
        raw = str(self._fix_meta.get(fid, {}).get("category") or "system").strip().lower()
        return raw if raw in ("network", "system") else "system"

    def _update_filter_chip_counts(self) -> None:
        total = len(self._fix_order)
        rec_n = sum(1 for fid in self._fix_order if fid in self._recommended_ids)
        net_n = sum(1 for fid in self._fix_order if self._fix_category(fid) == "network")
        sys_n = sum(1 for fid in self._fix_order if self._fix_category(fid) == "system")
        self.btn_filter_all.setText(f"All ({total})")
        self.btn_filter_recommended.setText(f"Recommended ({rec_n})")
        self.btn_filter_network.setText(f"Network ({net_n})")
        self.btn_filter_system.setText(f"System ({sys_n})")

    def _rebuild_cards_grid(self) -> None:
        while self._cards_grid.count():
            self._cards_grid.takeAt(0)

        rec_rank = {fid: idx for idx, fid in enumerate(self._recommended_order)}
        orig_rank = {fid: idx for idx, fid in enumerate(self._fix_order)}

        if self._active_category == "recommended":
            selected = [fid for fid in self._recommended_order if fid in self._fix_cards]
        elif self._active_category in ("network", "system"):
            selected = [fid for fid in self._fix_order if self._fix_category(fid) == self._active_category]
            selected.sort(key=lambda fid: (0 if fid in self._recommended_ids else 1, rec_rank.get(fid, 10_000), orig_rank[fid]))
        else:
            selected = list(self._fix_order)
            selected.sort(key=lambda fid: (0 if fid in self._recommended_ids else 1, rec_rank.get(fid, 10_000), orig_rank[fid]))

        self._visible_fids = selected
        visible_set = set(selected)

        if selected:
            self._empty_filter_card.setVisible(False)
            for idx, fid in enumerate(selected):
                card = self._fix_cards[fid]
                self._cards_grid.addWidget(card, idx // 2, idx % 2)
                card.setVisible(True)
        else:
            if self._active_category == "recommended":
                self._lbl_empty_filter.setText(
                    "No specific fixes are currently recommended. Run a diagnostic scan or switch to All."
                )
            else:
                self._lbl_empty_filter.setText("No remediation actions match the selected filter.")
            self._cards_grid.addWidget(self._empty_filter_card, 0, 0, 1, 2)
            self._empty_filter_card.setVisible(True)

        for fid, card in self._fix_cards.items():
            if fid not in visible_set:
                card.setVisible(False)

        count = len(selected)
        self.lbl_filter_count.setText(f"Showing {count} action" if count == 1 else f"Showing {count} actions")
        self._sync_tab_order(selected)

    def _sync_tab_order(self, visible_fids: list[str]) -> None:
        """Keep keyboard Tab navigation aligned with the visual grid order after filtering/reordering."""
        chain: list[QWidget] = [
            self.btn_filter_all,
            self.btn_filter_recommended,
            self.btn_filter_network,
            self.btn_filter_system,
        ]
        for fid in visible_fids:
            btn = self._fix_buttons.get(fid)
            if btn is not None:
                chain.append(btn)
        chain.extend([self.btn_copy_console, self.btn_clear_console])
        for first, second in itertools.pairwise(chain):
            QWidget.setTabOrder(first, second)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def apply_theme(self, palette: ThemePalette) -> None:
        self._palette = palette
        self._shield_lbl.setPixmap(
            svg_pixmap("shield_check" if self._is_admin else "shield", palette.accent_text, size=20)
        )
        self._term_lbl.setPixmap(svg_pixmap("terminal", palette.text_muted, size=16))
        if self.btn_elevate is not None:
            self.btn_elevate.setIcon(svg_icon("lock", palette.text_primary, size=14))
        play_ico = svg_icon("play", palette.accent_text, size=13)
        for btn in self._fix_buttons.values():
            btn.setIcon(play_ico)
        self.btn_copy_console.setIcon(svg_icon("copy", palette.text_secondary, size=13))
        self.btn_clear_console.setIcon(svg_icon("trash", palette.text_secondary, size=13))

    @property
    def scroll_area(self) -> Any:
        return self._scroll_area

    @property
    def active_filter(self) -> str:
        return self._active_category

    @property
    def fix_cards(self) -> dict[str, QFrame]:
        return dict(self._fix_cards)

    @property
    def command_preview_labels(self) -> dict[str, QLabel]:
        return dict(self._fix_cmd_labels)

    @property
    def empty_filter_card(self) -> QFrame:
        return self._empty_filter_card

    @property
    def temp_note_label(self) -> QLabel | None:
        return self._lbl_temp_note

    @property
    def console_entry_count(self) -> int:
        return len(self._raw_log_entries)

    def fix_card(self, action_id: str) -> QFrame:
        return self._fix_cards[action_id]

    def fix_button(self, action_id: str) -> QPushButton:
        return self._fix_buttons[action_id]

    def recommended_badge(self, action_id: str) -> BadgeLabel:
        return self._fix_rec_badges[action_id]

    def status_badge(self, action_id: str) -> BadgeLabel:
        return self._fix_status_badges[action_id]

    def visible_fix_ids(self) -> list[str]:
        """Return the currently displayed fix IDs in grid order."""
        return list(self._visible_fids)

    def get_fix_impact(self, action_id: str) -> str:
        """Return the registered impact string for `action_id`, defaulting to 'none'."""
        return str(self._fix_meta.get(action_id, {}).get("impact") or "none")

    def set_category_filter(self, category: str) -> None:
        norm = (category or "all").strip().lower()
        if norm not in self._filter_buttons:
            norm = "all"
        self._active_category = norm
        for key, btn in self._filter_buttons.items():
            btn.setProperty("active", key == norm)
            repolish(btn)
        self._rebuild_cards_grid()

    def set_recommendations(
        self,
        recommended_ids: Sequence[str] | None,
        temp_size_mb: Any = _UNSET,
        *,
        temp_mb: Any = _UNSET,
    ) -> None:
        """Highlight scan-recommended fixes, reorder cards, and optionally update %TEMP% size note."""
        seen: set[str] = set()
        ordered: list[str] = []
        for raw_id in recommended_ids or ():
            fid = str(raw_id)
            if fid in self._fix_meta and fid not in seen:
                seen.add(fid)
                ordered.append(fid)

        self._recommended_order = ordered
        self._recommended_ids = seen

        for fid, badge in self._fix_rec_badges.items():
            badge.setVisible(fid in seen)

        resolved_temp = temp_mb if temp_mb is not _UNSET else temp_size_mb
        if resolved_temp is not _UNSET:
            self.set_temp_size_mb(float(resolved_temp) if isinstance(resolved_temp, (int, float)) else None)

        self._update_filter_chip_counts()
        self._rebuild_cards_grid()

    def set_temp_size_mb(self, temp_size_mb: float | None) -> None:
        """Update the live %TEMP% size caption on the clear_temp card."""
        self._temp_size_mb = float(temp_size_mb) if isinstance(temp_size_mb, (int, float)) else None
        if self._lbl_temp_note is None:
            return
        note = _format_temp_note(self._temp_size_mb)
        self._lbl_temp_note.setText(note)
        self._lbl_temp_note.setVisible(bool(note))

    def record_fix_result(
        self,
        action_id: str,
        *,
        ok: bool,
        needs_admin: bool = False,
        duration_s: float | None = None,
    ) -> None:
        """Update the per-card last-run status badge for `action_id`."""
        badge = self._fix_status_badges.get(action_id)
        if badge is None:
            return
        if needs_admin:
            badge.setText("Admin needed")
            badge.set_variant("warning")
        elif ok:
            if isinstance(duration_s, (int, float)):
                badge.setText(f"OK · {float(duration_s):.1f}s")
            else:
                badge.setText("OK")
            badge.set_variant("ok")
        else:
            badge.setText("Failed")
            badge.set_variant("danger")
        badge.setVisible(True)

    def set_running(self, running: bool, action_id: str = "") -> None:
        for fid, btn in self._fix_buttons.items():
            btn.setEnabled(not running)
            if running and fid == action_id:
                btn.setText("Running...")
            else:
                btn.setText("Run")

    def get_fix_requires_admin(self, action_id: str) -> bool:
        return bool(self._fix_meta.get(action_id, {}).get("requires_admin"))

    def focus_fix(self, action_id: str) -> None:
        btn = self._fix_buttons.get(action_id)
        if btn is None:
            return
        if action_id not in self._visible_fids:
            self.set_category_filter("all")
        if self._content.layout() is not None:
            self._content.layout().activate()
        self._content.adjustSize()

        def _scroll_and_focus() -> None:
            card = self._fix_cards.get(action_id)
            if card is not None:
                self._scroll_area.ensureWidgetVisible(card, 16, 24)
            btn.setFocus()

        _scroll_and_focus()
        QTimer.singleShot(0, self, _scroll_and_focus)

    def set_privacy_mode(self, enabled: bool, extra_tokens: Sequence[str] = ()) -> None:
        self._privacy_mode = bool(enabled)
        self._extra_privacy_tokens = tuple(t for t in extra_tokens if t)
        self._render_console()

    # ------------------------------------------------------------------
    # Session History Console
    # ------------------------------------------------------------------

    @staticmethod
    def _timestamp() -> str:
        return dt.datetime.now().strftime("%H:%M:%S")

    def log_fix_started(self, action_id: str, title: str | None = None) -> None:
        """Append a timestamped 'Running' line to the session console."""
        display_title = title or str(self._fix_meta.get(action_id, {}).get("title") or action_id)
        self.append_console_entry(f"[{self._timestamp()}] Running: {display_title}...")

    def log_fix_result(self, res: Mapping[str, Any]) -> None:
        """Append a timestamped result block with status tag, duration, and output."""
        if res.get("needs_admin"):
            tag = "[ADMIN REQUIRED]"
        elif res.get("ok"):
            tag = "[OK]"
        else:
            tag = "[FAILED]"
        title = str(res.get("title") or res.get("action_id") or "Fix")
        raw_dur = res.get("duration_s")
        dur_suffix = f" ({float(raw_dur):.1f}s)" if isinstance(raw_dur, (int, float)) else ""
        lines = [f"[{self._timestamp()}] {tag} {title}{dur_suffix}"]
        out = str(res.get("output") or "").strip()
        if out:
            lines.append(out)
        lines.append(_CONSOLE_SEPARATOR)
        self.append_console_entry("\n".join(lines))

    def append_console_entry(self, entry: str) -> None:
        """Append a raw log entry to session history (capped at 100 entries) and re-render."""
        if not entry:
            return
        self._raw_log_entries.append(entry)
        if len(self._raw_log_entries) > 100:
            self._raw_log_entries = self._raw_log_entries[-100:]
        self._render_console(scroll_to_bottom=True)

    def set_console_text(self, text: str) -> None:
        """Replace the console contents with `text` (scrubbed under Privacy Mode)."""
        if text:
            self._raw_log_entries = [text]
        else:
            self._raw_log_entries = []
            self._empty_console_msg = ""
        self._render_console(scroll_to_bottom=bool(text))

    def clear_console(self) -> None:
        """Clear all session console history."""
        self._raw_log_entries.clear()
        self._empty_console_msg = "Console cleared."
        self._render_console(scroll_to_bottom=False)

    def _render_console(self, *, scroll_to_bottom: bool = False) -> None:
        sb = self.txt_console.verticalScrollBar()
        prev_val = sb.value() if sb is not None else 0
        was_at_bottom = sb is not None and (sb.maximum() == 0 or prev_val >= sb.maximum() - 4)

        raw_text = "\n".join(self._raw_log_entries) if self._raw_log_entries else self._empty_console_msg
        if self._privacy_mode and raw_text:
            rendered = sanitize_text(raw_text, extra_tokens=self._extra_privacy_tokens)
        else:
            rendered = raw_text
        self.txt_console.setPlainText(rendered)
        if sb is not None:
            if scroll_to_bottom or was_at_bottom:
                sb.setValue(sb.maximum())
            else:
                sb.setValue(min(prev_val, sb.maximum()))

    def _copy_console(self) -> None:
        cb = QApplication.clipboard()
        if cb is not None:
            cb.setText(self.txt_console.toPlainText())
        self.btn_copy_console.setText("Copied")
        self._copy_reset_timer.start()
