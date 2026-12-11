"""Immutable, slotted dataclass schemas with lossless dict/JSON round-trip serialization."""

from __future__ import annotations

import copy
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any


def _extras(data: Mapping[str, Any], known: frozenset[str]) -> tuple[tuple[str, Any], ...]:
    return tuple((k, copy.deepcopy(v)) for k, v in data.items() if k not in known)


def _merge_ordered(
    values: dict[str, Any],
    extras: tuple[tuple[str, Any], ...],
    key_order: tuple[str, ...],
) -> dict[str, Any]:
    merged: dict[str, Any] = dict(values)
    for k, v in extras:
        merged[k] = copy.deepcopy(v)
    if not key_order:
        return merged
    ordered: dict[str, Any] = {}
    for k in key_order:
        if k in merged:
            ordered[k] = merged[k]
    for k, v in merged.items():
        if k not in ordered:
            ordered[k] = v
    return ordered


def as_report_dict(report: DiagnosticReport | Mapping[str, Any]) -> dict[str, Any]:
    """Normalize either a DiagnosticReport dataclass or a mapping into a plain dict."""
    if isinstance(report, DiagnosticReport):
        return report.to_dict()
    return dict(report)


@dataclass(frozen=True, slots=True)
class PingRecord:
    label: str = ""
    target: str = ""
    reachable: bool = False
    loss_pct: int = 100
    avg_ms: float | None = None
    min_ms: float | None = None
    max_ms: float | None = None
    jitter_ms: float | None = None
    _extra: tuple[tuple[str, Any], ...] = ()
    _key_order: tuple[str, ...] = ()

    _KNOWN = frozenset({"label", "target", "reachable", "loss_pct", "avg_ms", "min_ms", "max_ms", "jitter_ms"})

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> PingRecord:
        return cls(
            label=str(data.get("label") or ""),
            target=str(data.get("target") or ""),
            reachable=bool(data.get("reachable", False)),
            loss_pct=int(data.get("loss_pct", 100)),
            avg_ms=float(data["avg_ms"]) if data.get("avg_ms") is not None else None,
            min_ms=float(data["min_ms"]) if data.get("min_ms") is not None else None,
            max_ms=float(data["max_ms"]) if data.get("max_ms") is not None else None,
            jitter_ms=float(data["jitter_ms"]) if data.get("jitter_ms") is not None else None,
            _extra=_extras(data, cls._KNOWN),
            _key_order=tuple(data.keys()),
        )

    def to_dict(self) -> dict[str, Any]:
        present = set(self._key_order) if self._key_order else self._KNOWN
        all_vals: dict[str, Any] = {
            "label": self.label,
            "target": self.target,
            "reachable": self.reachable,
            "loss_pct": self.loss_pct,
            "avg_ms": self.avg_ms,
            "min_ms": self.min_ms,
            "max_ms": self.max_ms,
            "jitter_ms": self.jitter_ms,
        }
        vals = {k: v for k, v in all_vals.items() if k in present}
        return _merge_ordered(vals, self._extra, self._key_order)


@dataclass(frozen=True, slots=True)
class DnsRecord:
    provider: str = ""
    detected_provider: str = ""
    is_current: bool = False
    server: str = ""
    ok: bool = False
    avg_ms: float | None = None
    is_fastest: bool = False
    _extra: tuple[tuple[str, Any], ...] = ()
    _key_order: tuple[str, ...] = ()

    _KNOWN = frozenset({"provider", "detected_provider", "is_current", "server", "ok", "avg_ms", "is_fastest"})

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> DnsRecord:
        return cls(
            provider=str(data.get("provider") or ""),
            detected_provider=str(data.get("detected_provider") or ""),
            is_current=bool(data.get("is_current", False)),
            server=str(data.get("server") or ""),
            ok=bool(data.get("ok", False)),
            avg_ms=float(data["avg_ms"]) if data.get("avg_ms") is not None else None,
            is_fastest=bool(data.get("is_fastest", False)),
            _extra=_extras(data, cls._KNOWN),
            _key_order=tuple(data.keys()),
        )

    def to_dict(self) -> dict[str, Any]:
        present = set(self._key_order) if self._key_order else self._KNOWN
        all_vals: dict[str, Any] = {
            "provider": self.provider,
            "detected_provider": self.detected_provider,
            "is_current": self.is_current,
            "server": self.server,
            "ok": self.ok,
            "avg_ms": self.avg_ms,
            "is_fastest": self.is_fastest,
        }
        vals = {k: v for k, v in all_vals.items() if k in present}
        return _merge_ordered(vals, self._extra, self._key_order)


