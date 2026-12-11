"""Unit tests for CPU temperature parsers in winnet.core.live_monitor."""

from __future__ import annotations

import struct
from pathlib import Path

import pytest

from winnet.core.sensors import (
    CORETEMP_MIN_BYTES as _CORETEMP_MIN_BYTES,
)
from winnet.core.sensors import (
    HWINFO_HEADER_FMT as _HWINFO_HEADER_FMT,
)
from winnet.core.sensors import (
    HWINFO_HEADER_SIZE as _HWINFO_HEADER_SIZE,
)
from winnet.core.sensors import (
    HWINFO_SIGNATURE as _HWINFO_SIGNATURE,
)
from winnet.core.sensors import (
    LiveCpuTempSensor,
    TemperatureSource,
)
from winnet.core.sensors import (
    parse_amd_smn_tctl as _parse_amd_smn_tctl,
)
from winnet.core.sensors import (
    parse_coretemp_buffer as _parse_coretemp_buffer,
)
from winnet.core.sensors import (
    parse_hwinfo_buffer as _parse_hwinfo_buffer,
)
from winnet.core.sensors import (
    parse_intel_msr_temp as _parse_intel_msr_temp,
)
from winnet.core.sensors import (
    parse_pdh_thermal_samples as _parse_pdh_thermal_samples,
)


def _make_coretemp_buf(
    temps: list[float],
    *,
    tj_max: int = 100,
    fahrenheit: bool = False,
    delta_to_tjmax: bool = False,
) -> bytes:
    buf = bytearray(_CORETEMP_MIN_BYTES)
    struct.pack_into("<I", buf, 1024, tj_max)
    struct.pack_into("<II", buf, 1536, len(temps), 1)
    for idx, val in enumerate(temps):
        struct.pack_into("<f", buf, 1544 + idx * 4, val)
    buf[2684] = 1 if fahrenheit else 0
    buf[2685] = 1 if delta_to_tjmax else 0
    return bytes(buf)


def _make_hwinfo_buf(
    sensor_name: str,
    reading_label: str,
    value: float,
    *,
    sig: int = _HWINFO_SIGNATURE,
    reading_type: int = 1,
    extra_pad: int = 0,
) -> bytes:
    sens_sz = 264 + extra_pad
    ent_sz = 316 + extra_pad
    sens_off = _HWINFO_HEADER_SIZE
    ent_off = sens_off + sens_sz
    buf = bytearray(ent_off + ent_sz)
    struct.pack_into(_HWINFO_HEADER_FMT, buf, 0, sig, 1, 1, 0, sens_off, sens_sz, 1, ent_off, ent_sz, 1)

    s_bytes = sensor_name.encode("latin-1")[:127]
    buf[sens_off + 8 : sens_off + 8 + len(s_bytes)] = s_bytes
    buf[sens_off + 136 : sens_off + 136 + len(s_bytes)] = s_bytes

    struct.pack_into("<III", buf, ent_off, reading_type, 0, 1)
    l_bytes = reading_label.encode("latin-1")[:127]
    buf[ent_off + 12 : ent_off + 12 + len(l_bytes)] = l_bytes
    buf[ent_off + 140 : ent_off + 140 + len(l_bytes)] = l_bytes
    struct.pack_into("<d", buf, ent_off + 284, value)
    return bytes(buf)


def test_parse_intel_msr_temp_reads_tjmax_and_delta() -> None:
    tj_raw = 105 << 16  # TjMax = 105 C
    status_raw = (1 << 31) | (48 << 16)  # valid=1, delta=48 -> 57.0 C
    assert _parse_intel_msr_temp(tj_raw, status_raw) == 57.0


def test_parse_intel_msr_temp_defaults_tjmax_and_checks_valid_bit() -> None:
    status_valid = (1 << 31) | (54 << 16)  # fallback TjMax=100 -> 46.0 C
    assert _parse_intel_msr_temp(None, status_valid) == 46.0
    status_invalid = 54 << 16  # bit 31 = 0
    assert _parse_intel_msr_temp(100 << 16, status_invalid) is None


def test_parse_amd_smn_tctl_normal_and_offset() -> None:
    # 55.0 C -> 55 / 0.125 = 440 -> 440 << 21
    assert _parse_amd_smn_tctl(440 << 21) == 55.0
    # With bit 19 (RANGE_SEL = -49 C): raw 800 * 0.125 = 100 - 49 = 51.0 C
    assert _parse_amd_smn_tctl((800 << 21) | (1 << 19)) == 51.0


def test_parse_hwinfo_buffer_reads_cpu_package_and_handles_v8_stride() -> None:
    raw = _make_hwinfo_buf("CPU [#0]: Intel Core i5-9600KF: DTS", "CPU Package", 53.5, extra_pad=32)
    assert _parse_hwinfo_buffer(raw) == 53.5

    dead = _make_hwinfo_buf("CPU", "CPU Package", 53.5, sig=0x44414544)
    assert _parse_hwinfo_buffer(dead) is None


