"""Pet Piano time entities — meal schedule (rounded to :00/:15/:30/:45)."""
from __future__ import annotations

from datetime import time

from homeassistant.components.time import TimeEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import protocol as p
from .const import DOMAIN
from .coordinator import PetPianoCoordinator
from .entity import PetPianoEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator: PetPianoCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(PetPianoMealTime(coordinator, n) for n in p.MEALS)


class PetPianoMealTime(PetPianoEntity, TimeEntity):
    _attr_icon = "mdi:clock-time-eight-outline"

    def __init__(self, coordinator: PetPianoCoordinator, meal: int) -> None:
        super().__init__(coordinator, f"meal{meal}_time")
        self._meal = meal
        self._attr_name = f"Meal {meal} Time"

    @property
    def native_value(self) -> time:
        return self.coordinator.data.meal_time[self._meal]

    async def async_set_value(self, value: time) -> None:
        await self.coordinator.async_set_meal_time(self._meal, value)
