"""Privacy helpers and full-report redaction for Privacy Mode."""

from __future__ import annotations

import copy
import getpass
import ipaddress
import logging
import os
import re
import socket
from collections.abc import Iterable
from typing import Any

logger = logging.getLogger(__name__)

REDACTED_HOSTNAME = "WORKSTATION-MASKED"
REDACTED_SSID = "<redacted-ssid>"
REDACTED_MAC = "XX:XX:XX:XX:XX:XX"
REDACTED_SID = "S-1-5-21-xxx-xxx-xxx-xxx"

_USER_PATH_SLASH_RE = re.compile(r"([A-Za-z]:[\\/]+Users[\\/]+)([^\\/\r\n\"'<>|:]+)(?=[\\/])", re.IGNORECASE)
_USER_PATH_FALLBACK_RE = re.compile(r"([A-Za-z]:[\\/]+Users[\\/]+)([^\\/\r\n\"'<>|\s]+)", re.IGNORECASE)
_MAC_RE = re.compile(r"(?<![0-9A-Fa-f])(?:[0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2}(?![0-9A-Fa-f])")
_SID_RE = re.compile(r"\bS-1-5-21-\d+-\d+-\d+(?:-\d+)+\b")
_DNS_SUFFIX_RE = re.compile(
    r"((?:Connection-specific DNS Suffix|Primary Dns Suffix|DNS Suffix Search List)[^\r\n:]*:[ \t]*)([A-Za-z0-9][A-Za-z0-9._-]+)",
    re.IGNORECASE,
)
_PRIVATE_IPV4_RE = re.compile(
    r"\b(?:10\.\d{1,3}|192\.168|172\.(?:1[6-9]|2\d|3[01])|169\.254|100\.(?:6[4-9]|[7-9]\d|1[01]\d|12[0-7]))\.\d{1,3}\.\d{1,3}\b"
)
# Candidate IPv6 tokens with strict identifier boundaries so C++/WinRT/.NET `::` names stay intact.
_IPV6_CANDIDATE_RE = re.compile(r"(?<![A-Za-z0-9_:])[0-9A-Fa-f:]{2,39}(?![A-Za-z0-9_:])")

_SYSTEM_ACCOUNTS = frozenset({
    "system",
    "local service",
    "network service",
    "nt authority",
    "nt service",
    "everyone",
    "public",
    "default",
    "default user",
    "all users",
})

_PLACEHOLDER_HOSTS = frozenset({"", "n/a", "unknown", REDACTED_HOSTNAME.lower(), "workstation-demo"})
_PLACEHOLDER_SSIDS = frozenset({"", "n/a", "wi-fi", "wi-fi (hidden)", REDACTED_SSID.lower()})
_PLACEHOLDER_SERIALS = frozenset({"", "n/a", "unknown", "masked"})


_PRIVATE_NETWORKS = (
    ipaddress.ip_network("10.0.0.0/8"),
    ipaddress.ip_network("100.64.0.0/10"),
    ipaddress.ip_network("172.16.0.0/12"),
    ipaddress.ip_network("192.168.0.0/16"),
    ipaddress.ip_network("127.0.0.0/8"),
    ipaddress.ip_network("169.254.0.0/16"),
    ipaddress.ip_network("::1/128"),
    ipaddress.ip_network("fe80::/10"),
    ipaddress.ip_network("fc00::/7"),
)


def has_real_serial(value: Any) -> bool:
    """Return True if value looks like a real hardware serial/MAC rather than empty/N/A/Unknown."""
    return bool(value) and str(value).strip().lower() not in _PLACEHOLDER_SERIALS


def is_private_ip(ip: str | None) -> bool:
    """Return True if the string is an RFC 1918, CGNAT (RFC 6598), ULA, loopback, or link-local IP address."""
    if not ip:
        return False
    raw = str(ip).strip().split("%", 1)[0]
    if not raw:
        return False
    try:
        addr = ipaddress.ip_address(raw)
    except ValueError:
        return False
    return any(addr in net for net in _PRIVATE_NETWORKS)


