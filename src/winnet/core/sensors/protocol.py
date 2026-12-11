"""Pluggable protocols for temperature sources and GPU vendor telemetry backends."""

from __future__ import annotations

from typing import Protocol, runtime_checkable


@runtime_checkable
class TemperatureSource(Protocol):
    """Pluggable CPU temperature backend."""

    @property
    def name(self) -> str:
        """Human-readable label of the active temperature source."""

    def read(self) -> float | None:
        """Return the current CPU temperature in Celsius, or None if unavailable."""

    def close(self) -> None:
        """Release any native handles held by this source."""


@runtime_checkable
class GpuVendorBackend(Protocol):
    """Pluggable GPU vendor library backend (NVML, ADL2, IGCL)."""

    @property
    def active(self) -> bool:
        """Whether this backend initialized successfully."""

    @property
    def device_name(self) -> str | None:
        """Optional vendor-reported GPU model name."""

    def sample(self, *, need_util: bool) -> tuple[float | None, float | None]:
        """Return (temp_c, util_pct_or_None)."""

    def close(self) -> None:
        """Release any native vendor handles."""
