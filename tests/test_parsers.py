"""Unit tests for pure Windows ping and traceroute output parsers."""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

import pytest

from winnet.core import shell
from winnet.core.connectivity import parse_ping_output, parse_tracert_output


class TestParsePingOutput:
    def test_english_normal_output(self) -> None:
        sample = """
Pinging 1.1.1.1 with 32 bytes of data:
Reply from 1.1.1.1: bytes=32 time=10ms TTL=58
Reply from 1.1.1.1: bytes=32 time=14ms TTL=58
Reply from 1.1.1.1: bytes=32 time=12ms TTL=58
Reply from 1.1.1.1: bytes=32 time=16ms TTL=58

Ping statistics for 1.1.1.1:
    Packets: Sent = 4, Received = 4, Lost = 0 (0% loss),
"""
        res = parse_ping_output(sample, returncode=0)
        assert res["reachable"] is True
        assert res["loss_pct"] == 0
        assert res["min_ms"] == 10.0
        assert res["max_ms"] == 16.0
        assert res["avg_ms"] == 13.0
        # Consecutive diffs: |14-10|=4, |12-14|=2, |16-12|=4 -> avg 3.3
        assert res["jitter_ms"] == 3.3

    def test_english_sub_millisecond_and_partial_loss(self) -> None:
        sample = """
Pinging 192.168.1.1 with 32 bytes of data:
Reply from 192.168.1.1: bytes=32 time<1ms TTL=64
Request timed out.
Reply from 192.168.1.1: bytes=32 time=2ms TTL=64
Reply from 192.168.1.1: bytes=32 time<1ms TTL=64

Ping statistics for 192.168.1.1:
    Packets: Sent = 4, Received = 3, Lost = 1 (25% loss),
"""
        res = parse_ping_output(sample, returncode=0)
        assert res["reachable"] is True
        assert res["loss_pct"] == 25
        assert res["min_ms"] == 0.5
        assert res["max_ms"] == 2.0
        assert res["avg_ms"] == 1.0
        assert res["jitter_ms"] == 1.5

    def test_full_packet_loss(self) -> None:
        sample = """
Pinging 192.0.2.1 with 32 bytes of data:
Request timed out.
Request timed out.
Request timed out.
Request timed out.

Ping statistics for 192.0.2.1:
    Packets: Sent = 4, Received = 0, Lost = 4 (100% loss),
"""
        res = parse_ping_output(sample, returncode=1)
        assert res["reachable"] is False
        assert res["loss_pct"] == 100
        assert res["min_ms"] is None
        assert res["avg_ms"] is None
        assert res["max_ms"] is None
        assert res["jitter_ms"] is None

    def test_romanian_output(self) -> None:
        sample = """
Se testează 1.1.1.1 cu 32 octeți de date:
Răspuns de la 1.1.1.1: octeți=32 timp=11ms TTL=58
Răspuns de la 1.1.1.1: octeți=32 timp=13ms TTL=58
Răspuns de la 1.1.1.1: octeți=32 timp<1ms TTL=58

Statistici ping pentru 1.1.1.1:
    Pachete: Trimise = 3, Primite = 3, Pierdute = 0 (0% pierdere),
"""
        res = parse_ping_output(sample, returncode=0)
        assert res["reachable"] is True
        assert res["loss_pct"] == 0
        assert res["min_ms"] == 0.5
        assert res["max_ms"] == 13.0
        assert res["avg_ms"] == 8.2

    def test_german_output_with_comma_decimals(self) -> None:
        sample = """
Ping wird ausgeführt für 1.1.1.1 mit 32 Bytes Daten:
Antwort von 1.1.1.1: Bytes=32 Zeit=12,5ms TTL=58
Antwort von 1.1.1.1: Bytes=32 Zeit=14,5ms TTL=58
Antwort von 1.1.1.1: Bytes=32 Zeit=13,5ms TTL=58

Ping-Statistik für 1.1.1.1:
    Pakete: Gesendet = 3, Empfangen = 3, Verloren = 0
    (0% Verlust),
"""
        res = parse_ping_output(sample, returncode=0)
        assert res["reachable"] is True
        assert res["loss_pct"] == 0
        assert res["min_ms"] == 12.5
        assert res["max_ms"] == 14.5
        assert res["avg_ms"] == 13.5
        assert res["jitter_ms"] == 1.5

    def test_french_output_with_perte_prefix(self) -> None:
        sample = """
Envoi d'une requête 'ping' sur 1.1.1.1 avec 32 octets de données :
Réponse de 1.1.1.1 : octets=32 temps=10 ms TTL=58
Délai d'attente de la demande dépassé.
Réponse de 1.1.1.1 : octets=32 temps=14 ms TTL=58
Délai d'attente de la demande dépassé.

Statistiques Ping pour 1.1.1.1:
    Paquets : envoyés = 4, reçus = 2, perdus = 2 (perte 50%),
"""
        res = parse_ping_output(sample, returncode=0)
        assert res["reachable"] is True
        assert res["loss_pct"] == 50
        assert res["min_ms"] == 10.0
        assert res["max_ms"] == 14.0
        assert res["avg_ms"] == 12.0
        assert res["jitter_ms"] == 4.0

    def test_empty_output(self) -> None:
        res = parse_ping_output("", returncode=-1)
        assert res["reachable"] is False
        assert res["loss_pct"] == 100
        assert res["avg_ms"] is None


