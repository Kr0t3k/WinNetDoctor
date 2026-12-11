"""Typed dictionary schemas and external endpoint metadata for WinNet Doctor."""

from __future__ import annotations

from typing import Literal, NotRequired, TypedDict


class DiskInfo(TypedDict):
    drive: str
    total_gb: float
    free_gb: float
    used_pct: float


class PhysicalDiskReliability(TypedDict, total=False):
    temperature_c: int | None
    wear_pct: int | None
    read_errors_uncorrected: int | None
    write_errors_uncorrected: int | None
    power_on_hours: int | None


class DiskHealthReason(TypedDict):
    state: str
    title: str
    detail: str


class PhysicalDiskInfo(TypedDict):
    name: str
    media: str
    bus_type: str
    health: str
    operational_status: str
    firmware: str
    size_gb: float
    spindle_rpm: int
    serial: str
    wmi_status: str
    partitions: int
    reliability: PhysicalDiskReliability | None
    device_id: NotRequired[str]
    health_reasons: NotRequired[list[DiskHealthReason]]


class GpuInfo(TypedDict):
    name: str
    vendor: str
    vram_gb: float
    driver_version: str
    driver_date: str
    resolution: str
    refresh_hz: int
    bits_per_pixel: int
    dac_type: str
    video_mode: str
    pnp_id: str
    status: str
    processor: str


class RamModuleInfo(TypedDict):
    slot_index: int
    device_locator: str
    bank_label: str
    manufacturer: str
    part_number: str
    serial: str
    capacity_gb: float
    memory_type: str
    form_factor: str
    speed_mhz: int
    configured_speed_mhz: int
    voltage: str
    data_width: str


class RamDetails(TypedDict):
    slots_total: int
    slots_used: int
    max_capacity_gb: int
    total_installed_gb: float
    memory_type: str
    configured_speed_mhz: int
    modules: list[RamModuleInfo]


class MotherboardInfo(TypedDict):
    manufacturer: str
    product: str
    version: str
    serial: NotRequired[str]


class BiosInfo(TypedDict):
    manufacturer: str
    version: str
    release_date: str
    firmware_type: NotRequired[str]
    secure_boot: NotRequired[str]


class OsDetails(TypedDict):
    display_version: str
    build: str
    version: str
    install_date: str
    last_boot: str
    system_dir: str
    os_arch: str
    startup_names: list[str]


class BatteryInfo(TypedDict):
    present: bool
    status: str
    power_plan: NotRequired[str]
    name: NotRequired[str]
    charge_pct: NotRequired[int | None]
    wear_pct: NotRequired[float | None]
    design_mwh: NotRequired[int | None]
    full_charge_mwh: NotRequired[int | None]
    design_voltage_mv: NotRequired[int]
    est_runtime_min: NotRequired[int | None]


class SystemInfo(TypedDict):
    hostname: str
    os: str
    architecture: str
    computer_model: str
    motherboard: MotherboardInfo
    bios: BiosInfo
    cpu_cores: int
    cpu_physical_cores: int
    cpu_logical_processors: int
    cpu_name: str
    cpu_max_clock_mhz: int
    cpu_l2_kb: int
    cpu_l3_kb: int
    cpu_socket: str
    cpu_load_pct: float
    gpus: list[GpuInfo]
    ram_total_gb: float
    ram_used_gb: float
    ram_used_pct: float
    ram_details: RamDetails
    uptime_hours: float
    startup_apps_count: int
    system_drive: str
    temp_drive: str
    temp_size_mb: float
    disks: list[DiskInfo]
    physical_disks: list[PhysicalDiskInfo]
    battery: BatteryInfo
    os_details: NotRequired[OsDetails]
    chassis_type: NotRequired[str]
    cpu_manufacturer: NotRequired[str]
    cpu_caption: NotRequired[str]
    cpu_current_clock_mhz: NotRequired[int]
    cpu_virtualization: NotRequired[bool | None]
    cpu_address_width: NotRequired[int]
    temp_just_cleaned: NotRequired[bool]


class ProcessInfo(TypedDict):
    name: str
    pid: int
    proc_count: int
    ram_mb: float
    cpu_s: float
    exe_path: str
    file_desc: str
    product_name: str
    display_name: str


class EventError(TypedDict):
    time: str
    time_full: str
    log: str
    level: str
    source: str
    event_id: int
    record_id: int
    task: str
    opcode: str
    process_id: int
    thread_id: int
    user: str
    machine: str
    message: str
    full_message: str


class EventAnalysis(TypedDict):
    headline: str
    summary: str
    causes: list[str]
    actions: list[str]
    parsed_fields: list[tuple[str, str]]


class ProcessesEvents(TypedDict):
    top_ram: list[ProcessInfo]
    top_cpu: list[ProcessInfo]
    event_errors: list[EventError]


class WifiInfo(TypedDict):
    connected: bool
    ssid: NotRequired[str]
    bssid: NotRequired[str]
    signal_pct: NotRequired[int | None]
    radio_type: NotRequired[str]
    channel: NotRequired[str]
    band: NotRequired[str]
    rx_mbps: NotRequired[str]
    tx_mbps: NotRequired[str]


class IspInfo(TypedDict):
    isp: str
    city: str
    public_ip: str


