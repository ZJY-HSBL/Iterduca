from queue import Empty, Queue
from threading import Event
from unittest.mock import patch

import pytest

from iterduca.services.network_controller import NetworkController, NetworkSession


def session(generation=1):
    return NetworkSession(generation, "http://127.0.0.1:9090", "private-token")


@pytest.mark.parametrize(
    ("kind", "method", "timeout"),
    [
        ("latency", "delay", 6.0),
        ("proxy-update", "update_proxy_provider", 20.0),
        ("proxy-healthcheck", "healthcheck_proxy_provider", 20.0),
        ("rule-update", "update_rule_provider", 20.0),
    ],
)
def test_dispatch_and_client_cleanup(kind, method, timeout):
    controller = NetworkController()
    results = Queue()
    try:
        controller.set_session(session())
        with patch("iterduca.services.network_controller.MihomoApi") as factory:
            api = factory.return_value
            api.delay.return_value = 42
            assert controller.submit(kind, ["alpha", "alpha"], results.put, group="g") == 1
            result = results.get(timeout=5)
            assert (result.generation, result.kind, result.name, result.group) == (
                1, kind, "alpha", "g"
            )
            assert result.delay == (42 if kind == "latency" else -1)
            assert not result.error
            factory.assert_called_once_with(session().base_url, session().secret, timeout=timeout)
            getattr(api, method).assert_called_once_with("alpha")
            api.close.assert_called_once_with()
    finally:
        controller.close()


def test_retired_session_drops_result_and_cancels_queued_work():
    controller = NetworkController(max_workers=1)
    started, release = Event(), Event()
    results = Queue()

    def delay(name):
        if name == "old":
            started.set()
            assert release.wait(5)
        return 20

    try:
        with patch("iterduca.services.network_controller.MihomoApi") as factory:
            factory.return_value.delay.side_effect = delay
            controller.set_session(session())
            assert controller.submit("latency", ["old", "queued"], results.put) == 2
            assert started.wait(5)
            controller.set_session(None)
            controller.set_session(session(2))
            assert controller.submit("latency", ["new"], results.put) == 1
            release.set()
            assert results.get(timeout=5).generation == 2
            assert [c.args[0] for c in factory.return_value.delay.call_args_list] == ["old", "new"]
            with pytest.raises(Empty):
                results.get_nowait()
    finally:
        release.set()
        controller.close()


def test_provider_conflicts_and_queue_limit():
    controller = NetworkController(max_workers=1, max_pending=1)
    started, release = Event(), Event()
    results = Queue()

    def update(name):
        started.set()
        assert release.wait(5)

    try:
        with patch("iterduca.services.network_controller.MihomoApi") as factory:
            factory.return_value.update_proxy_provider.side_effect = update
            controller.set_session(session())
            assert controller.submit("proxy-update", ["a"], results.put) == 1
            assert started.wait(5)
            assert controller.submit("proxy-healthcheck", ["a"], results.put) == 0
            with pytest.raises(RuntimeError, match="queue is full"):
                controller.submit("rule-update", ["b"], results.put)
            release.set()
            assert not results.get(timeout=5).error
    finally:
        release.set()
        controller.close()


def test_failure_result_and_secret_representation():
    controller = NetworkController()
    results = Queue()
    try:
        controller.set_session(session())
        assert "private-token" not in repr(session())
        with patch("iterduca.services.network_controller.MihomoApi") as factory:
            api = factory.return_value
            api.delay.side_effect = OSError("timeout")
            assert controller.submit("latency", ["alpha"], results.put) == 1
            result = results.get(timeout=5)
            assert result.delay == -1
            assert result.error == "timeout"
            api.close.assert_called_once_with()
    finally:
        controller.close()


def test_inactive_and_closed_controller_reject_work():
    controller = NetworkController()
    results = Queue()
    assert controller.submit("latency", ["alpha"], results.put) == 0
    controller.close()
    controller.set_session(session())
    assert controller.submit("latency", ["alpha"], results.put) == 0
    with pytest.raises(ValueError):
        controller.submit("invalid", ["alpha"], results.put)
