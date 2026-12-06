"""Single-flight update operations with immutable result identity."""
from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from threading import Lock

from iterduca.services.core_update_service import CoreRelease, CoreUpdateService
from iterduca.services.update_service import UpdateInfo, UpdateService


@dataclass(frozen=True, slots=True)
class UpdateResult:
    ticket: int
    kind: str
    value: object = None
    error: str = ""


@dataclass(frozen=True, slots=True)
class VerifiedInstaller:
    path: Path
    info: UpdateInfo


class UpdateController:
    """Keep an operation reserved until its GUI result has been acknowledged."""

    def __init__(
        self, app: UpdateService, core: CoreUpdateService, version: Callable[[Path], str]
    ) -> None:
        self.app = app
        self.core = core
        self.version = version
        self._pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="iterduca-update")
        self._lock = Lock()
        self._ticket = 0
        self._active: tuple[int, str] | None = None
        self._closed = False

    @property
    def busy(self) -> bool:
        with self._lock:
            return self._active is not None

    @property
    def core_busy(self) -> bool:
        with self._lock:
            return self._active is not None and self._active[1].startswith("core-")

    def _submit(
        self, kind: str, work: Callable[[], object], deliver: Callable[[UpdateResult], None]
    ) -> bool:
        with self._lock:
            if self._closed or self._active is not None:
                return False
            self._ticket += 1
            ticket = self._ticket
            self._active = (ticket, kind)
            future = self._pool.submit(work)
        future.add_done_callback(lambda done: self._completed(done, ticket, kind, deliver))
        return True

    def check_app(self, deliver: Callable[[UpdateResult], None]) -> bool:
        return self._submit("app-check", self.app.check, deliver)

    def download_app(
        self, info: UpdateInfo, directory: Path, deliver: Callable[[UpdateResult], None]
    ) -> bool:
        return self._submit(
            "app-download",
            lambda: VerifiedInstaller(self.app.download_verified_installer(info, directory), info),
            deliver,
        )

    def check_core(
        self, current_path: Path | None, deliver: Callable[[UpdateResult], None]
    ) -> bool:
        def work() -> object:
            release = self.core.latest_windows_amd64()
            output = ""
            if current_path is not None and current_path.is_file():
                try:
                    output = self.version(current_path)
                except Exception:
                    pass
            current = self.core.parse_version_output(output)
            available = current is None or self.core.is_newer_than_output(release, output)
            return release, current, available

        return self._submit("core-check", work, deliver)

    def install_core(
        self, release: CoreRelease, progress: Callable[[int], None],
        deliver: Callable[[UpdateResult], None],
    ) -> bool:
        def work() -> object:
            version_output = ""

            def validate(candidate: Path) -> None:
                nonlocal version_output
                version_output = self.version(candidate)
                if self.core.parse_version_output(version_output) != release.version:
                    raise RuntimeError("Candidate Mihomo version does not match the verified release")

            path = self.core.install(release, progress, validate=validate)
            return str(path), release.version, version_output

        return self._submit("core-install", work, deliver)

    def _completed(
        self, future: Future, ticket: int, kind: str, deliver: Callable[[UpdateResult], None]
    ) -> None:
        try:
            result = UpdateResult(ticket, kind, future.result())
        except Exception as exc:
            result = UpdateResult(ticket, kind, error=str(exc))
        if self.is_current(result):
            deliver(result)

    def is_current(self, result: UpdateResult) -> bool:
        with self._lock:
            return not self._closed and self._active == (result.ticket, result.kind)

    def acknowledge(self, result: UpdateResult) -> bool:
        with self._lock:
            if self._closed or self._active != (result.ticket, result.kind):
                return False
            self._active = None
            return True

    def close(self) -> None:
        with self._lock:
            if self._closed:
                return
            self._closed = True
            self._active = None
        self._pool.shutdown(wait=False, cancel_futures=True)
