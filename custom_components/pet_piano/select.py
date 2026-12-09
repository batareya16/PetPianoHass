"""Pet Piano select entities."""
from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import protocol as p
from .const import DOMAIN
from .coordinator import PetPianoCoordinator
from .entity import PetPianoEntity

_BY_NAME = {name: mode for mode, name in p.MODE_NAMES.items()}
# values as used by the official app: it writes 1 for "custom song only" and 2 for "all songs"
SONG_OPTIONS = {0: "No custom song", 1: "Custom song only", 2: "All songs"}
_SONG_BY_NAME = {v: k for k, v in SONG_OPTIONS.items()}


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([PetPianoModeSelect(coordinator), PetPianoSongSelect(coordinator)])


class PetPianoModeSelect(PetPianoEntity, SelectEntity):
    _attr_name = "Mode"
    _attr_icon = "mdi:music"
    _attr_options = list(p.MODE_NAMES.values())

    def __init__(self, coordinator: PetPianoCoordinator) -> None:
        super().__init__(coordinator, "mode_select")

    @property
    def current_option(self) -> str:
        return p.MODE_NAMES[self.coordinator.data.mode]

    async def async_select_option(self, option: str) -> None:
        await self.coordinator.async_set_mode(_BY_NAME[option])


class PetPianoSongSelect(PetPianoEntity, SelectEntity):
    """Which melodies the piano plays (CHAR4 custom-song field)."""

    _attr_name = "Song Playback"
    _attr_icon = "mdi:music-box-multiple"
    _attr_options = list(SONG_OPTIONS.values())

    def __init__(self, coordinator: PetPianoCoordinator) -> None:
        super().__init__(coordinator, "song_playback")

    @property
    def current_option(self) -> str | None:
        return SONG_OPTIONS.get(self.coordinator.data.custom_song)

    async def async_select_option(self, option: str) -> None:
        await self.coordinator.async_set_custom_song(_SONG_BY_NAME[option])
