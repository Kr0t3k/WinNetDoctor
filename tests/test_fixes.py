"""Unit tests for safe temp cleanup, path guards, admin checks, and uniform fix results."""

from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import pytest

from winnet.core import fixes, recommended_fixes_for_report
from winnet.core.fixes import clear_temp, list_safe_fixes, resolve_safe_temp_dir, run_safe_fix


class TestResolveSafeTempDir:
    def test_rejects_empty_missing_and_relative(self, tmp_path: Path) -> None:
        assert resolve_safe_temp_dir({}) is None
        assert resolve_safe_temp_dir({"TEMP": ""}) is None
        assert resolve_safe_temp_dir({"TEMP": "   ", "TMP": ""}) is None
        assert resolve_safe_temp_dir({"TEMP": "relative/temp"}) is None
        assert resolve_safe_temp_dir({"TEMP": str(tmp_path / "does_not_exist")}) is None

    def test_rejects_unc_paths(self) -> None:
        assert resolve_safe_temp_dir({"TEMP": r"\\fileserver\share\temp"}) is None
        assert resolve_safe_temp_dir({"TEMP": "//fileserver/share/temp"}) is None

    def test_rejects_regular_file(self, tmp_path: Path) -> None:
        f = tmp_path / "not_a_dir.txt"
        f.write_text("hi", encoding="utf-8")
        assert resolve_safe_temp_dir({"TEMP": str(f)}) is None

    def test_rejects_drive_root_home_and_system_dirs(self) -> None:
        assert resolve_safe_temp_dir({"TEMP": "C:\\"}) is None
        assert resolve_safe_temp_dir({"TEMP": str(Path.home())}) is None
        if Path(r"C:\Windows").exists():
            assert resolve_safe_temp_dir({"TEMP": r"C:\Windows"}) is None
        if Path(r"C:\Windows\System32").exists():
            assert resolve_safe_temp_dir({"TEMP": r"C:\Windows\System32"}) is None
        if Path(r"C:\Program Files").exists():
            assert resolve_safe_temp_dir({"TEMP": r"C:\Program Files"}) is None
        if Path(r"C:\ProgramData").exists():
            assert resolve_safe_temp_dir({"TEMP": r"C:\ProgramData"}) is None

    def test_accepts_valid_temp_directory(self, tmp_path: Path) -> None:
        assert resolve_safe_temp_dir({"TEMP": str(tmp_path)}) == tmp_path.resolve()
        assert resolve_safe_temp_dir({"TEMP": "", "TMP": str(tmp_path)}) == tmp_path.resolve()

    def test_rejects_junction_as_temp_root(self, tmp_path: Path) -> None:
        target = tmp_path / "real_target"
        target.mkdir()
        link = tmp_path / "junction_temp"
        if sys.platform == "win32":
            proc = subprocess.run(
                ["cmd", "/c", "mklink", "/J", str(link), str(target)],
                capture_output=True,
                text=True,
                check=False,
            )
            if proc.returncode != 0 or not link.exists():
                pytest.skip("OS denied creating NTFS junction")
        else:
            try:
                link.symlink_to(target, target_is_directory=True)
            except OSError:
                pytest.skip("OS denied creating symlink")
        try:
            assert resolve_safe_temp_dir({"TEMP": str(link)}) is None
        finally:
            if link.exists():
                os.rmdir(link)


