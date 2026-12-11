"""Subprocess helpers (hidden console, OEM/UTF-8 decoding, PowerShell JSON bridge)."""

from __future__ import annotations

import json
import logging
import os
import subprocess
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

_SCRIPTS_DIR = Path(__file__).resolve().parent / "scripts"


def resolve_system32_exe(exe_name: str) -> str:
    """Resolve a built-in Windows binary inside System32 to prevent CWD/app-dir binary planting."""
    candidate = Path(os.environ.get("SYSTEMROOT", r"C:\Windows")) / "System32" / exe_name
    if candidate.is_file():
        return str(candidate)
    return Path(exe_name).name.removesuffix(".exe")


def ps_script_path(name: str) -> Path:
    """Return the path to a bundled PowerShell script under core/scripts."""
    if not name or Path(name).name != name or not name.endswith(".ps1"):
        raise ValueError(f"Invalid PowerShell script name: {name!r}")
    base = getattr(sys, "_MEIPASS", None)
    if base:
        return Path(base, "winnet", "core", "scripts", name)
    return _SCRIPTS_DIR / name


def _decode_stream(data: bytes | str | None, encoding: str) -> str:
    if data is None:
        return ""
    if isinstance(data, bytes):
        return data.decode(encoding, errors="replace")
    return data


def run_cmd(
    cmd: list[str],
    timeout: int = 15,
    encoding: str | None = None,
    *,
    env: Mapping[str, str] | None = None,
) -> tuple[int, str]:
    """Execute a subprocess with no console window and return (returncode, combined_output)."""
    resolved_encoding = encoding if encoding is not None else ("oem" if sys.platform == "win32" else "utf-8")
    proc_env: dict[str, str] | None = None
    if env is not None:
        proc_env = os.environ.copy()
        proc_env.update(env)
    try:
        proc = subprocess.run(
            cmd,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=timeout,
            encoding=resolved_encoding,
            errors="replace",
            env=proc_env,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        return proc.returncode, (proc.stdout + "\n" + proc.stderr).strip()
    except subprocess.TimeoutExpired as exc:
        logger.warning("Command timed out after %ss: %s", timeout, cmd[0] if cmd else "<empty>")
        partial_out = _decode_stream(exc.stdout, resolved_encoding)
        partial_err = _decode_stream(exc.stderr, resolved_encoding)
        combined = (partial_out + "\n" + partial_err).strip()
        return -1, combined if combined else "Command timed out"
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        logger.warning("Subprocess execution failed for %s: %s", cmd[0] if cmd else "<empty>", exc)
        return -1, f"Error: {exc}"


def _parse_json_output(out: str) -> Any:
    if not out:
        return None
    starts = [i for i in (out.find("{"), out.find("[")) if i != -1]
    if not starts:
        return None
    try:
        return json.loads(out[min(starts) :])
    except json.JSONDecodeError as exc:
        logger.debug("Failed to parse PowerShell JSON output: %s", exc)
        return None


def run_ps_script_json(
    name: str,
    timeout: int = 15,
    *,
    env: Mapping[str, str] | None = None,
    args: list[str] | None = None,
) -> Any:
    """Run a bundled PowerShell script via -File and decode its JSON output."""
    script_path = ps_script_path(name)
    if not script_path.is_file():
        logger.error("Bundled PowerShell script not found: %s", script_path)
        return None
    ps_exe = resolve_system32_exe(str(Path("WindowsPowerShell") / "v1.0" / "powershell.exe"))
    cmd = [ps_exe, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script_path)]
    if args:
        cmd.extend(args)
    code, out = run_cmd(cmd, timeout=timeout, encoding="utf-8", env=env)
    if code != 0 or not out:
        if code != 0:
            logger.warning("PowerShell script %s exited with code %s", name, code)
        return None
    return _parse_json_output(out)
