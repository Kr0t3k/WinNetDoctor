"""Verified installer for the official Microsoft WHQL-signed PawnIO kernel driver.

WinNet Doctor ships with signed LGPL-2.1 PawnIO hardware modules (IntelMSR.bin and
AMDFamily17.bin) and uses this installer to fetch and install the unmodified official
PawnIO_setup.exe release with strict SHA-256 verification and explicit UAC elevation.
"""

from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import hashlib
import logging
import os
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from ..paths import resource_path
from ..version import USER_AGENT
from .fixes import is_user_admin

logger = logging.getLogger(__name__)

PAWNIO_VERSION = "2.2.0"
PAWNIO_URL = f"https://github.com/namazso/PawnIO.Setup/releases/download/{PAWNIO_VERSION}/PawnIO_setup.exe"
PAWNIO_SHA256 = "1f519a22e47187f70a1379a48ca604981c4fcf694f4e65b734aaa74a9fba3032"
_PAWNIO_MAX_BYTES = 12 * 1024 * 1024
_ERROR_SUCCESS_REBOOT_REQUIRED = 3010
_ERROR_CANCELLED = 1223
_SEE_MASK_NOCLOSEPROCESS = 0x00000040
_WAIT_OBJECT_0 = 0x00000000


class _SHELLEXECUTEINFOW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wt.DWORD),
        ("fMask", wt.ULONG),
        ("hwnd", wt.HWND),
        ("lpVerb", wt.LPCWSTR),
        ("lpFile", wt.LPCWSTR),
        ("lpParameters", wt.LPCWSTR),
        ("lpDirectory", wt.LPCWSTR),
        ("nShow", ctypes.c_int),
        ("hInstApp", wt.HINSTANCE),
        ("lpIDList", ctypes.c_void_p),
        ("lpClass", wt.LPCWSTR),
        ("hkeyClass", wt.HKEY),
        ("dwHotKey", wt.DWORD),
        ("hIconOrMonitor", wt.HANDLE),
        ("hProcess", wt.HANDLE),
    ]


def is_pawnio_installed() -> bool:
    """Return True if PawnIOLib.dll is present under Program Files."""
    if sys.platform != "win32":
        return False
    candidates = (
        Path(os.environ.get("PROGRAMFILES", r"C:\Program Files")) / "PawnIO" / "PawnIOLib.dll",
        Path(r"C:\Program Files\PawnIO\PawnIOLib.dll"),
    )
    return any(p.is_file() for p in candidates)


def verify_sha256(file_path: Path, expected_hex: str) -> bool:
    """Compute streaming SHA-256 digest and compare case-insensitively with expected_hex."""
    digest = hashlib.sha256()
    with file_path.open("rb") as fh:
        while chunk := fh.read(65536):
            digest.update(chunk)
    return digest.hexdigest().lower() == expected_hex.lower()


def download_and_verify_pawnio(dest_dir: Path | None = None) -> tuple[Path, bool]:
    """
    Locate a bundled copy or download the official signed PawnIO_setup.exe over HTTPS,
    verifying its SHA-256 checksum before returning.

    Returns ``(installer_path, is_temp_dir)`` where ``is_temp_dir`` indicates the caller
    should delete ``installer_path.parent`` once finished.
    """
    bundled = resource_path("pawnio", "PawnIO_setup.exe")
    if bundled.is_file():
        if verify_sha256(bundled, PAWNIO_SHA256):
            return bundled, False
        raise RuntimeError("Bundled PawnIO_setup.exe failed SHA-256 integrity verification.")

    owns_dir = dest_dir is None
    target_dir = Path(tempfile.mkdtemp(prefix="winnet_pawnio_")) if dest_dir is None else dest_dir
    target_dir.mkdir(parents=True, exist_ok=True)
    target_file = target_dir / "PawnIO_setup.exe"

    try:
        req = urllib.request.Request(PAWNIO_URL, headers={"User-Agent": USER_AGENT})
        digest = hashlib.sha256()
        total = 0
        with urllib.request.urlopen(req, timeout=30) as resp, target_file.open("wb") as out_f:
            while chunk := resp.read(65536):
                total += len(chunk)
                if total > _PAWNIO_MAX_BYTES:
                    raise RuntimeError("PawnIO download exceeded maximum expected file size.")
                out_f.write(chunk)
                digest.update(chunk)

        actual = digest.hexdigest().lower()
        if actual != PAWNIO_SHA256.lower():
            raise RuntimeError(
                f"SHA-256 mismatch for PawnIO_setup.exe (expected {PAWNIO_SHA256[:12]}..., got {actual[:12]}...)."
            )
        return target_file, owns_dir
    except Exception:
        if owns_dir:
            shutil.rmtree(target_dir, ignore_errors=True)
        elif target_file.exists():
            try:
                target_file.unlink()
            except OSError as exc:
                logger.debug("Cleanup of unverified installer failed: %s", exc)
        raise


