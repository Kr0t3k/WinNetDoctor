"""Prioritized CPU temperature orchestrator over pluggable TemperatureSource backends."""

from __future__ import annotations

from collections.abc import Sequence

from .cpu_temp_acpi import AcpiThermalZoneSource
from .cpu_temp_coretemp import CoreTempSource
from .cpu_temp_hwinfo import HwInfoSource
from .cpu_temp_pawnio import PawnIoCpuTempSource
from .protocol import TemperatureSource


class LiveCpuTempSensor:
    """
    Zero-subprocess live CPU temperature reader with prioritized pluggable backends:
      1. PawnIO signed kernel driver (IntelMSR / AMDFamily17) — standalone die temp, no helper app.
      2. Core Temp shared memory ('CoreTempMappingObject').
      3. HWiNFO64 shared memory ('Global\\HWiNFO_SENS_SM2').
      4. Windows native PDH '\\Thermal Zone Information(*)\\High Precision Temperature'
         (with '\\Temperature' fallback and BIOS static-stub filtering).
    """

    def __init__(
        self,
        sources: Sequence[TemperatureSource] | None = None,
        *,
        fallback_status: str | None = None,
    ) -> None:
        self._pawnio: PawnIoCpuTempSource | None = None
        self._fallback_status = fallback_status
        if sources is not None:
            self._sources: tuple[TemperatureSource, ...] = tuple(sources)
        else:
            pawnio = PawnIoCpuTempSource()
            self._pawnio = pawnio
            self._sources = (
                pawnio,
                CoreTempSource(),
                HwInfoSource(),
                AcpiThermalZoneSource(),
            )

    def sample(self) -> tuple[float | None, str, str]:
        """Return (temp_c, source_name, status) from the first working temperature source."""
        for source in self._sources:
            temp = source.read()
            if temp is not None:
                return temp, source.name, "ok"
        if self._fallback_status is not None:
            return None, "", self._fallback_status
        status = self._pawnio.status if self._pawnio is not None else "unavailable"
        return None, "", status

    def close(self) -> None:
        for source in self._sources:
            source.close()
