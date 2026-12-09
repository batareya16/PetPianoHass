"""Pet Piano birthday (stored on the device, used for the birthday melody)."""
from __future__ import annotations

from datetime import date

from homeassistant.components.date import DateEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .coordinator import PetPianoCoordinator
from .entity import PetPianoEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    async_add_entities([PetPianoBirthday(hass.data[DOMAIN][entry.entry_id])])


class PetPianoBirthday(PetPianoEntity, DateEntity):
    _attr_name = "Pet Birthday"
    _attr_icon = "mdi:cake-variant"

    def __init__(self, coordinator: PetPianoCoordinator) -> None:
        super().__init__(coordinator, "birthday")

    @property
    def native_value(self) -> date | None:
        return self.coordinator.data.birthday

    async def async_set_value(self, value: date) -> None:
        await self.coordinator.async_set_birthday(value)
