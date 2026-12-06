"""Exercise real Qt queued delivery with fake core/network boundaries."""

from queue import Queue
from threading import Event
from time import monotonic, sleep
from unittest.mock import Mock

import pytest
from PyQt6.QtWidgets import QApplication

from iterduca.paths import AppPaths
from iterduca.services.core_lifecycle import CoreState
from iterduca.services.network_controller import NetworkResult
from iterduca.ui.main_window import MainWindow


@pytest.fixture
def window(tmp_path, monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("APPDATA", str(tmp_path))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    monkeypatch.setattr("iterduca.ui.main_window.CoreLocator.discover", lambda self: None)
    monkeypatch.setattr("iterduca.ui.main_window.StartupService.is_enabled", lambda self: False)
    monkeypatch.setattr("iterduca.ui.main_window.SystemProxy.recover_stale", lambda self: False)
    app = QApplication.instance() or QApplication([])
    app.setQuitOnLastWindowClosed(False)
    paths = AppPaths.discover()
    paths.ensure()
    ui = MainWindow(paths)
    ui.health_timer.stop()
    ui.subscription_timer.stop()
    ui.core = Mock()
    ui.core.running = True
    ui.api = Mock()
    ui._lifecycle.begin_start()
    ui._lifecycle.started()
    try:
        yield app, ui
    finally:
        ui.core.running = False
        ui._force_quit = True
        ui.close()
        app.processEvents()


def spin(app, condition, timeout=5):
    deadline = monotonic() + timeout
    while not condition() and monotonic() < deadline:
        app.processEvents()
        sleep(0.005)
    assert condition()


def test_worker_result_is_delivered_on_qt_event_loop(window, monkeypatch):
    app, ui = window
    values = []
    monkeypatch.setattr(ui.overview, "set_memory", values.append)
    assert ui._poll_tasks.submit("memory", lambda: 1234, ui.bridge.poll_result.emit)
    spin(app, lambda: values == [1234])


def test_queued_read_invalidated_before_gui_delivery(window, monkeypatch):
    app, ui = window
    values = []
    monkeypatch.setattr(ui.overview, "set_memory", values.append)
    emitted = Event()

    def deliver(result):
        ui.bridge.poll_result.emit(result)
        emitted.set()

    assert ui._poll_tasks.submit("memory", lambda: 1234, deliver)
    assert emitted.wait(5)
    ui._poll_tasks.invalidate()
    app.processEvents()
    assert values == []


def test_old_network_and_traffic_events_rejected_after_restart(window, monkeypatch):
    app, ui = window
    values = Queue()
    monkeypatch.setattr(ui, "_on_latency_result", lambda *args: values.put(args))
    old = ui._lifecycle.generation
    ui._lifecycle.begin_stop()
    ui._lifecycle.stopped()
    ui._lifecycle.begin_start()
    ui._lifecycle.started()
    ui.bridge.network_result.emit(NetworkResult(old, "latency", "node", "group", 10))
    ui.bridge.traffic.emit(old, 100, 200)
    app.processEvents()
    assert values.empty()
    assert ui._latest_traffic == (0, 0)
    ui.bridge.network_result.emit(
        NetworkResult(ui._lifecycle.generation, "latency", "node", "group", 20)
    )
    spin(app, lambda: not values.empty())
    assert values.get_nowait() == ("group", "node", 20)


def test_cleanup_failure_blocks_restart_and_can_retry(window, monkeypatch):
    _, ui = window
    ui.core.running = False
    ui._system_proxy_active = True
    failure = Mock(side_effect=OSError("proxy restore failed"))
    monkeypatch.setattr(ui.system_proxy, "disable", failure)
    assert not ui.stop_core()
    assert ui._lifecycle.state is CoreState.FAILED
    assert ui._lifecycle.cleanup_pending
    ui.core.stop.assert_called_once()
    assert not ui._start_core(interactive=False, source="test")
    failure.side_effect = None
    assert ui.stop_core()
    assert ui._lifecycle.state is CoreState.STOPPED
