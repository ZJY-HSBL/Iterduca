"""Serialize profile and subscription operations without blocking the GUI on downloads."""

from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from threading import Lock

import httpx

from iterduca.services.backup_service import BackupService
from iterduca.services.profile_service import ProfileInfo, ProfileService
from iterduca.services.subscription_service import SubscriptionInfo, SubscriptionService


@dataclass(frozen=True, slots=True)
class ProfileResult:
    ticket: int
    operation: str
    background: bool
    updated: tuple[str, ...] = ()
    failures: tuple[str, ...] = ()


class ProfileBusyError(RuntimeError):
    pass


def safe_subscription_error(exc: Exception) -> str:
    # HTTP exceptions and YAML parser errors can contain credential-bearing URLs
    # or raw profile content. Never send their raw messages to the UI/log.
    if isinstance(exc, httpx.HTTPStatusError):
        return f"HTTP {exc.response.status_code}"
    if isinstance(exc, httpx.TimeoutException):
        return "Network request timed out"
    if isinstance(exc, httpx.HTTPError):
        return "Network request failed"
    if isinstance(exc, KeyError):
        return "Subscription not found"
    if isinstance(exc, OSError):
        return "Local file operation failed"
    if isinstance(exc, ValueError):
        return "Invalid subscription URL, content, or size"
    return f"Subscription operation failed ({type(exc).__name__})"


class ProfileController:
    """Own the single subscription writer and guard local profile operations.

    A submitted operation remains busy until its result is acknowledged on the
    GUI thread. This prevents a completed worker from racing a delete/restore
    before the UI applies its result. Local operations fail fast while busy.
    """

    def __init__(
        self, profiles: ProfileService, subscriptions: SubscriptionService, backup: BackupService
    ) -> None:
        self.profiles = profiles
        self.subscriptions = subscriptions
        self.backup = backup
        self._pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="iterduca-profile")
        self._lock = Lock()
        self._ticket = 0
        self._active: int | None = None
        self._local = False
        self._closed = False

    @property
    def busy(self) -> bool:
        with self._lock:
            return self._active is not None or self._local

    def _local_call(self, operation: Callable[[], object]):
        with self._lock:
            if self._closed or self._active is not None or self._local:
                raise ProfileBusyError("A profile operation is active; retry when it finishes.")
            self._local = True
        try:
            return operation()
        finally:
            with self._lock:
                self._local = False

    def import_file(self, path: Path) -> ProfileInfo:
        return self._local_call(lambda: self.profiles.import_file(path))

    def delete(self, name: str) -> None:
        def remove() -> None:
            self.profiles.delete(name)
            self.subscriptions.forget(name)

        self._local_call(remove)

    def export_backup(self, path: Path) -> None:
        self._local_call(lambda: self.backup.export(path))

    def restore_backup(self, path: Path) -> None:
        self._local_call(lambda: self.backup.restore(path))

    def snapshot(self) -> tuple[list[ProfileInfo], dict[str, SubscriptionInfo]]:
        return self._local_call(
            lambda: (
                self.profiles.list_profiles(),
                {item.profile_name: item for item in self.subscriptions.list()},
            )
        )

    def submit(
        self,
        operation: str,
        value: str,
        deliver: Callable[[ProfileResult], None],
        *,
        background: bool = False,
    ) -> bool:
        if operation not in ("add", "update", "update-all"):
            raise ValueError("Unsupported profile operation")
        with self._lock:
            if self._closed or self._active is not None or self._local:
                return False
            self._ticket += 1
            ticket = self._ticket
            self._active = ticket
            future = self._pool.submit(self._run, ticket, operation, value, background)
        future.add_done_callback(
            lambda done: self._completed(done, ticket, operation, background, deliver)
        )
        return True

    def _run(
        self, ticket: int, operation: str, value: str, background: bool
    ) -> ProfileResult:
        updated: list[str] = []
        failures: list[str] = []
        if operation == "update-all":
            for index, item in enumerate(self.subscriptions.list(), 1):
                try:
                    updated.append(self.subscriptions.update(item.profile_name).profile_name)
                except Exception as exc:
                    failures.append(f"Subscription {index}: {safe_subscription_error(exc)}")
        else:
            try:
                if operation == "add":
                    info = self.subscriptions.add(value)
                else:
                    info = self.subscriptions.update(value)
                updated.append(info.profile_name)
            except Exception as exc:
                failures.append(safe_subscription_error(exc))
        return ProfileResult(ticket, operation, background, tuple(updated), tuple(failures))

    def _completed(
        self, future: Future, ticket: int, operation: str, background: bool,
        deliver: Callable[[ProfileResult], None],
    ) -> None:
        try:
            result = future.result()
        except Exception as exc:
            result = ProfileResult(
                ticket, operation, background, failures=(safe_subscription_error(exc),)
            )
        with self._lock:
            if self._closed or self._active != ticket:
                return
        deliver(result)

    def acknowledge(self, ticket: int) -> bool:
        with self._lock:
            if self._closed or self._active != ticket:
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
