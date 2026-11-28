"""Cross-platform ARP-cache-based IP/MAC reconciliation.

This module only reads the operating system's own, already-populated ARP
cache (`arp -a` on Windows, `ip neigh`/`arp -n` elsewhere). It never performs
active network scanning and never registers or enables new devices: it can
only refresh the ``current_ip`` of a device the owner has already registered,
and only when that device's MAC address is present in the ARP cache. A MAC
address learned this way is not treated as verified; see ``PRIVACY.md`` for
why ARP-derived and randomized MAC addresses cannot be fully trusted.
"""

from __future__ import annotations

import logging
import platform
import re
import subprocess

from core.device_manager import DeviceManager

logger = logging.getLogger("mac_web_tracker")

_WINDOWS_ARP_LINE = re.compile(
    r"(?P<ip>\d{1,3}(?:\.\d{1,3}){3})\s+"
    r"(?P<mac>[0-9a-fA-F]{2}(?:-[0-9a-fA-F]{2}){5})\s+\S+"
)
_IP_PATTERN = re.compile(r"\d{1,3}(?:\.\d{1,3}){3}")
_MAC_PATTERN = re.compile(r"[0-9a-fA-F]{2}(?::[0-9a-fA-F]{2}){5}")


def parse_windows_arp_table(output: str) -> dict[str, str]:
    """Parse ``arp -a`` output on Windows into ``{MAC: IP}``."""
    entries: dict[str, str] = {}
    for line in output.splitlines():
        match = _WINDOWS_ARP_LINE.search(line)
        if match:
            mac = match.group("mac").replace("-", ":").upper()
            entries[mac] = match.group("ip")
    return entries


def parse_unix_arp_table(output: str) -> dict[str, str]:
    """Parse ``ip neigh`` or ``arp -n`` output into ``{MAC: IP}``."""
    entries: dict[str, str] = {}
    for line in output.splitlines():
        ip_match = _IP_PATTERN.search(line)
        mac_match = _MAC_PATTERN.search(line)
        if ip_match and mac_match:
            entries[mac_match.group(0).upper()] = ip_match.group(0)
    return entries


def _default_command_runner() -> dict[str, str]:
    """Read the OS's own ARP cache; raises on failure, never scans the LAN."""
    system = platform.system()
    if system == "Windows":
        output = subprocess.run(
            ["arp", "-a"], capture_output=True, text=True, timeout=5, check=True
        ).stdout
        return parse_windows_arp_table(output)

    try:
        output = subprocess.run(
            ["ip", "neigh"], capture_output=True, text=True, timeout=5, check=True
        ).stdout
        return parse_unix_arp_table(output)
    except (FileNotFoundError, subprocess.CalledProcessError):
        output = subprocess.run(
            ["arp", "-n"], capture_output=True, text=True, timeout=5, check=True
        ).stdout
        return parse_unix_arp_table(output)


class NetworkDiscovery:
    """Refreshes known devices' current IP from the OS ARP cache only."""

    def __init__(
        self,
        device_manager: DeviceManager,
        *,
        command_runner=_default_command_runner,
    ) -> None:
        self.device_manager = device_manager
        self._command_runner = command_runner

    def refresh_known_devices(self) -> list[dict[str, object]]:
        """Update ``current_ip`` for registered devices seen in the ARP cache.

        Devices whose MAC is absent from the cache are left untouched (the
        ARP cache is frequently incomplete). No new device is ever created
        here, and MAC/IP pairs are not assumed to be permanently trustworthy.
        """
        try:
            arp_table = self._command_runner()
        except (OSError, subprocess.SubprocessError, subprocess.TimeoutExpired):
            logger.warning("ARP table unavailable")
            return []

        updated: list[dict[str, object]] = []
        for device in self.device_manager.devices():
            observed_ip = arp_table.get(device["mac"])
            if observed_ip and observed_ip != device["current_ip"]:
                self.device_manager.storage.update_device_ip(
                    device["id"], observed_ip
                )
                updated.append(
                    {
                        "id": device["id"],
                        "name": device["name"],
                        "mac": device["mac"],
                        "previous_ip": device["current_ip"],
                        "current_ip": observed_ip,
                    }
                )
        return updated