class TestParseTracertOutput:
    SAMPLE_TRACERT = """
Tracing route to 1.1.1.1 over a maximum of 8 hops

  1    <1 ms    <1 ms     1 ms  192.168.1.1
  2     5 ms     *        7 ms  10.20.30.40
  3     *        *        *     Request timed out.
  4    12 ms    13 ms    11 ms  1.1.1.1

Trace complete.
"""

    def test_normal_and_timeout_hops(self) -> None:
        hops = parse_tracert_output(self.SAMPLE_TRACERT, sanitize=False)
        assert len(hops) == 4
        assert hops[0] == {"hop": 1, "ip": "192.168.1.1", "avg_ms": 0.7, "status": "OK"}
        assert hops[1] == {"hop": 2, "ip": "10.20.30.40", "avg_ms": 6.0, "status": "OK"}
        assert hops[2] == {"hop": 3, "ip": "*", "avg_ms": None, "status": "TIMEOUT"}
        assert hops[3] == {"hop": 4, "ip": "1.1.1.1", "avg_ms": 12.0, "status": "OK"}

    def test_sanitize_masks_first_two_hops_only(self) -> None:
        hops = parse_tracert_output(self.SAMPLE_TRACERT, sanitize=True)
        assert hops[0]["ip"] == "192.168.1.xxx"
        assert hops[1]["ip"] == "10.20.30.xxx"
        assert hops[2]["ip"] == "*"
        assert hops[3]["ip"] == "1.1.1.1"

    def test_ipv6_hop_sanitization(self) -> None:
        sample = """
  1     1 ms     1 ms     1 ms  2001:db8:85a3::8a2e:370:7334
  3     9 ms     8 ms    10 ms  2606:4700:4700::1111
"""
        hops = parse_tracert_output(sample, sanitize=True)
        assert len(hops) == 2
        assert hops[0]["ip"] == "2001:db8:85a3:xxxx:xxxx:xxxx:xxxx:xxxx"
        assert hops[1]["ip"] == "2606:4700:4700::1111"


class TestShellHelpers:
    def test_run_cmd_preserves_partial_output_on_timeout(self, monkeypatch: pytest.MonkeyPatch) -> None:
        partial_bytes = (
            b"  1     1 ms     1 ms     1 ms  192.168.1.1\r\n"
            b"  2     8 ms     9 ms     7 ms  1.1.1.1\r\n"
        )

        def fake_run(*_args: Any, **_kwargs: Any) -> Any:
            raise subprocess.TimeoutExpired(cmd=["tracert"], timeout=22, output=partial_bytes, stderr=b"")

        monkeypatch.setattr(shell.subprocess, "run", fake_run)
        code, out = shell.run_cmd(["tracert", "-d", "1.1.1.1"], timeout=22)
        assert code == -1
        hops = parse_tracert_output(out)
        assert len(hops) == 2
        assert hops[0]["ip"] == "192.168.1.1"
        assert hops[1]["ip"] == "1.1.1.1"

    def test_ps_script_path_prefers_meipass(self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
        monkeypatch.setattr(shell.sys, "_MEIPASS", str(tmp_path), raising=False)
        resolved = shell.ps_script_path("collect_system.ps1")
        assert resolved == tmp_path / "winnet" / "core" / "scripts" / "collect_system.ps1"
