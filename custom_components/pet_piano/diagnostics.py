"""Diagnostics download."""
from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .const import DOMAIN
from .coordinator import PetPianoCoordinator

TO_REDACT = {"address"}


async def async_get_config_entry_diagnostics(hass: HomeAssistant, entry: ConfigEntry) -> dict[str, Any]:
    coordinator: PetPianoCoordinator = hass.data[DOMAIN][entry.entry_id]
    data = coordinator.data
    return {
        "entry": async_redact_data({**entry.data, "options": dict(entry.options)}, TO_REDACT),
        "raw": data.raw if data else None,
        "state": {k: str(v) for k, v in vars(data).items() if k != "raw"} if data else None,
        "feeding": coordinator._tracker.as_dict(),  # noqa: SLF001
        "gatt": coordinator.gatt_dump,
    }