@dataclass(frozen=True, slots=True)
class SpeedTestRecord:
    ok: bool = False
    skipped: bool = True
    download_mbps: float | None = None
    upload_mbps: float | None = None
    ping_ms: float | None = None
    jitter_ms: float | None = None
    server_label: str = ""
    server_sponsor: str = ""
    server_location: str = ""
    engine: str = ""
    seconds: float = 0.0
    bytes_down: int = 0
    bytes_up: int = 0
    _extra: tuple[tuple[str, Any], ...] = ()
    _key_order: tuple[str, ...] = ()

    _KNOWN = frozenset({
        "ok",
        "skipped",
        "download_mbps",
        "upload_mbps",
        "ping_ms",
        "jitter_ms",
        "server_label",
        "server_sponsor",
        "server_location",
        "engine",
        "seconds",
        "bytes_down",
        "bytes_up",
    })

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> SpeedTestRecord:
        return cls(
            ok=bool(data.get("ok", False)),
            skipped=bool(data.get("skipped", False)),
            download_mbps=float(data["download_mbps"]) if data.get("download_mbps") is not None else None,
            upload_mbps=float(data["upload_mbps"]) if data.get("upload_mbps") is not None else None,
            ping_ms=float(data["ping_ms"]) if data.get("ping_ms") is not None else None,
            jitter_ms=float(data["jitter_ms"]) if data.get("jitter_ms") is not None else None,
            server_label=str(data.get("server_label") or ""),
            server_sponsor=str(data.get("server_sponsor") or ""),
            server_location=str(data.get("server_location") or ""),
            engine=str(data.get("engine") or ""),
            seconds=float(data.get("seconds") or 0.0),
            bytes_down=int(data.get("bytes_down") or 0),
            bytes_up=int(data.get("bytes_up") or 0),
            _extra=_extras(data, cls._KNOWN),
            _key_order=tuple(data.keys()),
        )

    def to_dict(self) -> dict[str, Any]:
        present = set(self._key_order) if self._key_order else self._KNOWN
        all_vals: dict[str, Any] = {
            "ok": self.ok,
            "skipped": self.skipped,
            "download_mbps": self.download_mbps,
            "upload_mbps": self.upload_mbps,
            "ping_ms": self.ping_ms,
            "jitter_ms": self.jitter_ms,
            "server_label": self.server_label,
            "server_sponsor": self.server_sponsor,
            "server_location": self.server_location,
            "engine": self.engine,
            "seconds": self.seconds,
            "bytes_down": self.bytes_down,
            "bytes_up": self.bytes_up,
        }
        vals = {k: v for k, v in all_vals.items() if k in present}
        return _merge_ordered(vals, self._extra, self._key_order)


