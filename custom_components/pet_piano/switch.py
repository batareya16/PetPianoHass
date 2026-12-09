"""Pet Piano switches."""
from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from homeassistant.components.switch import SwitchEntity, SwitchEntityDescription
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import protocol as p
from .const import DOMAIN
from .coordinator import PetPianoCoordinator
from .entity import PetPianoEntity


@dataclass(frozen=True, kw_only=True)
class PetPianoSwitchDescription(SwitchEntityDescription):
    value_fn: Callable[[p.PetPianoState], bool]
    set_fn: Callable[[PetPianoCoordinator, bool], Awaitable[None]]


SWITCHES: tuple[PetPianoSwitchDescription, ...] = (
    PetPianoSwitchDescription(
        key="schedule",
        name="Schedule",
        icon="mdi:calendar-clock",
        value_fn=lambda d: d.schedule_active,
        set_fn=lambda c, on: c.async_set_schedule_enabled(on),
    ),
    *(
        PetPianoSwitchDescription(
            key=f"meal{n}_switch",
            name=f"Meal {n}",
            icon="mdi:food",
            value_fn=lambda d, n=n: d.meal_enabled[n],
            set_fn=lambda c, on, n=n: c.async_set_meal_enabled(n, on),
        )
        for n in p.MEALS
    ),
    PetPianoSwitchDescription(
        key="melody_assist",
        name="Melody Assist",
        icon="mdi:music-note-plus",
        value_fn=lambda d: d.melody_assist,
        set_fn=lambda c, on: c.async_set_melody_assist(on),
    ),
    PetPianoSwitchDescription(
        key="double_note",
        name="Double Note",
        icon="mdi:music-note-eighth-dotted",
        value_fn=lambda d: d.double_note,
        set_fn=lambda c, on: c.async_set_double_note(on),
    ),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator: PetPianoCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(PetPianoSwitch(coordinator, d) for d in SWITCHES)


class PetPianoSwitch(PetPianoEntity, SwitchEntity):
    entity_description: PetPianoSwitchDescription

    def __init__(self, coordinator: PetPianoCoordinator, description: PetPianoSwitchDescription) -> None:
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    def is_on(self) -> bool:
        return self.entity_description.value_fn(self.coordinator.data)

    async def async_turn_on(self, **kwargs) -> None:
        await self.entity_description.set_fn(self.coordinator, True)

    async def async_turn_off(self, **kwargs) -> None:
        await self.entity_description.set_fn(self.coordinator, False)
