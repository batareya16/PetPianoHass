"""Pet Piano binary sensors."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import protocol as p
from .const import DOMAIN
from .coordinator import PetPianoCoordinator
from .entity import PetPianoEntity


@dataclass(frozen=True, kw_only=True)
class PetPianoBinarySensorDescription(BinarySensorEntityDescription):
    value_fn: Callable[[p.PetPianoState], bool]


BINARY_SENSORS: tuple[PetPianoBinarySensorDescription, ...] = (
    PetPianoBinarySensorDescription(
        key="motor_jam",
        name="Motor Jam",
        device_class=BinarySensorDeviceClass.PROBLEM,
        value_fn=lambda d: d.motor_jam,
    ),
    PetPianoBinarySensorDescription(
        key="power_source",
        name="Wall Power",
        device_class=BinarySensorDeviceClass.PLUG,
        value_fn=lambda d: not d.battery_powered,
    ),
    PetPianoBinarySensorDescription(
        key="schedule_enabled",
        name="Schedule Active",
        icon="mdi:calendar-clock",
        value_fn=lambda d: d.schedule_active,
    ),
    *(
        PetPianoBinarySensorDescription(
            key=f"meal{n}_active",
            name=f"Meal {n} Active",
            icon="mdi:food",
            value_fn=lambda d, n=n: d.meal_enabled[n],
        )
        for n in p.MEALS
    ),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator: PetPianoCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(PetPianoBinarySensor(coordinator, d) for d in BINARY_SENSORS)


class PetPianoBinarySensor(PetPianoEntity, BinarySensorEntity):
    entity_description: PetPianoBinarySensorDescription

    def __init__(
        self, coordinator: PetPianoCoordinator, description: PetPianoBinarySensorDescription
    ) -> None:
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    def is_on(self) -> bool:
        return self.entity_description.value_fn(self.coordinator.data)
