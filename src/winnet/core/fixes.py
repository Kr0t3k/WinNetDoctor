"""Safe one-click remediation actions with strict path and privilege guards."""

from __future__ import annotations

import ctypes
import logging
import os
import socket
import stat
import subprocess
import sys
import threading
import time
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from .connectivity import ping_with_jitter
from .dns import _udp_dns_query_ms
from .models import FixInfo, FixResult
from .shell import resolve_system32_exe, run_cmd
from .system import _measure_dir_bytes, is_reparse_or_symlink

logger = logging.getLogger(__name__)

_SHELL32_LOCK = threading.Lock()
_SHELL32: Any = None
_SHELL32_LOADED = False


def _get_shell32() -> Any:
    """Return a dedicated, thread-safely configured shell32 WinDLL instance."""
    global _SHELL32, _SHELL32_LOADED
    if _SHELL32_LOADED:
        return _SHELL32
    with _SHELL32_LOCK:
        if _SHELL32_LOADED:
            return _SHELL32
        if sys.platform == "win32":
            try:
                s32 = ctypes.WinDLL("shell32", use_last_error=True)
                s32.IsUserAnAdmin.argtypes = []
                s32.IsUserAnAdmin.restype = ctypes.c_int
                _SHELL32 = s32
            except (AttributeError, OSError) as exc:
                logger.debug("shell32.dll unavailable: %s", exc)
        _SHELL32_LOADED = True
        return _SHELL32

_SAFE_FIXES: tuple[FixInfo, ...] = (
    {
        "id": "flush_dns",
        "title": "Flush DNS Resolver Cache",
        "description": "Clears the local Windows DNS cache (ipconfig /flushdns) so stale or broken name records are re-queried.",
        "category": "network",
        "command_preview": "ipconfig /flushdns",
        "impact": "none",
        "requires_admin": False,
    },
    {
        "id": "clear_arp_netbios",
        "title": "Clear ARP & NetBIOS Cache",
        "description": "Clears local ARP neighbor tables and reloads the NetBIOS name cache to fix stale LAN or printer addressing.",
        "category": "network",
        "command_preview": "netsh interface ip delete arpcache && nbtstat -R",
        "impact": "none",
        "requires_admin": True,
    },
    {
        "id": "renew_dhcp",
        "title": "Renew IP Address (DHCP)",
        "description": "Releases and renews the local DHCP lease (ipconfig /release and /renew). Causes a brief network disconnect.",
        "category": "network",
        "command_preview": "ipconfig /release && ipconfig /renew",
        "impact": "brief_disconnect",
        "requires_admin": True,
    },
    {
        "id": "quick_recheck",
        "title": "Quick Connectivity Re-Check",
        "description": "Runs a quick ping, UDP DNS query, and HTTPS port check to verify basic internet connectivity.",
        "category": "network",
        "command_preview": "ping 1.1.1.1 + UDP DNS + HTTPS :443",
        "impact": "none",
        "requires_admin": False,
    },
    {
        "id": "open_network_settings",
        "title": "Open Windows Network & DNS Settings",
        "description": "Opens Windows Network & Internet settings so you can review adapters or switch DNS servers (e.g. 1.1.1.1 or 8.8.8.8).",
        "category": "network",
        "command_preview": "ms-settings:network",
        "impact": "none",
        "requires_admin": False,
    },
    {
        "id": "reset_network_stack",
        "title": "Reset Winsock & TCP/IP Stack",
        "description": "Resets the Windows Winsock catalog and TCP/IP stack to clear broken VPN/proxy hooks. Requires a PC reboot to complete.",
        "category": "network",
        "command_preview": "netsh winsock reset && netsh int ip reset",
        "impact": "reboot_required",
        "requires_admin": True,
    },
    {
        "id": "clear_temp",
        "title": "Clear User Temp Files",
        "description": "Removes files older than 24 hours from your %TEMP% folder while skipping in-use files, symlinks/junctions, and recent installers.",
        "category": "system",
        "command_preview": "Clean %TEMP% (files older than 24h, skip links)",
        "impact": "none",
        "requires_admin": False,
    },
    {
        "id": "restart_explorer",
        "title": "Restart Windows Explorer",
        "description": "Restarts the Windows desktop shell (Taskbar, Start Menu, File Explorer) without rebooting. Desktop flickers for ~2 seconds.",
        "category": "system",
        "command_preview": "taskkill /F /IM explorer.exe && start explorer.exe",
        "impact": "brief_shell_restart",
        "requires_admin": False,
    },
    {
        "id": "restart_print_spooler",
        "title": "Restart Print Spooler Service",
        "description": "Restarts the Windows Print Spooler service to clear stuck print jobs and unresponsive printers.",
        "category": "system",
        "command_preview": "net stop spooler && net start spooler",
        "impact": "none",
        "requires_admin": True,
    },
    {
        "id": "check_windows_image",
        "title": "Check Windows Image Health (Read-Only)",
        "description": "Runs a fast, read-only DISM health check to verify whether Windows system component store corruption has been flagged.",
        "category": "system",
        "command_preview": "DISM /Online /Cleanup-Image /CheckHealth",
        "impact": "none",
        "requires_admin": True,
    },
)

