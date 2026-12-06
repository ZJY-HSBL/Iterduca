from queue import Empty, Queue
from threading import Event

import pytest

from iterduca.services.session_tasks import SessionTaskScheduler


def test_duplicate_reads_are_coalesced_and_result_is_current():
    tasks = SessionTaskScheduler(["connections"], max_workers=1)
    started, release = Event(), Event()
    results = Queue()

    def read():
        started.set()
        assert release.wait(5)
        return {"connections": []}

    try:
        assert tasks.submit("connections", read, results.put)
        assert started.wait(5)
        assert not tasks.submit("connections", lambda: "duplicate", results.put)
        release.set()
        result = results.get(timeout=5)
        assert result.value == {"connections": []}
        assert result.error is None
        assert tasks.is_current(result)
        tasks.invalidate()
        assert not tasks.is_current(result)
    finally:
        release.set()
        tasks.close()


def test_retired_running_read_cannot_replace_new_session_result():
    tasks = SessionTaskScheduler(["memory"], max_workers=1)
    started, release = Event(), Event()
    results = Queue()

    def old_read():
        started.set()
        assert release.wait(5)
        return 100

    try:
        assert tasks.submit("memory", old_read, results.put)
        assert started.wait(5)
        tasks.invalidate()
        assert tasks.submit("memory", lambda: 200, results.put)
        release.set()
        result = results.get(timeout=5)
        assert result.value == 200
        assert tasks.is_current(result)
        with pytest.raises(Empty):
            results.get_nowait()
    finally:
        release.set()
        tasks.close()


def test_invalidating_one_key_does_not_retire_other_key():
    tasks = SessionTaskScheduler(["memory", "connections"])
    results = Queue()
    try:
        assert tasks.submit("memory", lambda: 512, results.put)
        first = results.get(timeout=5)
        assert tasks.submit("connections", lambda: {}, results.put)
        second = results.get(timeout=5)
        tasks.invalidate("connections")
        assert tasks.is_current(first)
        assert not tasks.is_current(second)
    finally:
        tasks.close()


def test_failure_is_delivered_and_key_can_be_reused():
    tasks = SessionTaskScheduler(["memory"])
    results = Queue()

    def fail():
        raise OSError("controller unavailable")

    try:
        assert tasks.submit("memory", fail, results.put)
        failed = results.get(timeout=5)
        assert isinstance(failed.error, OSError)
        assert tasks.submit("memory", lambda: 123, results.put)
        successful = results.get(timeout=5)
        assert successful.value == 123
        assert not tasks.is_current(failed)
        assert tasks.is_current(successful)
        with pytest.raises(ValueError):
            tasks.submit("unknown", lambda: None, results.put)
    finally:
        tasks.close()


def test_close_rejects_new_tasks_and_invalidates_delivered_results():
    tasks = SessionTaskScheduler(["memory"])
    results = Queue()
    try:
        assert tasks.submit("memory", lambda: 1, results.put)
        result = results.get(timeout=5)
        tasks.close()
        assert not tasks.is_current(result)
        assert not tasks.submit("memory", lambda: 2, results.put)
        tasks.close()
    finally:
        tasks.close()


def test_invalidation_cancels_queued_operation():
    tasks = SessionTaskScheduler(["memory", "connections"], max_workers=1)
    started, release, queued_ran = Event(), Event(), Event()
    results = Queue()

    def blocker():
        started.set()
        assert release.wait(5)
        return 1

    try:
        assert tasks.submit("memory", blocker, results.put)
        assert started.wait(5)
        assert tasks.submit("connections", queued_ran.set, results.put)
        tasks.invalidate("connections")
        assert tasks.submit("connections", lambda: 2, results.put)
        release.set()
        received = [results.get(timeout=5), results.get(timeout=5)]
        assert sorted(result.value for result in received) == [1, 2]
        assert not queued_ran.is_set()
    finally:
        release.set()
        tasks.close()
