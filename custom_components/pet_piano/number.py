"""Pet Piano number entities."""
from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from homeassistant.components.number import NumberEntity, NumberEntityDescription, NumberMode
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import protocol as p
from .const import DOMAIN
from .coordinator import PetPianoCoordinator
from .entity import PetPianoEntity


@dataclass(frozen=True, kw_only=True)
class PetPianoNumberDescription(NumberEntityDescription):
    value_fn: Callable[[p.PetPianoState], int]
    set_fn: Callable[[PetPianoCoordinator, int], Awaitable[None]]


NUMBERS: tuple[PetPianoNumberDescription, ...] = (
    PetPianoNumberDescription(
        key="volume",
        name="Volume",
        icon="mdi:volume-high",
        native_min_value=0,
        native_max_value=7,
        native_step=1,
        mode=NumberMode.SLIDER,
        value_fn=lambda d: d.volume,
        set_fn=lambda c, v: c.async_set_volume(v),
    ),
    PetPianoNumberDescription(
        key="tutor_level",
        name="Tutor Level",
        icon="mdi:paw",
        native_min_value=0,
        native_max_value=7,
        native_step=1,
        mode=NumberMode.SLIDER,
        value_fn=lambda d: d.tutor_level,
        set_fn=lambda c, v: c.async_set_tutor_level(v),
    ),
    PetPianoNumberDescription(
        key="max_portions",
        name="Max Portions Per Day",
        icon="mdi:bowl-mix",
        native_min_value=0,
        native_max_value=255,
        native_step=1,
        mode=NumberMode.BOX,
        value_fn=lambda d: d.max_portions,
        set_fn=lambda c, v: c.async_set_max_portions(v),
    ),
    *(
        PetPianoNumberDescription(
            key=f"meal{n}_size",
            name=f"Meal {n} Portion Size",
            icon="mdi:scale",
            native_min_value=0,
            native_max_value=31,
            native_step=1,
            mode=NumberMode.BOX,
            value_fn=lambda d, n=n: d.meal_size[n],
            set_fn=lambda c, v, n=n: c.async_set_meal_size(n, v),
        )
        for n in p.MEALS
    ),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator: PetPianoCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(PetPianoNumber(coordinator, d) for d in NUMBERS)


class PetPianoNumber(PetPianoEntity, NumberEntity):
    entity_description: PetPianoNumberDescription

    def __init__(self, coordinator: PetPianoCoordinator, description: PetPianoNumberDescription) -> None:
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> float:
        return float(self.entity_description.value_fn(self.coordinator.data))

    async def async_set_native_value(self, value: float) -> None:
        await self.entity_description.set_fn(self.coordinator, int(value))
