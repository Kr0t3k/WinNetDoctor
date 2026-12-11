"""Active network adapter, Wi-Fi link telemetry, and HTTPS ISP identification."""

from __future__ import annotations

import ctypes
import json
import logging
import re
import sys
import threading
import urllib.error
import urllib.request
from typing import Any

from ..version import USER_AGENT
from .models import IspInfo, NetworkInfo, WifiInfo
from .privacy import REDACTED_MAC, REDACTED_SSID, mask_ip
from .shell import resolve_system32_exe, run_cmd, run_ps_script_json

logger = logging.getLogger(__name__)

_MAX_HTTP_JSON_BYTES = 262_144
_WLAN_ERRORS = (OSError, AttributeError, ValueError, TypeError, ctypes.ArgumentError)


class _GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", ctypes.c_uint32),
        ("Data2", ctypes.c_uint16),
        ("Data3", ctypes.c_uint16),
        ("Data4", ctypes.c_ubyte * 8),
    ]


class _WLAN_INTERFACE_INFO(ctypes.Structure):
    _fields_ = [
        ("InterfaceGuid", _GUID),
        ("strInterfaceDescription", ctypes.c_wchar * 256),
        ("isState", ctypes.c_uint32),
    ]


class _WLAN_INTERFACE_INFO_LIST(ctypes.Structure):
    _fields_ = [
        ("dwNumberOfItems", ctypes.c_uint32),
        ("dwIndex", ctypes.c_uint32),
        ("InterfaceInfo", _WLAN_INTERFACE_INFO * 1),
    ]


class _DOT11_SSID(ctypes.Structure):
    _fields_ = [("uSSIDLength", ctypes.c_uint32), ("ucSSID", ctypes.c_ubyte * 32)]


class _WLAN_ASSOCIATION_ATTRIBUTES(ctypes.Structure):
    _fields_ = [
        ("dot11Ssid", _DOT11_SSID),
        ("dot11BssType", ctypes.c_uint32),
        ("dot11Bssid", ctypes.c_ubyte * 6),
        ("dot11PhyType", ctypes.c_uint32),
        ("uDot11PhyIndex", ctypes.c_uint32),
        ("wlanSignalQuality", ctypes.c_uint32),
        ("ulRxRate", ctypes.c_uint32),
        ("ulTxRate", ctypes.c_uint32),
    ]


class _WLAN_SECURITY_ATTRIBUTES(ctypes.Structure):
    _fields_ = [
        ("bSecurityEnabled", ctypes.c_int),
        ("bOneXEnabled", ctypes.c_int),
        ("dot11AuthAlgorithm", ctypes.c_uint32),
        ("dot11CipherAlgorithm", ctypes.c_uint32),
    ]


class _WLAN_CONNECTION_ATTRIBUTES(ctypes.Structure):
    _fields_ = [
        ("isState", ctypes.c_uint32),
        ("wlanConnectionMode", ctypes.c_uint32),
        ("strProfileName", ctypes.c_wchar * 256),
        ("wlanAssociationAttributes", _WLAN_ASSOCIATION_ATTRIBUTES),
        ("wlanSecurityAttributes", _WLAN_SECURITY_ATTRIBUTES),
    ]


class _WLAN_RATE_SET(ctypes.Structure):
    _fields_ = [("uRateSetLength", ctypes.c_uint32), ("usRateSet", ctypes.c_uint16 * 126)]


class _WLAN_BSS_ENTRY(ctypes.Structure):
    _fields_ = [
        ("dot11Ssid", _DOT11_SSID),
        ("uPhyId", ctypes.c_uint32),
        ("dot11Bssid", ctypes.c_ubyte * 6),
        ("dot11BssType", ctypes.c_uint32),
        ("dot11BssPhyType", ctypes.c_uint32),
        ("lRssi", ctypes.c_int32),
        ("uLinkQuality", ctypes.c_uint32),
        ("bInRegDomain", ctypes.c_uint8),
        ("usBeaconPeriod", ctypes.c_uint16),
        ("ullTimestamp", ctypes.c_uint64),
        ("ullHostTimestamp", ctypes.c_uint64),
        ("usCapabilityInformation", ctypes.c_uint16),
        ("ulChCenterFrequency", ctypes.c_uint32),
        ("wlanRateSet", _WLAN_RATE_SET),
        ("ulIeOffset", ctypes.c_uint32),
        ("ulIeSize", ctypes.c_uint32),
    ]


