"""Centralized diagnostic report store and instant Privacy Mode projection."""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import QObject, Signal

from winnet.core import DiagnosticReport, recalculate_triage, refresh_storage_and_triage, sanitize_report


class ReportStore(QObject):
    """Holds the raw diagnostic report, lazy sanitized projection, and Privacy Mode toggle state."""

    privacy_changed = Signal(bool)
    report_changed = Signal(dict)

    def __init__(self, *, privacy_active: bool = False, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._privacy_active: bool = bool(privacy_active)
        self._raw_report: dict[str, Any] | None = None
        self._sanitized_report: dict[str, Any] | None = None
        self._temp_mb_after_clean: float | None = None

    @property
    def privacy_active(self) -> bool:
        return self._privacy_active

    @property
    def raw_report(self) -> dict[str, Any] | None:
        return self._raw_report

    @property
    def temp_mb_after_clean(self) -> float | None:
        return self._temp_mb_after_clean

    def set_privacy_mode(self, enabled: bool) -> None:
        self._privacy_active = bool(enabled)
        self.privacy_changed.emit(self._privacy_active)
        disp = self.display_report()
        if disp is not None:
            self.report_changed.emit(disp)

    def toggle_privacy_mode(self) -> None:
        self.set_privacy_mode(not self._privacy_active)

    def display_report(self) -> dict[str, Any] | None:
        """Return the active display report, masked via sanitize_report() when Privacy Mode is ON."""
        if self._raw_report is None:
            return None
        if not self._privacy_active:
            return self._raw_report
        if self._sanitized_report is None:
            self._sanitized_report = sanitize_report(self._raw_report)
        return self._sanitized_report

    def current_report(self, *, raw: bool = False) -> dict[str, Any] | None:
        """Return either the raw or active display diagnostic report."""
        return self._raw_report if raw else self.display_report()

    def typed_report(self, *, raw: bool = False) -> DiagnosticReport | None:
        """Return the current report as an immutable DiagnosticReport dataclass."""
        rep = self.current_report(raw=raw)
        return DiagnosticReport.from_dict(rep) if rep is not None else None

    def extra_privacy_tokens(self) -> tuple[str, ...]:
        """Collect report-derived sensitive tokens (hostname, IPs, SSID) for console scrubbing."""
        if self._raw_report is None:
            return ()
        tokens: list[str] = []
        sys_i = self._raw_report.get("system") or {}
        net = self._raw_report.get("network") or {}
        wifi = net.get("wifi") or {}
        isp = net.get("isp_info") or {}
        for val in (
            sys_i.get("hostname"),
            net.get("local_ip"),
            net.get("gateway"),
            net.get("gateway_display"),
            isp.get("public_ip"),
            wifi.get("ssid"),
        ):
            s = str(val or "").strip()
            if s and s not in ("N/A", "Unknown"):
                tokens.append(s)
        return tuple(tokens)

    def set_report(self, report: DiagnosticReport | dict[str, Any]) -> dict[str, Any]:
        """Store a freshly collected or loaded diagnostic report and emit report_changed."""
        if isinstance(report, DiagnosticReport):
            report = report.to_dict()
        if self._temp_mb_after_clean is not None:
            cur_tmb = float((report.get("system") or {}).get("temp_size_mb") or 0.0)
            if cur_tmb <= self._temp_mb_after_clean + 150.0:
                refresh_storage_and_triage(report, temp_just_cleaned=True, temp_size_mb=cur_tmb)
        self._raw_report = report
        self._sanitized_report = None
        disp = self.display_report()
        assert disp is not None
        self.report_changed.emit(disp)
        return disp

    def merge_speedtest(self, spd: dict[str, Any]) -> dict[str, Any] | None:
        """Attach speed test results to the active report, recalculate triage, and return display view."""
        if self._raw_report is None:
            return None
        self._raw_report["speed_test"] = spd
        recalculate_triage(self._raw_report)
        self._sanitized_report = None
        return self.display_report()

    def merge_processes(self, key: str, plist: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Update top_ram / top_cpu in the active report and return the privacy-respecting display list."""
        if self._raw_report is not None:
            self._raw_report.setdefault("processes_events", {})[key] = plist
            self._sanitized_report = None
            disp = self.display_report()
            return list((disp or {}).get("processes_events", {}).get(key) or plist)
        if self._privacy_active:
            return list(
                sanitize_report({"processes_events": {key: plist}}).get("processes_events", {}).get(key) or []
            )
        return list(plist)

    def mark_temp_cleaned(self, remaining_temp_mb: float | None) -> dict[str, Any] | None:
        """Recalculate storage/triage after a successful clear_temp fix."""
        if self._raw_report is None:
            return None
        refresh_storage_and_triage(
            self._raw_report,
            temp_just_cleaned=True,
            temp_size_mb=remaining_temp_mb,
        )
        self._temp_mb_after_clean = float((self._raw_report.get("system") or {}).get("temp_size_mb") or 0.0)
        self._sanitized_report = None
        disp = self.display_report()
        if disp is not None:
            self.report_changed.emit(disp)
        return disp
