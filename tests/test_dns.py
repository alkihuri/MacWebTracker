"""Phase 2 DNS engine tests using a local mock upstream resolver only."""

import socket
import struct
import threading
import time
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from dnslib import AAAA, QTYPE, RCODE, RR, A, DNSRecord

from core.device_manager import DeviceManager
from core.dns_cache import DnsCache
from core.dns_forwarder import DnsForwarder, UpstreamError
from core.dns_server import DnsServer, DnsServerConfig
from core.event_processor import EventProcessor
from core.storage import Storage


class _MockUpstreamHandler:
    """Base behavior shared by the UDP mock upstream resolvers below."""

    answers: dict[str, bytes] = {}

    @classmethod
    def build_reply(cls, query: bytes) -> bytes | None:
        request = DNSRecord.parse(query)
        question = request.questions[0]
        name = str(question.qname).rstrip(".")
        reply = request.reply()

        if name == "timeout.test":
            return None
        if name == "nxdomain.test":
            reply.header.rcode = RCODE.NXDOMAIN
            return reply.pack()
        if question.qtype == QTYPE.AAAA:
            reply.add_answer(
                RR(question.qname, QTYPE.AAAA, rclass=1, ttl=30, rdata=AAAA("::1"))
            )
            return reply.pack()
        reply.add_answer(
            RR(question.qname, QTYPE.A, rclass=1, ttl=30, rdata=A("93.184.216.34"))
        )
        return reply.pack()


def _start_mock_upstream_udp() -> tuple[socket.socket, int, threading.Thread, threading.Event]:
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind(("127.0.0.1", 0))
    sock.settimeout(0.2)
    stop_event = threading.Event()

    def serve() -> None:
        while not stop_event.is_set():
            try:
                data, addr = sock.recvfrom(65535)
            except socket.timeout:
                continue
            except OSError:
                return
            reply = _MockUpstreamHandler.build_reply(data)
            if reply is not None:
                sock.sendto(reply, addr)

    thread = threading.Thread(target=serve, daemon=True)
    thread.start()
    return sock, sock.getsockname()[1], thread, stop_event


class DnsCacheTests(unittest.TestCase):
    def test_expired_entries_are_not_returned(self) -> None:
        cache = DnsCache(maxsize=2, ttl=1)
        cache.set(("example.com", 1), b"answer")
        self.assertEqual(cache.get(("example.com", 1)), b"answer")
        time.sleep(1.1)
        self.assertIsNone(cache.get(("example.com", 1)))

    def test_cache_is_bounded(self) -> None:
        cache = DnsCache(maxsize=1, ttl=60)
        cache.set(("a.test", 1), b"a")
        cache.set(("b.test", 1), b"b")
        self.assertIsNone(cache.get(("a.test", 1)))
        self.assertEqual(cache.get(("b.test", 1)), b"b")


class DnsForwarderTests(unittest.TestCase):
    def setUp(self) -> None:
        self.sock, self.port, self.thread, self.stop_event = _start_mock_upstream_udp()

    def tearDown(self) -> None:
        self.stop_event.set()
        self.sock.close()
        self.thread.join(timeout=1)

    def test_forward_a_query(self) -> None:
        forwarder = DnsForwarder("127.0.0.1", self.port, timeout=1)
        query = DNSRecord.question("example.com", "A").pack()
        response = DNSRecord.parse(forwarder.forward(query))
        self.assertEqual(response.header.rcode, RCODE.NOERROR)
        self.assertEqual(str(response.rr[0].rdata), "93.184.216.34")

    def test_forward_aaaa_query(self) -> None:
        forwarder = DnsForwarder("127.0.0.1", self.port, timeout=1)
        query = DNSRecord.question("example.com", "AAAA").pack()
        response = DNSRecord.parse(forwarder.forward(query))
        self.assertEqual(str(response.rr[0].rdata), "::1")

    def test_forward_nxdomain(self) -> None:
        forwarder = DnsForwarder("127.0.0.1", self.port, timeout=1)
        query = DNSRecord.question("nxdomain.test", "A").pack()
        response = DNSRecord.parse(forwarder.forward(query))
        self.assertEqual(response.header.rcode, RCODE.NXDOMAIN)

    def test_forward_timeout_raises(self) -> None:
        forwarder = DnsForwarder("127.0.0.1", self.port, timeout=0.3)
        query = DNSRecord.question("timeout.test", "A").pack()
        with self.assertRaises(UpstreamError):
            forwarder.forward(query)

    def test_upstream_unavailable_raises(self) -> None:
        forwarder = DnsForwarder("127.0.0.1", 1, timeout=0.3)
        query = DNSRecord.question("example.com", "A").pack()
        with self.assertRaises(UpstreamError):
            forwarder.forward(query)

    def test_cache_avoids_second_upstream_round_trip(self) -> None:
        cache = DnsCache(maxsize=16, ttl=60)
        forwarder = DnsForwarder("127.0.0.1", self.port, timeout=1, cache=cache)
        query = DNSRecord.question("example.com", "A").pack()
        forwarder.forward(query)
        self.stop_event.set()
        self.sock.close()
        # The second call must be served from the cache, not the now-closed
        # mock upstream socket.
        response = DNSRecord.parse(forwarder.forward(query))
        self.assertEqual(response.header.rcode, RCODE.NOERROR)


class DnsServerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.upstream_sock, self.upstream_port, self.upstream_thread, self.upstream_stop = (
            _start_mock_upstream_udp()
        )
        self.temp_dir = TemporaryDirectory()
        self.storage = Storage(Path(self.temp_dir.name) / "tracker.db")
        self.devices = DeviceManager(self.storage)
        self.processor = EventProcessor(self.storage)
        self.forwarder = DnsForwarder("127.0.0.1", self.upstream_port, timeout=1)
        self.config = DnsServerConfig(
            listen_ip="127.0.0.1",
            listen_port=0,
            trusted_subnet="127.0.0.1/32",
            max_concurrent_requests=10,
        )
        self.server = DnsServer(self.config, self.forwarder, self.processor)
        self.server.start()
        self.server_port = self.server._udp_server.server_address[1]

    def tearDown(self) -> None:
        self.server.stop()
        self.upstream_stop.set()
        self.upstream_sock.close()
        self.upstream_thread.join(timeout=1)
        self.temp_dir.cleanup()

    def _query_udp(self, domain: str, qtype: str = "A", timeout: float = 2.0) -> DNSRecord:
        query = DNSRecord.question(domain, qtype).pack()
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.settimeout(timeout)
            sock.sendto(query, ("127.0.0.1", self.server_port))
            data, _ = sock.recvfrom(65535)
            return DNSRecord.parse(data)

    def _query_tcp(self, domain: str, qtype: str = "A") -> DNSRecord:
        query = DNSRecord.question(domain, qtype).pack()
        with socket.create_connection(("127.0.0.1", self.server_port), timeout=2) as sock:
            sock.sendall(struct.pack("!H", len(query)) + query)
            (length,) = struct.unpack("!H", sock.recv(2))
            data = sock.recv(length)
            return DNSRecord.parse(data)

    def test_enabled_device_event_is_recorded(self) -> None:
        device_id = self.devices.register(
            "Test Phone", "AA:BB:CC:11:22:33", "127.0.0.1", enabled=True
        )
        response = self._query_udp("example.com", "A")
        self.assertEqual(response.header.rcode, RCODE.NOERROR)

        with self.storage._connect() as connection:
            row = connection.execute(
                "SELECT domain, query_type, response_status FROM dns_events "
                "WHERE device_id = ?",
                (device_id,),
            ).fetchone()
        self.assertEqual(tuple(row), ("example.com", "A", "noerror"))

    def test_tcp_query_is_served(self) -> None:
        response = self._query_tcp("example.com", "A")
        self.assertEqual(response.header.rcode, RCODE.NOERROR)

    def test_nxdomain_is_relayed(self) -> None:
        response = self._query_udp("nxdomain.test", "A")
        self.assertEqual(response.header.rcode, RCODE.NXDOMAIN)

    def test_upstream_timeout_yields_servfail(self) -> None:
        response = self._query_udp("timeout.test", "A", timeout=3)
        self.assertEqual(response.header.rcode, RCODE.SERVFAIL)

    def test_disabled_device_query_is_not_recorded(self) -> None:
        self.devices.register("Phone", "AA:BB:CC:11:22:33", "127.0.0.1", enabled=False)
        self._query_udp("private.example", "A")
        with self.storage._connect() as connection:
            count = connection.execute(
                "SELECT COUNT(*) FROM dns_events"
            ).fetchone()[0]
        self.assertEqual(count, 0)

    def test_unknown_device_query_is_not_recorded(self) -> None:
        self._query_udp("unknown.example", "A")
        with self.storage._connect() as connection:
            count = connection.execute(
                "SELECT COUNT(*) FROM dns_events"
            ).fetchone()[0]
        self.assertEqual(count, 0)

    def test_untrusted_client_is_refused(self) -> None:
        config = DnsServerConfig(
            listen_ip="127.0.0.1",
            listen_port=0,
            trusted_subnet="10.0.0.0/24",
            max_concurrent_requests=10,
        )
        server = DnsServer(config, self.forwarder, self.processor)
        server.start()
        try:
            port = server._udp_server.server_address[1]
            query = DNSRecord.question("example.com", "A").pack()
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
                sock.settimeout(2)
                sock.sendto(query, ("127.0.0.1", port))
                data, _ = sock.recvfrom(65535)
            response = DNSRecord.parse(data)
            self.assertEqual(response.header.rcode, RCODE.REFUSED)
        finally:
            server.stop()

    def test_concurrent_requests_all_succeed(self) -> None:
        self.devices.register(
            "Test Phone", "AA:BB:CC:11:22:33", "127.0.0.1", enabled=True
        )
        results: list[int] = []
        lock = threading.Lock()

        def worker(index: int) -> None:
            response = self._query_udp(f"concurrent{index}.example", "A")
            with lock:
                results.append(response.header.rcode)

        threads = [threading.Thread(target=worker, args=(i,)) for i in range(8)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=5)

        self.assertEqual(len(results), 8)
        self.assertTrue(all(code == RCODE.NOERROR for code in results))

    def test_server_rejects_self_as_upstream(self) -> None:
        loopback_forwarder = DnsForwarder("127.0.0.1", 0, timeout=1)
        bad_config = DnsServerConfig(listen_ip="127.0.0.1", listen_port=0)
        with self.assertRaises(ValueError):
            DnsServer(bad_config, loopback_forwarder, self.processor)


if __name__ == "__main__":
    unittest.main()
