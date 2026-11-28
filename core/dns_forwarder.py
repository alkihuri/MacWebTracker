"""Upstream DNS forwarding over UDP with TCP fallback.

This module only relays already-received DNS wire-format messages. It does
not inspect or store question/answer contents beyond what is needed to key
a small bounded cache (see ``core.dns_cache``), and it never synthesizes
DNS payload content on its own.
"""

import socket
import struct

from dnslib import DNSRecord

from core.dns_cache import DnsCache


class UpstreamError(Exception):
    """Raised when the upstream resolver cannot be reached in time."""


def _cache_key(query: bytes) -> tuple[str, int] | None:
    try:
        record = DNSRecord.parse(query)
    except Exception:  # noqa: BLE001 - malformed queries are never cached
        return None
    if not record.questions:
        return None
    question = record.questions[0]
    return (str(question.qname).lower(), int(question.qtype))


class DnsForwarder:
    """Forwards raw DNS messages to a single upstream resolver."""

    def __init__(
        self,
        upstream_host: str,
        upstream_port: int = 53,
        *,
        timeout: float = 4.0,
        cache: DnsCache | None = None,
    ) -> None:
        if timeout <= 0:
            raise ValueError("timeout must be positive")
        self.upstream_host = upstream_host
        self.upstream_port = upstream_port
        self.timeout = timeout
        self.cache = cache

    def forward(self, query: bytes, *, prefer_tcp: bool = False) -> bytes:
        """Forward ``query`` upstream and return the raw wire-format answer.

        Raises ``UpstreamError`` if the upstream resolver does not respond
        within the configured timeout, or the connection otherwise fails.
        """
        key = _cache_key(query)
        if key is not None and self.cache is not None:
            cached = self.cache.get(key)
            if cached is not None:
                return cached

        if prefer_tcp:
            response = self._forward_tcp(query)
        else:
            response = self._forward_udp(query)
            if response is not None and _is_truncated(response):
                response = self._forward_tcp(query)

        if response is None:
            raise UpstreamError("no response received from upstream resolver")

        if key is not None and self.cache is not None:
            self.cache.set(key, response)
        return response

    def _forward_udp(self, query: bytes) -> bytes | None:
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
                sock.settimeout(self.timeout)
                sock.sendto(query, (self.upstream_host, self.upstream_port))
                data, _ = sock.recvfrom(65535)
                return data
        except (OSError, socket.timeout) as error:
            raise UpstreamError(str(error)) from error

    def _forward_tcp(self, query: bytes) -> bytes | None:
        try:
            with socket.create_connection(
                (self.upstream_host, self.upstream_port), timeout=self.timeout
            ) as sock:
                sock.settimeout(self.timeout)
                sock.sendall(struct.pack("!H", len(query)) + query)
                length_prefix = _recv_exact(sock, 2)
                (length,) = struct.unpack("!H", length_prefix)
                return _recv_exact(sock, length)
        except (OSError, socket.timeout) as error:
            raise UpstreamError(str(error)) from error


def _recv_exact(sock: socket.socket, length: int) -> bytes:
    chunks = []
    remaining = length
    while remaining > 0:
        chunk = sock.recv(remaining)
        if not chunk:
            raise UpstreamError("upstream connection closed unexpectedly")
        chunks.append(chunk)
        remaining -= len(chunk)
    return b"".join(chunks)


def _is_truncated(message: bytes) -> bool:
    if len(message) < 3:
        return False
    flags = message[2]
    return bool(flags & 0x02)
