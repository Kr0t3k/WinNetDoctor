"""Report export (HTML/JSON), ticket clipboard copy, and log-folder opener controller."""

from __future__ import annotations

import datetime as dt
import logging
import os
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

from PySide6.QtCore import QObject, QTimer, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox, QPushButton, QWidget

from winnet.core import export_json, export_standalone_html
from winnet.paths import logs_dir

from .report_store import ReportStore

logger = logging.getLogger(__name__)


class ExportController(QObject):
    """Handles HTML/JSON export dialogs, clipboard summary copy feedback, and opening logs."""

    def __init__(
        self,
        parent_widget: QWidget,
        report_store: ReportStore,
        *,
        btn_copy_bar: QPushButton,
        btn_copy_overview: QPushButton,
        log_path: Path | None = None,
    ) -> None:
        super().__init__(parent_widget)
        self._parent_widget = parent_widget
        self._report_store = report_store
        self._btn_copy_bar = btn_copy_bar
        self._btn_copy_overview = btn_copy_overview
        self._log_path = log_path
        self._copy_reset_timer = QTimer(self)
        self._copy_reset_timer.setSingleShot(True)
        self._copy_reset_timer.setInterval(1600)
        self._copy_reset_timer.timeout.connect(self._reset_copy_labels)

    def copy_ticket_summary(self) -> None:
        disp = self._report_store.display_report()
        if disp is None:
            return
        cb = QApplication.clipboard()
        if cb is not None:
            cb.setText(str(disp.get("ticket_summary") or ""))
        self._btn_copy_bar.setText("Copied")
        self._btn_copy_overview.setText("Copied")
        self._copy_reset_timer.start()

    def _reset_copy_labels(self) -> None:
        self._btn_copy_bar.setText("Copy Summary")
        self._btn_copy_overview.setText("Copy")

    def export_html_report(self) -> None:
        self._save_export("HTML", "html", export_standalone_html)

    def export_json_report(self) -> None:
        self._save_export("JSON", "json", export_json)

    def _save_export(self, label: str, ext: str, serializer: Callable[[dict[str, Any]], str]) -> None:
        disp = self._report_store.display_report()
        if disp is None:
            return
        stamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
        path, _ = QFileDialog.getSaveFileName(
            self._parent_widget,
            f"Save {label} Diagnostic Report",
            f"winnet_report_{stamp}.{ext}",
            f"{label} Files (*.{ext})",
        )
        if path:
            try:
                Path(path).write_text(serializer(disp), encoding="utf-8")
                QMessageBox.information(
                    self._parent_widget, "Export Complete", f"Saved {label} report to:\n{path}"
                )
            except OSError as exc:
                logger.error("%s export failed: %s", label, exc)
                QMessageBox.critical(
                    self._parent_widget, "Export Error", f"Could not write {label} report:\n{exc}"
                )

    def open_logs_folder(self) -> None:
        folder = self._log_path.parent if self._log_path else logs_dir()
        try:
            folder.mkdir(parents=True, exist_ok=True)
            if sys.platform == "win32" and hasattr(os, "startfile"):
                os.startfile(str(folder))  # type: ignore[attr-defined]
            else:
                QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))
        except OSError as exc:
            logger.warning("Could not open logs folder %s: %s", folder, exc)