class NetworkInfo(TypedDict):
    adapter: str
    link_speed: str
    local_ip: str
    gateway_display: str
    dns_servers: list[str]
    wifi: WifiInfo
    isp_info: IspInfo
    mac_address: NotRequired[str]
    gateway: NotRequired[str | None]


class PingResult(TypedDict):
    label: str
    target: str
    reachable: bool
    loss_pct: int
    avg_ms: float | None
    min_ms: float | None
    max_ms: float | None
    jitter_ms: float | None


class TracerouteHop(TypedDict):
    hop: int
    ip: str
    avg_ms: float | None
    status: str


class PortCheck(TypedDict):
    service: str
    target: str
    ok: bool
    ms: float


class DnsResult(TypedDict):
    provider: str
    detected_provider: str
    is_current: bool
    server: str
    ok: bool
    avg_ms: float | None
    is_fastest: bool


class SpeedTestResult(TypedDict):
    ok: bool
    skipped: bool
    download_mbps: float | None
    upload_mbps: float | None
    ping_ms: float | None
    jitter_ms: float | None
    server_label: str
    server_sponsor: str
    server_location: str
    engine: str
    seconds: float
    bytes_down: int
    bytes_up: int


class Finding(TypedDict):
    severity: str
    category: str
    title: str
    detail: str
    action: str
    fixable: bool
    fix_action: str | None


class FixResult(TypedDict):
    action_id: str
    ok: bool
    title: str
    output: str
    needs_admin: bool
    remaining_temp_mb: NotRequired[float]
    duration_s: NotRequired[float]
    reboot_required: NotRequired[bool]


class FixInfo(TypedDict):
    id: str
    title: str
    description: str
    category: Literal["network", "system"]
    command_preview: str
    impact: Literal["none", "brief_disconnect", "brief_shell_restart", "reboot_required"]
    requires_admin: bool


class ScanError(TypedDict):
    stage: str
    message: str


class ExternalHost(TypedDict):
    host: str
    purpose: str
    optional: str


class LiveGpuSample(TypedDict):
    name: str
    util_pct: float
    temp_c: float | None


class LiveDiskSample(TypedDict):
    index: int
    title: str
    short_tag: str
    model: str
    bus: str
    letters: list[str]
    active_pct: float
    total_mbs: float
    read_mbs: float
    write_mbs: float
    free_gb: float
    total_gb: float
    used_pct: float
    temp_c: float | None
    warn_temp_c: float | None


class LiveSample(TypedDict):
    cpu_pct: float
    cpu_temp_c: float | None
    cpu_temp_source: str
    cpu_temp_status: str
    ram_pct: float
    ram_used_gb: float
    ram_total_gb: float
    gpu: LiveGpuSample
    disks: list[LiveDiskSample]


class Report(TypedDict):
    app_version: str
    generated_at: str
    sanitized: bool
    system: SystemInfo
    processes_events: ProcessesEvents
    network: NetworkInfo
    pings: list[PingResult]
    dns_benchmark: list[DnsResult]
    port_checks: list[PortCheck]
    traceroute: list[TracerouteHop]
    speed_test: SpeedTestResult
    health_score: int
    overall_status: str
    findings: list[Finding]
    errors: list[ScanError]
    ticket_summary: str


EXTERNAL_HOSTS: tuple[dict[str, str], ...] = (
    {
        "host": "1.1.1.1",
        "purpose": "ICMP ping, mini-traceroute, raw UDP DNS benchmark, and TCP/53 reachability check",
        "optional": "No",
    },
    {
        "host": "8.8.8.8",
        "purpose": "Raw UDP DNS latency benchmark (Google Public DNS)",
        "optional": "No",
    },
    {
        "host": "9.9.9.9",
        "purpose": "Raw UDP DNS latency benchmark (Quad9)",
        "optional": "No",
    },
    {
        "host": "google.com",
        "purpose": "ICMP ping, outbound HTTPS (TCP/443) reachability check, and DNS query target",
        "optional": "No",
    },
    {
        "host": "cloudflare.com",
        "purpose": "DNS query target used during the raw UDP DNS benchmark",
        "optional": "No",
    },
    {
        "host": "github.com",
        "purpose": "Outbound HTTPS (TCP/443) reachability check, DNS target, and optional verified PawnIO driver download",
        "optional": "No (core check; PawnIO download only on user click)",
    },
    {
        "host": "teams.microsoft.com",
        "purpose": "Outbound HTTPS (TCP/443) reachability check for Microsoft Teams",
        "optional": "No",
    },
    {
        "host": "ipinfo.io",
        "purpose": "HTTPS ISP/city lookup and public DNS server owner identification",
        "optional": "Yes (disabled when external lookups are off)",
    },
    {
        "host": "ipwho.is",
        "purpose": "HTTPS fallback for ISP/city lookup and public DNS server owner identification",
        "optional": "Yes (disabled when external lookups are off)",
    },
    {
        "host": "www.speedtest.net",
        "purpose": "HTTPS speed test server list discovery (probes up to 6 nearby Ookla HTTPS nodes and selects the fastest)",
        "optional": "Yes (opt-in speed test only)",
    },
    {
        "host": "speed.cloudflare.com",
        "purpose": "HTTPS speed test fallback server for download, upload, and latency measurement",
        "optional": "Yes (opt-in speed test only)",
    },
)