class TestClearTemp:
    def test_removes_old_skips_recent_and_meipass(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        old_file = tmp_path / "stale.tmp"
        old_file.write_bytes(b"x" * 4096)
        old_ts = time.time() - (48 * 3600)
        os.utime(old_file, (old_ts, old_ts))

        old_dir = tmp_path / "old_sub"
        old_dir.mkdir()
        nested_old = old_dir / "inner.tmp"
        nested_old.write_bytes(b"y" * 2048)
        os.utime(nested_old, (old_ts, old_ts))
        os.utime(old_dir, (old_ts, old_ts))

        recent_file = tmp_path / "installer_active.tmp"
        recent_file.write_bytes(b"z" * 1024)

        mei_dir = tmp_path / "_MEI99999"
        mei_dir.mkdir()
        mei_dll = mei_dir / "python313.dll"
        mei_dll.write_bytes(b"m" * 1024)
        os.utime(mei_dll, (old_ts, old_ts))
        os.utime(mei_dir, (old_ts, old_ts))
        monkeypatch.setattr(sys, "_MEIPASS", str(mei_dir), raising=False)

        res = clear_temp(tmp_path, min_age_hours=24.0)
        assert res["ok"] is True
        assert res["action_id"] == "clear_temp"
        assert res["needs_admin"] is False
        assert "remaining_temp_mb" in res
        assert isinstance(res["remaining_temp_mb"], float)
        assert res["remaining_temp_mb"] >= 0.0
        assert not old_file.exists()
        assert not nested_old.exists()
        assert not old_dir.exists()
        assert recent_file.exists()
        assert mei_dll.exists()

    def test_never_deletes_target_inside_junction_or_symlink(self, tmp_path: Path) -> None:
        temp_root = tmp_path / "temp_root"
        temp_root.mkdir()
        outside_dir = tmp_path / "important_outside"
        outside_dir.mkdir()
        precious = outside_dir / "keep_me.txt"
        precious.write_text("do not delete", encoding="utf-8")
        old_ts = time.time() - (72 * 3600)
        os.utime(precious, (old_ts, old_ts))
        os.utime(outside_dir, (old_ts, old_ts))

        link_path = temp_root / "linked_dir"
        created = False
        if sys.platform == "win32":
            proc = subprocess.run(
                ["cmd", "/c", "mklink", "/J", str(link_path), str(outside_dir)],
                capture_output=True,
                text=True,
                check=False,
            )
            created = proc.returncode == 0 and link_path.exists()
        if not created:
            try:
                link_path.symlink_to(outside_dir, target_is_directory=True)
                created = True
            except OSError:
                pytest.skip("OS denied creating symlink or junction")

        try:
            res = clear_temp(temp_root, min_age_hours=0.0)
            assert res["ok"] is True
            assert precious.exists(), "Target file inside junction/symlink must never be deleted"
        finally:
            if link_path.exists() or link_path.is_symlink():
                if sys.platform == "win32" and not link_path.is_symlink():
                    os.rmdir(link_path)
                else:
                    link_path.unlink()

    def test_refuses_empty_temp_env(self) -> None:
        res = clear_temp(env={"TEMP": ""})
        assert res["ok"] is False
        assert res["needs_admin"] is False


class TestRunSafeFixContract:
    EXPECTED_KEYS = frozenset({"action_id", "ok", "title", "output", "needs_admin", "duration_s"})
    VALID_IMPACTS = frozenset({"none", "brief_disconnect", "brief_shell_restart", "reboot_required"})
    ALL_FIX_IDS = frozenset({
        "flush_dns",
        "clear_arp_netbios",
        "renew_dhcp",
        "quick_recheck",
        "open_network_settings",
        "reset_network_stack",
        "clear_temp",
        "restart_explorer",
        "restart_print_spooler",
        "check_windows_image",
    })
    ADMIN_FIX_IDS = (
        "renew_dhcp",
        "clear_arp_netbios",
        "reset_network_stack",
        "restart_print_spooler",
        "check_windows_image",
    )

    def test_list_safe_fixes_metadata(self) -> None:
        items = list_safe_fixes()
        assert len(items) == 10
        ids = {item["id"] for item in items}
        assert ids == self.ALL_FIX_IDS
        for item in items:
            assert set(item.keys()) == {
                "id",
                "title",
                "description",
                "category",
                "command_preview",
                "impact",
                "requires_admin",
            }
            assert item["title"].strip()
            assert item["description"].strip()
            assert item["category"] in ("network", "system")
            assert isinstance(item["command_preview"], str)
            assert item["command_preview"].strip()
            assert item["impact"] in self.VALID_IMPACTS
            assert isinstance(item["requires_admin"], bool)

    def test_unknown_action_uniform_shape(self) -> None:
        res = run_safe_fix("nonexistent_fix")
        assert set(res.keys()) == self.EXPECTED_KEYS
        assert res["action_id"] == "nonexistent_fix"
        assert res["ok"] is False
        assert res["needs_admin"] is False
        assert isinstance(res["duration_s"], float)
        assert res["duration_s"] >= 0.0

    def test_renew_dhcp_without_admin_does_not_call_ipconfig(self, monkeypatch: pytest.MonkeyPatch) -> None:
        called: list[Any] = []
        monkeypatch.setattr(fixes, "is_user_admin", lambda: False)
        monkeypatch.setattr(fixes, "run_cmd", lambda *a, **kw: called.append((a, kw)) or (0, ""))

        res = run_safe_fix("renew_dhcp")
        assert set(res.keys()) == self.EXPECTED_KEYS
        assert res["action_id"] == "renew_dhcp"
        assert res["ok"] is False
        assert res["needs_admin"] is True
        assert isinstance(res["duration_s"], float)
        assert res["duration_s"] >= 0.0
        assert called == []

    @pytest.mark.parametrize("action_id", ADMIN_FIX_IDS)
    def test_all_admin_fixes_blocked_without_admin_without_running_cmd(
        self, action_id: str, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        called: list[Any] = []
        monkeypatch.setattr(fixes, "is_user_admin", lambda: False)
        monkeypatch.setattr(fixes, "run_cmd", lambda *a, **kw: called.append((a, kw)) or (0, ""))

        res = run_safe_fix(action_id)
        assert set(res.keys()) == self.EXPECTED_KEYS
        assert res["action_id"] == action_id
        assert res["ok"] is False
        assert res["needs_admin"] is True
        assert isinstance(res["duration_s"], float)
        assert res["duration_s"] >= 0.0
        assert called == []

    def test_renew_dhcp_with_admin_calls_release_and_renew(self, monkeypatch: pytest.MonkeyPatch) -> None:
        commands: list[tuple[list[str], int]] = []
        monkeypatch.setattr(fixes, "is_user_admin", lambda: True)

        def fake_run_cmd(cmd: list[str], timeout: int = 15, **_kw: Any) -> tuple[int, str]:
            commands.append((cmd, timeout))
            return 0, f"ok {' '.join(cmd)}"

        monkeypatch.setattr(fixes, "run_cmd", fake_run_cmd)
        res = run_safe_fix("renew_dhcp")
        assert set(res.keys()) == self.EXPECTED_KEYS
        assert res["ok"] is True
        assert res["needs_admin"] is False
        assert isinstance(res["duration_s"], float)
        assert res["duration_s"] >= 0.0
        assert len(commands) == 2
        assert Path(commands[0][0][0]).name.lower() in {"ipconfig", "ipconfig.exe"}
        assert commands[0][0][1:] == ["/release"]
        assert Path(commands[1][0][0]).name.lower() in {"ipconfig", "ipconfig.exe"}
        assert commands[1][0][1:] == ["/renew"]
        assert commands[1][1] >= 35

    def test_flush_dns_and_quick_recheck_uniform_shape(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(fixes, "run_cmd", lambda *_a, **_kw: (0, "Successfully flushed"))
        monkeypatch.setattr(
            fixes,
            "ping_with_jitter",
            lambda *_a, **_kw: {"reachable": True, "avg_ms": 8.0, "jitter_ms": 0.5, "loss_pct": 0},
        )
        monkeypatch.setattr(fixes, "_udp_dns_query_ms", lambda *_a, **_kw: 9.2)

        class _DummySock:
            def __enter__(self) -> _DummySock:
                return self

            def __exit__(self, *_args: Any) -> None:
                return None

        monkeypatch.setattr(fixes.socket, "create_connection", lambda *_a, **_kw: _DummySock())

        for action_id in ("flush_dns", "quick_recheck"):
            res = run_safe_fix(action_id)
            assert set(res.keys()) == self.EXPECTED_KEYS
            assert res["action_id"] == action_id
            assert res["ok"] is True
            assert res["needs_admin"] is False
            assert isinstance(res["duration_s"], float)
            assert res["duration_s"] >= 0.0

    def test_clear_temp_via_run_safe_fix_includes_duration(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("TEMP", str(tmp_path))
        res = run_safe_fix("clear_temp")
        assert res["ok"] is True
        assert "remaining_temp_mb" in res
        assert isinstance(res["duration_s"], float)
        assert res["duration_s"] >= 0.0

    def test_quick_recheck_formats_none_as_na_and_requires_dns(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(
            fixes,
            "ping_with_jitter",
            lambda *_a, **_kw: {"reachable": False, "avg_ms": None, "jitter_ms": None, "loss_pct": 100},
        )
        monkeypatch.setattr(fixes, "_udp_dns_query_ms", lambda *_a, **_kw: None)

        def fail_connect(*_a: Any, **_kw: Any) -> Any:
            raise OSError("network unreachable")

        monkeypatch.setattr(fixes.socket, "create_connection", fail_connect)

        res = run_safe_fix("quick_recheck")
        assert set(res.keys()) == self.EXPECTED_KEYS
        assert res["ok"] is False
        assert "None" not in res["output"]
        assert "avg N/A" in res["output"]
        assert "jitter N/A" in res["output"]
        assert "TIMEOUT" in res["output"]
        assert "BLOCKED" in res["output"]

        # Even if ping and HTTPS succeed, a DNS timeout must report ok=False.
        monkeypatch.setattr(
            fixes,
            "ping_with_jitter",
            lambda *_a, **_kw: {"reachable": True, "avg_ms": 9.0, "jitter_ms": 0.4, "loss_pct": 0},
        )

        class _DummySock:
            def __enter__(self) -> _DummySock:
                return self

            def __exit__(self, *_args: Any) -> None:
                return None

        monkeypatch.setattr(fixes.socket, "create_connection", lambda *_a, **_kw: _DummySock())
        res_dns_fail = run_safe_fix("quick_recheck")
        assert res_dns_fail["ok"] is False
        assert "TIMEOUT" in res_dns_fail["output"]


class TestNewSafeFixes:
    def test_resolve_system32_exe_prefers_system32_on_windows(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(fixes.sys, "platform", "win32")
        resolved = fixes._resolve_system32_exe("ipconfig.exe")
        assert Path(resolved).name.lower() == "ipconfig.exe"
        if Path(resolved).is_absolute():
            assert "system32" in resolved.lower()

    def test_clear_arp_netbios_success_and_netbios_disabled_still_ok(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(fixes, "is_user_admin", lambda: True)
        commands: list[tuple[list[str], int]] = []

        def fake_run_cmd(cmd: list[str], timeout: int = 15, **_kw: Any) -> tuple[int, str]:
            commands.append((cmd, timeout))
            if Path(cmd[0]).name.lower() in {"netsh", "netsh.exe"}:
                return 0, "Ok."
            return 1, "No NetBIOS over TCP/IP enabled."

        monkeypatch.setattr(fixes, "run_cmd", fake_run_cmd)
        res = run_safe_fix("clear_arp_netbios")
        assert res["action_id"] == "clear_arp_netbios"
        assert res["ok"] is True
        assert res["needs_admin"] is False
        assert isinstance(res["duration_s"], float)
        assert res["duration_s"] >= 0.0
        assert Path(commands[0][0][0]).name.lower() in {"netsh", "netsh.exe"}
        assert commands[0][0][1:] == ["interface", "ip", "delete", "arpcache"]
        assert commands[0][1] == 10
        assert Path(commands[1][0][0]).name.lower() in {"nbtstat", "nbtstat.exe"}
        assert commands[1][0][1:] == ["-R"]
        assert commands[1][1] == 10
        assert "arpcache" in res["output"]
        assert "nbtstat -R" in res["output"]
        assert "NetBIOS" in res["output"]

    def test_clear_arp_netbios_fails_when_arp_delete_fails(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(fixes, "is_user_admin", lambda: True)
        monkeypatch.setattr(
            fixes,
            "run_cmd",
            lambda cmd, **_kw: (1, "Access denied")
            if Path(cmd[0]).name.lower() in {"netsh", "netsh.exe"}
            else (0, "Reloaded"),
        )
        res = run_safe_fix("clear_arp_netbios")
        assert res["ok"] is False
        assert res["needs_admin"] is False
        assert isinstance(res["duration_s"], float)

    def test_reset_network_stack_success_sets_reboot_required(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(fixes, "is_user_admin", lambda: True)
        commands: list[tuple[list[str], int]] = []

        def fake_run_cmd(cmd: list[str], timeout: int = 15, **_kw: Any) -> tuple[int, str]:
            commands.append((cmd, timeout))
            return 0, f"Reset ok: {' '.join(cmd)}"

        monkeypatch.setattr(fixes, "run_cmd", fake_run_cmd)
        res = run_safe_fix("reset_network_stack")
        assert res["action_id"] == "reset_network_stack"
        assert res["ok"] is True
        assert res["needs_admin"] is False
        assert res["reboot_required"] is True
        assert isinstance(res["duration_s"], float)
        assert res["duration_s"] >= 0.0
        assert len(commands) == 2
        assert Path(commands[0][0][0]).name.lower() in {"netsh", "netsh.exe"}
        assert commands[0][0][1:] == ["winsock", "reset"]
        assert commands[0][1] == 15
        assert Path(commands[1][0][0]).name.lower() in {"netsh", "netsh.exe"}
        assert commands[1][0][1:] == ["int", "ip", "reset"]
        assert commands[1][1] == 15
        assert "reboot" in res["output"].lower() or "restart" in res["output"].lower()

    def test_reset_network_stack_partial_success_still_requires_reboot(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(fixes, "is_user_admin", lambda: True)
        monkeypatch.setattr(
            fixes,
            "run_cmd",
            lambda cmd, **_kw: (0, "Winsock ok") if "winsock" in cmd else (1, "IP reset failed"),
        )
        res = run_safe_fix("reset_network_stack")
        assert res["ok"] is False
        assert res["reboot_required"] is True
        assert res["needs_admin"] is False

    def test_reset_network_stack_total_failure_sets_reboot_required_false(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(fixes, "is_user_admin", lambda: True)
        monkeypatch.setattr(fixes, "run_cmd", lambda _cmd, **_kw: (1, "Reset failed"))
        res = run_safe_fix("reset_network_stack")
        assert res["ok"] is False
        assert res["reboot_required"] is False
        assert res["needs_admin"] is False

    def test_open_network_settings_success_and_error(self, monkeypatch: pytest.MonkeyPatch) -> None:
        opened: list[str] = []
        monkeypatch.setattr(fixes.sys, "platform", "win32")
        monkeypatch.setattr(fixes.os, "startfile", lambda uri: opened.append(uri), raising=False)

        res = run_safe_fix("open_network_settings")
        assert res["action_id"] == "open_network_settings"
        assert res["ok"] is True
        assert res["needs_admin"] is False
        assert isinstance(res["duration_s"], float)
        assert opened == ["ms-settings:network"]

        def fail_startfile(_uri: str) -> None:
            raise OSError("shell association missing")

        monkeypatch.setattr(fixes.os, "startfile", fail_startfile, raising=False)
        res_err = run_safe_fix("open_network_settings")
        assert res_err["ok"] is False
        assert "shell association missing" in res_err["output"]

        monkeypatch.setattr(fixes.sys, "platform", "linux")
        res_non_win = run_safe_fix("open_network_settings")
        assert res_non_win["ok"] is False

    def test_restart_explorer_auto_respawn_skips_popen(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(fixes.sys, "platform", "win32")
        monkeypatch.setenv("SYSTEMROOT", r"C:\Windows")
        sleeps: list[float] = []
        monkeypatch.setattr(fixes.time, "sleep", lambda s: sleeps.append(s))

        commands: list[tuple[list[str], int]] = []
        popen_calls: list[tuple[list[str], dict[str, Any]]] = []

        def fake_run_cmd(cmd: list[str], timeout: int = 15, **_kw: Any) -> tuple[int, str]:
            commands.append((cmd, timeout))
            if Path(cmd[0]).name.lower() in {"taskkill", "taskkill.exe"}:
                return 0, "SUCCESS: The process explorer.exe has been terminated."
            return 0, "explorer.exe                  4242 Console                    1    120,000 K"

        def fake_popen(args: list[str], **kwargs: Any) -> Any:
            popen_calls.append((args, kwargs))
            return object()

        monkeypatch.setattr(fixes, "run_cmd", fake_run_cmd)
        monkeypatch.setattr(fixes.subprocess, "Popen", fake_popen)

        res = run_safe_fix("restart_explorer")
        assert res["action_id"] == "restart_explorer"
        assert res["ok"] is True
        assert res["needs_admin"] is False
        assert isinstance(res["duration_s"], float)
        assert sleeps == [0.7]
        assert len(commands) == 2
        assert Path(commands[0][0][0]).name.lower() in {"taskkill", "taskkill.exe"}
        assert commands[0][0][1:] == ["/F", "/IM", "explorer.exe"]
        assert Path(commands[1][0][0]).name.lower() in {"tasklist", "tasklist.exe"}
        assert commands[1][0][1:] == ["/FI", "IMAGENAME eq explorer.exe", "/NH"]
        # Windows AutoRestartShell already relaunched explorer.exe; Popen must NOT open an extra window.
        assert popen_calls == []

    def test_restart_explorer_manual_relaunch_and_failure_paths(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(fixes.sys, "platform", "win32")
        monkeypatch.setenv("SYSTEMROOT", r"C:\Windows")
        monkeypatch.setattr(fixes.time, "sleep", lambda _s: None)

        tasklist_count = 0
        popen_calls: list[tuple[list[str], dict[str, Any]]] = []

        class _DummyProc:
            returncode: int | None = None

        def fake_run_cmd(cmd: list[str], timeout: int = 15, **_kw: Any) -> tuple[int, str]:
            nonlocal tasklist_count
            if Path(cmd[0]).name.lower() in {"taskkill", "taskkill.exe"}:
                return 0, "SUCCESS: The process explorer.exe has been terminated."
            tasklist_count += 1
            if tasklist_count == 1:
                return 0, "INFO: No tasks are running which match the specified criteria."
            return 0, "explorer.exe                  4242 Console                    1    120,000 K"

        def fake_popen(args: list[str], **kwargs: Any) -> _DummyProc:
            popen_calls.append((args, kwargs))
            return _DummyProc()

        monkeypatch.setattr(fixes, "run_cmd", fake_run_cmd)
        monkeypatch.setattr(fixes.subprocess, "Popen", fake_popen)

        res = run_safe_fix("restart_explorer")
        assert res["ok"] is True
        assert len(popen_calls) == 1
        assert popen_calls[0][0] == [str(Path(r"C:\Windows") / "explorer.exe")]
        assert popen_calls[0][1].get("close_fds") is True
        assert not popen_calls[0][1].get("shell", False)

        # Failure when taskkill itself fails (e.g., Access Denied) must NOT call Popen.
        popen_calls.clear()
        monkeypatch.setattr(fixes, "run_cmd", lambda _cmd, **_kw: (1, "ERROR: Access is denied."))
        res_kill_fail = run_safe_fix("restart_explorer")
        assert res_kill_fail["ok"] is False
        assert popen_calls == []

        # Failure when explorer.exe is not confirmed running after manual relaunch.
        monkeypatch.setattr(
            fixes,
            "run_cmd",
            lambda cmd, **_kw: (0, "terminated")
            if Path(cmd[0]).name.lower() in {"taskkill", "taskkill.exe"}
            else (0, "INFO: No tasks are running."),
        )
        res_not_running = run_safe_fix("restart_explorer")
        assert res_not_running["ok"] is False

        # Failure when Popen raises OSError.
        def fail_popen(*_a: Any, **_kw: Any) -> Any:
            raise OSError("explorer.exe missing")

        monkeypatch.setattr(fixes.subprocess, "Popen", fail_popen)
        res_popen_fail = run_safe_fix("restart_explorer")
        assert res_popen_fail["ok"] is False
        assert "explorer.exe missing" in res_popen_fail["output"]

        # Non-Windows platform returns ok=False without running commands.
        monkeypatch.setattr(fixes.sys, "platform", "linux")
        res_non_win = run_safe_fix("restart_explorer")
        assert res_non_win["ok"] is False

    def test_restart_print_spooler_normal_already_stopped_and_start_failure(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(fixes, "is_user_admin", lambda: True)
        commands: list[tuple[list[str], int]] = []

        def fake_run_cmd(cmd: list[str], timeout: int = 15, **_kw: Any) -> tuple[int, str]:
            commands.append((cmd, timeout))
            if cmd[1:] == ["stop", "spooler", "/y"]:
                return 0, "The Print Spooler service was stopped successfully."
            return 0, "The Print Spooler service was started successfully."

        monkeypatch.setattr(fixes, "run_cmd", fake_run_cmd)
        res = run_safe_fix("restart_print_spooler")
        assert res["action_id"] == "restart_print_spooler"
        assert res["ok"] is True
        assert res["needs_admin"] is False
        assert isinstance(res["duration_s"], float)
        assert len(commands) == 2
        assert Path(commands[0][0][0]).name.lower() in {"net", "net.exe"}
        assert commands[0][0][1:] == ["stop", "spooler", "/y"]
        assert commands[0][1] == 15
        assert Path(commands[1][0][0]).name.lower() in {"net", "net.exe"}
        assert commands[1][0][1:] == ["start", "spooler"]
        assert commands[1][1] == 15

        # Stop exit code 2 (already stopped) should still start spooler and succeed.
        monkeypatch.setattr(
            fixes,
            "run_cmd",
            lambda cmd, **_kw: (2, "The Print Spooler service is not started.")
            if cmd[1] == "stop"
            else (0, "The Print Spooler service was started successfully."),
        )
        res_stopped = run_safe_fix("restart_print_spooler")
        assert res_stopped["ok"] is True
        assert "already stopped" in res_stopped["output"]

        # Start failure returns ok=False and does not falsely claim "(already stopped)".
        monkeypatch.setattr(
            fixes,
            "run_cmd",
            lambda cmd, **_kw: (2, "System error 5") if cmd[1] == "stop" else (2, "System error 1068"),
        )
        res_fail = run_safe_fix("restart_print_spooler")
        assert res_fail["ok"] is False
        assert "already stopped" not in res_fail["output"]

    def test_check_windows_image_success_and_failure(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(fixes, "is_user_admin", lambda: True)
        captured: list[tuple[list[str], int]] = []

        def fake_run_cmd(cmd: list[str], timeout: int = 15, **_kw: Any) -> tuple[int, str]:
            captured.append((cmd, timeout))
            return 0, "No component store corruption detected."

        monkeypatch.setattr(fixes, "run_cmd", fake_run_cmd)
        res = run_safe_fix("check_windows_image")
        assert res["action_id"] == "check_windows_image"
        assert res["ok"] is True
        assert res["needs_admin"] is False
        assert isinstance(res["duration_s"], float)
        assert len(captured) == 1
        assert Path(captured[0][0][0]).name.lower() in {"dism", "dism.exe"}
        assert captured[0][0][1:] == ["/Online", "/Cleanup-Image", "/CheckHealth"]
        assert captured[0][1] == 30
        assert "No component store corruption detected." in res["output"]

        monkeypatch.setattr(fixes, "run_cmd", lambda *_a, **_kw: (87, "DISM error"))
        res_fail = run_safe_fix("check_windows_image")
        assert res_fail["ok"] is False
        assert "DISM error" in res_fail["output"]


class TestRecommendedFixesForReport:
    def test_none_empty_and_healthy_reports(self) -> None:
        assert recommended_fixes_for_report(None) == []
        assert recommended_fixes_for_report({}) == []
        assert recommended_fixes_for_report(
            {
                "findings": [
                    {
                        "severity": "OK",
                        "category": "All Good",
                        "title": "Everything looks healthy",
                        "fix_action": None,
                    }
                ]
            }
        ) == []

    def test_full_system_drive_recommends_clear_temp(self) -> None:
        report = {
            "findings": [
                {
                    "severity": "CRITICAL",
                    "category": "Storage",
                    "title": "System drive C: is almost full",
                    "fix_action": "clear_temp",
                }
            ]
        }
        assert recommended_fixes_for_report(report) == ["clear_temp"]

    def test_slow_dns_recommends_open_network_settings_not_flush_dns(self) -> None:
        report = {
            "findings": [
                {
                    "severity": "WARNING",
                    "category": "DNS Speed",
                    "title": "Faster DNS available",
                    "fix_action": None,
                }
            ]
        }
        recs = recommended_fixes_for_report(report)
        assert recs == ["open_network_settings"]
        assert "flush_dns" not in recs

    def test_unresponsive_dns_recommends_settings_and_recheck(self) -> None:
        report = {
            "findings": [
                {
                    "severity": "CRITICAL",
                    "category": "DNS",
                    "title": "Current DNS server is not responding",
                    "fix_action": None,
                }
            ]
        }
        assert recommended_fixes_for_report(report) == ["open_network_settings", "quick_recheck"]

    def test_critical_network_and_isp_failures_include_stack_reset(self) -> None:
        net_report = {
            "findings": [
                {
                    "severity": "CRITICAL",
                    "category": "Network",
                    "title": "No connection to your router or internet",
                    "fix_action": "renew_dhcp",
                }
            ]
        }
        recs = recommended_fixes_for_report(net_report)
        assert recs == ["renew_dhcp", "quick_recheck", "clear_arp_netbios", "reset_network_stack"]

        isp_report = {
            "findings": [
                {
                    "severity": "CRITICAL",
                    "category": "Internet / ISP",
                    "title": "Router is reachable, but internet is down",
                    "fix_action": None,
                }
            ]
        }
        isp_recs = recommended_fixes_for_report(isp_report)
        assert isp_recs == ["quick_recheck", "renew_dhcp", "clear_arp_netbios", "reset_network_stack"]

    def test_warning_network_categories_omit_stack_reset(self) -> None:
        for cat in ("Internet", "Wi-Fi / Router", "Firewall"):
            recs = recommended_fixes_for_report(
                {"findings": [{"severity": "WARNING", "category": cat, "fix_action": None}]}
            )
            assert recs == ["quick_recheck", "renew_dhcp", "clear_arp_netbios"]
            assert "reset_network_stack" not in recs

    def test_windows_health_recommends_dism_check(self) -> None:
        report = {
            "findings": [
                {
                    "severity": "WARNING",
                    "category": "Windows Health",
                    "title": "2 critical Windows error(s) in last 48h",
                    "fix_action": None,
                }
            ]
        }
        assert recommended_fixes_for_report(report) == ["check_windows_image"]

    def test_deduplicates_and_filters_invalid_fix_actions(self) -> None:
        report = {
            "findings": [
                {"severity": "OK", "category": "Storage", "fix_action": "clear_temp"},
                {"severity": "WARNING", "category": "Storage", "fix_action": "not_a_real_fix"},
                {"severity": "WARNING", "category": "DNS Speed", "fix_action": None},
                {"severity": "CRITICAL", "category": "DNS", "fix_action": None},
                {"severity": "WARNING", "category": "Windows Health", "fix_action": "check_windows_image"},
            ]
        }
        assert recommended_fixes_for_report(report) == [
            "open_network_settings",
            "quick_recheck",
            "check_windows_image",
        ]