_VALID_FIX_IDS: frozenset[str] = frozenset(item["id"] for item in _SAFE_FIXES)


def is_user_admin() -> bool:
    """Return True if the current process runs with Administrator privileges on Windows."""
    s32 = _get_shell32()
    if s32 is None:
        return False
    try:
        return bool(s32.IsUserAnAdmin())
    except (AttributeError, OSError) as exc:
        logger.debug("Could not query Windows admin token status: %s", exc)
        return False


def list_safe_fixes() -> list[FixInfo]:
    """Return metadata for every supported remediation action."""
    return [dict(item) for item in _SAFE_FIXES]  # type: ignore[misc]


def _norm_resolved(path: Path) -> str:
    return os.path.normcase(os.path.normpath(str(path.resolve())))


def _is_same_or_descendant(candidate_norm: str, forbidden_norm: str) -> bool:
    if candidate_norm == forbidden_norm:
        return True
    prefix = forbidden_norm if forbidden_norm.endswith(os.sep) else forbidden_norm + os.sep
    return candidate_norm.startswith(prefix)


def resolve_safe_temp_dir(env: Mapping[str, str] | None = None) -> Path | None:
    """Validate and return the user's TEMP directory, or None if unset or unsafe to clean."""
    source: Mapping[str, str] = os.environ if env is None else env
    raw = (source.get("TEMP") or source.get("TMP") or "").strip()
    if not raw:
        return None

    if raw.startswith(("\\\\", "//")):
        logger.warning("Refusing UNC TEMP path: %s", raw)
        return None

    candidate = Path(raw)
    if not candidate.is_absolute():
        logger.warning("Refusing non-absolute TEMP path: %s", raw)
        return None

    try:
        st = os.lstat(candidate)
    except OSError as exc:
        logger.debug("TEMP directory does not exist or cannot be lstat'd (%s): %s", raw, exc)
        return None

    if is_reparse_or_symlink(candidate, st):
        logger.warning("Refusing symlink or reparse-point TEMP path: %s", raw)
        return None

    if not stat.S_ISDIR(st.st_mode):
        logger.warning("Refusing non-directory TEMP path: %s", raw)
        return None

    try:
        resolved = candidate.resolve()
    except OSError as exc:
        logger.warning("Could not resolve TEMP path %s: %s", raw, exc)
        return None

    # Reject drive roots such as C:\ or /.
    if resolved == resolved.parent or len(resolved.parts) <= 1:
        logger.warning("Refusing drive-root TEMP path: %s", resolved)
        return None

    resolved_norm = os.path.normcase(os.path.normpath(str(resolved)))

    # Reject the user's home directory itself (subdirectories like AppData\Local\Temp are allowed).
    exact_forbidden: set[str] = set()
    try:
        home = Path.home().resolve()
        exact_forbidden.add(os.path.normcase(os.path.normpath(str(home))))
        if home.parent != home:
            exact_forbidden.add(os.path.normcase(os.path.normpath(str(home.parent))))
    except (OSError, RuntimeError) as exc:
        logger.debug("Could not resolve user home directory: %s", exc)

    for env_key in ("USERPROFILE", "HOME"):
        val = (source.get(env_key) or "").strip()
        if val:
            try:
                exact_forbidden.add(_norm_resolved(Path(val)))
            except OSError as exc:
                logger.debug("Could not resolve %s=%s: %s", env_key, val, exc)

    if resolved_norm in exact_forbidden:
        logger.warning("Refusing user profile root as TEMP path: %s", resolved)
        return None

    # Reject Windows, System32, Program Files, Program Files (x86), and ProgramData subtrees.
    subtree_candidates: list[str] = [
        r"C:\Windows",
        r"C:\Program Files",
        r"C:\Program Files (x86)",
        r"C:\ProgramData",
    ]
    for env_key in ("WINDIR", "SYSTEMROOT", "PROGRAMFILES", "PROGRAMFILES(X86)", "PROGRAMDATA"):
        for mapping in (source, os.environ):
            val = (mapping.get(env_key) or "").strip()
            if val:
                subtree_candidates.append(val)

    for raw_forbidden in subtree_candidates:
        try:
            fb_norm = _norm_resolved(Path(raw_forbidden))
        except OSError:
            continue
        if _is_same_or_descendant(resolved_norm, fb_norm):
            logger.warning("Refusing protected system directory as TEMP path: %s", resolved)
            return None

    return resolved


