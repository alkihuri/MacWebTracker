"""Explicit device allowlist management."""

from core.storage import Storage


class DeviceManager:
    def __init__(self, storage: Storage) -> None:
        self.storage = storage

    def register(
        self,
        name: str,
        mac: str,
        ip: str | None = None,
        *,
        enabled: bool = False,
        description: str = "",
    ) -> int:
        return self.storage.add_device(
            name,
            mac,
            ip,
            enabled=enabled,
            description=description,
        )

    def devices(self) -> list[dict[str, object]]:
        return self.storage.list_devices()

    def enable(self, device_id: int, enabled: bool = True) -> bool:
        return self.storage.set_device_enabled(device_id, enabled)

    def remove(self, device_id: int) -> bool:
        return self.storage.delete_device(device_id)