class _WLAN_BSS_LIST(ctypes.Structure):
    _fields_ = [
        ("dwTotalSize", ctypes.c_uint32),
        ("dwNumberOfItems", ctypes.c_uint32),
        ("wlanBssEntries", _WLAN_BSS_ENTRY * 1),
    ]


_WLAN_LOCK = threading.Lock()
_WLANAPI: Any = None
_WLANAPI_LOADED = False


def _get_wlanapi() -> Any:
    """Return a dedicated, thread-safely configured wlanapi WinDLL instance."""
    global _WLANAPI, _WLANAPI_LOADED
    if _WLANAPI_LOADED:
        return _WLANAPI
    with _WLAN_LOCK:
        if _WLANAPI_LOADED:
            return _WLANAPI
        if sys.platform == "win32":
            try:
                wlan = ctypes.WinDLL("wlanapi", use_last_error=True)
                wlan.WlanOpenHandle.argtypes = [
                    ctypes.c_uint32,
                    ctypes.c_void_p,
                    ctypes.POINTER(ctypes.c_uint32),
                    ctypes.POINTER(ctypes.c_void_p),
                ]
                wlan.WlanOpenHandle.restype = ctypes.c_uint32

                wlan.WlanEnumInterfaces.argtypes = [
                    ctypes.c_void_p,
                    ctypes.c_void_p,
                    ctypes.POINTER(ctypes.c_void_p),
                ]
                wlan.WlanEnumInterfaces.restype = ctypes.c_uint32

                wlan.WlanQueryInterface.argtypes = [
                    ctypes.c_void_p,
                    ctypes.POINTER(_GUID),
                    ctypes.c_uint32,
                    ctypes.c_void_p,
                    ctypes.POINTER(ctypes.c_uint32),
                    ctypes.POINTER(ctypes.c_void_p),
                    ctypes.c_void_p,
                ]
                wlan.WlanQueryInterface.restype = ctypes.c_uint32

                if hasattr(wlan, "WlanGetNetworkBssList"):
                    wlan.WlanGetNetworkBssList.argtypes = [
                        ctypes.c_void_p,
                        ctypes.POINTER(_GUID),
                        ctypes.POINTER(_DOT11_SSID),
                        ctypes.c_uint32,
                        ctypes.c_int,
                        ctypes.c_void_p,
                        ctypes.POINTER(ctypes.c_void_p),
                    ]
                    wlan.WlanGetNetworkBssList.restype = ctypes.c_uint32

                wlan.WlanFreeMemory.argtypes = [ctypes.c_void_p]
                wlan.WlanFreeMemory.restype = None

                wlan.WlanCloseHandle.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
                wlan.WlanCloseHandle.restype = ctypes.c_uint32

                _WLANAPI = wlan
            except (AttributeError, OSError) as exc:
                logger.debug("wlanapi.dll unavailable: %s", exc)
        _WLANAPI_LOADED = True
        return _WLANAPI


def _classify_wifi_band(
    channel: int | None,
    freq_khz: int | None = None,
    phy_type: int | None = None,
) -> str:
    """Determine Wi-Fi frequency band using center frequency (kHz) when available, else channel number."""
    if freq_khz is not None and freq_khz > 0:
        if freq_khz >= 5_925_000:
            return "6 GHz"
        if freq_khz >= 4_900_000:
            return "5 GHz"
        if freq_khz >= 2_400_000:
            return "2.4 GHz"
    if channel is not None and channel > 0:
        if channel > 177:
            return "6 GHz"
        if channel <= 14:
            # Wi-Fi 6E/7 6 GHz channels (1, 5, 9, 13) overlap 2.4 GHz numbering; prefer frequency above.
            if phy_type is not None and phy_type >= 10 and channel in (1, 5, 9, 13):
                return "2.4 / 6 GHz"
            return "2.4 GHz"
        return "5 GHz"
    return "Unknown"


