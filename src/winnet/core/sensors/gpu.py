"""Composite live GPU sensor orchestrating PDH utilization and vendor backends."""

from __future__ import annotations

from ..models import LiveGpuSample
from .gpu_amd import AmdAdlBackend
from .gpu_intel import IntelIgclBackend
from .gpu_nvidia import NvidiaNvmlBackend
from .gpu_pdh import PdhGpuUtilSensor, get_primary_gpu_name_fast
from .protocol import GpuVendorBackend


class LiveGpuSensor:
    """In-process GPU utilization and temperature reader via PDH and vendor DLLs (NVML, ADL2, IGCL)."""

    def __init__(self, *, vendor_backend: GpuVendorBackend | None = None) -> None:
        self.gpu_name = get_primary_gpu_name_fast()
        self._pdh = PdhGpuUtilSensor()
        self._vendor: GpuVendorBackend | None = vendor_backend
        if self._vendor is None:
            self._vendor = self._probe_vendor_backend()
        if self._vendor is not None and self._vendor.device_name:
            self.gpu_name = self._vendor.device_name

    @staticmethod
    def _probe_vendor_backend() -> GpuVendorBackend | None:
        for backend_cls in (NvidiaNvmlBackend, AmdAdlBackend, IntelIgclBackend):
            backend = backend_cls()
            if backend.active:
                return backend
        return None

    def sample(self) -> LiveGpuSample:
        util_pct: float | None = self._pdh.sample()
        temp_c: float | None = None
        if self._vendor is not None:
            v_temp, v_util = self._vendor.sample(need_util=(util_pct is None))
            temp_c = v_temp
            if util_pct is None and v_util is not None:
                util_pct = v_util
        return {
            "name": self.gpu_name,
            "util_pct": round(util_pct, 1) if util_pct is not None else 0.0,
            "temp_c": round(temp_c, 1) if temp_c is not None else None,
        }

    def close(self) -> None:
        self._pdh.close()
        if self._vendor is not None:
            self._vendor.close()
            self._vendor = None
