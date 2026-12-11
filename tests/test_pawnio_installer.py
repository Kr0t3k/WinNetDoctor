"""Unit tests for the SHA-256 verified PawnIO driver installer."""

from __future__ import annotations

import hashlib
import io
import subprocess
from pathlib import Path

import pytest

from winnet.core import pawnio_installer


def test_verify_sha256_matches_and_rejects(tmp_path: Path) -> None:
    sample = tmp_path / "payload.bin"
    data = b"winnet-doctor-pawnio-test-payload"
    sample.write_bytes(data)
    expected = hashlib.sha256(data).hexdigest()

    assert pawnio_installer.verify_sha256(sample, expected) is True
    assert pawnio_installer.verify_sha256(sample, expected.upper()) is True
    assert pawnio_installer.verify_sha256(sample, "0" * 64) is False


def test_download_and_verify_pawnio_rejects_tampered_download_and_cleans_up(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    class _FakeResp(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *_a):
            self.close()

    monkeypatch.setattr(pawnio_installer, "resource_path", lambda *_p: tmp_path / "nonexistent.exe")
    monkeypatch.setattr(pawnio_installer.urllib.request, "urlopen", lambda *_a, **_kw: _FakeResp(b"tampered-bytes"))

    dest = tmp_path / "dl"
    with pytest.raises(RuntimeError, match="SHA-256 mismatch"):
        pawnio_installer.download_and_verify_pawnio(dest_dir=dest)
    assert not (dest / "PawnIO_setup.exe").exists()


def test_download_and_verify_pawnio_accepts_matching_hash(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    payload = b"verified-installer-bytes"
    digest = hashlib.sha256(payload).hexdigest()

    class _FakeResp(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *_a):
            self.close()

    monkeypatch.setattr(pawnio_installer, "resource_path", lambda *_p: tmp_path / "nonexistent.exe")
    monkeypatch.setattr(pawnio_installer, "PAWNIO_SHA256", digest)
    monkeypatch.setattr(pawnio_installer.urllib.request, "urlopen", lambda *_a, **_kw: _FakeResp(payload))

    dest = tmp_path / "dl"
    path, owns_dir = pawnio_installer.download_and_verify_pawnio(dest_dir=dest)
    assert path == dest / "PawnIO_setup.exe"
    assert owns_dir is False
    assert path.read_bytes() == payload


def test_install_pawnio_driver_elevated_success_and_reboot_code(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    installer = tmp_path / "PawnIO_setup.exe"
    payload = b"fake-signed-setup"
    installer.write_bytes(payload)
    monkeypatch.setattr(pawnio_installer, "PAWNIO_SHA256", hashlib.sha256(payload).hexdigest())
    monkeypatch.setattr(pawnio_installer, "is_user_admin", lambda: True)
    monkeypatch.setattr(pawnio_installer.sys, "platform", "win32")

    calls: list[list[str]] = []

    def _fake_run(cmd, **_kw):
        calls.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

    monkeypatch.setattr(pawnio_installer.subprocess, "run", _fake_run)
    res = pawnio_installer.install_pawnio_driver(installer_path=installer)
    assert res["ok"] is True
    assert res["reboot_required"] is False
    assert calls == [[str(installer), "-install", "-silent"]]

    # Exit code 3010 (ERROR_SUCCESS_REBOOT_REQUIRED)
    monkeypatch.setattr(
        pawnio_installer.subprocess,
        "run",
        lambda cmd, **_kw: subprocess.CompletedProcess(cmd, 3010, stdout="", stderr=""),
    )
    res_reboot = pawnio_installer.install_pawnio_driver(installer_path=installer)
    assert res_reboot["ok"] is True
    assert res_reboot["reboot_required"] is True


def test_install_pawnio_driver_uac_cancelled(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    installer = tmp_path / "PawnIO_setup.exe"
    payload = b"fake-signed-setup"
    installer.write_bytes(payload)
    monkeypatch.setattr(pawnio_installer, "PAWNIO_SHA256", hashlib.sha256(payload).hexdigest())
    monkeypatch.setattr(pawnio_installer, "is_user_admin", lambda: False)
    monkeypatch.setattr(pawnio_installer.sys, "platform", "win32")
    monkeypatch.setattr(pawnio_installer, "_run_elevated_and_wait", lambda *_a, **_kw: (1223, "cancelled"))

    res = pawnio_installer.install_pawnio_driver(installer_path=installer)
    assert res["ok"] is False
    assert res["cancelled"] is True