def _query_bss_center_freq_khz(
    wlan: Any,
    h_client: ctypes.c_void_p,
    guid: _GUID,
    assoc: _WLAN_ASSOCIATION_ATTRIBUTES,
    security_enabled: int,
) -> int | None:
    """Look up the connected BSSID's center frequency (kHz) from WlanGetNetworkBssList."""
    if not hasattr(wlan, "WlanGetNetworkBssList"):
        return None
    p_bss_list = ctypes.c_void_p()
    try:
        rc = wlan.WlanGetNetworkBssList(
            h_client,
            ctypes.byref(guid),
            ctypes.byref(assoc.dot11Ssid),
            int(assoc.dot11BssType),
            int(bool(security_enabled)),
            None,
            ctypes.byref(p_bss_list),
        )
        if rc != 0 or not p_bss_list.value:
            return None
        try:
            hdr = ctypes.cast(p_bss_list, ctypes.POINTER(_WLAN_BSS_LIST)).contents
            n_items = int(hdr.dwNumberOfItems)
            entry_sz = ctypes.sizeof(_WLAN_BSS_ENTRY)
            min_total = _WLAN_BSS_LIST.wlanBssEntries.offset + n_items * entry_sz
            if n_items <= 0 or hdr.dwTotalSize < min_total:
                return None
            target_bssid = bytes(assoc.dot11Bssid)
            arr_type = _WLAN_BSS_ENTRY * n_items
            entries = arr_type.from_address(p_bss_list.value + _WLAN_BSS_LIST.wlanBssEntries.offset)
            for idx in range(n_items):
                if bytes(entries[idx].dot11Bssid) == target_bssid:
                    freq = int(entries[idx].ulChCenterFrequency)
                    return freq if freq > 0 else None
        finally:
            wlan.WlanFreeMemory(p_bss_list)
    except _WLAN_ERRORS as exc:
        logger.debug("WlanGetNetworkBssList frequency lookup failed: %s", exc)
    return None


def collect_isp_info(sanitize: bool = False, external_lookups: bool = True) -> IspInfo:
    """Identify the active ISP, city, and public IP via HTTPS-only endpoints."""
    if not external_lookups:
        return {"isp": "Skipped (external lookups off)", "city": "", "public_ip": "N/A"}

    info: IspInfo = {"isp": "Unknown ISP", "city": "", "public_ip": "N/A"}
    endpoints = (
        ("https://ipinfo.io/json", "ipinfo"),
        ("https://ipwho.is/", "ipwho"),
    )
    for url, kind in endpoints:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=3.5) as resp:
                data = json.loads(resp.read(_MAX_HTTP_JSON_BYTES).decode("utf-8", errors="replace"))
            if not isinstance(data, dict):
                continue
            if kind == "ipinfo" and data.get("org"):
                # ipinfo org format is typically "AS8708 RCS & RDS S.A."
                org = re.sub(r"^AS\d+\s+", "", str(data.get("org") or "")).strip()
                pub = str(data.get("ip") or "")
                info["isp"] = org or "Unknown ISP"
                info["city"] = f"{data.get('city', '')}, {data.get('country', '')}".strip(", ")
                info["public_ip"] = mask_ip(pub) if sanitize else (pub or "N/A")
                return info
            if kind == "ipwho" and data.get("success") is True:
                conn = data.get("connection") if isinstance(data.get("connection"), dict) else {}
                isp = str(conn.get("isp") or conn.get("org") or "Unknown ISP").strip()
                pub = str(data.get("ip") or "")
                info["isp"] = isp or "Unknown ISP"
                info["city"] = f"{data.get('city', '')}, {data.get('country_code', '')}".strip(", ")
                info["public_ip"] = mask_ip(pub) if sanitize else (pub or "N/A")
                return info
        except (OSError, urllib.error.URLError, ValueError, KeyError) as exc:
            logger.debug("ISP lookup failed via %s: %s", kind, exc)
            continue
    return info