def _resolve_own_meipass() -> str | None:
    meipass = getattr(sys, "_MEIPASS", None)
    if not meipass:
        return None
    try:
        return _norm_resolved(Path(meipass))
    except OSError as exc:
        logger.debug("Could not resolve _MEIPASS path: %s", exc)
        return None


def clear_temp(
    temp_dir: Path | None = None,
    *,
    min_age_hours: float = 24.0,
    env: Mapping[str, str] | None = None,
) -> FixResult:
    """Safely remove stale temporary files older than min_age_hours without descending into links."""
    safe_dir = (
        resolve_safe_temp_dir({"TEMP": str(temp_dir)})
        if temp_dir is not None
        else resolve_safe_temp_dir(env)
    )
    if safe_dir is None:
        return {
            "action_id": "clear_temp",
            "ok": False,
            "title": "Clear User Temp Files",
            "output": "TEMP directory is not set or failed safety validation. No files were modified.",
            "needs_admin": False,
        }

    own_mei_norm = _resolve_own_meipass()
    cutoff = time.time() - (max(0.0, float(min_age_hours)) * 3600.0)
    deleted = 0
    skipped = 0
    freed_bytes = 0

    def _clean_directory(directory: Path) -> bool:
        """Recursively clean directory and return True if any item remains inside."""
        nonlocal deleted, skipped, freed_bytes
        has_remaining = False
        try:
            with os.scandir(directory) as it:
                entries = list(it)
        except OSError as exc:
            logger.debug("Could not list directory %s: %s", directory, exc)
            skipped += 1
            return True

        for entry in entries:
            p = Path(entry.path)
            try:
                st = os.lstat(p)
            except OSError as exc:
                logger.debug("Could not lstat %s: %s", p, exc)
                skipped += 1
                has_remaining = True
                continue

            # Never traverse symlinks or Windows NTFS junctions/reparse points.
            if is_reparse_or_symlink(p, st):
                logger.debug("Skipping symlink or reparse point: %s", p)
                skipped += 1
                has_remaining = True
                continue

            if own_mei_norm is not None:
                try:
                    if _norm_resolved(p) == own_mei_norm:
                        logger.debug("Skipping own PyInstaller _MEIPASS directory: %s", p)
                        skipped += 1
                        has_remaining = True
                        continue
                except OSError as exc:
                    logger.debug("Could not resolve %s for _MEIPASS check: %s", p, exc)

            if stat.S_ISREG(st.st_mode):
                if st.st_mtime > cutoff:
                    skipped += 1
                    has_remaining = True
                    continue
                try:
                    os.unlink(p)
                    deleted += 1
                    freed_bytes += st.st_size
                except OSError as exc:
                    logger.debug("Could not remove temp file %s: %s", p, exc)
                    skipped += 1
                    has_remaining = True
            elif stat.S_ISDIR(st.st_mode):
                # Record mtime before cleaning children because child unlinks update directory mtime.
                dir_mtime = st.st_mtime
                sub_remaining = _clean_directory(p)
                if not sub_remaining and dir_mtime <= cutoff:
                    try:
                        os.rmdir(p)
                    except OSError as exc:
                        logger.debug("Could not remove empty temp directory %s: %s", p, exc)
                        skipped += 1
                        has_remaining = True
                else:
                    if not sub_remaining:
                        skipped += 1
                    has_remaining = True
            else:
                skipped += 1
                has_remaining = True

        return has_remaining

    _clean_directory(safe_dir)
    rem_mb = round(_measure_dir_bytes(safe_dir, own_mei_norm) / (1024 * 1024), 1)
    freed_mb = round(freed_bytes / (1024 * 1024), 2)
    age_note = f"items newer than {min_age_hours:g}h, in-use files, and links"
    return {
        "action_id": "clear_temp",
        "ok": True,
        "title": "Clear User Temp Files",
        "output": (
            f"Removed {deleted} temporary file(s) ({freed_mb} MB freed). "
            f"Skipped {skipped} item(s) ({age_note}).\n"
            f"Remaining user %TEMP% size: ~{rem_mb} MB."
        ),
        "needs_admin": False,
        "remaining_temp_mb": rem_mb,
    }


