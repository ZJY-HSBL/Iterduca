from pathlib import Path
from queue import Queue
from threading import Event
from unittest.mock import Mock

from iterduca.services.update_controller import UpdateController, VerifiedInstaller
from iterduca.services.core_update_service import CoreRelease


def make_controller():
    app, core, version = Mock(), Mock(), Mock()
    return UpdateController(app, core, version), app, core, version


def test_single_flight_until_result_acknowledged():
    controller, app, _, _ = make_controller()
    started, release = Event(), Event()
    results = Queue()

    def check():
        started.set()
        assert release.wait(5)
        return "release"

    app.check.side_effect = check
    try:
        assert controller.check_app(results.put)
        assert started.wait(5)
        assert controller.busy and not controller.core_busy
        assert not controller.check_core(None, results.put)
        release.set()
        result = results.get(timeout=5)
        assert result.kind == "app-check" and result.value == "release"
        assert controller.busy and controller.is_current(result)
        assert controller.acknowledge(result)
        assert not controller.acknowledge(result)
        assert not controller.busy
    finally:
        release.set()
        controller.close()


def test_app_download_keeps_original_release_identity(tmp_path):
    controller, app, _, _ = make_controller()
    results = Queue()
    info = Mock()
    path = tmp_path / "setup.exe"
    app.download_verified_installer.return_value = path
    try:
        assert controller.download_app(info, tmp_path, results.put)
        result = results.get(timeout=5)
        assert result.value == VerifiedInstaller(path, info)
        app.download_verified_installer.assert_called_once_with(info, tmp_path)
        assert controller.acknowledge(result)
    finally:
        controller.close()


def test_core_install_checks_candidate_before_commit():
    controller, _, core, version = make_controller()
    results = Queue()
    release = CoreRelease("1.2.3", "v1.2.3", "core.zip", "https://github.com/a", "a"*64, 1)
    candidate = Path("candidate.exe")
    managed = Path("mihomo.exe")
    version.return_value = "Mihomo v1.2.3"
    core.parse_version_output.return_value = "1.2.3"

    def install(release, progress, *, validate):
        validate(candidate)
        return managed

    core.install.side_effect = install
    try:
        assert controller.install_core(release, lambda value: None, results.put)
        result = results.get(timeout=5)
        assert controller.core_busy
        version.assert_called_once_with(candidate)
        assert result.value == (str(managed), "1.2.3", "Mihomo v1.2.3")
        assert controller.acknowledge(result)
    finally:
        controller.close()


def test_core_version_mismatch_returns_error():
    controller, _, core, version = make_controller()
    results = Queue()
    release = CoreRelease("1.2.3", "v1.2.3", "core.zip", "https://github.com/a", "a"*64, 1)
    version.return_value = "Mihomo v0.0.1"
    core.parse_version_output.return_value = "0.0.1"

    def install(release, progress, *, validate):
        validate(Path("candidate.exe"))
        raise AssertionError("candidate must not reach commit")

    core.install.side_effect = install
    try:
        assert controller.install_core(release, lambda value: None, results.put)
        result = results.get(timeout=5)
        assert "does not match" in result.error
        assert controller.acknowledge(result)
    finally:
        controller.close()


def test_closed_controller_rejects_operations():
    controller, _, _, _ = make_controller()
    controller.close()
    assert not controller.check_app(lambda result: None)
    assert not controller.check_core(None, lambda result: None)
    controller.close()