@dataclass(frozen=True, slots=True)
class FindingRecord:
    severity: str = "INFO"
    category: str = ""
    title: str = ""
    detail: str = ""
    action: str = ""
    fixable: bool = False
    fix_action: str | None = None
    _extra: tuple[tuple[str, Any], ...] = ()
    _key_order: tuple[str, ...] = ()

    _KNOWN = frozenset({"severity", "category", "title", "detail", "action", "fixable", "fix_action"})

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> FindingRecord:
        return cls(
            severity=str(data.get("severity") or "INFO"),
            category=str(data.get("category") or ""),
            title=str(data.get("title") or ""),
            detail=str(data.get("detail") or ""),
            action=str(data.get("action") or ""),
            fixable=bool(data.get("fixable", False)),
            fix_action=str(data["fix_action"]) if data.get("fix_action") is not None else None,
            _extra=_extras(data, cls._KNOWN),
            _key_order=tuple(data.keys()),
        )

    def to_dict(self) -> dict[str, Any]:
        present = set(self._key_order) if self._key_order else self._KNOWN
        all_vals: dict[str, Any] = {
            "severity": self.severity,
            "category": self.category,
            "title": self.title,
            "detail": self.detail,
            "action": self.action,
            "fixable": self.fixable,
            "fix_action": self.fix_action,
        }
        vals = {k: v for k, v in all_vals.items() if k in present}
        return _merge_ordered(vals, self._extra, self._key_order)


@dataclass(frozen=True, slots=True)
class FixResultRecord:
    action_id: str = ""
    ok: bool = False
    title: str = ""
    output: str = ""
    needs_admin: bool = False
    duration_s: float | None = None
    reboot_required: bool = False
    remaining_temp_mb: float | None = None
    _extra: tuple[tuple[str, Any], ...] = ()
    _key_order: tuple[str, ...] = ()

    _KNOWN = frozenset({
        "action_id",
        "ok",
        "title",
        "output",
        "needs_admin",
        "duration_s",
        "reboot_required",
        "remaining_temp_mb",
    })

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> FixResultRecord:
        return cls(
            action_id=str(data.get("action_id") or ""),
            ok=bool(data.get("ok", False)),
            title=str(data.get("title") or ""),
            output=str(data.get("output") or ""),
            needs_admin=bool(data.get("needs_admin", False)),
            duration_s=float(data["duration_s"]) if data.get("duration_s") is not None else None,
            reboot_required=bool(data.get("reboot_required", False)),
            remaining_temp_mb=(
                float(data["remaining_temp_mb"]) if data.get("remaining_temp_mb") is not None else None
            ),
            _extra=_extras(data, cls._KNOWN),
            _key_order=tuple(data.keys()),
        )

    def to_dict(self) -> dict[str, Any]:
        present = set(self._key_order) if self._key_order else self._KNOWN
        all_vals: dict[str, Any] = {
            "action_id": self.action_id,
            "ok": self.ok,
            "title": self.title,
            "output": self.output,
            "needs_admin": self.needs_admin,
            "duration_s": self.duration_s,
            "reboot_required": self.reboot_required,
            "remaining_temp_mb": self.remaining_temp_mb,
        }
        vals = {k: v for k, v in all_vals.items() if k in present}
        return _merge_ordered(vals, self._extra, self._key_order)


@dataclass(frozen=True, slots=True)
class LiveGpuRecord:
    name: str = ""
    util_pct: float = 0.0
    temp_c: float | None = None

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> LiveGpuRecord:
        return cls(
            name=str(data.get("name") or ""),
            util_pct=float(data.get("util_pct") or 0.0),
            temp_c=float(data["temp_c"]) if data.get("temp_c") is not None else None,
        )

    def to_dict(self) -> dict[str, Any]:
        return {"name": self.name, "util_pct": self.util_pct, "temp_c": self.temp_c}