def _run_elevated_and_wait(exe_path: Path, params: str, timeout_ms: int = 120_000) -> tuple[int, str]:
    """Launch an installer elevated via ShellExecuteExW ('runas') and wait for its exit code."""
    shell32 = ctypes.WinDLL("shell32", use_last_error=True)
    shell32.ShellExecuteExW.argtypes = [ctypes.POINTER(_SHELLEXECUTEINFOW)]
    shell32.ShellExecuteExW.restype = wt.BOOL

    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.WaitForSingleObject.argtypes = [wt.HANDLE, wt.DWORD]
    k32.WaitForSingleObject.restype = wt.DWORD
    k32.GetExitCodeProcess.argtypes = [wt.HANDLE, ctypes.POINTER(wt.DWORD)]
    k32.GetExitCodeProcess.restype = wt.BOOL
    k32.CloseHandle.argtypes = [wt.HANDLE]
    k32.CloseHandle.restype = wt.BOOL

    sei = _SHELLEXECUTEINFOW()
    sei.cbSize = ctypes.sizeof(_SHELLEXECUTEINFOW)
    sei.fMask = _SEE_MASK_NOCLOSEPROCESS
    sei.lpVerb = "runas"
    sei.lpFile = str(exe_path)
    sei.lpParameters = params
    sei.lpDirectory = str(exe_path.parent)
    sei.nShow = 0  # SW_HIDE for -silent install

    if not shell32.ShellExecuteExW(ctypes.byref(sei)):
        err = ctypes.get_last_error()
        if err == _ERROR_CANCELLED:
            return _ERROR_CANCELLED, "Installation cancelled at the Windows UAC prompt."
        return err or -1, f"Windows could not start the elevated installer (error {err})."

    proc = sei.hProcess
    if not proc:
        return 0, "Installer launched."

    try:
        wait_rc = k32.WaitForSingleObject(proc, timeout_ms)
        if wait_rc != _WAIT_OBJECT_0:
            return -1, "Installer timed out before completing."
        exit_code = wt.DWORD(0)
        if not k32.GetExitCodeProcess(proc, ctypes.byref(exit_code)):
            return -1, "Could not read installer exit code."
        return int(exit_code.value), ""
    finally:
        k32.CloseHandle(proc)


def install_pawnio_driver(installer_path: Path | None = None) -> dict[str, Any]:
    """
    Download (if needed), SHA-256 verify, and silently install the Microsoft WHQL-signed
    PawnIO kernel driver.

    Returns ``{"ok": bool, "reboot_required": bool, "cancelled": bool, "message": str}``.
    """
    if sys.platform != "win32":
        return {"ok": False, "reboot_required": False, "cancelled": False, "message": "PawnIO is Windows-only."}

    owns_temp = False
    path = installer_path
    try:
        if path is None:
            path, owns_temp = download_and_verify_pawnio()
        elif not verify_sha256(path, PAWNIO_SHA256):
            return {
                "ok": False,
                "reboot_required": False,
                "cancelled": False,
                "message": "PawnIO installer failed SHA-256 verification.",
            }

        if is_user_admin():
            proc = subprocess.run(
                [str(path), "-install", "-silent"],
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                timeout=120,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                check=False,
            )
            rc = proc.returncode
            err_msg = (proc.stderr or proc.stdout or "").strip()
        else:
            rc, err_msg = _run_elevated_and_wait(path, "-install -silent")

        if rc == 0:
            logger.info("PawnIO %s installed successfully.", PAWNIO_VERSION)
            return {
                "ok": True,
                "reboot_required": False,
                "cancelled": False,
                "message": f"PawnIO {PAWNIO_VERSION} kernel driver installed successfully.",
            }
        if rc == _ERROR_SUCCESS_REBOOT_REQUIRED:
            logger.info("PawnIO %s installed; reboot required.", PAWNIO_VERSION)
            return {
                "ok": True,
                "reboot_required": True,
                "cancelled": False,
                "message": f"PawnIO {PAWNIO_VERSION} installed. Please reboot Windows to activate the driver.",
            }
        if rc == _ERROR_CANCELLED:
            return {
                "ok": False,
                "reboot_required": False,
                "cancelled": True,
                "message": "Installation was cancelled at the Windows UAC prompt.",
            }
        detail = f": {err_msg}" if err_msg else ""
        logger.warning("PawnIO installer exited with code %s%s", rc, detail)
        return {
            "ok": False,
            "reboot_required": False,
            "cancelled": False,
            "message": f"PawnIO installation failed (exit code {rc}){detail}.",
        }
    except (urllib.error.URLError, OSError, RuntimeError, subprocess.TimeoutExpired) as exc:
        logger.warning("PawnIO installation failed: %s", exc)
        return {
            "ok": False,
            "reboot_required": False,
            "cancelled": False,
            "message": f"Could not install PawnIO driver: {exc}",
        }
    finally:
        if owns_temp and path is not None:
            shutil.rmtree(path.parent, ignore_errors=True)
