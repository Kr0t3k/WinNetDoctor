"""Application bootstrap: logging setup, Windows AppUserModelID, QApplication, and safe exit."""

from __future__ import annotations

import ctypes
import logging
import os
import sys

from PySide6.QtWidgets import QApplication

from winnet.logging_setup import configure_logging
from winnet.ui.main_window import WinNetDoctorWindow
from winnet.version import APP_NAME, APP_USER_MODEL_ID, __version__

logger = logging.getLogger(__name__)


def _set_windows_app_id() -> None:
    if sys.platform != "win32":
        return
    try:
        import ctypes.wintypes as wt

        shell32 = ctypes.WinDLL("shell32")
        set_app_id = shell32.SetCurrentProcessExplicitAppUserModelID
        set_app_id.argtypes = [wt.LPCWSTR]
        set_app_id.restype = ctypes.c_long
        set_app_id(APP_USER_MODEL_ID)
    except (OSError, AttributeError, ctypes.ArgumentError, ValueError) as exc:
        logger.debug("SetCurrentProcessExplicitAppUserModelID unavailable: %s", exc)


def main(argv: list[str] | None = None) -> int:
    """Launch the WinNet Doctor desktop UI and return the process exit code."""
    log_path = configure_logging()
    _set_windows_app_id()
    logger.info("Starting %s %s", APP_NAME, __version__)

    app = QApplication(sys.argv if argv is None else argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(__version__)

    window = WinNetDoctorWindow(log_path=log_path)
    window.show()
    rc = app.exec()

    if window._need_clean_os_exit:
        logger.info("Workers still blocked in Win32/socket calls at exit; terminating cleanly via os._exit(%d)", rc)
        for stream in (sys.stdout, sys.stderr):
            if stream is not None:
                try:
                    stream.flush()
                except OSError:
                    logger.debug("Stream flush failed during exit")
        logging.shutdown()
        os._exit(rc)
    return rc
