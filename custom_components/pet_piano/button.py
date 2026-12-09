"""Pet Piano buttons."""
from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from homeassistant.components.button import ButtonEntity, ButtonEntityDescription
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .coordinator import PetPianoCoordinator
from .entity import PetPianoEntity


@dataclass(frozen=True, kw_only=True)
class PetPianoButtonDescription(ButtonEntityDescription):
    press_fn: Callable[[PetPianoCoordinator], Awaitable[object]]


BUTTONS: tuple[PetPianoButtonDescription, ...] = (
    PetPianoButtonDescription(
        key="dispense_now",
        name="Dispense Now",
        icon="mdi:food-drumstick",
        press_fn=lambda c: c.async_dispense_now(),
    ),
    PetPianoButtonDescription(
        key="sync_rtc",
        name="Sync RTC",
        icon="mdi:clock-check",
        entity_category=EntityCategory.CONFIG,
        press_fn=lambda c: c.async_sync_rtc(),
    ),
    PetPianoButtonDescription(
        key="clear_motor_jam",
        name="Clear Motor Jam",
        icon="mdi:wrench-check",
        entity_category=EntityCategory.CONFIG,
        press_fn=lambda c: c.async_clear_motor_jam(),
    ),
    PetPianoButtonDescription(
        key="dump_gatt",
        name="Scan GATT Table",
        icon="mdi:bluetooth-audio",
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        press_fn=lambda c: c.async_dump_gatt(),
    ),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator: PetPianoCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(PetPianoButton(coordinator, d) for d in BUTTONS)


class PetPianoButton(PetPianoEntity, ButtonEntity):
    entity_description: PetPianoButtonDescription

    def __init__(self, coordinator: PetPianoCoordinator, description: PetPianoButtonDescription) -> None:
        super().__init__(coordinator, description.key)
        self.entity_description = description

    async def async_press(self) -> None:
        await self.entity_description.press_fn(self.coordinator)