def _needs_admin_result(action_id: str, title: str, command_desc: str) -> FixResult:
    return {
        "action_id": action_id,
        "ok": False,
        "title": title,
        "output": (
            f"Administrator privileges are required to run {command_desc}. "
            "Restart WinNet Doctor as Administrator and try again."
        ),
        "needs_admin": True,
    }


_resolve_system32_exe = resolve_system32_exe


def _execute_safe_fix(action_id: str) -> FixResult:
    if action_id == "flush_dns":
        code, out = run_cmd([_resolve_system32_exe("ipconfig.exe"), "/flushdns"], timeout=10)
        return {
            "action_id": action_id,
            "ok": code == 0,
            "title": "Flush DNS Resolver Cache",
            "output": out or "DNS cache flushed.",
            "needs_admin": False,
        }

    if action_id == "clear_temp":
        return clear_temp()

    if action_id == "renew_dhcp":
        if not is_user_admin():
            return _needs_admin_result(
                action_id,
                "Renew IP Address (DHCP)",
                "'ipconfig /release' and 'ipconfig /renew'",
            )
        ipconfig_exe = _resolve_system32_exe("ipconfig.exe")
        c1, o1 = run_cmd([ipconfig_exe, "/release"], timeout=15)
        c2, o2 = run_cmd([ipconfig_exe, "/renew"], timeout=35)
        return {
            "action_id": action_id,
            "ok": c2 == 0,
            "title": "Renew IP Address (DHCP)",
            "output": (
                f"--- ipconfig /release (code {c1}) ---\n{o1[:2000]}\n\n"
                f"--- ipconfig /renew (code {c2}) ---\n{o2[:3000]}"
            ),
            "needs_admin": False,
        }

    if action_id == "quick_recheck":
        p = ping_with_jitter("1.1.1.1", "Cloudflare", count=3)
        dns_ms = _udp_dns_query_ms("1.1.1.1", "google.com")
        try:
            t0 = time.perf_counter()
            with socket.create_connection(("google.com", 443), timeout=3):
                https_ms: float | None = round((time.perf_counter() - t0) * 1000, 1)
            https_ok = True
        except OSError as exc:
            logger.debug("Quick recheck HTTPS probe failed: %s", exc)
            https_ms, https_ok = None, False
        avg_s = f"{p['avg_ms']} ms" if p["avg_ms"] is not None else "N/A"
        jit_s = f"{p['jitter_ms']} ms" if p["jitter_ms"] is not None else "N/A"
        lines = [
            (
                f"Ping 1.1.1.1   : {'OK' if p['reachable'] else 'FAIL'} "
                f"(avg {avg_s}, jitter {jit_s}, loss {p['loss_pct']}%)"
            ),
            f"DNS 1.1.1.1    : {f'{dns_ms} ms' if dns_ms is not None else 'TIMEOUT'}",
            f"HTTPS google   : {'OPEN (' + str(https_ms) + ' ms)' if https_ok else 'BLOCKED'}",
        ]
        return {
            "action_id": action_id,
            "ok": bool(p["reachable"] and https_ok and dns_ms is not None),
            "title": "Quick Connectivity Re-Check",
            "output": "\n".join(lines),
            "needs_admin": False,
        }

    if action_id == "clear_arp_netbios":
        if not is_user_admin():
            return _needs_admin_result(
                action_id,
                "Clear ARP & NetBIOS Cache",
                "'netsh interface ip delete arpcache' and 'nbtstat -R'",
            )
        c1, o1 = run_cmd([_resolve_system32_exe("netsh.exe"), "interface", "ip", "delete", "arpcache"], timeout=10)
        nbtstat_exe = _resolve_system32_exe("nbtstat.exe")
        c2, o2 = run_cmd([nbtstat_exe, "-R"], timeout=10)
        nbt_note = (
            "\n(NetBIOS reload returned non-zero; NetBIOS over TCP/IP may be disabled on active adapters.)"
            if c1 == 0 and c2 != 0
            else ""
        )
        return {
            "action_id": action_id,
            "ok": c1 == 0,
            "title": "Clear ARP & NetBIOS Cache",
            "output": (
                f"--- netsh interface ip delete arpcache (code {c1}) ---\n"
                f"{(o1 or 'ARP cache cleared.')[:2000]}\n\n"
                f"--- nbtstat -R (code {c2}) ---\n"
                f"{(o2 or 'No output.')[:2000]}{nbt_note}"
            ),
            "needs_admin": False,
        }

    if action_id == "reset_network_stack":
        if not is_user_admin():
            return _needs_admin_result(
                action_id,
                "Reset Winsock & TCP/IP Stack",
                "'netsh winsock reset' and 'netsh int ip reset'",
            )
        netsh_exe = _resolve_system32_exe("netsh.exe")
        c1, o1 = run_cmd([netsh_exe, "winsock", "reset"], timeout=15)
        c2, o2 = run_cmd([netsh_exe, "int", "ip", "reset"], timeout=15)
        ok = c1 == 0 and c2 == 0
        reboot_needed = c1 == 0 or c2 == 0
        if ok:
            reboot_note = "\n\nReboot required: Restart your PC to finish applying the Winsock and TCP/IP stack reset."
        elif reboot_needed:
            reboot_note = (
                "\n\nPartial reset applied (reboot required): At least one stack reset succeeded; "
                "restart your PC so the changes take effect."
            )
        else:
            reboot_note = ""
        return {
            "action_id": action_id,
            "ok": ok,
            "title": "Reset Winsock & TCP/IP Stack",
            "output": (
                f"--- netsh winsock reset (code {c1}) ---\n{(o1 or 'No output.')[:2000]}\n\n"
                f"--- netsh int ip reset (code {c2}) ---\n{(o2 or 'No output.')[:2000]}"
                f"{reboot_note}"
            ),
            "needs_admin": False,
            "reboot_required": reboot_needed,
        }

    if action_id == "open_network_settings":
        if sys.platform != "win32":
            return {
                "action_id": action_id,
                "ok": False,
                "title": "Open Windows Network & DNS Settings",
                "output": "Windows Network & Internet settings ('ms-settings:network') are only available on Windows.",
                "needs_admin": False,
            }
        try:
            os.startfile("ms-settings:network")
        except OSError as exc:
            logger.debug("Could not open ms-settings:network: %s", exc)
            return {
                "action_id": action_id,
                "ok": False,
                "title": "Open Windows Network & DNS Settings",
                "output": f"Could not open Windows Network & Internet settings: {exc}",
                "needs_admin": False,
            }
        return {
            "action_id": action_id,
            "ok": True,
            "title": "Open Windows Network & DNS Settings",
            "output": (
                "Opened Windows Network & Internet settings (ms-settings:network). "
                "Review active adapters or switch DNS servers (e.g. 1.1.1.1 or 8.8.8.8)."
            ),
            "needs_admin": False,
        }

    if action_id == "restart_explorer":
        if sys.platform != "win32":
            return {
                "action_id": action_id,
                "ok": False,
                "title": "Restart Windows Explorer",
                "output": "Restarting Windows Explorer is only supported on Windows.",
                "needs_admin": False,
            }
        taskkill_exe = _resolve_system32_exe("taskkill.exe")
        tasklist_exe = _resolve_system32_exe("tasklist.exe")
        c_kill, o_kill = run_cmd([taskkill_exe, "/F", "/IM", "explorer.exe"], timeout=10)
        # 128 = process not found (acceptable when reviving an already-crashed shell).
        if c_kill not in (0, 128):
            return {
                "action_id": action_id,
                "ok": False,
                "title": "Restart Windows Explorer",
                "output": (
                    f"--- taskkill /F /IM explorer.exe (code {c_kill}) ---\n"
                    f"{(o_kill or 'Could not stop explorer.exe.')[:1500]}"
                ),
                "needs_admin": False,
            }

        # Windows (AutoRestartShell=1 by default) typically respawns explorer.exe automatically
        # within ~100-500 ms. Check first so we do not open an unwanted File Explorer folder window.
        time.sleep(0.7)
        c_chk, o_chk = run_cmd([tasklist_exe, "/FI", "IMAGENAME eq explorer.exe", "/NH"], timeout=10)
        running = c_chk == 0 and "explorer.exe" in o_chk.lower()
        relaunch_note = "Windows automatically respawned the desktop shell (AutoRestartShell)."

        if not running:
            explorer_exe = Path(os.environ.get("SYSTEMROOT", r"C:\Windows")) / "explorer.exe"
            detach_flags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(
                subprocess, "CREATE_NEW_PROCESS_GROUP", 0
            )
            try:
                proc = subprocess.Popen(
                    [str(explorer_exe)],
                    stdin=subprocess.DEVNULL,
                    creationflags=detach_flags,
                    close_fds=True,
                )
                proc.returncode = 0  # Avoid ResourceWarning on GC for intentionally detached shell.
            except OSError as exc:
                logger.debug("Could not relaunch explorer.exe: %s", exc)
                return {
                    "action_id": action_id,
                    "ok": False,
                    "title": "Restart Windows Explorer",
                    "output": (
                        f"--- taskkill /F /IM explorer.exe (code {c_kill}) ---\n"
                        f"{(o_kill or 'No output.')[:1500]}\n\n"
                        f"Failed to relaunch {explorer_exe}: {exc}"
                    ),
                    "needs_admin": False,
                }
            relaunch_note = f"Launched desktop shell ({explorer_exe})."
            time.sleep(0.6)
            c_chk, o_chk = run_cmd([tasklist_exe, "/FI", "IMAGENAME eq explorer.exe", "/NH"], timeout=10)
            running = c_chk == 0 and "explorer.exe" in o_chk.lower()

        status_note = (
            "Windows Explorer restarted and is running."
            if running
            else (
                "Could not confirm explorer.exe is running. "
                "Press Ctrl+Shift+Esc -> File -> Run new task -> explorer.exe."
            )
        )
        return {
            "action_id": action_id,
            "ok": running,
            "title": "Restart Windows Explorer",
            "output": (
                f"--- taskkill /F /IM explorer.exe (code {c_kill}) ---\n"
                f"{(o_kill or 'Terminated explorer.exe.')[:1500]}\n\n"
                f"--- Shell Recovery ---\n"
                f"{relaunch_note}\n\n"
                f"--- Verify explorer.exe (code {c_chk}) ---\n"
                f"{(o_chk or 'No matching process found.')[:1500]}\n\n"
                f"{status_note}"
            ),
            "needs_admin": False,
        }

    if action_id == "restart_print_spooler":
        if not is_user_admin():
            return _needs_admin_result(
                action_id,
                "Restart Print Spooler Service",
                "'net stop spooler' and 'net start spooler'",
            )
        net_exe = _resolve_system32_exe("net.exe")
        c1, o1 = run_cmd([net_exe, "stop", "spooler", "/y"], timeout=15)
        c2, o2 = run_cmd([net_exe, "start", "spooler"], timeout=15)
        stop_note = " (already stopped)" if c1 == 2 and c2 == 0 else ""
        return {
            "action_id": action_id,
            "ok": c2 == 0,
            "title": "Restart Print Spooler Service",
            "output": (
                f"--- net stop spooler /y (code {c1}{stop_note}) ---\n{(o1 or 'No output.')[:2000]}\n\n"
                f"--- net start spooler (code {c2}) ---\n{(o2 or 'No output.')[:2000]}"
            ),
            "needs_admin": False,
        }

    if action_id == "check_windows_image":
        if not is_user_admin():
            return _needs_admin_result(
                action_id,
                "Check Windows Image Health (Read-Only)",
                "'DISM /Online /Cleanup-Image /CheckHealth'",
            )
        code, out = run_cmd(
            [_resolve_system32_exe("dism.exe"), "/Online", "/Cleanup-Image", "/CheckHealth"],
            timeout=30,
        )
        return {
            "action_id": action_id,
            "ok": code == 0,
            "title": "Check Windows Image Health (Read-Only)",
            "output": (out or "DISM health check completed.")[:4000],
            "needs_admin": False,
        }

    return {
        "action_id": action_id,
        "ok": False,
        "title": "Unknown Action",
        "output": f"Unsupported action: {action_id}",
        "needs_admin": False,
    }


