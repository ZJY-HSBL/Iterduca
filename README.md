<p align="center">
  <img src="docs/branding/logo.png" alt="Iterduca logo" width="420">
</p>

# Iterduca

Iterduca is a Windows client for Mihomo, written in Python and PyQt6. It manages profiles, subscriptions, proxy groups, connections, TUN and the Mihomo process.

> Current version: **v1.10.0**

[中文说明](README.zh-CN.md)

## Interface preview

The screenshots below are captured from the real PyQt6 application on a Windows GitHub runner. They use deterministic demo data only; no real subscription URLs, proxy credentials, traffic records, or connection metadata are included.

### Overview

![Iterduca Overview](docs/screenshots/overview.png)

### Proxies

![Iterduca Proxies](docs/screenshots/proxies.png)

### Connections

![Iterduca Connections](docs/screenshots/connections.png)

### Settings

![Iterduca Settings](docs/screenshots/settings.png)

### Quick navigation (Ctrl+K)

![Iterduca Quick Switcher](docs/screenshots/quick-switcher.png)

Use **Ctrl+K** or the sidebar search button to jump between the 12 pages.
The grouped sidebar scrolls on compact window sizes.

## v1.10.0 highlights

- Session-aware background Controller reads and bounded network tasks; stale events are discarded after stop/restart.
- Explicit core lifecycle and bounded crash recovery.
- Serialized profile and subscription operations, validated backup restoration with exception rollback.
- Single-flight updates, verified installer identity, and staged Mihomo candidate validation.
- Model/view Connections table with cached search keys, numeric sorting and selection restoration on refresh.

### Measured performance

| Metric | Before | After |
|---|---:|---:|
| 1,000 connections load | 75.83 ms | 6.56 ms |
| 10,000 connections load | 658.51 ms | 58.98 ms |
| 10,000 connections filter | 102.18 ms | 0.92 ms |
| 10,000 connections client RSS | 157.05 MiB | 97.62 MiB |

Windows Server 2025 runner, Python 3.12, Mihomo v1.19.34; synthetic connection snapshots and offscreen Qt. These are two individual CI runs, not guaranteed desktop performance. See [before](https://github.com/ZJY-HSBL/Iterduca/actions/runs/47647622421), [after](https://github.com/ZJY-HSBL/Iterduca/actions/runs/47648458037), and [reproduction instructions](docs/RUNTIME-ACCEPTANCE.md).

## Features

- Import YAML profiles, refresh subscriptions, inspect usage and switch routing modes.
- Search proxy nodes, test latency, inspect and close connections, view rules and providers.
- Monitor traffic, latency history and Mihomo logs.
- Manage TUN, Windows system proxy and the core process, including optional crash recovery.
- Install and verify official Mihomo binaries and Iterduca updates.
- Export settings and profiles, restore backups and generate diagnostics without credentials.

## Architecture

```text
PyQt6 Desktop / MainWindow
          │
          ├── CoreLifecycle
          ├── NetworkController
          ├── ProfileController
          └── UpdateController
          │
SessionTaskScheduler · ControllerReadSession
          │
Mihomo API / Process · Local Storage · Windows API
```

The imported profile is never edited in place. Iterduca writes a separate runtime `config.yaml` and injects only application-owned values such as `mixed-port`, `external-controller`, `secret`, and routing mode.

## Requirements

- Windows 10/11
- Python 3.12+ when running from source

Mihomo is not embedded in the Iterduca repository or application package. Iterduca can download the official Windows x64 Mihomo release on demand from MetaCubeX/mihomo, verify its SHA-256 digest, and manage it under the Iterduca application-data directory. You can also select your own external Mihomo executable in **Settings**; Iterduca never overwrites a user-selected external Core.

Official project: https://github.com/MetaCubeX/mihomo

## Windows releases

Each release can provide a standalone executable, a portable ZIP, and a per-user Setup installer. The installer places Iterduca under the current user's local Programs directory, so installation itself does not require administrator privileges. TUN elevation remains an explicit runtime action.

Maintainers: see [Release Process](docs/RELEASING.md). From v1.7.0 onward, creating a validated `release/vX.Y.Z` branch automatically publishes the matching Git tag and GitHub Release.

## Run from source

```powershell
git clone https://github.com/ZJY-HSBL/Iterduca.git
cd Iterduca
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
python -m iterduca
```

Alternatively:

```powershell
.\scripts\run.ps1
```

## First run

1. Open **Settings**. Use the built-in Core Manager to install the latest verified Windows x64 Mihomo Core, or select an external Mihomo executable.
2. Set the Mixed Port and Controller Port if the defaults conflict with another application.
3. Open **Profiles** and import a valid Mihomo/Clash-compatible YAML profile or add a subscription URL.
4. Select the Profile and click **Use selected**.
5. Return to **Overview** and click **Start core**.
6. Enable Windows System Proxy or TUN according to how you want traffic to enter Iterduca.

The Controller is always bound to `127.0.0.1` and receives a fresh random secret for each generated runtime configuration.

## Project structure

```text
Iterduca/
├── src/iterduca/
│   ├── core/          # Mihomo API, process and runtime config
│   ├── models/        # Application data models
│   ├── services/      # Profile and settings services
│   ├── system/        # Windows system integration
│   └── ui/            # PyQt6 window, pages and theme
├── tests/
├── scripts/
└── .github/workflows/
```

## Tests

```powershell
python -m pytest
python -m ruff check src tests
```

## Security design

Iterduca defaults the Mihomo Controller to loopback only and uses a generated bearer secret. Imported profiles are preserved as source material and are not overwritten. The application does not upload profiles, subscription contents, traffic data, or logs to an Iterduca service.

Profiles can contain sensitive server credentials. Do not commit personal profiles to Git repositories.

## License

Iterduca is released under the MIT License. Mihomo is an independent project and is distributed under its own license.
