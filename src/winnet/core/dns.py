"""Raw UDP DNS benchmark and thread-safe DNS provider identification."""

from __future__ import annotations

import ipaddress
import json
import logging
import random
import re
import socket
import struct
import threading
import time
import urllib.error
import urllib.request

from ..version import USER_AGENT
from .models import DnsResult
from .privacy import is_private_ip, mask_ip

logger = logging.getLogger(__name__)

_MAX_HTTP_JSON_BYTES = 262_144
_MULTI_PART_TLDS = frozenset({
    "co.uk",
    "org.uk",
    "ac.uk",
    "gov.uk",
    "com.au",
    "net.au",
    "org.au",
    "co.jp",
    "ne.jp",
    "or.jp",
    "co.nz",
    "net.nz",
    "com.br",
    "net.br",
    "org.br",
})


def _udp_dns_query_ms(server_ip: str, domain: str, timeout: float = 2.0) -> float | None:
    """Send a single raw UDP DNS A-record query and return round-trip time in ms."""
    try:
        addr = ipaddress.ip_address(server_ip.strip().split("%", 1)[0])
    except ValueError:
        return None
    family = socket.AF_INET6 if addr.version == 6 else socket.AF_INET
    tx_id = random.randint(0, 65535)
    header = struct.pack("!HHHHHH", tx_id, 0x0100, 1, 0, 0, 0)
    qname = b"".join(bytes([len(p)]) + p.encode("ascii") for p in domain.split(".")) + b"\x00"
    packet = header + qname + struct.pack("!HH", 1, 1)
    try:
        with socket.socket(family, socket.SOCK_DGRAM) as sock:
            sock.settimeout(timeout)
            t0 = time.perf_counter()
            sock.sendto(packet, (str(addr), 53))
            resp, _ = sock.recvfrom(512)
            elapsed = round((time.perf_counter() - t0) * 1000, 1)
            if len(resp) >= 12 and struct.unpack("!H", resp[:2])[0] == tx_id:
                return elapsed
    except OSError as exc:
        logger.debug("UDP DNS query to %s for %s failed: %s", server_ip, domain, exc)
        return None
    return None


_KNOWN_DNS_PROVIDERS: dict[str, str] = {
    "8.8.8.8": "Google DNS",
    "8.8.4.4": "Google DNS",
    "2001:4860:4860::8888": "Google DNS",
    "2001:4860:4860::8844": "Google DNS",
    "1.1.1.1": "Cloudflare",
    "1.0.0.1": "Cloudflare",
    "1.1.1.2": "Cloudflare Security",
    "1.0.0.2": "Cloudflare Security",
    "1.1.1.3": "Cloudflare Family",
    "2606:4700:4700::1111": "Cloudflare",
    "2606:4700:4700::1001": "Cloudflare",
    "9.9.9.9": "Quad9",
    "149.112.112.112": "Quad9",
    "9.9.9.11": "Quad9",
    "2620:fe::fe": "Quad9",
    "208.67.222.222": "OpenDNS",
    "208.67.220.220": "OpenDNS",
    "208.67.222.123": "OpenDNS Family",
    "94.140.14.14": "AdGuard DNS",
    "94.140.15.15": "AdGuard DNS",
    "94.140.14.15": "AdGuard Family",
    "45.90.28.0": "NextDNS",
    "45.90.30.0": "NextDNS",
    "76.76.2.0": "Control D",
    "76.76.10.0": "Control D",
    "185.228.168.9": "CleanBrowsing",
    "185.228.169.9": "CleanBrowsing",
    "185.228.168.168": "CleanBrowsing",
    "8.26.56.26": "Comodo Secure",
    "8.20.247.20": "Comodo Secure",
    "194.242.2.2": "Mullvad DNS",
    "64.6.64.6": "Verisign DNS",
    "64.6.65.6": "Verisign DNS",
    "77.88.8.8": "Yandex DNS",
    "77.88.8.1": "Yandex DNS",
    "193.231.252.1": "Digi / RCS & RDS",
    "213.154.124.1": "Digi / RCS & RDS",
}


def _reverse_dns_lookup(ip: str, timeout: float = 1.5) -> str | None:
    """Resolve PTR hostname on a daemon thread so global socket timeouts are never mutated."""
    result: list[str | None] = [None]

    def _worker() -> None:
        try:
            host, _, _ = socket.gethostbyaddr(ip)
            result[0] = host
        except OSError as exc:
            logger.debug("Reverse DNS lookup failed for %s: %s", ip, exc)

    worker = threading.Thread(target=_worker, name="winnet-rdns", daemon=True)
    worker.start()
    worker.join(timeout=timeout)
    return result[0]


