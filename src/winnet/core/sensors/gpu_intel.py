"""Intel Graphics Control Library (IGCL) GPU temperature backend (System32 absolute path only)."""

from __future__ import annotations

import ctypes
import logging
import os
import sys
from typing import Any

from ._win32 import LOAD_LIBRARY_SEARCH_SYSTEM32, WIN32_ERRORS

logger = logging.getLogger(__name__)


class _CtlInitArgs(ctypes.Structure):
    _fields_ = [
        ("Size", ctypes.c_uint32),
        ("Version", ctypes.c_uint8),
        ("AppVersion", ctypes.c_uint32),
        ("flags", ctypes.c_uint32),
        ("SupportedVersion", ctypes.c_uint32),
        ("ApplicationUID", ctypes.c_ubyte * 16),
    ]


def _configure_igcl(igcl: Any) -> None:
    igcl.ctlInit.argtypes = [ctypes.POINTER(_CtlInitArgs), ctypes.POINTER(ctypes.c_void_p)]
    igcl.ctlInit.restype = ctypes.c_int32

    igcl.ctlEnumerateDevices.argtypes = [
        ctypes.c_void_p,
        ctypes.POINTER(ctypes.c_uint32),
        ctypes.POINTER(ctypes.c_void_p),
    ]
    igcl.ctlEnumerateDevices.restype = ctypes.c_int32

    igcl.ctlEnumTemperatureSensors.argtypes = [
        ctypes.c_void_p,
        ctypes.POINTER(ctypes.c_uint32),
        ctypes.POINTER(ctypes.c_void_p),
    ]
    igcl.ctlEnumTemperatureSensors.restype = ctypes.c_int32

    igcl.ctlTemperatureGetState.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_double)]
    igcl.ctlTemperatureGetState.restype = ctypes.c_int32

    igcl.ctlClose.argtypes = [ctypes.c_void_p]
    igcl.ctlClose.restype = ctypes.c_int32


class IntelIgclBackend:
    """Intel IGCL telemetry backend loaded strictly from System32."""

    def __init__(self, sys_root: str | None = None) -> None:
        self._igcl: Any = None
        self._api = ctypes.c_void_p()
        self._temp_sensor = ctypes.c_void_p()
        self._ok = False
        if sys.platform != "win32":
            return
        root = sys_root if sys_root is not None else os.environ.get("SYSTEMROOT", r"C:\Windows")
        self._init_igcl(root)

    def _init_igcl(self, sys_root: str) -> None:
        ctrl_path = os.path.join(sys_root, "System32", "ControlLib.dll")
        if not os.path.isfile(ctrl_path):
            return
        api_opened = False
        igcl: Any = None
        try:
            igcl = ctypes.CDLL(ctrl_path, winmode=LOAD_LIBRARY_SEARCH_SYSTEM32)
            _configure_igcl(igcl)

            args = _CtlInitArgs()
            args.Size = ctypes.sizeof(_CtlInitArgs)
            args.Version = 0
            args.AppVersion = 1 << 16  # CTL_IMPL_MAJOR_VERSION 1.0
            args.flags = 0
            if igcl.ctlInit(ctypes.byref(args), ctypes.byref(self._api)) != 0:
                return
            api_opened = True
            dev_cnt = ctypes.c_uint32(0)
            if igcl.ctlEnumerateDevices(self._api, ctypes.byref(dev_cnt), None) != 0 or dev_cnt.value == 0:
                return
            devs = (ctypes.c_void_p * dev_cnt.value)()
            if igcl.ctlEnumerateDevices(self._api, ctypes.byref(dev_cnt), devs) != 0:
                return
            for i in range(dev_cnt.value):
                dev_handle = devs[i]
                if not dev_handle:
                    continue
                t_cnt = ctypes.c_uint32(0)
                if (
                    igcl.ctlEnumTemperatureSensors(ctypes.c_void_p(dev_handle), ctypes.byref(t_cnt), None) == 0
                    and t_cnt.value > 0
                ):
                    sensors = (ctypes.c_void_p * t_cnt.value)()
                    if (
                        igcl.ctlEnumTemperatureSensors(ctypes.c_void_p(dev_handle), ctypes.byref(t_cnt), sensors) == 0
                        and t_cnt.value > 0
                        and sensors[0]
                    ):
                        self._igcl = igcl
                        self._temp_sensor = ctypes.c_void_p(sensors[0])
                        self._ok = True
                        return
        except WIN32_ERRORS as exc:
            logger.debug("Intel IGCL unavailable: %s", exc)
            self._ok = False
        finally:
            if api_opened and not self._ok and igcl is not None:
                try:
                    igcl.ctlClose(self._api)
                except WIN32_ERRORS as exc:
                    logger.debug("IGCL ctlClose cleanup after failed init failed: %s", exc)
                self._api = ctypes.c_void_p()

    @property
    def active(self) -> bool:
        return self._ok

    @property
    def device_name(self) -> str | None:
        return None

    def sample(self, *, need_util: bool) -> tuple[float | None, float | None]:
        del need_util
        if not self._ok or not self._igcl or not self._temp_sensor:
            return None, None
        try:
            temp_d = ctypes.c_double(0.0)
            if (
                self._igcl.ctlTemperatureGetState(self._temp_sensor, ctypes.byref(temp_d)) == 0
                and 5.0 < temp_d.value < 130.0
            ):
                return round(temp_d.value, 1), None
        except WIN32_ERRORS as exc:
            logger.debug("IGCL sample failed: %s", exc)
        return None, None

    def close(self) -> None:
        if self._ok and self._igcl:
            try:
                self._igcl.ctlClose(self._api)
            except WIN32_ERRORS as exc:
                logger.debug("IGCL ctlClose failed: %s", exc)
            self._ok = False
            self._api = ctypes.c_void_p()
            self._temp_sensor = ctypes.c_void_p()