@dataclass(frozen=True, slots=True)
class LiveSampleRecord:
    cpu_pct: float = 0.0
    cpu_temp_c: float | None = None
    cpu_temp_source: str = ""
    cpu_temp_status: str = ""
    ram_pct: float = 0.0
    ram_used_gb: float = 0.0
    ram_total_gb: float = 0.0
    gpu: LiveGpuRecord = LiveGpuRecord()
    disks: tuple[dict[str, Any], ...] = ()

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> LiveSampleRecord:
        gpu_raw = data.get("gpu")
        return cls(
            cpu_pct=float(data.get("cpu_pct") or 0.0),
            cpu_temp_c=float(data["cpu_temp_c"]) if data.get("cpu_temp_c") is not None else None,
            cpu_temp_source=str(data.get("cpu_temp_source") or ""),
            cpu_temp_status=str(data.get("cpu_temp_status") or ""),
            ram_pct=float(data.get("ram_pct") or 0.0),
            ram_used_gb=float(data.get("ram_used_gb") or 0.0),
            ram_total_gb=float(data.get("ram_total_gb") or 0.0),
            gpu=LiveGpuRecord.from_dict(gpu_raw) if isinstance(gpu_raw, Mapping) else LiveGpuRecord(),
            disks=tuple(copy.deepcopy(d) for d in (data.get("disks") or []) if isinstance(d, Mapping)),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "cpu_pct": self.cpu_pct,
            "cpu_temp_c": self.cpu_temp_c,
            "cpu_temp_source": self.cpu_temp_source,
            "cpu_temp_status": self.cpu_temp_status,
            "ram_pct": self.ram_pct,
            "ram_used_gb": self.ram_used_gb,
            "ram_total_gb": self.ram_total_gb,
            "gpu": self.gpu.to_dict(),
            "disks": [copy.deepcopy(d) for d in self.disks],
        }


@dataclass(frozen=True, slots=True)
class SystemRecord:
    hostname: str = ""
    os: str = ""
    cpu_name: str = ""
    ram_total_gb: float = 0.0
    ram_used_gb: float = 0.0
    ram_used_pct: float = 0.0
    uptime_hours: float = 0.0
    temp_size_mb: float = 0.0
    _extra: tuple[tuple[str, Any], ...] = ()
    _key_order: tuple[str, ...] = ()

    _KNOWN = frozenset({
        "hostname",
        "os",
        "cpu_name",
        "ram_total_gb",
        "ram_used_gb",
        "ram_used_pct",
        "uptime_hours",
        "temp_size_mb",
    })

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> SystemRecord:
        return cls(
            hostname=str(data.get("hostname") or ""),
            os=str(data.get("os") or ""),
            cpu_name=str(data.get("cpu_name") or ""),
            ram_total_gb=float(data.get("ram_total_gb") or 0.0),
            ram_used_gb=float(data.get("ram_used_gb") or 0.0),
            ram_used_pct=float(data.get("ram_used_pct") or 0.0),
            uptime_hours=float(data.get("uptime_hours") or 0.0),
            temp_size_mb=float(data.get("temp_size_mb") or 0.0),
            _extra=_extras(data, cls._KNOWN),
            _key_order=tuple(data.keys()),
        )

    def to_dict(self) -> dict[str, Any]:
        present = set(self._key_order) if self._key_order else self._KNOWN
        all_vals: dict[str, Any] = {
            "hostname": self.hostname,
            "os": self.os,
            "cpu_name": self.cpu_name,
            "ram_total_gb": self.ram_total_gb,
            "ram_used_gb": self.ram_used_gb,
            "ram_used_pct": self.ram_used_pct,
            "uptime_hours": self.uptime_hours,
            "temp_size_mb": self.temp_size_mb,
        }
        vals = {k: v for k, v in all_vals.items() if k in present}
        return _merge_ordered(vals, self._extra, self._key_order)


