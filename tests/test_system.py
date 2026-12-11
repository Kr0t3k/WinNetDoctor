"""Unit tests for system disk health explanations, disk temp matching, GPU/PDH helpers, and Wi-Fi bands."""

from __future__ import annotations

import ctypes
from pathlib import Path
from typing import Any

import pytest

from winnet.core import network, system
from winnet.core.sensors import IntelIgclBackend, aggregate_pdh_gpu_util, gpu_intel


def test_disk_health_explanation_unhealthy_with_no_reliability_never_claims_passed() -> None:
    reasons = system._build_disk_health_explanation({
        "name": "Faulty NVMe",
        "health": "Unhealthy",
        "operational_status": "Degraded",
        "wmi_status": "Pred Fail",
        "media": "SSD",
        "bus_type": "NVMe",
        "reliability": None,
    })
    smart_reason = reasons[-1]
    assert "Standard User Mode" in smart_reason["title"]
    assert "passed" not in smart_reason["detail"].lower()
    assert "Extended S.M.A.R.T. reliability counters are unavailable for this drive." in smart_reason["detail"]


def test_disk_health_explanation_healthy_with_no_reliability_mentions_checks_passed() -> None:
    reasons = system._build_disk_health_explanation({
        "name": "Healthy NVMe",
        "health": "Healthy",
        "operational_status": "OK",
        "wmi_status": "OK",
        "media": "SSD",
        "bus_type": "NVMe",
        "reliability": None,
    })
    smart_reason = reasons[-1]
    assert "All standard Windows health and operational checks passed." in smart_reason["detail"]


def test_physical_disk_temp_matching_uses_device_id_and_avoids_empty_or_duplicate_reuse(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        system,
        "run_ps_script_json",
        lambda *_a, **_kw: {
            "physical_disks": [
                {"device_id": "1", "name": "Samsung 980 PRO", "health": "Healthy", "reliability": None},
                {"name": "Samsung 980 PRO", "health": "Healthy", "reliability": None},
                {"name": "", "health": "Healthy", "reliability": None},
            ],
        },
    )
    monkeypatch.setattr(
        system,
        "discover_physical_disks_fast",
        lambda: [
            {"index": 0, "model": "Samsung 980 PRO"},
            {"index": 1, "model": "Samsung 980 PRO"},
            {"index": 2, "model": "WD Black SN850X"},
        ],
    )
    temps_by_idx = {0: (39.0, 70.0), 1: (44.0, 70.0), 2: (51.0, 70.0)}
    monkeypatch.setattr(system, "read_disk_temp_c", lambda idx: temps_by_idx.get(idx, (None, None)))

    info = system.collect_system_and_hardware(sanitize=False)
    pds = info["physical_disks"]
    assert len(pds) == 3
    # Disk 0 in PS output explicitly had device_id="1" -> must get index 1's 44 C.
    assert pds[0]["reliability"] == {"temperature_c": 44}
    # Second identical model must NOT reuse index 1 -> gets index 0's 39 C.
    assert pds[1]["reliability"] == {"temperature_c": 39}
    # Empty name must NEVER falsely match index 2.
    assert pds[2]["reliability"] is None


def test_pdh_gpu_util_groups_by_luid_instead_of_summing_separate_gpus() -> None:
    samples = [
        ("pid_100_luid_0x00000000_0x00010001_phys_0_eng_0_engtype_3D", 40.0),
        ("pid_200_luid_0x00000000_0x00010001_phys_0_eng_0_engtype_3D", 15.0),
        ("pid_300_luid_0x00000000_0x00020002_phys_0_eng_0_engtype_3D", 35.0),
        ("pid_400_luid_0x00000000_0x00020002_phys_0_eng_1_engtype_Copy", 20.0),
    ]
    # GPU 1 has 40 + 15 = 55% on 3D; GPU 2 has 35% on 3D. Must return max(55, 35) = 55.0 (NOT 90.0).
    assert aggregate_pdh_gpu_util(samples) == 55.0


def test_igcl_configures_64bit_argtypes_and_closes_handle_on_failed_init(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    closed_handles: list[Any] = []

    class _FakeFn:
        def __init__(self, impl: Any) -> None:
            self.argtypes: Any = None
            self.restype: Any = None
            self._impl = impl

        def __call__(self, *args: Any) -> Any:
            return self._impl(*args)

    class _FakeIgcl:
        def __init__(self) -> None:
            self.ctlInit = _FakeFn(self._init)
            self.ctlEnumerateDevices = _FakeFn(self._enum_devs)
            self.ctlEnumTemperatureSensors = _FakeFn(lambda *_a: -1)
            self.ctlTemperatureGetState = _FakeFn(lambda *_a: -1)
            self.ctlClose = _FakeFn(self._close)

        def _init(self, _args_ptr: Any, api_out: Any) -> int:
            # Set a 64-bit pointer value exceeding 32-bit signed c_int range.
            ctypes.cast(api_out, ctypes.POINTER(ctypes.c_void_p)).contents.value = 0x00007FF812345678
            return 0

        def _enum_devs(self, _api: Any, _cnt_ptr: Any, _devs: Any) -> int:
            return -1  # Force failure after ctlInit succeeded

        def _close(self, api: Any) -> int:
            closed_handles.append(api.value if isinstance(api, ctypes.c_void_p) else api)
            return 0

    fake_igcl = _FakeIgcl()
    monkeypatch.setattr(gpu_intel.ctypes, "CDLL", lambda *_a, **_kw: fake_igcl)

    sys32 = tmp_path / "System32"
    sys32.mkdir()
    (sys32 / "ControlLib.dll").write_bytes(b"")
    backend = IntelIgclBackend(sys_root=str(tmp_path))

    assert backend.active is False
    assert fake_igcl.ctlInit.argtypes[1] == ctypes.POINTER(ctypes.c_void_p)
    assert fake_igcl.ctlEnumerateDevices.argtypes[0] is ctypes.c_void_p
    assert fake_igcl.ctlEnumTemperatureSensors.argtypes[0] is ctypes.c_void_p
    assert fake_igcl.ctlTemperatureGetState.argtypes[0] is ctypes.c_void_p
    assert fake_igcl.ctlClose.argtypes == [ctypes.c_void_p]
    assert closed_handles == [0x00007FF812345678]


def test_wifi_6ghz_band_classification_from_center_frequency() -> None:
    # Channel 5 on 6 GHz (5975 MHz = 5975000 kHz) must never be misclassified as 2.4 GHz.
    assert network._classify_wifi_band(channel=5, freq_khz=5_975_000, phy_type=10) == "6 GHz"
    assert network._classify_wifi_band(channel=36, freq_khz=5_180_000, phy_type=10) == "5 GHz"
    assert network._classify_wifi_band(channel=6, freq_khz=2_437_000, phy_type=10) == "2.4 GHz"
    assert network._classify_wifi_band(channel=197, freq_khz=None, phy_type=10) == "6 GHz"
