from __future__ import annotations

import json
import re
import shutil
import tempfile
import zipfile
from datetime import UTC, datetime
from pathlib import Path

import yaml

from iterduca.models.settings import AppSettings
from iterduca.paths import AppPaths


class BackupService:
    FORMAT_VERSION = 1
    MAX_MEMBERS = 2048
    MAX_MEMBER_BYTES = 16 * 1024 * 1024
    MAX_TOTAL_BYTES = 128 * 1024 * 1024

    def __init__(self, paths: AppPaths) -> None:
        self.paths = paths

    def export(self, destination: Path) -> None:
        destination.parent.mkdir(parents=True, exist_ok=True)
        temporary = destination.with_suffix(destination.suffix + ".tmp")
        with zipfile.ZipFile(
            temporary,
            "w",
            compression=zipfile.ZIP_DEFLATED,
        ) as archive:
            archive.writestr(
                "manifest.json",
                json.dumps(
                    {
                        "format": self.FORMAT_VERSION,
                        "created_at": datetime.now(UTC).isoformat(timespec="seconds"),
                    },
                    indent=2,
                ),
            )
            self._write_if_exists(archive, self.paths.settings_file, "settings.json")
            self._write_if_exists(
                archive,
                self.paths.subscriptions_file,
                "subscriptions.json",
            )
            self._write_if_exists(archive, self.paths.override_file, "override.yaml")
            for profile in sorted(self.paths.profiles.glob("*.y*ml")):
                archive.write(profile, f"profiles/{profile.name}")
        temporary.replace(destination)

    def restore(self, source: Path) -> None:
        # Read and validate all members before touching the live configuration.
        with zipfile.ZipFile(source, "r") as archive:
            entries = archive.infolist()
            self._validate_names([entry.filename for entry in entries])
            if len(entries) > self.MAX_MEMBERS:
                raise ValueError("Backup contains too many members")
            if any(entry.file_size > self.MAX_MEMBER_BYTES for entry in entries):
                raise ValueError("Backup member exceeds the size limit")
            if sum(entry.file_size for entry in entries) > self.MAX_TOTAL_BYTES:
                raise ValueError("Backup exceeds the expanded size limit")
            payloads = {entry.filename: archive.read(entry) for entry in entries}
        self._validate_payloads(payloads)

        mapping = {
            "settings.json": self.paths.settings_file,
            "subscriptions.json": self.paths.subscriptions_file,
            "override.yaml": self.paths.override_file,
        }
        for profile in self.paths.profiles.glob("*.y*ml"):
            mapping[f"profiles/{profile.name}"] = profile
        for member in payloads:
            if member.startswith("profiles/"):
                mapping[member] = self.paths.profiles / member.removeprefix("profiles/")

        # Windows paths are case-insensitive. Match an existing case variant
        # with its incoming archive member instead of deleting the new file.
        destinations = {}
        for member, target in mapping.items():
            key = str(target.absolute()).casefold()
            if key not in destinations or member in payloads:
                destinations[key] = (member, target)

        staging = Path(tempfile.mkdtemp(prefix=".restore-", dir=self.paths.root))
        retain_staging = False
        previous = {}
        try:
            for index, (member, target) in enumerate(destinations.values()):
                if target.is_symlink():
                    raise ValueError("Backup restore does not replace symbolic links")
                saved = staging / f"{index}.bak"
                if target.exists():
                    shutil.copy2(target, saved)
                    previous[target] = saved
                else:
                    previous[target] = None
            changed = []
            try:
                for member, target in destinations.values():
                    changed.append(target)
                    if member in payloads:
                        self._atomic_write(target, payloads[member])
                    elif target.exists():
                        target.unlink()
            except Exception:
                errors = []
                for target in reversed(changed):
                    try:
                        saved = previous[target]
                        if saved is None:
                            target.unlink(missing_ok=True)
                        else:
                            self._atomic_write(target, saved.read_bytes())
                    except OSError as exc:
                        errors.append(str(exc))
                if errors:
                    retain_staging = True
                    raise RuntimeError(
                        f"Backup rollback incomplete; recovery files retained in {staging}"
                    )
                raise
        finally:
            if not retain_staging:
                shutil.rmtree(staging, ignore_errors=True)

    @classmethod
    def _validate_payloads(cls, payloads: dict[str, bytes]) -> None:
        try:
            manifest = json.loads(payloads["manifest.json"].decode("utf-8"))
            if not isinstance(manifest, dict) or manifest.get("format") != cls.FORMAT_VERSION:
                raise ValueError("Unsupported Iterduca backup format")
            for member, content in payloads.items():
                if member == "manifest.json":
                    continue
                if member.endswith(".json"):
                    value = json.loads(content.decode("utf-8"))
                    if not isinstance(value, dict):
                        raise ValueError(f"Invalid JSON mapping: {member}")
                    if member == "settings.json":
                        settings = AppSettings.from_dict(value)
                        if not (1 <= settings.mixed_port <= 65535 and
                                1 <= settings.controller_port <= 65535):
                            raise ValueError("Invalid port in backup settings")
                else:
                    value = yaml.safe_load(content.decode("utf-8"))
                    if member == "override.yaml" and value is None:
                        continue
                    if not isinstance(value, dict):
                        raise ValueError(f"Invalid YAML mapping: {member}")
        except (UnicodeError, TypeError, yaml.YAMLError) as exc:
            raise ValueError("Backup contains invalid configuration data") from exc

    @staticmethod
    def _write_if_exists(
        archive: zipfile.ZipFile,
        source: Path,
        member: str,
    ) -> None:
        if source.exists():
            archive.write(source, member)

    @classmethod
    def _validate_names(cls, names: list[str]) -> None:
        allowed_exact = {
            "manifest.json",
            "settings.json",
            "subscriptions.json",
            "override.yaml",
        }
        if "manifest.json" not in names:
            raise ValueError("Backup manifest is missing")

        if len({member.casefold() for member in names}) != len(names):
            raise ValueError("Backup contains duplicate members")

        for member in names:
            if member in allowed_exact:
                continue
            if member.startswith("profiles/") and not member.endswith("/"):
                relative = member.removeprefix("profiles/")
                path = Path(relative)
                if (
                    len(path.parts) == 1
                    and path.suffix.lower() in {".yaml", ".yml"}
                    and path.name == relative
                    and not re.search(r'[<>:"/\\|?*\x00-\x1f]', relative)
                    and not relative.endswith((" ", "."))
                    and not re.fullmatch(
                        r"(CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(?:\..*)?",
                        relative, flags=re.IGNORECASE
                    )
                ):
                    continue
            raise ValueError(f"Unexpected backup member: {member}")

    @staticmethod
    def _atomic_write(target: Path, content: bytes) -> None:
        target.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(
            dir=target.parent, prefix=".restore-", delete=False
        ) as handle:
            temporary = Path(handle.name)
            try:
                handle.write(content)
            except Exception:
                handle.close()
                temporary.unlink(missing_ok=True)
                raise
        try:
            temporary.replace(target)
        finally:
            temporary.unlink(missing_ok=True)