def mask_ip(ip: str | None) -> str:
    """Mask the host portion of an IPv4 or IPv6 address for safe sharing."""
    if ip is None or not str(ip).strip():
        return "N/A"
    raw = str(ip).strip().split("%", 1)[0]
    try:
        addr = ipaddress.ip_address(raw)
    except ValueError:
        return "masked"
    if isinstance(addr, ipaddress.IPv4Address):
        parts = str(addr).split(".")
        return f"{parts[0]}.{parts[1]}.{parts[2]}.xxx"
    groups = addr.exploded.split(":")
    prefix = ":".join(f"{int(g, 16):x}" for g in groups[:3])
    return f"{prefix}:xxxx:xxxx:xxxx:xxxx:xxxx"


def _mask_ip_if_needed(value: str | None) -> str:
    if value is None or not str(value).strip():
        return "N/A"
    text = str(value).strip()
    if text in ("N/A", "masked") or text.endswith((".xxx", ":xxxx")):
        return text
    return mask_ip(text)


def _current_usernames() -> set[str]:
    names: set[str] = set()
    env_user = (os.environ.get("USERNAME") or os.environ.get("USER") or "").strip()
    if env_user:
        names.add(env_user)
    try:
        gp_user = getpass.getuser().strip()
        if gp_user:
            names.add(gp_user)
    except (OSError, KeyError) as exc:
        logger.debug("Could not determine current username: %s", exc)
    return names


def _build_scrubber(
    *,
    hostnames: set[str],
    ips: set[str],
    ssids: set[str],
    usernames: set[str],
    extra_literals: set[str] | None = None,
) -> Any:
    ip_replacements: list[tuple[re.Pattern[str], str]] = []
    for ip_str in sorted(ips, key=len, reverse=True):
        clean = ip_str.strip()
        if not clean or clean in ("N/A", "*", "masked") or clean.endswith((".xxx", ":xxxx")):
            continue
        try:
            addr = ipaddress.ip_address(clean.split("%", 1)[0])
        except ValueError:
            continue
        if isinstance(addr, ipaddress.IPv4Address):
            pat = re.compile(rf"(?<![0-9.]){re.escape(clean)}(?![0-9.])")
        else:
            pat = re.compile(rf"(?<![A-Za-z0-9_:]){re.escape(clean)}(?![A-Za-z0-9_:])", re.IGNORECASE)
        ip_replacements.append((pat, mask_ip(clean)))

    host_patterns = [
        re.compile(rf"(?<![A-Za-z0-9_-]){re.escape(h)}(?![A-Za-z0-9_-])", re.IGNORECASE)
        for h in sorted(hostnames, key=len, reverse=True)
        if len(h) >= 2 and h.lower() not in _PLACEHOLDER_HOSTS
    ]
    ssid_patterns = [
        re.compile(re.escape(s))
        for s in sorted(ssids, key=len, reverse=True)
        if len(s) >= 2 and s.lower() not in _PLACEHOLDER_SSIDS
    ]
    user_patterns = [
        re.compile(rf"(?<![A-Za-z0-9_<]){re.escape(u)}(?![A-Za-z0-9_>])", re.IGNORECASE)
        for u in sorted(usernames, key=len, reverse=True)
        if len(u) >= 2 and u.lower() not in _SYSTEM_ACCOUNTS
    ]
    extra_patterns = [
        re.compile(re.escape(tok), re.IGNORECASE)
        for tok in sorted(extra_literals or (), key=len, reverse=True)
        if len(tok) >= 2
    ]

    def _mask_ipv6_match(match: re.Match[str]) -> str:
        token = match.group(0)
        if token == "::" or token.count(":") < 2:
            return token
        try:
            addr = ipaddress.ip_address(token)
        except ValueError:
            return token
        if isinstance(addr, ipaddress.IPv6Address):
            return mask_ip(token)
        return token

    def scrub(text: str) -> str:
        if not text:
            return text
        out = _USER_PATH_SLASH_RE.sub(r"\1<user>", text)
        out = _MAC_RE.sub(REDACTED_MAC, out)
        out = _SID_RE.sub(REDACTED_SID, out)
        out = _DNS_SUFFIX_RE.sub(r"\1<redacted-domain>", out)
        for ip_pat, masked in ip_replacements:
            out = ip_pat.sub(masked, out)
        out = _PRIVATE_IPV4_RE.sub(lambda m: mask_ip(m.group(0)), out)
        out = _IPV6_CANDIDATE_RE.sub(_mask_ipv6_match, out)
        for pat in host_patterns:
            out = pat.sub(REDACTED_HOSTNAME, out)
        for pat in ssid_patterns:
            out = pat.sub(REDACTED_SSID, out)
        for pat in user_patterns:
            out = pat.sub("<user>", out)
        for pat in extra_patterns:
            out = pat.sub("<redacted>", out)
        out = _USER_PATH_FALLBACK_RE.sub(r"\1<user>", out)
        return out

    return scrub


