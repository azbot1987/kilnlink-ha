"""Polls KilnLink and fires events when a kiln's state changes."""
from __future__ import annotations

from datetime import timedelta
import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import KilnLinkAuthError, KilnLinkClient, KilnLinkError
from .const import (
    CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL, DOMAIN, MIN_SCAN_INTERVAL,
    EVENT_FIRING_ENDED, EVENT_MODE_CHANGED,
)

_LOGGER = logging.getLogger(__name__)


class KilnLinkCoordinator(DataUpdateCoordinator[dict[str, dict[str, Any]]]):
    """Data is {serial_number: kiln record from /kilns/view}."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, client: KilnLinkClient) -> None:
        # Clamp: older setups may have saved a shorter interval than now allowed.
        interval = max(MIN_SCAN_INTERVAL, entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL))
        super().__init__(
            hass, _LOGGER, name=DOMAIN, update_interval=timedelta(seconds=interval),
        )
        self.client = client
        # Names set in the KilnLink account ("Serena"), keyed by kiln id/serial.
        self.kiln_names: dict[str, str] = {}

    async def _async_update_data(self) -> dict[str, dict[str, Any]]:
        try:
            if not self.client.kiln_info:
                await self.client.login()
            self.kiln_names = {
                str(k["id"]): k.get("name") for k in self.client.kiln_info if k.get("id")
            }
            kilns = await self.client.get_kilns()
        except KilnLinkAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except KilnLinkError as err:
            raise UpdateFailed(str(err)) from err

        new = {str(k.get("serial_number")): k for k in kilns if k.get("serial_number")}
        self._fire_events(self.data or {}, new)
        return new

    def _fire_events(self, old: dict[str, Any], new: dict[str, Any]) -> None:
        for serial, kiln in new.items():
            prev = old.get(serial)
            if prev is None:
                continue  # first poll: nothing to compare against
            name = self.kiln_names.get(serial) or kiln.get("name") or serial
            old_mode = (prev.get("status") or {}).get("mode")
            new_mode = (kiln.get("status") or {}).get("mode")
            if old_mode != new_mode:
                self.hass.bus.async_fire(EVENT_MODE_CHANGED, {
                    "serial_number": serial, "name": name,
                    "from_mode": old_mode, "to_mode": new_mode,
                })
            was_ended = (prev.get("latest_firing") or {}).get("ended")
            now_ended = (kiln.get("latest_firing") or {}).get("ended")
            if was_ended is False and now_ended is True:
                firing = (kiln.get("status") or {}).get("firing") or {}
                self.hass.bus.async_fire(EVENT_FIRING_ENDED, {
                    "serial_number": serial, "name": name,
                    "program": (kiln.get("program") or {}).get("name"),
                    "max_temp_f": firing.get("max_temp"),
                    "cost": firing.get("cost"),
                })
