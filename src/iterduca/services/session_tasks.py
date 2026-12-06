"""Bounded, session-aware scheduling for read-only background operations."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from concurrent.futures import CancelledError, Future, ThreadPoolExecutor
from dataclasses import dataclass
from threading import Lock


@dataclass(frozen=True, slots=True)
class TaskResult:
    key: str
    ticket: int
    value: object = None
    error: Exception | None = None


class SessionTaskScheduler:
    """Coalesce duplicate reads and invalidate results from retired sessions.

    Delivery may happen on a worker thread. Consumers must marshal results to
    their own event loop and call is_current again immediately before applying
    them. Running operations cannot be forcibly cancelled; they must use
    finite I/O timeouts and must not mutate application or network state.
    """

    def __init__(self, keys: Iterable[str], *, max_workers: int = 2) -> None:
        self._keys = frozenset(keys)
        if not self._keys or max_workers < 1:
            raise ValueError("Expected task keys and at least one worker")
        self._executor = ThreadPoolExecutor(
            max_workers=max_workers, thread_name_prefix="iterduca-read"
        )
        self._lock = Lock()
        self._closed = False
        self._ticket = 0
        self._latest: dict[str, int] = {}
        self._pending: dict[str, Future] = {}

    def submit(
        self,
        key: str,
        operation: Callable[[], object],
        deliver: Callable[[TaskResult], None],
    ) -> bool:
        if key not in self._keys:
            raise ValueError(f"Unregistered task: {key}")
        with self._lock:
            if self._closed or key in self._pending:
                return False
            self._ticket += 1
            ticket = self._ticket
            future = self._executor.submit(operation)
            self._latest[key] = ticket
            self._pending[key] = future

        def completed(done: Future) -> None:
            try:
                result = TaskResult(key, ticket, value=done.result())
            except CancelledError:
                return
            except Exception as exc:
                result = TaskResult(key, ticket, error=exc)
            with self._lock:
                if self._pending.get(key) is done:
                    del self._pending[key]
                if self._closed or self._latest.get(key) != ticket:
                    return
            # Invalidation can race delivery; the event-loop consumer must
            # recheck the ticket before applying a result.
            deliver(result)

        future.add_done_callback(completed)
        return True

    def is_current(self, result: TaskResult) -> bool:
        with self._lock:
            return not self._closed and self._latest.get(result.key) == result.ticket

    def invalidate(self, key: str | None = None) -> None:
        """Discard queued/results for one key or all keys; keep scheduler open."""
        with self._lock:
            keys = tuple(self._latest) if key is None else (key,)
            pending = []
            for name in keys:
                self._latest.pop(name, None)
                future = self._pending.pop(name, None)
                if future is not None:
                    pending.append(future)
        # Future.cancel can synchronously invoke a callback; never hold lock.
        for future in pending:
            future.cancel()

    def close(self) -> None:
        with self._lock:
            if self._closed:
                return
            self._closed = True
        self.invalidate()
        self._executor.shutdown(wait=False, cancel_futures=True)
