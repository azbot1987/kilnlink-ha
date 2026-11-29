"""KilnLink binary sensors: firing, alarm, error, online."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass, BinarySensorEntity, BinarySensorEntityDescription,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN, STALE_AFTER_MINUTES
from .coordinator import KilnLinkCoordinator
from .entity import KilnEntity, last_seen, status


def _is_firing(k: dict[str, Any]) -> bool:
    mode = str(status(k).get("mode") or "").lower()
    ended = (k.get("latest_firing") or {}).get("ended")
    return ended is False and "delay" not in mode and "idle" not in mode


def _is_online(k: dict[str, Any]) -> bool:
    seen = last_seen(k)
    return bool(seen) and datetime.now(timezone.utc) - seen < timedelta(minutes=STALE_AFTER_MINUTES)


@dataclass(frozen=True, kw_only=True)
class KilnBinaryDescription(BinarySensorEntityDescription):
    value: Callable[[dict[str, Any]], bool]


BINARY_SENSORS = (
    KilnBinaryDescription(key="firing", name="Firing", icon="mdi:fire",
                          device_class=BinarySensorDeviceClass.RUNNING, value=_is_firing),
    KilnBinaryDescription(key="delay_start_active", name="Delay start active",
                          icon="mdi:clock-start",
                          value=lambda k: "delay" in str(status(k).get("mode") or "").lower()),
    KilnBinaryDescription(key="alarm", name="Alarm", device_class=BinarySensorDeviceClass.PROBLEM,
                          value=lambda k: str(status(k).get("alarm") or "OFF").upper() != "OFF"),
    KilnBinaryDescription(key="error", name="Error", device_class=BinarySensorDeviceClass.PROBLEM,
                          value=lambda k: str((status(k).get("error") or {}).get("err_num", 255))
                          not in ("255", "None")),
    KilnBinaryDescription(key="online", name="Reporting to cloud",
                          device_class=BinarySensorDeviceClass.CONNECTIVITY,
                          entity_category=EntityCategory.DIAGNOSTIC, value=_is_online),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator: KilnLinkCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(
        KilnBinarySensor(coordinator, serial, desc)
        for serial in coordinator.data for desc in BINARY_SENSORS
    )


class KilnBinarySensor(KilnEntity, BinarySensorEntity):
    entity_description: KilnBinaryDescription

    def __init__(self, coordinator, serial, description: KilnBinaryDescription) -> None:
        super().__init__(coordinator, serial, description.key)
        self.entity_description = description

    @property
    def is_on(self) -> bool | None:
        try:
            return self.entity_description.value(self.kiln)
        except (KeyError, TypeError, ValueError):
            return None