def run_safe_fix(action_id: str) -> FixResult:
    """Execute a named remediation action and return a uniform FixResult dictionary."""
    t0 = time.perf_counter()
    res = _execute_safe_fix(action_id)
    res["duration_s"] = round(time.perf_counter() - t0, 2)
    return res


def recommended_fixes_for_report(report: Any) -> list[str]:
    """Return ordered, deduplicated safe fix IDs recommended by a diagnostic report."""
    from .schemas import DiagnosticReport

    if not report:
        return []
    if isinstance(report, DiagnosticReport):
        report = report.to_dict()
    if not isinstance(report, Mapping):
        return []

    raw_findings = report.get("findings") or []
    recommended: list[str] = []
    seen: set[str] = set()

    def _add(fix_id: Any) -> None:
        if isinstance(fix_id, str) and fix_id in _VALID_FIX_IDS and fix_id not in seen:
            seen.add(fix_id)
            recommended.append(fix_id)

    for finding in raw_findings:
        if not isinstance(finding, Mapping):
            continue
        severity = str(finding.get("severity") or "").upper()
        if severity not in ("WARNING", "CRITICAL"):
            continue

        _add(finding.get("fix_action"))

        category = str(finding.get("category") or "")
        if category in ("DNS", "DNS Speed"):
            _add("open_network_settings")
            if category == "DNS":
                _add("quick_recheck")
        elif category in ("Network", "Internet", "Internet / ISP", "Wi-Fi / Router", "Firewall"):
            _add("quick_recheck")
            _add("renew_dhcp")
            _add("clear_arp_netbios")
            if severity == "CRITICAL" and category in ("Network", "Internet / ISP"):
                _add("reset_network_stack")
        elif category == "Windows Health":
            _add("check_windows_image")

    return recommended
