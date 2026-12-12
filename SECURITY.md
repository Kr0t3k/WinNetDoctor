# Security & Release Integrity Policy

## Supported Versions

Only the latest tagged release on `main` receives security updates and fixes.

## Reporting a Vulnerability

Please report security issues privately using GitHub Security Advisories on this repository
(`Security -> Advisories -> Report a vulnerability`) rather than opening a public issue.
Include steps to reproduce, affected Windows version, and any relevant sanitized logs.

## Release Integrity & Build Governance

- **Maintainer:** [@Kr0t3k](https://github.com/Kr0t3k) (multi-factor authentication enabled on GitHub).
- **Reproducible CI builds:** All release binaries (`WinNetDoctor-v*-win64.zip`,
  `WinNetDoctor-Setup-v*.exe`) and `SHA256SUMS.txt` are built on GitHub-hosted runners from
  tagged commits via [`.github/workflows/release.yml`](.github/workflows/release.yml).
- **Code signing status:** Community releases are currently unsigned; verify `SHA256SUMS.txt`
  before running or build locally from source. Optional Authenticode signing hooks are wired into
  `release.yml` and remain safely skipped unless signing secrets are configured.
- **Code review:** Pull requests from external contributors are reviewed before merge, including
  changes to CI workflows, build scripts, and packaging configuration.

### Privacy & Network Behavior

This program will not transfer any information to other networked systems unless specifically
requested by the user or the person installing or operating it.

- WinNet Doctor sends **zero telemetry** and has no analytics or crash-reporting endpoints.
- Standard diagnostic scans run only when triggered by the user and perform read-only network
  connectivity checks (`1.1.1.1`, `8.8.8.8`, `9.9.9.9`, `google.com`, `cloudflare.com`,
  `github.com`, `teams.microsoft.com`).
- Optional ISP/DNS owner lookups (`ipinfo.io`, `ipwho.is`) can be disabled in **Settings**.
- Speed tests (`www.speedtest.net`, `speed.cloudflare.com`) and the optional Microsoft-signed
  [PawnIO](https://pawnio.eu/) CPU temperature sensor driver download (`github.com`, SHA-256
  verified) are strictly opt-in and never run automatically.
- Full host-by-host transparency is documented in [`README.md`](README.md#external-network-calls--privacy)
  and displayed inside the application under **Settings -> External Services Transparency**.

### Uninstallation

- **Installer builds (`WinNetDoctor-Setup-v*.exe`)**: Uninstall cleanly via Windows
  **Settings -> Apps -> Installed apps -> WinNet Doctor -> Uninstall**.
- **Portable builds (`WinNetDoctor-v*-win64.zip`)**: Delete the extracted folder (and optionally
  `%APPDATA%\WinNetDoctor` and `%LOCALAPPDATA%\WinNetDoctor` to remove saved settings and logs).
