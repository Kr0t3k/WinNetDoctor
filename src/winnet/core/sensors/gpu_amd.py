"""AMD ADL2 GPU temperature and utilization backend (System32 absolute path only)."""

from __future__ import annotations

import ctypes
import logging
import os
import sys
from typing import Any

from ._win32 import LOAD_LIBRARY_SEARCH_SYSTEM32, WIN32_ERRORS, get_msvcrt

logger = logging.getLogger(__name__)


class _ADLTemperature(ctypes.Structure):
    _fields_ = [("iSize", ctypes.c_int), ("iTemperature", ctypes.c_int)]


class _ADLPMActivity(ctypes.Structure):
    _fields_ = [
        ("iSize", ctypes.c_int),
        ("iEngineClock", ctypes.c_int),
        ("iMemoryClock", ctypes.c_int),
        ("iVddc", ctypes.c_int),
        ("iActivityPercent", ctypes.c_int),
        ("iCurrentPerformanceLevel", ctypes.c_int),
        ("iCurrentBusSpeed", ctypes.c_int),
        ("iCurrentBusLanes", ctypes.c_int),
        ("iMaximumBusLanes", ctypes.c_int),
        ("iReserved", ctypes.c_int),
    ]


class _ADLSingleSensorData(ctypes.Structure):
    _fields_ = [("supported", ctypes.c_int), ("value", ctypes.c_int)]


class _ADLPMLogDataOutput(ctypes.Structure):
    _fields_ = [("size", ctypes.c_int), ("sensors", _ADLSingleSensorData * 256)]


_ADL_MALLOC_CB_TYPE = ctypes.CFUNCTYPE(ctypes.c_void_p, ctypes.c_int)


def _configure_adl(adl: Any) -> None:
    adl.ADL2_Main_Control_Create.argtypes = [
        _ADL_MALLOC_CB_TYPE,
        ctypes.c_int,
        ctypes.POINTER(ctypes.c_void_p),
    ]
    adl.ADL2_Main_Control_Create.restype = ctypes.c_int

    adl.ADL2_Adapter_NumberOfAdapters_Get.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_int)]
    adl.ADL2_Adapter_NumberOfAdapters_Get.restype = ctypes.c_int

    if hasattr(adl, "ADL2_Adapter_Active_Get"):
        adl.ADL2_Adapter_Active_Get.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.POINTER(ctypes.c_int)]
        adl.ADL2_Adapter_Active_Get.restype = ctypes.c_int

    if hasattr(adl, "ADL2_OverdriveN_Temperature_Get"):
        adl.ADL2_OverdriveN_Temperature_Get.argtypes = [
            ctypes.c_void_p,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.POINTER(ctypes.c_int),
        ]
        adl.ADL2_OverdriveN_Temperature_Get.restype = ctypes.c_int

    if hasattr(adl, "ADL2_Overdrive5_Temperature_Get"):
        adl.ADL2_Overdrive5_Temperature_Get.argtypes = [
            ctypes.c_void_p,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.POINTER(_ADLTemperature),
        ]
        adl.ADL2_Overdrive5_Temperature_Get.restype = ctypes.c_int

    if hasattr(adl, "ADL2_Overdrive5_CurrentActivity_Get"):
        adl.ADL2_Overdrive5_CurrentActivity_Get.argtypes = [
            ctypes.c_void_p,
            ctypes.c_int,
            ctypes.POINTER(_ADLPMActivity),
        ]
        adl.ADL2_Overdrive5_CurrentActivity_Get.restype = ctypes.c_int

    if hasattr(adl, "ADL2_New_QueryPMLogData_Get"):
        adl.ADL2_New_QueryPMLogData_Get.argtypes = [
            ctypes.c_void_p,
            ctypes.c_int,
            ctypes.POINTER(_ADLPMLogDataOutput),
        ]
        adl.ADL2_New_QueryPMLogData_Get.restype = ctypes.c_int

    adl.ADL2_Main_Control_Destroy.argtypes = [ctypes.c_void_p]
    adl.ADL2_Main_Control_Destroy.restype = ctypes.c_int


