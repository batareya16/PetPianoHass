"""Pet Piano BLE integration."""
from __future__ import annotations

import logging
import pathlib

from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import device_registry as dr
import voluptuous as vol

from .const import DOMAIN
from .coordinator import MAX_FEED_PORTIONS, PetPianoCoordinator

_LOGGER = logging.getLogger(__name__)

PLATFORMS = [
    Platform.SENSOR,
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
    Platform.SWITCH,
    Platform.NUMBER,
    Platform.SELECT,
    Platform.TIME,
    Platform.DATE,
]

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

SERVICE_FEED = "feed"
FEED_SCHEMA = vol.Schema(
    {
        vol.Required("portions", default=1): vol.All(vol.Coerce(int), vol.Range(min=1, max=MAX_FEED_PORTIONS)),
        vol.Optional("device_id"): cv.string,
    }
)

CARD_URL = "/pet_piano/pet-piano-card.js"
CARD_DIR = pathlib.Path(__file__).parent / "www"


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    """Serve the Lovelace card."""
    if CARD_DIR.exists():
        await hass.http.async_register_static_paths(
            [StaticPathConfig(CARD_URL.rsplit("/", 1)[0], str(CARD_DIR), cache_headers=False)]
        )

    async def _feed(call: ServiceCall) -> dict[str, int]:
        coordinator = _resolve_coordinator(hass, call.data.get("device_id"))
        return {"dispensed": await coordinator.async_feed(call.data["portions"])}

    hass.services.async_register(
        DOMAIN, SERVICE_FEED, _feed, schema=FEED_SCHEMA, supports_response=SupportsResponse.OPTIONAL
    )
    return True


def _resolve_coordinator(hass: HomeAssistant, device_id: str | None) -> PetPianoCoordinator:
    coordinators: dict[str, PetPianoCoordinator] = hass.data.get(DOMAIN, {})
    if device_id:
        device = dr.async_get(hass).async_get(device_id)
        for entry_id in device.config_entries if device else ():
            if entry_id in coordinators:
                return coordinators[entry_id]
        raise ServiceValidationError("The selected device is not a loaded Pet Piano")
    if len(coordinators) == 1:
        return next(iter(coordinators.values()))
    raise ServiceValidationError("Select a device: there is not exactly one Pet Piano set up")


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    coordinator = PetPianoCoordinator(hass, entry)
    await coordinator.async_load()
    # raises ConfigEntryNotReady (and retries) if the device cannot be read yet
    await coordinator.async_config_entry_first_refresh()

    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_options_updated))
    return True


async def _async_options_updated(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Connection mode / interval changes need a fresh coordinator."""
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    if unload_ok := await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        coordinator: PetPianoCoordinator = hass.data[DOMAIN].pop(entry.entry_id)
        await coordinator.async_shutdown()
    return unload_ok
