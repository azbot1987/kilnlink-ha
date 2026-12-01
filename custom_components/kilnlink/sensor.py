"""KilnLink sensors. Raw kiln temperatures are °F regardless of the display setting."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass, SensorEntity, SensorEntityDescription, SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory, UnitOfTemperature, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .coordinator import KilnLinkCoordinator
from .entity import KilnEntity, firing, last_seen, ms_to_dt, status


def _num(v: Any) -> float | None:
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _temp(v: Any) -> float | None:
    """9999 is the controller's 'no thermocouple' value."""
    n = _num(v)
    return None if n is None or n >= 9000 else n


def _reading(v: Any) -> float | None:
    """A reading where 0°F means "none": the kiln sends t1 = 0 while it powers up and
    set_pt = 0 when it isn't firing (both shown as -17.8°C), so 0 is treated as unknown."""
    n = _temp(v)
    return None if n == 0 else n


def _minutes(h: Any, m: Any) -> float | None:
    hh, mm = _num(h), _num(m)
    return None if hh is None and mm is None else (hh or 0) * 60 + (mm or 0)


@dataclass(frozen=True, kw_only=True)
class KilnSensorDescription(SensorEntityDescription):
    value: Callable[[dict[str, Any]], Any]
    attrs: Callable[[dict[str, Any]], dict[str, Any]] | None = None
    multi_zone_only: bool = False


TEMP = dict(device_class=SensorDeviceClass.TEMPERATURE,
            native_unit_of_measurement=UnitOfTemperature.FAHRENHEIT,
            state_class=SensorStateClass.MEASUREMENT, suggested_display_precision=0)

SENSORS: tuple[KilnSensorDescription, ...] = (
    KilnSensorDescription(key="temperature", name="Temperature",
                          value=lambda k: _reading(status(k).get("t1")), **TEMP),
    KilnSensorDescription(key="temperature_2", name="Temperature zone 2", multi_zone_only=True,
                          value=lambda k: _reading(status(k).get("t2")), **TEMP),
    KilnSensorDescription(key="temperature_3", name="Temperature zone 3", multi_zone_only=True,
                          value=lambda k: _reading(status(k).get("t3")), **TEMP),
    KilnSensorDescription(key="set_point", name="Set point",
                          value=lambda k: _reading(firing(k).get("set_pt")), **TEMP),
    KilnSensorDescription(key="max_temp", name="Max temperature this firing",
                          value=lambda k: _temp(firing(k).get("max_temp")), **TEMP),
    KilnSensorDescription(key="mode", name="Mode", icon="mdi:fire",
                          value=lambda k: status(k).get("mode")),
    KilnSensorDescription(key="step", name="Step", icon="mdi:stairs",
                          value=lambda k: firing(k).get("step")),
    KilnSensorDescription(
        key="program", name="Program", icon="mdi:script-text",
        value=lambda k: (k.get("program") or {}).get("name"),
        attrs=lambda k: {
            key: (k.get("program") or {}).get(key)
            for key in ("cone", "speed", "type", "num_steps", "alarm_t")
        } | {"steps_f": [
            {"step": s.get("num"), "rate_f_per_hr": s.get("rt"), "target_f": s.get("t"),
             "hold_min": (s.get("hr") or 0) * 60 + (s.get("mn") or 0)}
            for s in (k.get("program") or {}).get("steps") or []
        ]},
    ),
    KilnSensorDescription(key="time_remaining", name="Estimated time remaining",
                          icon="mdi:timer-sand", value=lambda k: firing(k).get("etr")),
    KilnSensorDescription(key="fire_time", name="Firing time",
                          device_class=SensorDeviceClass.DURATION,
                          native_unit_of_measurement=UnitOfTime.MINUTES,
                          value=lambda k: _minutes(firing(k).get("fire_hour"),
                                                   firing(k).get("fire_min"))),
    KilnSensorDescription(key="hold_time", name="Hold time",
                          device_class=SensorDeviceClass.DURATION,
                          native_unit_of_measurement=UnitOfTime.MINUTES,
                          value=lambda k: _minutes(firing(k).get("hold_hour"),
                                                   firing(k).get("hold_min"))),
    KilnSensorDescription(key="delay_start", name="Delay start", icon="mdi:clock-start",
                          value=lambda k: (
                              f"{int(firing(k)['start_hour'])}:{int(firing(k)['start_min']):02d}"
                              if _num(firing(k).get("start_hour")) is not None
                              and _num(firing(k).get("start_min")) is not None else None)),
    KilnSensorDescription(key="cost", name="Firing cost", icon="mdi:cash",
                          value=lambda k: _num(firing(k).get("cost"))),
    KilnSensorDescription(key="firings_count", name="Total firings", icon="mdi:counter",
                          state_class=SensorStateClass.TOTAL_INCREASING,
                          value=lambda k: int(n) if (n := _num(status(k).get("num_fire"))) is not None else None),
    KilnSensorDescription(key="last_firing_start", name="Last firing started",
                          device_class=SensorDeviceClass.TIMESTAMP,
                          value=lambda k: ms_to_dt((k.get("latest_firing") or {}).get("start_time"))),
    KilnSensorDescription(key="last_firing_end", name="Last firing ended",
                          device_class=SensorDeviceClass.TIMESTAMP,
                          value=lambda k: ms_to_dt((k.get("latest_firing") or {}).get("ended_time"))
                          if (k.get("latest_firing") or {}).get("ended") else None),
    KilnSensorDescription(key="error", name="Error", icon="mdi:alert-circle-outline",
                          entity_category=EntityCategory.DIAGNOSTIC,
                          value=lambda k: (status(k).get("error") or {}).get("err_text")),
    KilnSensorDescription(key="board_temp", name="Controller board temperature",
                          entity_category=EntityCategory.DIAGNOSTIC,
                          value=lambda k: _reading(status(k).get("board_t")), **TEMP),
    KilnSensorDescription(key="last_seen", name="Last report",
                          device_class=SensorDeviceClass.TIMESTAMP,
                          entity_category=EntityCategory.DIAGNOSTIC, value=last_seen),
    KilnSensorDescription(key="firmware", name="Firmware",
                          entity_category=EntityCategory.DIAGNOSTIC,
                          value=lambda k: status(k).get("fw")),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator: KilnLinkCoordinator = hass.data[DOMAIN][entry.entry_id]
    entities = []
    for serial, kiln in coordinator.data.items():
        zones = int(_num((kiln.get("config") or {}).get("num_zones")) or 1)
        for desc in SENSORS:
            if desc.multi_zone_only and zones < 2:
                continue
            if desc.key == "temperature_3" and zones < 3:
                continue
            entities.append(KilnSensor(coordinator, serial, desc))
    async_add_entities(entities)


class KilnSensor(KilnEntity, SensorEntity):
    entity_description: KilnSensorDescription

    def __init__(self, coordinator, serial, description: KilnSensorDescription) -> None:
        super().__init__(coordinator, serial, description.key)
        self.entity_description = description

    @property
    def native_value(self):
        try:
            return self.entity_description.value(self.kiln)
        except (KeyError, TypeError, ValueError):
            return None

    @property
    def extra_state_attributes(self):
        if not self.entity_description.attrs:
            return None
        try:
            return self.entity_description.attrs(self.kiln)
        except (KeyError, TypeError, ValueError):
            return None