def _lookup_dns_owner_https(ip: str) -> str | None:
    """Look up the network owner of a public DNS IP via HTTPS-only endpoints."""
    endpoints = (
        (f"https://ipinfo.io/{ip}/json", "ipinfo"),
        (f"https://ipwho.is/{ip}", "ipwho"),
    )
    for url, kind in endpoints:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=2.5) as resp:
                data = json.loads(resp.read(_MAX_HTTP_JSON_BYTES).decode("utf-8", errors="replace"))
            if not isinstance(data, dict):
                continue
            if kind == "ipinfo" and data.get("org"):
                org = re.sub(r"^AS\d+\s+", "", str(data["org"])).strip()
                if org:
                    return org[:28]
            if kind == "ipwho" and data.get("success") is True:
                conn = data.get("connection")
                if isinstance(conn, dict):
                    org = str(conn.get("isp") or conn.get("org") or "").strip()
                    if org:
                        return org[:28]
        except (OSError, urllib.error.URLError, ValueError, KeyError) as exc:
            logger.debug("HTTPS DNS owner lookup failed via %s for %s: %s", kind, ip, exc)
    return None


def identify_dns_provider(ip: str, external_lookups: bool = True) -> str:
    """Identify the provider name for a DNS server IP via table, LAN check, PTR, or HTTPS lookup."""
    clean = (ip or "").strip()
    if not clean:
        return "Unknown"
    if clean in _KNOWN_DNS_PROVIDERS:
        return _KNOWN_DNS_PROVIDERS[clean]
    if is_private_ip(clean):
        return "Local Router"

    try:
        validated_ip = str(ipaddress.ip_address(clean.split("%", 1)[0]))
    except ValueError:
        return "Custom ISP"

    host = _reverse_dns_lookup(validated_ip, timeout=1.5)
    if host:
        h_low = host.lower()
        if "google" in h_low:
            return "Google DNS"
        if "cloudflare" in h_low or "one.one" in h_low:
            return "Cloudflare"
        if "quad9" in h_low:
            return "Quad9"
        if "opendns" in h_low:
            return "OpenDNS"
        if "adguard" in h_low:
            return "AdGuard DNS"
        if "nextdns" in h_low:
            return "NextDNS"
        if "rcs-rds" in h_low or "digi" in h_low:
            return "Digi / RCS & RDS"
        if "." in h_low:
            parts = [p for p in h_low.strip(".").split(".") if p]
            if len(parts) >= 2:
                last_two = f"{parts[-2]}.{parts[-1]}"
                label = parts[-3] if (last_two in _MULTI_PART_TLDS and len(parts) >= 3) else parts[-2]
                return label.upper() if len(label) <= 4 else label.capitalize()

    if external_lookups:
        owner = _lookup_dns_owner_https(validated_ip)
        if owner:
            return owner

    return "Custom ISP"


def run_dns_benchmark(
    current_dns: list[str],
    sanitize: bool = False,
    external_lookups: bool = True,
) -> list[DnsResult]:
    """Compare raw UDP DNS query latency across the current DNS server and public resolvers."""
    domains = ["google.com", "cloudflare.com", "github.com"]
    targets: list[tuple[str, str, str, bool, str]] = []
    if current_dns:
        primary = current_dns[0]
        disp = mask_ip(primary) if (sanitize and is_private_ip(primary)) else primary
        detected = identify_dns_provider(primary, external_lookups=external_lookups)
        targets.append((f"Current DNS ({detected})", primary, disp, True, detected))
    for name, ip in [("Cloudflare", "1.1.1.1"), ("Google DNS", "8.8.8.8"), ("Quad9", "9.9.9.9")]:
        if not current_dns or current_dns[0] != ip:
            targets.append((name, ip, ip, False, name))

    results: list[DnsResult] = []
    for name, ip, disp_ip, is_cur, detected in targets:
        samples = [ms for dom in domains if (ms := _udp_dns_query_ms(ip, dom)) is not None]
        if samples:
            results.append({
                "provider": name,
                "detected_provider": detected,
                "is_current": is_cur,
                "server": disp_ip,
                "ok": True,
                "avg_ms": round(sum(samples) / len(samples), 1),
                "is_fastest": False,
            })
        else:
            results.append({
                "provider": name,
                "detected_provider": detected,
                "is_current": is_cur,
                "server": disp_ip,
                "ok": False,
                "avg_ms": None,
                "is_fastest": False,
            })

    valid = [r for r in results if r["ok"] and r["avg_ms"] is not None]
    fastest = min(valid, key=lambda r: float(r["avg_ms"] or 0.0)) if valid else None
    for r in results:
        r["is_fastest"] = r is fastest
    return results
