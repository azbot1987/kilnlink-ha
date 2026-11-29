"""Shared entity base and helpers."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import KilnLinkCoordinator


def status(k: dict[str, Any]) -> dict[str, Any]:
    return k.get("status") or {}


def firing(k: dict[str, Any]) -> dict[str, Any]:
    return status(k).get("firing") or {}


def ms_to_dt(value: Any) -> datetime | None:
    """KilnLink timestamps are epoch milliseconds, sometimes as strings."""
    try:
        return datetime.fromtimestamp(int(value) / 1000, tz=timezone.utc)
    except (TypeError, ValueError):
        return None


def iso_to_dt(value: Any) -> datetime | None:
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None


def last_seen(k: dict[str, Any]) -> datetime | None:
    times = [t for t in (ms_to_dt((k.get("latest_firing") or {}).get("update_time")),
                         iso_to_dt(k.get("updatedAt"))) if t]
    return max(times) if times else None


class KilnEntity(CoordinatorEntity[KilnLinkCoordinator]):
    _attr_has_entity_name = True

    def __init__(self, coordinator: KilnLinkCoordinator, serial: str, key: str) -> None:
        super().__init__(coordinator)
        self.serial = serial
        self._attr_unique_id = f"{serial}_{key}"
        k = coordinator.data[serial]
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, serial)},
            name=coordinator.kiln_names.get(serial) or k.get("name") or f"Kiln {serial}",
            manufacturer="Skutt / Bartlett",
            model=k.get("product"),
            serial_number=serial,
            sw_version=status(k).get("fw"),
        )

    @property
    def kiln(self) -> dict[str, Any]:
        return (self.coordinator.data or {}).get(self.serial, {})

    @property
    def available(self) -> bool:
        return super().available and bool(self.kiln)
