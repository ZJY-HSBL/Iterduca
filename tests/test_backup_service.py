import json
import zipfile
from pathlib import Path

import pytest

from iterduca.paths import AppPaths
from iterduca.services.backup_service import BackupService


def make_paths(root: Path) -> AppPaths:
    return AppPaths(
        root=root,
        profiles=root / "profiles",
        runtime=root / "runtime",
        logs=root / "logs",
        settings_file=root / "settings.json",
        subscriptions_file=root / "subscriptions.json",
        override_file=root / "override.yaml",
        proxy_state_file=root / "proxy-state.json",
        metrics_file=root / "metrics.json",
    )


def test_backup_round_trip_replaces_configuration(tmp_path: Path) -> None:
    paths = make_paths(tmp_path / "app")
    paths.ensure()
    paths.settings_file.write_text('{"mixed_port": 7890}', encoding="utf-8")
    paths.subscriptions_file.write_text(
        '{"profile.yaml": {"url": "https://example.com/sub"}}',
        encoding="utf-8",
    )
    paths.override_file.write_text("dns:\n  enable: true\n", encoding="utf-8")
    profile = paths.profiles / "profile.yaml"
    profile.write_text("proxies: []\n", encoding="utf-8")

    archive = tmp_path / "backup.zip"
    service = BackupService(paths)
    service.export(archive)

    paths.settings_file.write_text('{"mixed_port": 9999}', encoding="utf-8")
    profile.write_text("proxies:\n  - {name: changed}\n", encoding="utf-8")
    extra = paths.profiles / "extra.yaml"
    extra.write_text("proxies: []\n", encoding="utf-8")

    service.restore(archive)

    assert json.loads(paths.settings_file.read_text(encoding="utf-8"))["mixed_port"] == 7890
    assert profile.read_text(encoding="utf-8") == "proxies: []\n"
    assert not extra.exists()


def test_backup_restore_rejects_unexpected_members(tmp_path: Path) -> None:
    paths = make_paths(tmp_path / "app")
    paths.ensure()
    archive = tmp_path / "malicious.zip"

    with zipfile.ZipFile(archive, "w") as payload:
        payload.writestr("manifest.json", '{"format": 1}')
        payload.writestr("../outside.txt", "nope")

    with pytest.raises(ValueError, match="Unexpected backup member"):
        BackupService(paths).restore(archive)

    assert not (tmp_path / "outside.txt").exists()


@pytest.mark.parametrize("member,content", [
    ("profiles/new.yaml", b"- invalid"),
    ("settings.json", b'{"mixed_port": "bad"}'),
    ("subscriptions.json", b"[]"),
    ("profiles/CON.yaml", b"proxies: []"),
    ("profiles/a:stream.yaml", b"proxies: []"),
])
def test_invalid_backup_does_not_touch_live_data(tmp_path, member, content):
    paths = make_paths(tmp_path / "app")
    paths.ensure()
    current = paths.profiles / "current.yaml"
    current.write_bytes(b"proxies: []")
    paths.settings_file.write_bytes(b'{"mixed_port": 7890}')
    source = tmp_path / "bad.zip"
    with zipfile.ZipFile(source, "w") as archive:
        archive.writestr("manifest.json", '{"format": 1}')
        archive.writestr(member, content)
    with pytest.raises(ValueError):
        BackupService(paths).restore(source)
    assert current.read_bytes() == b"proxies: []"
    assert paths.settings_file.read_bytes() == b'{"mixed_port": 7890}'


def test_duplicate_case_insensitive_members_rejected(tmp_path):
    paths = make_paths(tmp_path / "app")
    paths.ensure()
    source = tmp_path / "duplicate.zip"
    with zipfile.ZipFile(source, "w") as archive:
        archive.writestr("manifest.json", '{"format": 1}')
        archive.writestr("profiles/a.yaml", "proxies: []")
        archive.writestr("profiles/A.yaml", "proxies: []")
    with pytest.raises(ValueError, match="duplicate"):
        BackupService(paths).restore(source)


def test_restore_size_limit(tmp_path, monkeypatch):
    paths = make_paths(tmp_path / "app")
    paths.ensure()
    source = tmp_path / "large.zip"
    with zipfile.ZipFile(source, "w") as archive:
        archive.writestr("manifest.json", '{"format": 1}')
        archive.writestr("profiles/a.yaml", "x" * 100)
    monkeypatch.setattr(BackupService, "MAX_MEMBER_BYTES", 50)
    with pytest.raises(ValueError, match="size limit"):
        BackupService(paths).restore(source)


def test_write_failure_rolls_back_changed_files(tmp_path, monkeypatch):
    paths = make_paths(tmp_path / "app")
    paths.ensure()
    paths.settings_file.write_bytes(b'{"mixed_port": 7890}')
    original = paths.profiles / "old.yaml"
    original.write_bytes(b"proxies: []")
    source = tmp_path / "new.zip"
    with zipfile.ZipFile(source, "w") as archive:
        archive.writestr("manifest.json", '{"format": 1}')
        archive.writestr("settings.json", '{"mixed_port": 9000}')
        archive.writestr("profiles/new.yaml", "rules: []")
    service = BackupService(paths)
    real_write = service._atomic_write

    def fail(target, content):
        if target.name == "new.yaml":
            raise OSError("simulated disk failure")
        real_write(target, content)

    monkeypatch.setattr(service, "_atomic_write", fail)
    with pytest.raises(OSError, match="disk failure"):
        service.restore(source)
    assert paths.settings_file.read_bytes() == b'{"mixed_port": 7890}'
    assert original.read_bytes() == b"proxies: []"
    assert not (paths.profiles / "new.yaml").exists()
