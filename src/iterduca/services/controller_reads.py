"""Read-only operations bound to the endpoint of a running Controller session."""

from __future__ import annotations

from dataclasses import dataclass, field

from iterduca.core.api import MihomoApi

POLL_KEYS = (
    "connections",
    "memory",
    "proxies",
    "proxy-providers",
    "rules",
    "rule-providers",
    "dns",
)


@dataclass(frozen=True, slots=True)
class ControllerReadSession:
    base_url: str
    secret: str = field(repr=False)

    def read(self, key: str, *args: str) -> object:
        if key not in POLL_KEYS:
            raise ValueError(f"Unsupported Controller read: {key}")
        if key == "dns":
            if len(args) != 2:
                raise ValueError("DNS reads require a name and record type")
        elif args:
            raise ValueError(f"Unexpected arguments for Controller read: {key}")

        client = MihomoApi(
            self.base_url, self.secret, timeout=5.0 if key == "dns" else 3.0
        )
        try:
            if key == "dns":
                return client.dns_query(*args)
            operations = {
                "connections": client.connections,
                "memory": client.memory,
                "proxies": client.proxy_groups,
                "proxy-providers": client.proxy_providers,
                "rules": client.rules,
                "rule-providers": client.rule_providers,
            }
            return operations[key]()
        finally:
            client.close()