def _read_wifi_win32(sanitize: bool = False) -> WifiInfo | None:
    """Read connected Wi-Fi details via Windows wlanapi.dll regardless of OS display language."""
    wlan = _get_wlanapi()
    if wlan is None:
        return None

    phy_map = {
        4: "802.11a",
        5: "802.11b",
        6: "802.11g",
        7: "802.11n (Wi-Fi 4)",
        8: "802.11ac (Wi-Fi 5)",
        9: "802.11ad",
        10: "802.11ax (Wi-Fi 6)",
        11: "802.11be (Wi-Fi 7)",
    }

    neg_ver = ctypes.c_uint32(0)
    h_client = ctypes.c_void_p()
    try:
        if wlan.WlanOpenHandle(2, None, ctypes.byref(neg_ver), ctypes.byref(h_client)) != 0:
            return None
    except _WLAN_ERRORS as exc:
        logger.debug("WlanOpenHandle failed: %s", exc)
        return None

    try:
        p_list = ctypes.c_void_p()
        if wlan.WlanEnumInterfaces(h_client, None, ctypes.byref(p_list)) != 0 or not p_list.value:
            return None
        try:
            hdr = ctypes.cast(p_list, ctypes.POINTER(_WLAN_INTERFACE_INFO_LIST)).contents
            n_if = hdr.dwNumberOfItems
            arr_type = _WLAN_INTERFACE_INFO * max(1, n_if)
            base_addr = p_list.value + _WLAN_INTERFACE_INFO_LIST.InterfaceInfo.offset
            ifaces = arr_type.from_address(base_addr)

            for i in range(n_if):
                if ifaces[i].isState != 1:  # wlan_interface_state_connected
                    continue
                guid = ifaces[i].InterfaceGuid
                data_sz = ctypes.c_uint32(0)
                p_conn = ctypes.c_void_p()
                # Opcode 7 = wlan_intf_opcode_current_connection
                if (
                    wlan.WlanQueryInterface(
                        h_client, ctypes.byref(guid), 7, None, ctypes.byref(data_sz), ctypes.byref(p_conn), None
                    )
                    == 0
                    and p_conn.value
                ):
                    try:
                        conn = ctypes.cast(p_conn, ctypes.POINTER(_WLAN_CONNECTION_ATTRIBUTES)).contents
                        assoc = conn.wlanAssociationAttributes
                        ssid_len = min(32, int(assoc.dot11Ssid.uSSIDLength))
                        ssid_raw = bytes(assoc.dot11Ssid.ucSSID[:ssid_len]).decode("utf-8", errors="replace").strip()
                        bssid_raw = ":".join(f"{b:02X}" for b in assoc.dot11Bssid)
                        sig_pct = max(0, min(100, int(assoc.wlanSignalQuality)))
                        rx_mbps = round(int(assoc.ulRxRate) / 1000.0, 1) if assoc.ulRxRate else None
                        tx_mbps = round(int(assoc.ulTxRate) / 1000.0, 1) if assoc.ulTxRate else None
                        phy_type = int(assoc.dot11PhyType)

                        # Opcode 8 = wlan_intf_opcode_channel_number
                        ch_num: int | None = None
                        ch_sz = ctypes.c_uint32(0)
                        p_ch = ctypes.c_void_p()
                        if (
                            wlan.WlanQueryInterface(
                                h_client, ctypes.byref(guid), 8, None, ctypes.byref(ch_sz), ctypes.byref(p_ch), None
                            )
                            == 0
                            and p_ch.value
                        ):
                            try:
                                ch_num = int(ctypes.cast(p_ch, ctypes.POINTER(ctypes.c_uint32)).contents.value)
                            finally:
                                wlan.WlanFreeMemory(p_ch)

                        freq_khz = _query_bss_center_freq_khz(
                            wlan,
                            h_client,
                            guid,
                            assoc,
                            conn.wlanSecurityAttributes.bSecurityEnabled,
                        )
                        band = _classify_wifi_band(ch_num, freq_khz=freq_khz, phy_type=phy_type)
                        if phy_type == 10 and band == "6 GHz":
                            radio = "802.11ax (Wi-Fi 6E)"
                        else:
                            radio = phy_map.get(phy_type, f"802.11 (PHY {phy_type})")

                        return {
                            "connected": True,
                            "ssid": REDACTED_SSID if sanitize else (ssid_raw or conn.strProfileName or "Wi-Fi"),
                            "bssid": REDACTED_MAC if sanitize else bssid_raw,
                            "signal_pct": sig_pct,
                            "radio_type": radio,
                            "channel": str(ch_num) if ch_num else "N/A",
                            "band": band,
                            "rx_mbps": str(rx_mbps) if rx_mbps is not None else "N/A",
                            "tx_mbps": str(tx_mbps) if tx_mbps is not None else "N/A",
                        }
                    finally:
                        wlan.WlanFreeMemory(p_conn)
        finally:
            wlan.WlanFreeMemory(p_list)
    except _WLAN_ERRORS as exc:
        logger.debug("Wi-Fi query via wlanapi.dll failed: %s", exc)
        return None
    finally:
        try:
            wlan.WlanCloseHandle(h_client, None)
        except _WLAN_ERRORS as exc:
            logger.debug("WlanCloseHandle failed: %s", exc)
    return {"connected": False}


