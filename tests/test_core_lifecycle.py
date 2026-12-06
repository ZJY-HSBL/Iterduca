import pytest

from iterduca.services.core_lifecycle import CoreLifecycle, CoreState, attempt_cleanup


def running_lifecycle():
    lifecycle = CoreLifecycle()
    assert lifecycle.begin_start()
    lifecycle.started()
    return lifecycle


def test_normal_start_stop_and_duplicate_start():
    lifecycle = CoreLifecycle()
    assert lifecycle.state is CoreState.STOPPED
    assert lifecycle.begin_start()
    assert lifecycle.state is CoreState.STARTING
    assert not lifecycle.begin_start()
    lifecycle.started()
    assert lifecycle.state is CoreState.RUNNING
    assert lifecycle.can_stop and not lifecycle.can_start
    lifecycle.begin_stop()
    assert lifecycle.state is CoreState.STOPPING
    lifecycle.stopped()
    assert lifecycle.state is CoreState.STOPPED
    assert lifecycle.can_start and not lifecycle.can_stop


def test_failed_start_with_successful_cleanup_can_retry():
    lifecycle = CoreLifecycle()
    lifecycle.begin_start()
    lifecycle.begin_stop()
    lifecycle.stopped(failed=True)
    assert lifecycle.state is CoreState.FAILED
    assert lifecycle.can_start


def test_cleanup_failure_blocks_start_and_recovery_until_retried():
    lifecycle = running_lifecycle()
    lifecycle.begin_stop()
    lifecycle.stopped(cleanup_pending=True)
    assert lifecycle.state is CoreState.FAILED
    assert lifecycle.can_stop and not lifecycle.can_start
    assert not lifecycle.begin_start()
    assert lifecycle.schedule_recovery() is None
    lifecycle.begin_stop()
    lifecycle.stopped()
    assert lifecycle.can_start


def test_recovery_ticket_cannot_restart_a_new_recovery():
    lifecycle = running_lifecycle()
    lifecycle.begin_stop()
    lifecycle.stopped(failed=True)
    first = lifecycle.schedule_recovery()
    assert first is not None
    assert lifecycle.recovery_is_current(first)
    assert lifecycle.schedule_recovery() is None
    lifecycle.begin_stop()
    lifecycle.stopped()
    assert not lifecycle.recovery_is_current(first)
    assert lifecycle.begin_start()
    lifecycle.started()
    lifecycle.begin_stop()
    lifecycle.stopped(failed=True)
    second = lifecycle.schedule_recovery()
    assert second is not None and second != first
    assert not lifecycle.recovery_is_current(first)
    assert lifecycle.recovery_is_current(second)


def test_manual_start_retires_pending_recovery():
    lifecycle = running_lifecycle()
    lifecycle.begin_stop()
    lifecycle.stopped(failed=True)
    ticket = lifecycle.schedule_recovery()
    assert ticket is not None
    assert lifecycle.begin_start()
    assert not lifecycle.recovery_is_current(ticket)
    lifecycle.started()
    assert lifecycle.state is CoreState.RUNNING


def test_old_traffic_result_rejected_after_restart():
    lifecycle = running_lifecycle()
    ticket = lifecycle.generation
    assert lifecycle.accepts_runtime_result(ticket)
    lifecycle.begin_stop()
    assert not lifecycle.accepts_runtime_result(ticket)
    lifecycle.stopped()
    lifecycle.begin_start()
    lifecycle.started()
    assert not lifecycle.accepts_runtime_result(ticket)
    assert lifecycle.accepts_runtime_result(lifecycle.generation)


def test_invalid_completion_transitions_raise():
    lifecycle = CoreLifecycle()
    with pytest.raises(RuntimeError):
        lifecycle.started()
    with pytest.raises(RuntimeError):
        lifecycle.stopped()


def test_cleanup_attempts_all_steps_even_if_first_fails():
    calls = []

    def failed_proxy():
        calls.append("proxy")
        raise OSError("access denied")

    errors = attempt_cleanup([
        ("proxy", failed_proxy),
        ("process", lambda: calls.append("process")),
        ("history", lambda: calls.append("history")),
    ])
    assert calls == ["proxy", "process", "history"]
    assert errors == ["proxy: access denied"]