class AmdAdlBackend:
    """AMD ADL2 telemetry backend loaded strictly from System32."""

    def __init__(self, sys_root: str | None = None) -> None:
        self._adl: Any = None
        self._ctx = ctypes.c_void_p()
        self._adapter_idx: int | None = None
        self._malloc_cb: Any = None
        self._ok = False
        if sys.platform != "win32":
            return

        root = sys_root if sys_root is not None else os.environ.get("SYSTEMROOT", r"C:\Windows")
        adl_path = os.path.join(root, "System32", "atiadlxx.dll")
        if not os.path.isfile(adl_path):
            return

        created = False
        adl: Any = None
        try:
            adl = ctypes.CDLL(adl_path, winmode=LOAD_LIBRARY_SEARCH_SYSTEM32)
            _configure_adl(adl)
            msvcrt = get_msvcrt()
            if msvcrt is None:
                raise OSError("msvcrt unavailable")

            @_ADL_MALLOC_CB_TYPE
            def _adl_alloc(size: int) -> Any:
                return msvcrt.malloc(max(1, size))

            self._malloc_cb = _adl_alloc
            if adl.ADL2_Main_Control_Create(self._malloc_cb, 1, ctypes.byref(self._ctx)) == 0:
                created = True
                num = ctypes.c_int(0)
                if adl.ADL2_Adapter_NumberOfAdapters_Get(self._ctx, ctypes.byref(num)) == 0 and num.value > 0:
                    if hasattr(adl, "ADL2_Adapter_Active_Get"):
                        for idx in range(min(num.value, 16)):
                            active = ctypes.c_int(0)
                            if (
                                adl.ADL2_Adapter_Active_Get(self._ctx, idx, ctypes.byref(active)) == 0
                                and active.value
                            ):
                                self._adapter_idx = idx
                                break
                    if self._adapter_idx is None:
                        self._adapter_idx = 0
                    self._adl = adl
                    self._ok = True
        except WIN32_ERRORS as exc:
            logger.debug("AMD ADL2 unavailable: %s", exc)
            self._ok = False
        finally:
            if created and not self._ok and adl is not None:
                try:
                    adl.ADL2_Main_Control_Destroy(self._ctx)
                except WIN32_ERRORS as exc:
                    logger.debug("ADL2_Main_Control_Destroy cleanup after failed init failed: %s", exc)
                self._ctx = ctypes.c_void_p()

    @property
    def active(self) -> bool:
        return self._ok

    @property
    def device_name(self) -> str | None:
        return None

    def sample(self, *, need_util: bool) -> tuple[float | None, float | None]:
        if not self._ok or not self._adl or self._adapter_idx is None:
            return None, None
        idx = self._adapter_idx
        temp_c: float | None = None
        util_pct: float | None = None
        try:
            if hasattr(self._adl, "ADL2_OverdriveN_Temperature_Get"):
                t_odn = ctypes.c_int(0)
                if (
                    self._adl.ADL2_OverdriveN_Temperature_Get(self._ctx, idx, 1, ctypes.byref(t_odn)) == 0
                    and t_odn.value > 0
                ):
                    temp_c = round(t_odn.value / 1000.0, 1)
            if temp_c is None and hasattr(self._adl, "ADL2_Overdrive5_Temperature_Get"):
                t_od5 = _ADLTemperature(iSize=ctypes.sizeof(_ADLTemperature))
                if (
                    self._adl.ADL2_Overdrive5_Temperature_Get(self._ctx, idx, 0, ctypes.byref(t_od5)) == 0
                    and t_od5.iTemperature > 0
                ):
                    temp_c = round(t_od5.iTemperature / 1000.0, 1)
            if (temp_c is None or (need_util and util_pct is None)) and hasattr(
                self._adl, "ADL2_New_QueryPMLogData_Get"
            ):
                pm_out = _ADLPMLogDataOutput()
                pm_out.size = ctypes.sizeof(_ADLPMLogDataOutput)
                if self._adl.ADL2_New_QueryPMLogData_Get(self._ctx, idx, ctypes.byref(pm_out)) == 0:
                    # Sensor 1 = PMLOG_TEMPERATURE_EDGE, 2 = HOTSPOT, 18 = INFO_ACTIVITY_GFX
                    if temp_c is None:
                        for s_id in (1, 2):
                            if pm_out.sensors[s_id].supported and 0 < pm_out.sensors[s_id].value < 130:
                                temp_c = float(pm_out.sensors[s_id].value)
                                break
                    if need_util and util_pct is None and pm_out.sensors[18].supported:
                        util_pct = float(max(0, min(100, pm_out.sensors[18].value)))
            if need_util and util_pct is None and hasattr(self._adl, "ADL2_Overdrive5_CurrentActivity_Get"):
                act = _ADLPMActivity(iSize=ctypes.sizeof(_ADLPMActivity))
                if self._adl.ADL2_Overdrive5_CurrentActivity_Get(self._ctx, idx, ctypes.byref(act)) == 0:
                    util_pct = float(max(0, min(100, act.iActivityPercent)))
        except WIN32_ERRORS as exc:
            logger.debug("ADL2 sample failed: %s", exc)
        return temp_c, util_pct

    def close(self) -> None:
        if self._ok and self._adl:
            try:
                self._adl.ADL2_Main_Control_Destroy(self._ctx)
            except WIN32_ERRORS as exc:
                logger.debug("ADL2_Main_Control_Destroy failed: %s", exc)
            self._ok = False
            self._ctx = ctypes.c_void_p()
