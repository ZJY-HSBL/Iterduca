"""Bounded session-scoped latency and provider operations, independent of Qt."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass, field
from threading import Lock

from iterduca.core.api import MihomoApi


@dataclass(frozen=True, slots=True)
class NetworkSession:
    generation: int
    base_url: str
    secret: str = field(repr=False)


@dataclass(frozen=True, slots=True)
class NetworkResult:
    generation: int
    kind: str
    name: str
    group: str = ""
    delay: int = -1
    error: str = ""


class NetworkController:
    """Own one bounded executor across all sessions.

    Session replacement cancels queued work and drops retired results. Work
    already inside a Controller request cannot be forcibly cancelled. The UI
    must recheck generation when consuming a result on its event thread.
    """

    def __init__(self, *, max_workers: int = 6, max_pending: int = 2048) -> None:
        if max_workers < 1 or max_pending < 1:
            raise ValueError("Network worker and queue limits must be positive")
        self._pool = ThreadPoolExecutor(
            max_workers=max_workers, thread_name_prefix="iterduca-network"
        )
        self._max_pending = max_pending
        self._lock = Lock()
        self._session: NetworkSession | None = None
        self._closed = False
        self._pending: dict[tuple, Future] = {}

    def set_session(self, session: NetworkSession | None) -> None:
        with self._lock:
            if self._closed:
                return
            self._session = session
            retired = tuple(self._pending.values())
        for future in retired:
            future.cancel()

    def submit(
        self,
        kind: str,
        names: Iterable[str],
        deliver: Callable[[NetworkResult], None],
        *,
        group: str = "",
    ) -> int:
        if kind not in ("latency", "proxy-update", "proxy-healthcheck", "rule-update"):
            raise ValueError(f"Unsupported network operation: {kind}")
        names = tuple(dict.fromkeys(name for name in names if name))
        if not names:
            return 0
        submitted = []
        with self._lock:
            session = self._session
            if self._closed or session is None:
                return 0
            # Updates and health checks on the same proxy provider must not overlap.
            category = "proxy-provider" if kind.startswith("proxy-") else kind
            jobs = [
                ((session.generation, category, group, name), name)
                for name in names
                if (session.generation, category, group, name) not in self._pending
            ]
            if len(self._pending) + len(jobs) > self._max_pending:
                raise RuntimeError("Network task queue is full; retry after active tasks finish.")
            for key, name in jobs:
                future = self._pool.submit(self._execute, session, kind, name, group)
                self._pending[key] = future
                submitted.append((key, future))

        for key, future in submitted:
            future.add_done_callback(
                lambda done, key=key: self._completed(key, done, deliver)
            )
        return len(submitted)

    def _execute(
        self, session: NetworkSession, kind: str, name: str, group: str
    ) -> NetworkResult:
        with self._lock:
            if self._closed or self._session != session:
                return NetworkResult(session.generation, kind, name, group)
        client = None
        try:
            client = MihomoApi(
                session.base_url, session.secret, timeout=6.0 if kind == "latency" else 20.0
            )
            if kind == "latency":
                delay = client.delay(name)
                return NetworkResult(session.generation, kind, name, group, delay)
            if kind == "proxy-update":
                client.update_proxy_provider(name)
            elif kind == "proxy-healthcheck":
                client.healthcheck_proxy_provider(name)
            else:
                client.update_rule_provider(name)
            return NetworkResult(session.generation, kind, name, group)
        except Exception as exc:
            return NetworkResult(session.generation, kind, name, group, error=str(exc))
        finally:
            if client is not None:
                client.close()

    def _completed(
        self, key: tuple, future: Future, deliver: Callable[[NetworkResult], None]
    ) -> None:
        with self._lock:
            if self._pending.get(key) is future:
                del self._pending[key]
            current = (
                not self._closed and self._session is not None
                and self._session.generation == key[0]
            )
        if not current or future.cancelled():
            return
        try:
            result = future.result()
        except Exception as exc:
            # Includes unexpected cleanup errors; preserve operation identity.
            kind = "proxy-update" if key[1] == "proxy-provider" else key[1]
            result = NetworkResult(key[0], kind, key[3], key[2], error=str(exc))
        deliver(result)

    def close(self) -> None:
        with self._lock:
            if self._closed:
                return
            self._closed = True
            self._session = None
        self._pool.shutdown(wait=False, cancel_futures=True)
