from unittest.mock import patch

import pytest

from iterduca.services.controller_reads import ControllerReadSession, POLL_KEYS


@pytest.mark.parametrize(
    ("key", "method"),
    [
        ("connections", "connections"),
        ("memory", "memory"),
        ("proxies", "proxy_groups"),
        ("proxy-providers", "proxy_providers"),
        ("rules", "rules"),
        ("rule-providers", "rule_providers"),
    ],
)
def test_read_dispatch_and_session_endpoint(key, method):
    session = ControllerReadSession("http://127.0.0.1:9090", "secret")
    with patch("iterduca.services.controller_reads.MihomoApi") as factory:
        api = factory.return_value
        getattr(api, method).return_value = "payload"
        assert session.read(key) == "payload"
        factory.assert_called_once_with(session.base_url, "secret", timeout=3.0)
        getattr(api, method).assert_called_once_with()
        api.close.assert_called_once_with()


def test_dns_query_and_timeout():
    session = ControllerReadSession("http://127.0.0.1:9090", "secret")
    with patch("iterduca.services.controller_reads.MihomoApi") as factory:
        api = factory.return_value
        api.dns_query.return_value = {"Answer": []}
        assert session.read("dns", "example.com", "AAAA") == {"Answer": []}
        factory.assert_called_once_with(session.base_url, "secret", timeout=5.0)
        api.dns_query.assert_called_once_with("example.com", "AAAA")
        api.close.assert_called_once_with()


def test_read_failure_closes_client():
    session = ControllerReadSession("http://127.0.0.1:9090", "secret")
    with patch("iterduca.services.controller_reads.MihomoApi") as factory:
        api = factory.return_value
        api.memory.side_effect = OSError("unavailable")
        with pytest.raises(OSError, match="unavailable"):
            session.read("memory")
        api.close.assert_called_once_with()


@pytest.mark.parametrize(
    ("key", "args"),
    [
        ("close_connection", ("id",)),
        ("dns", ("example.com",)),
        ("rules", ("unexpected",)),
    ],
)
def test_reject_invalid_operations_before_opening_client(key, args):
    session = ControllerReadSession("http://127.0.0.1:9090", "secret")
    with patch("iterduca.services.controller_reads.MihomoApi") as factory:
        with pytest.raises(ValueError):
            session.read(key, *args)
        factory.assert_not_called()


def test_registry_and_secret_repr():
    session = ControllerReadSession("http://127.0.0.1:9090", "private-token")
    assert len(POLL_KEYS) == len(set(POLL_KEYS)) == 7
    assert "private-token" not in repr(session)
