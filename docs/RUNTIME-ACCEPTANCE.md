# Runtime acceptance / 运行验收

Run on Windows using Python 3.12:

```powershell
python -m pip install -e ".[dev]" "psutil>=6,<8"
python scripts/runtime_acceptance.py --output build/runtime-acceptance.json
# Optional: use a local executable instead of downloading the official release
python scripts/runtime_acceptance.py --core C:\path\mihomo.exe
```

The default path fetches the official Mihomo Windows amd64 release through the
existing updater and validates its archive digest and candidate version before
execution. The report records the selected version and archive SHA-256.
The local executable option assumes the caller has verified that executable.

The test uses temporary settings, ephemeral loopback ports and a direct-only
profile. It does not enable system proxy, TUN, startup, subscriptions, or
connect to external proxy nodes. It tests real process start, authenticated
Controller calls, selector updates, crash recovery, shutdown, and profile
preservation. It deliberately kills only the child process that it started.

The JSON artifact contains measurements, not guaranteed product specifications:

| Metric | Measurement |
|---|---|
| UI initialization | QApplication construction through first processed show |
| Idle CPU | Three-second sampling period, psutil single-core scale |
| Idle memory | Client process RSS, no core running |
| Page navigation | Three passes across all pages, median and maximum |
| Core start/stop | MainWindow start and stop call duration |
| Crash recovery | Time from recovery scheduling to running state |
| Connection list | Synthetic 1,000 / 10,000 rows, load and exact-host filter |

The Windows CI offscreen run is not a full packaged cold-start benchmark,
real traffic throughput test, visible-frame rendering test, or 72-hour soak.
Metrics are observational; functional assertions are the gate. The proposed
3 s / 1% / 120 MiB / 100 ms targets require controlled hardware and repeat runs.
Network availability and official release asset availability can affect CI.
