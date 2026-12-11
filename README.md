# WinNet Doctor

[![CI](https://github.com/Kr0t3k/WinNetDoctor/actions/workflows/ci.yml/badge.svg)](https://github.com/Kr0t3k/WinNetDoctor/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/Python-3.11%2B-3776ab)
![Platform](https://img.shields.io/badge/Platform-Windows%2010%20%2F%2011-0067c0)
![License](https://img.shields.io/badge/License-MIT-107c10)

**WinNet Doctor** (`v3.0.0`) is a native Windows desktop diagnostics utility built with Python and PySide6 (Qt 6) for L1/L2 IT support technicians, remote troubleshooting, and end-user PC health checks.

It collects hardware, storage S.M.A.R.T., Windows Event Log, Wi-Fi/Ethernet, latency/jitter, DNS, port reachability, and opt-in speed test diagnostics in parallel, computes an automated health triage with a ticket-ready summary, and exports standalone HTML or JSON reports with one-click Privacy Mode redaction.

---

## Demo

![WinNet Doctor Demo — Scan, Triage, Safe Fixes & Privacy Mode](docs/demo.gif)

*Captured headlessly with synthetic RFC 5737 data (`scripts/record_demo.py`). See [docs/RECORDING.md](docs/RECORDING.md) for manual recording settings.*

<details>
<summary><strong>Screenshots (Light &amp; Dark — all 6 pages with Privacy Mode ON)</strong></summary>

| Overview (Dark) | Overview (Light) |
|---|---|
| ![Overview Dark](docs/screenshots/overview_dark.png) | ![Overview Light](docs/screenshots/overview_light.png) |

| Network & Speed Test (Dark) | Network & Speed Test (Light) |
|---|---|
| ![Network Dark](docs/screenshots/network_dark.png) | ![Network Light](docs/screenshots/network_light.png) |

| Hardware & Storage | Event Log Inspector |
|---|---|
| ![Hardware Dark](docs/screenshots/hardware_dark.png) | ![Events Dark](docs/screenshots/events_dark.png) |

| Safe Remediations | Settings & Transparency |
|---|---|
| ![Fixes Dark](docs/screenshots/fixes_dark.png) | ![Settings Dark](docs/screenshots/settings_dark.png) |

</details>

---

## Features

- **Health Overview & Automated Triage** — Weighted 0–100 health ring, plain-language severity cards (`Critical` / `Warning` / `OK`) with inline **Fix now** links, real-time 1-second telemetry sparklines (CPU + °C, RAM, GPU + °C, and every physical disk + °C), and a 1-click **Copy Summary** formatted for Jira/Slack tickets.
- **Network & Opt-In Speed Test** — Active adapter and Wi-Fi link details via native `wlanapi.dll` (language-independent), Gateway vs. Cloudflare vs. Google latency/jitter/packet-loss isolation, raw UDP/53 DNS resolver benchmark with provider detection, hop-by-hop mini-traceroute timeline, outbound TCP port checks (`53`, `443`, GitHub, Teams), and an **opt-in** multi-stream HTTPS speed test with an animated arc speedometer and data-consumed counter.
- **System & Hardware Deep-Dive** — CPU, GPU (with 64-bit `CurrentControlSet` VRAM detection), RAM slot-by-slot DIMM specs, Motherboard/BIOS/UEFI/Secure Boot, OS details, Power/Battery wear, logical drive usage donut, physical disk S.M.A.R.T. health breakdown, and Top 5 RAM & CPU processes with native Windows icons.
- **Windows Event Log Inspector (Last 48h)** — Master-detail view with severity filter chips, search, and plain-English root-cause analysis for common crash, driver, disk, network, and service events.
- **Safe 1-Click Remediations (10 Actions)** — Non-destructive L1/L2 maintenance actions grouped by category (`All`, `Recommended`, `Network`, `System`) with scan-driven `Recommended` badges, transparent monospace command previews, impact confirmations, per-card run status, and a timestamped session history console (scrubbed under Privacy Mode): `Flush DNS`, `Clear ARP & NetBIOS Cache`, `Renew DHCP`, `Quick Connectivity Re-Check`, `Open Windows Network & DNS Settings`, `Reset Winsock & TCP/IP Stack`, `Clear User Temp Files`, `Restart Windows Explorer`, `Restart Print Spooler`, and read-only `Check Windows Image Health (DISM)`. `Clear User Temp` validates `%TEMP%` strictly, ignores files modified within 24 hours, and never descends into symlinks or NTFS junctions. Elevated actions check `IsUserAnAdmin()` upfront and offer an explicit **Restart as Administrator** option.
- **Zero-Rescan Privacy Mode & Exports** — Toggle Privacy Mode (`Ctrl+P`) at any time to redact hostnames, IPv4/IPv6 addresses, MAC/BSSID, Wi-Fi SSID, hardware serials, user profile paths, and event/ticket strings across both the live UI and exported standalone **HTML** (`Ctrl+E`) or **JSON** (`Ctrl+Shift+E`) reports.
- **Windows 11 Fluent UI & Accessibility** — Neutral Light/Dark Fluent surfaces synchronized with Windows OS theme and native DWM titlebar, dynamic Windows accent color with guaranteed WCAG 2.1 AA contrast (`>= 4.5:1`), inline SVG vector icons, full keyboard focus rings and shortcuts (`Ctrl+1`–`6`, `Ctrl+R`, `Ctrl+T`, `Ctrl+P`, `Ctrl+E`, `Ctrl+Shift+E`, `Ctrl+Shift+C`, `F1`), and automatic respect for Windows animation settings.

---

## Quick Start

### Run from Source (Windows 10 / 11, Python 3.11+)

```powershell
git clone https://github.com/Kr0t3k/WinNetDoctor.git
cd WinNetDoctor
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
$env:PYTHONPATH = "src"
python -m winnet
```

Or install in editable mode and launch via the registered entry point:

```powershell
pip install -e .
winnet-doctor
```

### Download Portable Bundle or Windows Installer

Pre-built Windows releases are published under **GitHub Releases** (built automatically via `.github/workflows/release.yml` on tagged releases):
- `WinNetDoctor-v3.0.0-win64.zip` — fast-starting portable `--onedir` bundle (extract and run `WinNetDoctor.exe`, no temporary self-extraction delay)
- `WinNetDoctor-Setup-v3.0.0.exe` — per-user Inno Setup installer (Start Menu shortcut + uninstaller, no Administrator prompt required)
- `SHA256SUMS.txt` — cryptographic SHA-256 checksums for every release file

Verify integrity before running:

```powershell
Get-FileHash .\WinNetDoctor-v3.0.0-win64.zip -Algorithm SHA256
Get-Content .\SHA256SUMS.txt
```

> **Windows SmartScreen / Antivirus note:** Official signed releases use SignPath Foundation Authenticode certificates (see [Code signing policy](#code-signing-policy) below). Community or pre-approval builds without an Authenticode certificate may trigger a SmartScreen warning on first launch — always verify `SHA256SUMS.txt` against the GitHub Release, or build locally from source. If Microsoft Defender flags a false positive, you can submit the verified release binary via the [Microsoft Security Intelligence submission portal](https://www.microsoft.com/en-us/wdsi/filesubmission).

### Build Portable Bundle & Installer Locally

```powershell
pip install -r requirements-dev.txt
pyinstaller --noconfirm --clean WinNetDoctor.spec
# Portable bundle: dist\WinNetDoctor\WinNetDoctor.exe
# Optional Inno Setup installer (requires Inno Setup 6):
iscc /DAppVersion=3.0.0 packaging\installer.iss
```

### Run Tests & Linter

```powershell
pip install -r requirements-dev.txt
ruff check .
$env:QT_QPA_PLATFORM = "offscreen"
pytest -v
```

---

## Architecture

```text
src/winnet/
├── __main__.py              # Entry point (`python -m winnet`)
├── version.py               # Single source of truth for version, identity & User-Agent
├── paths.py                 # Bundled assets, %APPDATA% settings & %LOCALAPPDATA% logs
├── logging_setup.py         # Rotating file logger (winnet.log) + stderr handler
├── assets/
│   ├── app_icon.ico
│   └── pawnio/              # Signed PawnIO.Modules binaries (IntelMSR.bin, AMDFamily17.bin, LGPL-2.1)
├── core/                    # Pure Python + Win32/PowerShell diagnostics engine (no Qt imports)
│   ├── __init__.py          # Public engine facade
│   ├── models.py            # TypedDict report and telemetry schemas
│   ├── schemas.py           # Frozen, slotted @dataclass models with lossless dict/JSON round-trip
│   ├── shell.py             # Hidden-console System32-pinned subprocess & PowerShell -File JSON runner
│   ├── live_monitor.py      # Thin live telemetry facade composing core/sensors/
│   ├── sensors/             # Modular Win32 sensors (CPU load, RAM, disks, NVML/ADL2/IGCL/PDH GPU, PawnIO/CoreTemp/HWiNFO/ACPI thermal)
│   ├── pawnio_installer.py  # SHA-256 verified PawnIO driver downloader & UAC installer
│   ├── system.py            # Hardware inventory, logical drives & S.M.A.R.T. explanation
│   ├── processes.py         # Top RAM/CPU processes with friendly app display names
│   ├── events.py            # 48h Event Log collection & plain-English event analyzer
│   ├── network.py           # Active adapter, native wlanapi.dll Wi-Fi & HTTPS ISP lookup
│   ├── connectivity.py      # Language-independent ping/jitter, traceroute & TCP port checks
│   ├── dns.py               # Raw UDP/53 DNS benchmark & thread-safe provider lookup
│   ├── speedtest.py         # Opt-in multi-stream HTTPS speed test (Ookla + Cloudflare fallback)
│   ├── triage.py            # Weighted 0-100 health score, recommendations & ticket summary
│   ├── scan.py              # Fault-isolated parallel scan orchestrator
│   ├── fixes.py             # 10 safe remediations, strict %TEMP% guard & UAC elevation check
│   ├── privacy.py           # Non-mutating deep-copy report redaction (IPv4/IPv6/paths/IDs/serials)
│   ├── export.py            # Escaped standalone HTML & schema-versioned JSON exporters
│   └── scripts/             # External PowerShell CIM/Registry/EventLog scripts (*.ps1)
└── ui/                      # PySide6 Fluent Design 2 presentation layer
    ├── app.py               # QApplication bootstrap, AppUserModelID & safe thread exit
    ├── theme.py             # Light/Dark Fluent tokens, Windows accent + WCAG contrast math
    ├── qss.py               # Single dynamic QSS stylesheet generator
    ├── settings.py          # Validated JSON persistence (%APPDATA%\WinNetDoctor\settings.json)
    ├── icons.py             # Inline SVG vector icon library (QtSvg, theme-tinted)
    ├── workers.py           # QThread workers for scan, speed test, fixes & process refresh
    ├── chrome.py            # Left navigation rail, top command bar & bottom status bar
    ├── controllers/         # Cohesive QObject controllers (Scan, Fix, ReportStore, Export, Elevation, Telemetry, ChromePresenter, WorkerRegistry)
    ├── main_window.py       # Slim window composition root wiring chrome, pages, shortcuts & controllers
    ├── pages/               # Overview, Network, Hardware, Events, Fixes, Settings
    ├── widgets/             # HealthRing, Sparkline, Speedometer, StorageDonut, Scroll, InfoBar
    └── dialogs/             # Hardware detail dialogs & S.M.A.R.T. DiskHealthDialog
packaging/
├── launcher.py              # PyInstaller entry point
└── installer.iss            # Per-user Inno Setup 6 Windows installer script
scripts/
└── record_demo.py           # Headless synthetic README demo GIF generator
tests/
├── test_events.py           # Event Log categorization, plain-English diagnosis & parser tests
├── test_export.py           # JSON schema & HTML XSS-escaping tests
├── test_fixes.py            # All 10 remediations, TEMP guard, NTFS junction safety & UAC tests
├── test_live_monitor.py     # Win32 telemetry, GPU sensor fallback & PawnIO thermal reader tests
├── test_parsers.py          # Multi-language ping & tracert parser unit tests
├── test_pawnio_installer.py # SHA-256 verification, HTTPS download & installer error-path tests
├── test_privacy.py          # IPv4/IPv6/SID/DNS/serial masking & full report redaction tests
├── test_scan_resilience.py  # Partial collector failure & offline/opt-in isolation tests
├── test_schemas.py          # Frozen dataclass immutability & byte-for-byte JSON round-trip tests
├── test_system.py           # Hardware inventory, drive stats & S.M.A.R.T. health tests
├── test_triage.py           # Scoring, finding accuracy & ticket summary tests
└── ui/
    ├── test_theme_contrast.py  # Automated WCAG 2.1 AA contrast verification (Light/Dark + 9 accents)
    └── test_ui_smoke.py        # Public-API headless Qt tests, Privacy toggle, stray-window & private-access AST guards
```

---

## External Network Calls & Privacy

WinNet Doctor sends **zero telemetry** and never uses plain `http://`. Every HTTP request sends an honest `User-Agent` (`WinNetDoctor/3.0.0 (+https://github.com/Kr0t3k/WinNetDoctor)`). The same table below is displayed inside **Settings -> External Services Transparency**:

| Host | Purpose | Optional |
|---|---|---|
| `1.1.1.1` | ICMP ping, mini-traceroute, raw UDP DNS benchmark (querying `google.com`, `cloudflare.com`, `github.com`), and TCP/53 reachability check | No |
| `8.8.8.8` | Raw UDP DNS latency benchmark (Google Public DNS) | No |
| `9.9.9.9` | Raw UDP DNS latency benchmark (Quad9) | No |
| `google.com` | ICMP ping, outbound HTTPS (TCP/443) reachability check, and DNS query target | No |
| `cloudflare.com` | DNS query target used during the raw UDP DNS benchmark | No |
| `github.com` | Outbound HTTPS (TCP/443) reachability check, DNS query target, and optional SHA-256 verified PawnIO driver download | No (core check; PawnIO download only on user click) |
| `teams.microsoft.com` | Outbound HTTPS (TCP/443) reachability check for Microsoft Teams | No |
| `ipinfo.io` | HTTPS ISP/city lookup and public DNS server owner identification | Yes (disabled when external lookups are off) |
| `ipwho.is` | HTTPS fallback for ISP/city lookup and public DNS server owner identification | Yes (disabled when external lookups are off) |
| `www.speedtest.net` | HTTPS speed test server discovery (probes up to 6 nearby Ookla HTTPS nodes and selects the fastest) | Yes (opt-in speed test only) |
| `speed.cloudflare.com` | HTTPS speed test fallback for download, upload, and latency measurement | Yes (opt-in speed test only) |

---

## Technical Highlights & Engineering Decisions

*For a deep dive into the rationale, alternatives considered, and trade-offs behind these choices, see [docs/DESIGN_DECISIONS.md](docs/DESIGN_DECISIONS.md).*

- **Zero-subprocess live telemetry**: `LiveResourceMonitor` queries CPU (`GetSystemTimes`), RAM (`GlobalMemoryStatusEx`), physical disk I/O and temperatures (`DeviceIoControl` `IOCTL_DISK_PERFORMANCE` / `IOCTL_STORAGE_QUERY_PROPERTY`), GPU utilization/temperature (Windows PDH counters plus NVIDIA NVML, AMD ADL, and Intel IGCL DLLs), and CPU die temperature (direct Intel `MSR` / AMD `SMN` via the optional Microsoft-signed [PawnIO](https://pawnio.eu/) driver when installed and elevated, with Core Temp / HWiNFO64 shared-memory and dynamic ACPI fallbacks) directly via `ctypes`.
- **Language-independent Windows diagnostics**: Wi-Fi metrics are read directly through `wlanapi.dll` (`WlanQueryInterface`) rather than parsing localized `netsh` labels, and `parse_ping_output` matches universal `TTL` + latency patterns across English, Romanian, German, French, and other Windows locales.
- **Defensive cleanup & explicit UAC**: `resolve_safe_temp_dir()` rejects empty, relative, drive-root, user-home, system, and reparse-point paths before deletion; `clear_temp()` inspects `FILE_ATTRIBUTE_REPARSE_POINT` via `os.lstat` so symlinks and NTFS junctions are never traversed, and skips files modified in the last 24 hours. Actions requiring elevation check `IsUserAnAdmin()` upfront and ask the user before relaunching via `ShellExecuteW(..., "runas", ...)`.
- **Crash-safe Qt thread shutdown**: Background `QThread` workers running blocking Win32/socket calls are never killed with `QThread.terminate()` (which corrupts CPython's GIL/thread state on Windows); instead, signals are disconnected, interruption is requested, and if a blocking native call outlives the brief grace window, the process exits cleanly via `os._exit()` after Qt teardown.
- **Automated visual contrast verification**: Instead of hand-tuning static accent colors, `ui/theme.py` derives accessible Light and Dark accent shades in HSL space from the user's Windows DWM accent color and `tests/ui/test_theme_contrast.py` verifies `>= 4.5:1` WCAG 2.1 AA contrast across normal and extreme accent colors in CI.

---

## Code signing policy

Free code signing provided by [SignPath.io](https://signpath.io/), certificate by [SignPath Foundation](https://signpath.org/).

- **Committers, reviewers, and approvers:** [@Kr0t3k](https://github.com/Kr0t3k)
- **Privacy policy:** This program will not transfer any information to other networked systems unless specifically requested by the user or the person installing or operating it. See [External Network Calls & Privacy](#external-network-calls--privacy) and [SECURITY.md](SECURITY.md) for the complete host list, governance rules, and uninstall instructions.
- **Reproducible CI builds:** Release binaries are built exclusively on GitHub-hosted runners via [`.github/workflows/release.yml`](.github/workflows/release.yml) and require manual maintainer approval before signing.

---

## License

Released under the [MIT License](LICENSE). Optional bundled PawnIO sensor modules (`IntelMSR.bin`, `AMDFamily17.bin`) are redistributed under `LGPL-2.1-or-later`; see [THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md).
