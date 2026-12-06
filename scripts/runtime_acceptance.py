"""Windows real-core acceptance and observational desktop benchmark.

Uses a temporary application root, loopback-only controller/mixed ports,
and a direct-only profile. Never enables system proxy, TUN or startup.
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import socket
import statistics
import sys
import tempfile
import time
from pathlib import Path

import httpx
import psutil

from iterduca.core.manager import CoreManager
from iterduca.models.settings import AppSettings
from iterduca.paths import AppPaths
from iterduca.services.core_lifecycle import CoreState
from iterduca.services.core_update_service import CoreUpdateService
from iterduca.services.settings_service import SettingsService


def make_paths(root: Path) -> AppPaths:
    return AppPaths(
        root=root, profiles=root / "profiles", runtime=root / "runtime",
        logs=root / "logs", settings_file=root / "settings.json",
        subscriptions_file=root / "subscriptions.json",
        override_file=root / "override.yaml", proxy_state_file=root / "proxy-state.json",
        metrics_file=root / "metrics.json",
    )


def ports() -> tuple[int, int]:
    with socket.socket() as a, socket.socket() as b:
        a.bind(("127.0.0.1", 0))
        b.bind(("127.0.0.1", 0))
        return a.getsockname()[1], b.getsockname()[1]


def wait_for(app, predicate, timeout: float = 15.0) -> None:
    deadline = time.monotonic() + timeout
    while not predicate():
        if time.monotonic() >= deadline:
            raise RuntimeError("Acceptance condition timed out")
        app.processEvents()
        time.sleep(0.01)


def timed(operation) -> float:
    start = time.perf_counter()
    operation()
    return round((time.perf_counter() - start) * 1000, 2)


def connection_payload(count: int) -> dict:
    return {"connections": [
        {
            "id": f"demo-{i}",
            "metadata": {"host": f"host-{i}.example.invalid", "network": "tcp",
                         "process": "benchmark.exe"},
            "chains": ["DIRECT"], "rule": "MATCH",
            "upload": i * 10, "download": i * 100,
        }
        for i in range(count)
    ]}


def acquire_core(root: Path, executable: Path | None) -> tuple[Path, str, str]:
    manager = CoreManager()
    if executable is not None:
        return executable.resolve(), manager.version(executable), "local executable"
    service = CoreUpdateService(root / "downloaded-core")
    release = service.latest_windows_amd64()

    def validate(candidate: Path) -> None:
        if service.parse_version_output(manager.version(candidate)) != release.version:
            raise RuntimeError("Downloaded core version mismatch")

    path = service.install(release, validate=validate)
    return path, manager.version(path), release.sha256


def run(root: Path, executable: Path | None, report: dict) -> None:
    from PyQt6.QtWidgets import QApplication
    from iterduca.ui.main_window import MainWindow
    from iterduca.ui.theme import APP_STYLESHEET

    path, version, digest = acquire_core(root, executable)
    report["core"] = {"version": version, "archive_sha256_or_source": digest}
    paths = make_paths(root / "app")
    paths.ensure()
    mixed, controller = ports()
    profile = paths.profiles / "acceptance.yaml"
    profile.write_text(
        "allow-lan: false\n"
        "bind-address: 127.0.0.1\n"
        "ipv6: false\n"
        "mode: rule\n"
        "log-level: warning\n"
        "proxy-groups:\n"
        "  - name: Smoke\n"
        "    type: select\n"
        "    proxies: [DIRECT, REJECT]\n"
        "rules:\n"
        "  - MATCH,Smoke\n",
        encoding="utf-8",
    )
    original = profile.read_bytes()
    settings = AppSettings(
        core_path=str(path), active_profile=profile.name, mixed_port=mixed,
        controller_port=controller, system_proxy_enabled=False, tun_enabled=False,
        startup_enabled=False, auto_start_core=False, restart_core_on_crash=True,
        subscription_auto_update_enabled=False, minimize_to_tray=False,
    )
    SettingsService(paths.settings_file).save(settings)
    start = time.perf_counter()
    app = QApplication([])
    app.setQuitOnLastWindowClosed(False)
    app.setStyleSheet(APP_STYLESHEET)
    window = MainWindow(paths)
    window.resize(1220, 780)
    window.show()
    app.processEvents()
    report["metrics"]["ui_initialization_ms"] = round((time.perf_counter() - start) * 1000, 2)
    report["checks"]["ui_created"] = True
    # No system integration calls are needed in this test.
    assert not window.settings.system_proxy_enabled and not window.settings.tun_enabled
    try:
        process = psutil.Process()
        process.cpu_percent(None)
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            app.processEvents()
            time.sleep(0.02)
        report["metrics"]["idle_cpu_percent_one_core_scale"] = round(process.cpu_percent(None), 2)
        report["metrics"]["idle_rss_mib"] = round(process.memory_info().rss / 1048576, 2)
        samples = []
        for _ in range(3):
            for index in range(window.stack.count()):
                samples.append(timed(lambda: (window._navigate(index), app.processEvents())))
        report["metrics"]["page_navigation_ms"] = {
            "median": round(statistics.median(samples), 2),
            "max": max(samples), "samples": len(samples),
        }
        # Start on Overview before core polling becomes active.
        window._navigate(0)
        app.processEvents()
        start = time.perf_counter()
        assert window._start_core(interactive=False, source="acceptance")
        report["metrics"]["core_start_ms"] = round((time.perf_counter() - start) * 1000, 2)
        assert window._lifecycle.state is CoreState.RUNNING
        assert window.api is not None and window.core.running
        report["checks"]["core_started"] = True
        base = f"http://127.0.0.1:{controller}"
        with httpx.Client(timeout=3, trust_env=False) as client:
            unauthorized = client.get(base + "/version")
            assert unauthorized.status_code == 401, unauthorized.status_code
            authorized = client.get(
                base + "/version",
                headers={"Authorization": f"Bearer {window._controller_secret}"},
            )
            assert authorized.status_code == 200
        report["checks"]["controller_authentication"] = True
        assert window.api.version()
        memory = window.api.memory()
        assert isinstance(memory, int) and memory > 0
        report["metrics"]["core_memory_bytes"] = memory
        report["checks"]["controller_memory_stream"] = True
        assert isinstance(window.api.connections(), dict)
        groups = window.api.proxy_groups()
        assert any(group.name == "Smoke" for group in groups)
        window.api.select_proxy("Smoke", "REJECT")
        assert any(group.name == "Smoke" and group.now == "REJECT"
                   for group in window.api.proxy_groups())
        window.api.select_proxy("Smoke", "DIRECT")
        report["checks"]["controller_reads_and_selection"] = True
        old_generation = window._lifecycle.generation
        old_secret = window._controller_secret
        child = window.core._process
        assert child is not None
        child.kill()
        child.wait(timeout=5)
        window._poll_core_state()
        assert window._lifecycle.state is CoreState.RECOVERING
        started = time.perf_counter()
        wait_for(app, lambda: window._lifecycle.state is CoreState.RUNNING and window.core.running)
        report["metrics"]["crash_recovery_ms"] = round((time.perf_counter() - started) * 1000, 2)
        assert window._lifecycle.generation != old_generation
        assert window._controller_secret != old_secret
        report["checks"]["crash_recovery"] = True
        start = time.perf_counter()
        assert window.stop_core()
        report["metrics"]["core_stop_ms"] = round((time.perf_counter() - start) * 1000, 2)
        assert not window.core.running and window._lifecycle.state is CoreState.STOPPED
        assert window.api is None
        report["checks"]["core_stopped"] = True
        assert profile.read_bytes() == original
        report["checks"]["original_profile_unchanged"] = True
        results = []
        for count in (1000, 10000):
            payload = connection_payload(count)
            elapsed = timed(lambda: (window.connections.set_connections(payload), app.processEvents()))
            assert window.connections.table.rowCount() == count
            filter_ms = timed(lambda: (window.connections.search.setText("host-1.example.invalid"),
                                       app.processEvents()))
            assert len(window.connections._visible_payloads()) == 1
            window.connections.search.clear()
            results.append({"rows": count, "load_ms": elapsed, "filter_ms": filter_ms,
                            "rss_mib": round(process.memory_info().rss / 1048576, 2)})
        report["metrics"]["synthetic_connections"] = results
        report["checks"]["connection_capacity_10000"] = True
    finally:
        window._force_quit = True
        try:
            window.stop_core()
        finally:
            window.close()
            app.processEvents()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--core", type=Path, help="Use a preinstalled Mihomo executable")
    parser.add_argument("--output", type=Path, default=Path("build/runtime-acceptance.json"))
    args = parser.parse_args()
    if os.name != "nt":
        raise SystemExit("Windows runtime acceptance requires Windows")
    report = {"status": "failed", "environment": {
        "platform": platform.platform(), "python": sys.version,
        "logical_cpus": psutil.cpu_count(), "runner": os.environ.get("RUNNER_OS", "local"),
    }, "checks": {}, "metrics": {}}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    os.environ["NO_PROXY"] = "127.0.0.1,localhost"
    try:
        with tempfile.TemporaryDirectory(prefix="iterduca-acceptance-") as temp:
            run(Path(temp), args.core, report)
        report["status"] = "passed"
    except Exception as exc:
        report["error"] = f"{type(exc).__name__}: {exc}"
        raise
    finally:
        args.output.write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