@dataclass(frozen=True, slots=True)
class NetworkRecord:
    adapter: str = ""
    link_speed: str = ""
    local_ip: str = ""
    gateway_display: str = ""
    dns_servers: tuple[str, ...] = ()
    _extra: tuple[tuple[str, Any], ...] = ()
    _key_order: tuple[str, ...] = ()

    _KNOWN = frozenset({"adapter", "link_speed", "local_ip", "gateway_display", "dns_servers"})

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> NetworkRecord:
        return cls(
            adapter=str(data.get("adapter") or ""),
            link_speed=str(data.get("link_speed") or ""),
            local_ip=str(data.get("local_ip") or ""),
            gateway_display=str(data.get("gateway_display") or ""),
            dns_servers=tuple(str(d) for d in (data.get("dns_servers") or [])),
            _extra=_extras(data, cls._KNOWN),
            _key_order=tuple(data.keys()),
        )

    def to_dict(self) -> dict[str, Any]:
        present = set(self._key_order) if self._key_order else self._KNOWN
        all_vals: dict[str, Any] = {
            "adapter": self.adapter,
            "link_speed": self.link_speed,
            "local_ip": self.local_ip,
            "gateway_display": self.gateway_display,
            "dns_servers": list(self.dns_servers),
        }
        vals = {k: v for k, v in all_vals.items() if k in present}
        return _merge_ordered(vals, self._extra, self._key_order)


@dataclass(frozen=True, slots=True)
class DiagnosticReport:
    """Immutable, strongly typed diagnostic report with lossless dict/JSON round-trip."""

    generated_at: str = ""
    sanitized: bool = False
    health_score: int = 100
    overall_status: str = "HEALTHY"
    system: SystemRecord = SystemRecord()
    network: NetworkRecord = NetworkRecord()
    pings: tuple[PingRecord, ...] = ()
    dns_benchmark: tuple[DnsRecord, ...] = ()
    speed_test: SpeedTestRecord = SpeedTestRecord()
    findings: tuple[FindingRecord, ...] = ()
    ticket_summary: str = ""
    _extra: tuple[tuple[str, Any], ...] = ()
    _key_order: tuple[str, ...] = ()

    _KNOWN = frozenset({
        "generated_at",
        "sanitized",
        "health_score",
        "overall_status",
        "system",
        "network",
        "pings",
        "dns_benchmark",
        "speed_test",
        "findings",
        "ticket_summary",
    })

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> DiagnosticReport:
        sys_raw = data.get("system")
        net_raw = data.get("network")
        spd_raw = data.get("speed_test")
        return cls(
            generated_at=str(data.get("generated_at") or ""),
            sanitized=bool(data.get("sanitized", False)),
            health_score=int(data.get("health_score", 100)),
            overall_status=str(data.get("overall_status") or "HEALTHY"),
            system=SystemRecord.from_dict(sys_raw) if isinstance(sys_raw, Mapping) else SystemRecord(),
            network=NetworkRecord.from_dict(net_raw) if isinstance(net_raw, Mapping) else NetworkRecord(),
            pings=tuple(PingRecord.from_dict(p) for p in (data.get("pings") or []) if isinstance(p, Mapping)),
            dns_benchmark=tuple(
                DnsRecord.from_dict(d) for d in (data.get("dns_benchmark") or []) if isinstance(d, Mapping)
            ),
            speed_test=SpeedTestRecord.from_dict(spd_raw) if isinstance(spd_raw, Mapping) else SpeedTestRecord(),
            findings=tuple(
                FindingRecord.from_dict(f) for f in (data.get("findings") or []) if isinstance(f, Mapping)
            ),
            ticket_summary=str(data.get("ticket_summary") or ""),
            _extra=_extras(data, cls._KNOWN),
            _key_order=tuple(data.keys()),
        )

    def to_dict(self) -> dict[str, Any]:
        present = set(self._key_order) if self._key_order else self._KNOWN
        all_vals: dict[str, Any] = {
            "generated_at": self.generated_at,
            "sanitized": self.sanitized,
            "health_score": self.health_score,
            "overall_status": self.overall_status,
            "system": self.system.to_dict(),
            "network": self.network.to_dict(),
            "pings": [p.to_dict() for p in self.pings],
            "dns_benchmark": [d.to_dict() for d in self.dns_benchmark],
            "speed_test": self.speed_test.to_dict(),
            "findings": [f.to_dict() for f in self.findings],
            "ticket_summary": self.ticket_summary,
        }
        vals = {k: v for k, v in all_vals.items() if k in present}
        return _merge_ordered(vals, self._extra, self._key_order)
