"""GUI-thread lifecycle state and cleanup orchestration, independent of Qt."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from enum import Enum


class CoreState(str, Enum):
    STOPPED = "stopped"
    STARTING = "starting"
    RUNNING = "running"
    STOPPING = "stopping"
    FAILED = "failed"
    RECOVERING = "recovering"


class CoreLifecycle:
    def __init__(self) -> None:
        self.state = CoreState.STOPPED
        self.generation = 0
        self.cleanup_pending = False

    @property
    def can_start(self) -> bool:
        return not self.cleanup_pending and self.state in (
            CoreState.STOPPED, CoreState.FAILED, CoreState.RECOVERING
        )

    @property
    def can_stop(self) -> bool:
        return self.cleanup_pending or self.state in (
            CoreState.RUNNING, CoreState.RECOVERING
        )

    def begin_start(self) -> bool:
        if not self.can_start:
            return False
        self.generation += 1
        self.state = CoreState.STARTING
        return True

    def started(self) -> None:
        if self.state is not CoreState.STARTING:
            raise RuntimeError("Core startup is not in progress")
        self.state = CoreState.RUNNING

    def begin_stop(self) -> None:
        self.generation += 1
        self.state = CoreState.STOPPING

    def stopped(self, *, failed: bool = False, cleanup_pending: bool = False) -> None:
        if self.state is not CoreState.STOPPING:
            raise RuntimeError("Core cleanup is not in progress")
        self.cleanup_pending = cleanup_pending
        self.state = CoreState.FAILED if failed or cleanup_pending else CoreState.STOPPED

    def schedule_recovery(self) -> int | None:
        if self.state is not CoreState.FAILED or self.cleanup_pending:
            return None
        self.generation += 1
        self.state = CoreState.RECOVERING
        return self.generation

    def recovery_is_current(self, ticket: int) -> bool:
        return self.state is CoreState.RECOVERING and self.generation == ticket

    def accepts_runtime_result(self, ticket: int) -> bool:
        return self.state is CoreState.RUNNING and self.generation == ticket


def attempt_cleanup(steps: Iterable[tuple[str, Callable[[], None]]]) -> list[str]:
    """Attempt every cleanup step and retain labeled errors for retry/reporting."""
    errors = []
    for name, operation in steps:
        try:
            operation()
        except Exception as exc:
            errors.append(f"{name}: {exc}")
    return errors