def sanitize_text(text: str, extra_tokens: Iterable[str] = ()) -> str:
    """Redact user paths, usernames, hostnames, MACs, SIDs, and private/IPv6/supplied IPs from text."""
    if not text:
        return text
    hostnames: set[str] = set()
    try:
        hn = socket.gethostname().strip()
        if hn:
            hostnames.add(hn)
    except OSError as exc:
        logger.debug("Could not determine local hostname for sanitize_text: %s", exc)

    ips: set[str] = set()
    extras: set[str] = set()
    for tok in extra_tokens:
        clean = str(tok or "").strip()
        if not clean:
            continue
        try:
            ipaddress.ip_address(clean.split("%", 1)[0])
        except ValueError:
            low = clean.lower()
            if len(clean) >= 2 and low not in _PLACEHOLDER_HOSTS and low not in _PLACEHOLDER_SSIDS:
                extras.add(clean)
        else:
            ips.add(clean)

    scrub = _build_scrubber(
        hostnames=hostnames,
        ips=ips,
        ssids=set(),
        usernames=_current_usernames(),
        extra_literals=extras,
    )
    return scrub(text)


def sanitize_report(report: Any) -> dict[str, Any]:
    """Return a deep copy of a diagnostic report (dict or DiagnosticReport) with identifying data redacted."""
    from .schemas import as_report_dict
    from .triage import build_ticket_summary

    out: dict[str, Any] = copy.deepcopy(as_report_dict(report))
    sys_i = out.get("system") if isinstance(out.get("system"), dict) else {}
    net_c = out.get("network") if isinstance(out.get("network"), dict) else {}
    isp = net_c.get("isp_info") if isinstance(net_c.get("isp_info"), dict) else {}
    wifi = net_c.get("wifi") if isinstance(net_c.get("wifi"), dict) else {}
    proc_ev = out.get("processes_events") if isinstance(out.get("processes_events"), dict) else {}

    hostnames: set[str] = set()
    ips: set[str] = set()
    ssids: set[str] = set()
    usernames = _current_usernames()
    extra_literals: set[str] = set()

    def _collect_serial(val: Any) -> None:
        if has_real_serial(val):
            clean = str(val).strip()
            if len(clean) >= 4:
                extra_literals.add(clean)

    if sys_i.get("hostname"):
        hostnames.add(str(sys_i["hostname"]).strip())
    mb_raw = sys_i.get("motherboard")
    if isinstance(mb_raw, dict):
        _collect_serial(mb_raw.get("serial"))
    ram_raw = sys_i.get("ram_details")
    if isinstance(ram_raw, dict):
        for mod in ram_raw.get("modules") or []:
            if isinstance(mod, dict):
                _collect_serial(mod.get("serial"))
    for pd in sys_i.get("physical_disks") or []:
        if isinstance(pd, dict):
            _collect_serial(pd.get("serial"))

    for key in ("local_ip", "gateway", "gateway_display"):
        if net_c.get(key):
            ips.add(str(net_c[key]).strip())
    _collect_serial(net_c.get("mac_address"))
    if isp.get("public_ip"):
        ips.add(str(isp["public_ip"]).strip())
    if wifi.get("ssid"):
        ssids.add(str(wifi["ssid"]).strip())
    _collect_serial(wifi.get("bssid"))

    for ping in out.get("pings") or []:
        if isinstance(ping, dict) and ping.get("label") == "Default Gateway" and ping.get("target"):
            ips.add(str(ping["target"]).strip())

    for ev in proc_ev.get("event_errors") or []:
        if not isinstance(ev, dict):
            continue
        if ev.get("machine"):
            hostnames.add(str(ev["machine"]).strip())
        ev_user = str(ev.get("user") or "").strip()
        if "\\" in ev_user:
            dom, acct = ev_user.split("\\", 1)
            if dom.strip():
                hostnames.add(dom.strip())
            if acct.strip():
                usernames.add(acct.strip())
        elif ev_user:
            usernames.add(ev_user)

    scrub = _build_scrubber(
        hostnames=hostnames,
        ips=ips,
        ssids=ssids,
        usernames=usernames,
        extra_literals=extra_literals,
    )

    out["sanitized"] = True

    if sys_i:
        sys_i["hostname"] = REDACTED_HOSTNAME
        mb = sys_i.get("motherboard")
        if isinstance(mb, dict) and has_real_serial(mb.get("serial")):
            mb["serial"] = "MASKED"
        ram_details = sys_i.get("ram_details")
        if isinstance(ram_details, dict):
            for mod in ram_details.get("modules") or []:
                if isinstance(mod, dict) and has_real_serial(mod.get("serial")):
                    mod["serial"] = "MASKED"
        for pd in sys_i.get("physical_disks") or []:
            if isinstance(pd, dict) and has_real_serial(pd.get("serial")):
                pd["serial"] = "MASKED"
        os_det = sys_i.get("os_details")
        if isinstance(os_det, dict) and isinstance(os_det.get("startup_names"), list):
            os_det["startup_names"] = [scrub(str(name)) for name in os_det["startup_names"]]

    if net_c:
        if "local_ip" in net_c:
            net_c["local_ip"] = _mask_ip_if_needed(net_c.get("local_ip"))
        if net_c.get("gateway"):
            net_c["gateway"] = _mask_ip_if_needed(net_c.get("gateway"))
        if "gateway_display" in net_c:
            net_c["gateway_display"] = _mask_ip_if_needed(net_c.get("gateway_display"))
        if has_real_serial(net_c.get("mac_address")):
            net_c["mac_address"] = REDACTED_MAC
        if isp and "public_ip" in isp:
            isp["public_ip"] = _mask_ip_if_needed(isp.get("public_ip"))
        if isinstance(net_c.get("dns_servers"), list):
            net_c["dns_servers"] = [
                _mask_ip_if_needed(d) if is_private_ip(d) else d
                for d in net_c["dns_servers"]
            ]
        if wifi:
            if wifi.get("connected") or wifi.get("ssid"):
                wifi["ssid"] = REDACTED_SSID
            if has_real_serial(wifi.get("bssid")):
                wifi["bssid"] = REDACTED_MAC

    for ping in out.get("pings") or []:
        if not isinstance(ping, dict):
            continue
        target = ping.get("target")
        if ping.get("label") == "Default Gateway" or is_private_ip(target):
            ping["target"] = _mask_ip_if_needed(target)

    for dns_item in out.get("dns_benchmark") or []:
        if isinstance(dns_item, dict) and is_private_ip(dns_item.get("server")):
            dns_item["server"] = _mask_ip_if_needed(dns_item.get("server"))

    for hop in out.get("traceroute") or []:
        if not isinstance(hop, dict):
            continue
        hop_ip = str(hop.get("ip") or "")
        hop_num = int(hop.get("hop") or 0)
        if hop_ip and hop_ip != "*" and (hop_num <= 2 or is_private_ip(hop_ip)):
            hop["ip"] = _mask_ip_if_needed(hop_ip)

    if proc_ev:
        for list_key in ("top_ram", "top_cpu"):
            for proc in proc_ev.get(list_key) or []:
                if isinstance(proc, dict) and proc.get("exe_path"):
                    proc["exe_path"] = scrub(str(proc["exe_path"]))
        for ev in proc_ev.get("event_errors") or []:
            if not isinstance(ev, dict):
                continue
            if ev.get("machine"):
                ev["machine"] = REDACTED_HOSTNAME
            if ev.get("user"):
                ev["user"] = scrub(str(ev["user"]))
            if ev.get("message"):
                ev["message"] = scrub(str(ev["message"]))
            if ev.get("full_message"):
                ev["full_message"] = scrub(str(ev["full_message"]))

    for finding in out.get("findings") or []:
        if not isinstance(finding, dict):
            continue
        for field in ("title", "detail", "action"):
            if finding.get(field):
                finding[field] = scrub(str(finding[field]))

    for err in out.get("errors") or []:
        if isinstance(err, dict) and err.get("message"):
            err["message"] = scrub(str(err["message"]))

    out["ticket_summary"] = scrub(build_ticket_summary(out))
    return out
