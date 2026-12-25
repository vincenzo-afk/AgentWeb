"""Conservative trust and safety gates for outbound URL access."""

from __future__ import annotations

import ipaddress
import os
import socket
from dataclasses import dataclass
from urllib.parse import urlparse


@dataclass(frozen=True)
class GateDecision:
    allowed: bool
    reason: str | None = None


PRIVATE_TARGET = "private, loopback, link-local, or reserved IP targets are blocked"


def private_targets_allowed() -> bool:
    return os.getenv("AGENTWEB_ALLOW_PRIVATE_TARGETS") == "1"


def is_private_address(value: str) -> bool:
    """Tell whether an IP address is not on the public internet; names raise ValueError."""
    address = ipaddress.ip_address(value.split("%", 1)[0])
    address = getattr(address, "ipv4_mapped", None) or address
    return not address.is_global or address.is_multicast


def public_addresses(host: str, port: int) -> list[tuple]:
    """Resolve a name, refusing it when it leads to a private address."""
    found = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    if not private_targets_allowed() and any(is_private_address(item[4][0]) for item in found):
        raise PermissionError(PRIVATE_TARGET)
    return [item[4] for item in found]


class TrustEngine:
    """Perform local safety checks before the fetch adapter touches a URL."""

    def __init__(self, blocked_domains: set[str] | None = None) -> None:
        self.blocked_domains = {domain.lower().strip(".") for domain in (blocked_domains or set())}

    def should_fetch(self, url: str) -> GateDecision:
        parsed = urlparse(url)
        if parsed.scheme not in {"http", "https"} or not parsed.hostname:
            return GateDecision(False, "only absolute http and https URLs are allowed")
        if parsed.username is not None or parsed.password is not None or "@" in parsed.netloc:
            return GateDecision(False, "URL credentials are not accepted")
        try:
            _ = parsed.port
        except ValueError:
            return GateDecision(False, "URL port is invalid")
        host = parsed.hostname.lower().strip(".")
        if host in self.blocked_domains or any(host.endswith("." + domain) for domain in self.blocked_domains):
            return GateDecision(False, "target domain is blocked by the trust engine")
        if (host == "localhost" or host.endswith(".localhost")) and not private_targets_allowed():
            return GateDecision(False, PRIVATE_TARGET)
        try:
            if is_private_address(host) and not private_targets_allowed():
                return GateDecision(False, PRIVATE_TARGET)
        except ValueError:
            pass
        return GateDecision(True)

    def should_surface(self, content: str) -> GateDecision:
        if not content.strip():
            return GateDecision(False, "empty content cannot support a grounded result")
        return GateDecision(True)
