"""Shared base entity."""
from __future__ import annotations

from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .coordinator import PetPianoCoordinator, pet_piano_device_info


class PetPianoEntity(CoordinatorEntity[PetPianoCoordinator]):
    _attr_has_entity_name = True

    def __init__(self, coordinator: PetPianoCoordinator, key: str) -> None:
        super().__init__(coordinator)
        entry_id = coordinator.config_entry.entry_id
        self._attr_unique_id = f"{entry_id}_{key}"
        self._attr_device_info = pet_piano_device_info(coordinator.address)