def collect_network_and_wifi(sanitize: bool = False, external_lookups: bool = True) -> NetworkInfo:
    """Collect active default-route adapter configuration, Wi-Fi state, and ISP metadata."""
    cfg: NetworkInfo = {
        "adapter": "Unknown",
        "link_speed": "N/A",
        "mac_address": "",
        "local_ip": "N/A",
        "gateway": None,
        "gateway_display": "N/A",
        "dns_servers": [],
        "wifi": {"connected": False},
        "isp_info": {"isp": "Unknown ISP", "city": "", "public_ip": "N/A"},
    }

    data = run_ps_script_json("collect_network.ps1", timeout=10)
    if isinstance(data, dict):
        cfg["adapter"] = str(data.get("adapter") or "Unknown")
        cfg["link_speed"] = str(data.get("link_speed") or "N/A")
        raw_mac = str(data.get("mac_address") or "").strip()
        cfg["mac_address"] = REDACTED_MAC if (sanitize and raw_mac) else raw_mac
        raw_ip = data.get("local_ip")
        raw_gw = data.get("gateway")
        cfg["local_ip"] = mask_ip(raw_ip) if sanitize else (str(raw_ip) if raw_ip else "N/A")
        cfg["gateway"] = str(raw_gw) if raw_gw else None
        cfg["gateway_display"] = mask_ip(raw_gw) if sanitize else (str(raw_gw) if raw_gw else "N/A")
        dns_list = data.get("dns_servers") or []
        if isinstance(dns_list, str):
            dns_list = [dns_list]
        cfg["dns_servers"] = [str(d) for d in dns_list if d]

    wifi_win32 = _read_wifi_win32(sanitize=sanitize)
    if isinstance(wifi_win32, dict):
        cfg["wifi"] = wifi_win32
    else:
        # Fallback to netsh when wlanapi.dll is not available.
        code, wlan_out = run_cmd([resolve_system32_exe("netsh.exe"), "wlan", "show", "interfaces"], timeout=6)
        if code == 0 and re.search(r"State\s*:\s*connected", wlan_out, re.IGNORECASE):
            def grab(pattern: str) -> str | None:
                m = re.search(pattern, wlan_out, re.IGNORECASE | re.MULTILINE)
                return m.group(1).strip() if m else None

            ssid = grab(r"^\s*SSID\s*:\s*(.+)$")
            bssid = grab(r"^\s*BSSID\s*:\s*(.+)$")
            sig = grab(r"Signal\s*:\s*(\d+)%")
            radio = grab(r"Radio type\s*:\s*(.+)")
            chan = grab(r"Channel\s*:\s*(\d+)")
            band_raw = grab(r"Band\s*:\s*(.+)")
            rx = grab(r"Receive rate \(Mbps\)\s*:\s*([\d.]+)")
            tx = grab(r"Transmit rate \(Mbps\)\s*:\s*([\d.]+)")
            if band_raw and "ghz" in band_raw.lower():
                band = band_raw
            else:
                band = _classify_wifi_band(int(chan) if (chan and chan.isdigit()) else None)
            cfg["wifi"] = {
                "connected": True,
                "ssid": REDACTED_SSID if sanitize else (ssid or "Wi-Fi"),
                "bssid": REDACTED_MAC if (sanitize and bssid) else (bssid or "N/A"),
                "signal_pct": int(sig) if sig and sig.isdigit() else None,
                "radio_type": radio or "N/A",
                "channel": chan or "N/A",
                "band": band,
                "rx_mbps": rx or "N/A",
                "tx_mbps": tx or "N/A",
            }

    cfg["isp_info"] = collect_isp_info(sanitize=sanitize, external_lookups=external_lookups)
    return cfg
