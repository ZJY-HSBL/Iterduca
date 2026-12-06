from queue import Queue
from threading import Event
from types import SimpleNamespace
from unittest.mock import Mock

import httpx
import pytest

from iterduca.services.profile_controller import (
    ProfileBusyError,
    ProfileController,
    safe_subscription_error,
)


def make_controller():
    profiles, subscriptions, backup = Mock(), Mock(), Mock()
    return ProfileController(profiles, subscriptions, backup), profiles, subscriptions, backup


def info(name):
    return SimpleNamespace(profile_name=name)


def test_single_writer_and_busy_until_acknowledged(tmp_path):
    controller, profiles, subscriptions, backup = make_controller()
    started, release = Event(), Event()
    results = Queue()

    def update(name):
        started.set()
        assert release.wait(5)
        return info(name)

    subscriptions.update.side_effect = update
    try:
        assert controller.submit("update", "a.yaml", results.put)
        assert started.wait(5)
        assert controller.busy
        assert not controller.submit("update-all", "", results.put)
        for op in (
            lambda: controller.delete("a.yaml"),
            lambda: controller.import_file(tmp_path / "a.yaml"),
            lambda: controller.export_backup(tmp_path / "backup.zip"),
            lambda: controller.restore_backup(tmp_path / "backup.zip"),
            controller.snapshot,
        ):
            with pytest.raises(ProfileBusyError):
                op()
        release.set()
        result = results.get(timeout=5)
        assert result.updated == ("a.yaml",)
        assert controller.busy
        assert not controller.acknowledge(result.ticket + 1)
        assert controller.acknowledge(result.ticket)
        assert not controller.busy
        controller.delete("a.yaml")
        profiles.delete.assert_called_once_with("a.yaml")
        subscriptions.forget.assert_called_once_with("a.yaml")
        backup.restore.assert_not_called()
    finally:
        release.set()
        controller.close()


def test_bulk_update_continues_after_individual_failure():
    controller, _, subscriptions, _ = make_controller()
    results = Queue()
    subscriptions.list.return_value = [info("a"), info("b"), info("c")]
    subscriptions.update.side_effect = [
        info("a"), ValueError("https://example.com/?token=secret"), info("c")
    ]
    try:
        assert controller.submit("update-all", "", results.put, background=True)
        result = results.get(timeout=5)
        assert result.updated == ("a", "c")
        assert result.background
        assert len(result.failures) == 1
        assert "secret" not in result.failures[0]
        assert subscriptions.update.call_count == 3
        assert controller.acknowledge(result.ticket)
    finally:
        controller.close()


def test_http_error_does_not_expose_url_or_credentials():
    request = httpx.Request("GET", "https://example.com/sub?token=private")
    response = httpx.Response(403, request=request)
    error = httpx.HTTPStatusError(str(request.url), request=request, response=response)
    assert safe_subscription_error(error) == "HTTP 403"
    assert safe_subscription_error(httpx.ReadTimeout("private")) == "Network request timed out"


def test_local_failure_releases_guard(tmp_path):
    controller, profiles, subscriptions, backup = make_controller()
    backup.restore.side_effect = OSError("disk unavailable")
    try:
        with pytest.raises(OSError):
            controller.restore_backup(tmp_path / "backup.zip")
        assert not controller.busy
        profiles.list_profiles.return_value = []
        subscriptions.list.return_value = [info("a")]
        assert controller.snapshot()[1]["a"].profile_name == "a"
    finally:
        controller.close()


def test_add_error_delivered_and_acknowledged():
    controller, _, subscriptions, _ = make_controller()
    results = Queue()
    subscriptions.add.side_effect = ValueError("raw secret")
    try:
        assert controller.submit("add", "https://example.com", results.put)
        result = results.get(timeout=5)
        assert result.updated == ()
        assert result.failures
        assert "secret" not in result.failures[0]
        assert controller.acknowledge(result.ticket)
    finally:
        controller.close()


def test_closed_controller_rejects_work(tmp_path):
    controller, _, _, _ = make_controller()
    controller.close()
    assert not controller.submit("add", "url", lambda result: None)
    with pytest.raises(ProfileBusyError):
        controller.import_file(tmp_path / "a.yaml")
    controller.close()