def test_parse_pdh_thermal_high_precision_prefers_cpu_zone() -> None:
    samples = [
        (r"\_tz.tz00", 3010.0),  # 27.85 C
        (r"\_tz.cpu0", 3255.0),  # 52.35 C
        (r"\_tz.pch0", 3400.0),  # 66.85 C (non-CPU, should not override CPU-named zone)
    ]
    assert _parse_pdh_thermal_samples(samples, high_precision=True) == 52.4


def test_parse_pdh_thermal_fallback_and_kelvin() -> None:
    samples = [
        (r"\_tz.tz00", 318.0),  # 44.85 C
        (r"\_tz.tz01", 321.0),  # 47.85 C
    ]
    assert _parse_pdh_thermal_samples(samples, high_precision=False) == 47.9


def test_parse_pdh_thermal_rejects_bios_static_stub_pair() -> None:
    assert _parse_pdh_thermal_samples([(r"\_tz.tz00", 3010.0), (r"\_tz.tz01", 3030.0)], high_precision=True) is None
    assert _parse_pdh_thermal_samples([(r"\_tz.tz00", 301.0), (r"\_tz.tz01", 303.0)], high_precision=False) is None


def test_parse_pdh_thermal_rejects_out_of_range_values() -> None:
    samples = [
        (r"\_tz.tz00", 0.0),
        (r"\_tz.tz01", 99999.0),
        (r"\_tz.tz02", 273.15),  # 0 C, below valid 10 C floor
    ]
    assert _parse_pdh_thermal_samples(samples, high_precision=True) is None


def test_parse_coretemp_celsius_peak() -> None:
    raw = _make_coretemp_buf([44.0, 51.5, 48.0, 49.0])
    assert _parse_coretemp_buffer(raw) == 51.5


def test_parse_coretemp_delta_to_tjmax() -> None:
    raw = _make_coretemp_buf([52.0, 41.0], tj_max=100, delta_to_tjmax=True)
    assert _parse_coretemp_buffer(raw) == 59.0


def test_parse_coretemp_fahrenheit() -> None:
    raw = _make_coretemp_buf([104.0, 122.0], fahrenheit=True)
    assert _parse_coretemp_buffer(raw) == 50.0


def test_parse_coretemp_rejects_short_or_invalid_buffer() -> None:
    assert _parse_coretemp_buffer(b"too-short") is None
    assert _parse_coretemp_buffer(bytes(_CORETEMP_MIN_BYTES)) is None


def test_gpu_probe_never_loads_bare_dll_names(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    from winnet.core import live_monitor
    from winnet.core.sensors import gpu_amd, gpu_intel, gpu_nvidia

    cdll_calls: list[tuple[str, int | None]] = []

    def fake_cdll(name: str, *args: object, **kwargs: object) -> object:
        cdll_calls.append((str(name), kwargs.get("winmode") if isinstance(kwargs.get("winmode"), int) else None))
        raise OSError("missing")

    # Point SYSTEMROOT and PROGRAMFILES to an empty temp dir so no vendor DLLs exist.
    monkeypatch.setenv("SYSTEMROOT", str(tmp_path / "Windows"))
    monkeypatch.setenv("PROGRAMFILES", str(tmp_path / "ProgramFiles"))
    for mod in (gpu_nvidia, gpu_amd, gpu_intel):
        monkeypatch.setattr(mod.ctypes, "CDLL", fake_cdll)

    mon = live_monitor.LiveResourceMonitor()
    try:
        # Must never attempt bare relative loads like "nvml.dll", "atiadlxx.dll", or "ControlLib.dll".
        for dll_name, _winmode in cdll_calls:
            assert Path(dll_name).is_absolute(), f"Bare DLL load attempted: {dll_name!r}"
    finally:
        mon.close()


def test_live_cpu_temp_sensor_priority_and_protocol() -> None:
    class _StubSource:
        def __init__(self, label: str, value: float | None) -> None:
            self._label = label
            self._value = value
            self.closed = False

        @property
        def name(self) -> str:
            return self._label

        def read(self) -> float | None:
            return self._value

        def close(self) -> None:
            self.closed = True

    s1 = _StubSource("Primary", None)
    s2 = _StubSource("Secondary", 54.5)
    assert isinstance(s1, TemperatureSource)
    sensor = LiveCpuTempSensor([s1, s2], fallback_status="driver_missing")
    assert sensor.sample() == (54.5, "Secondary", "ok")
    sensor.close()
    assert s1.closed and s2.closed

    empty = LiveCpuTempSensor([_StubSource("Empty", None)], fallback_status="needs_admin")
    assert empty.sample() == (None, "", "needs_admin")
