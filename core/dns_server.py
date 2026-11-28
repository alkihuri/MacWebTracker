"""A trusted-LAN-only DNS forwarder (UDP + TCP) with device-aware logging.

The server never answers recursively on its own: every forwardable query is
relayed to a single configured upstream resolver. Clients outside the
configured trusted subnet receive REFUSED and are not treated as an open
resolver. DNS event metadata (question name/type and response status) is
only persisted for devices that have been explicitly registered and
enabled; unknown or disabled clients are never recorded.
"""

from __future__ import annotations

import ipaddress
import logging
import socketserver
import struct
import threading
from dataclasses import dataclass

from dnslib import QTYPE, RCODE, DNSRecord

from core.dns_forwarder import DnsForwarder, UpstreamError
from core.event_processor import EventProcessor

logger = logging.getLogger("mac_web_tracker")


@dataclass
class DnsServerConfig:
    listen_ip: str = "127.0.0.1"
    listen_port: int = 53
    trusted_subnet: str | None = None
    max_concurrent_requests: int = 50
    query_timeout: float = 4.0


def _build_error_reply(query: bytes, rcode: int) -> bytes | None:
    try:
        request = DNSRecord.parse(query)
    except Exception:  # noqa: BLE001 - cannot build a reply to a bad query
        return None
    reply = request.reply()
    reply.header.rcode = rcode
    return reply.pack()


def _describe_response(response: bytes) -> tuple[str, str, str] | None:
    try:
        parsed = DNSRecord.parse(response)
    except Exception:  # noqa: BLE001 - unparsable upstream answers are skipped
        return None
    if not parsed.questions:
        return None
    question = parsed.questions[0]
    domain = str(question.qname).rstrip(".")
    query_type = QTYPE.get(question.qtype, str(question.qtype))
    status = RCODE.get(parsed.header.rcode, str(parsed.header.rcode))
    return domain, query_type, status


class _QueryHandlerMixin:
    """Shared request handling for the UDP and TCP server implementations."""

    def _handle_query(self, data: bytes, client_ip: str) -> bytes | None:
        server: DnsServer = self.server.owner  # type: ignore[attr-defined]

        if server.trusted_network is not None and ipaddress.ip_address(
            client_ip
        ) not in server.trusted_network:
            logger.warning("Rejected query from untrusted client" + client_ip)
            return _build_error_reply(data, RCODE.REFUSED)

        if not server.request_slots.acquire(blocking=False):
            logger.warning("Dropping DNS request: concurrency limit reached")
            return _build_error_reply(data, RCODE.SERVFAIL)

        try:
            try:
                response = server.forwarder.forward(data)
            except UpstreamError:
                logger.error("Upstream DNS timeout")
                return _build_error_reply(data, RCODE.SERVFAIL)

            described = _describe_response(response)
            if described is not None:
                domain, query_type, status = described
                server.event_processor.process(client_ip, domain, query_type, status)
            return response
        finally:
            server.request_slots.release()


class _UdpHandler(_QueryHandlerMixin, socketserver.BaseRequestHandler):
    def handle(self) -> None:
        data, sock = self.request
        response = self._handle_query(data, self.client_address[0])
        if response is not None:
            sock.sendto(response, self.client_address)


class _TcpHandler(_QueryHandlerMixin, socketserver.BaseRequestHandler):
    def handle(self) -> None:
        length_prefix = self._recv_exact(2)
        if length_prefix is None:
            return
        (length,) = struct.unpack("!H", length_prefix)
        data = self._recv_exact(length)
        if data is None:
            return
        response = self._handle_query(data, self.client_address[0])
        if response is not None:
            self.request.sendall(struct.pack("!H", len(response)) + response)

    def _recv_exact(self, length: int) -> bytes | None:
        chunks = []
        remaining = length
        while remaining > 0:
            chunk = self.request.recv(remaining)
            if not chunk:
                return None
            chunks.append(chunk)
            remaining -= len(chunk)
        return b"".join(chunks)


class _ThreadingUdpServer(socketserver.ThreadingMixIn, socketserver.UDPServer):
    daemon_threads = True
    allow_reuse_address = True


class _ThreadingTcpServer(socketserver.ThreadingMixIn, socketserver.TCPServer):
    daemon_threads = True
    allow_reuse_address = True


class DnsServer:
    """Owns the UDP/TCP listeners and coordinates graceful shutdown."""

    def __init__(
        self,
        config: DnsServerConfig,
        forwarder: DnsForwarder,
        event_processor: EventProcessor,
    ) -> None:
        if (
            config.listen_ip == forwarder.upstream_host
            and config.listen_port == forwarder.upstream_port
        ):
            raise ValueError("upstream resolver must not be the tracker itself")
        if config.max_concurrent_requests < 1:
            raise ValueError("max_concurrent_requests must be positive")

        self.config = config
        self.forwarder = forwarder
        self.event_processor = event_processor
        self.trusted_network = (
            ipaddress.ip_network(config.trusted_subnet)
            if config.trusted_subnet
            else None
        )
        self.request_slots = threading.Semaphore(config.max_concurrent_requests)

        self._udp_server: _ThreadingUdpServer | None = None
        self._tcp_server: _ThreadingTcpServer | None = None
        self._threads: list[threading.Thread] = []

    def start(self) -> None:
        if self._udp_server is not None:
            raise RuntimeError("server already started")

        address = (self.config.listen_ip, self.config.listen_port)
        self._udp_server = _ThreadingUdpServer(address, _UdpHandler)
        self._udp_server.owner = self  # type: ignore[attr-defined]
        self._tcp_server = _ThreadingTcpServer(
            self._udp_server.server_address, _TcpHandler
        )
        self._tcp_server.owner = self  # type: ignore[attr-defined]

        for server in (self._udp_server, self._tcp_server):
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            self._threads.append(thread)
        logger.info("DNS Server started")

    def stop(self) -> None:
        for server in (self._udp_server, self._tcp_server):
            if server is not None:
                server.shutdown()
                server.server_close()
        for thread in self._threads:
            thread.join(timeout=2)
        self._udp_server = None
        self._tcp_server = None
        self._threads = []
        logger.info("DNS Server stopped")

    def __enter__(self) -> "DnsServer":
        self.start()
        return self

    def __exit__(self, *_exc_info: object) -> None:
        self.stop()
