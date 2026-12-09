"""Pet Piano sensors."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import PERCENTAGE, EntityCategory, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import dt as dt_util

from . import protocol as p
from .const import DOMAIN
from .coordinator import PetPianoCoordinator
from .entity import PetPianoEntity


@dataclass(frozen=True, kw_only=True)
class PetPianoSensorDescription(SensorEntityDescription):
    value_fn: Callable[[p.PetPianoState, PetPianoCoordinator], object]


def _meal_time(n: int) -> Callable[[p.PetPianoState, PetPianoCoordinator], str]:
    return lambda d, _c: (
        d.meal_time[n].strftime("%H:%M") if d.meal_enabled[n] else "Disabled"
    )


def _drift(d: p.PetPianoState, _c: PetPianoCoordinator) -> int | None:
    return None if d.rtc is None else round((d.rtc - dt_util.now()).total_seconds())


def _grams(d: p.PetPianoState, c: PetPianoCoordinator) -> float | None:
    if c.grams_per_portion is None:
        return None
    return round(d.portions_today * c.grams_per_portion, 1)


SENSORS: tuple[PetPianoSensorDescription, ...] = (
    PetPianoSensorDescription(
        key="battery",
        name="Battery",
        native_unit_of_measurement=PERCENTAGE,
        device_class=SensorDeviceClass.BATTERY,
        state_class=SensorStateClass.MEASUREMENT,
        # the firmware only measures the battery while running on it, so the value is stale on the adapter
        value_fn=lambda d, _c: d.battery if d.battery_powered else None,
    ),
    PetPianoSensorDescription(
        key="portions_today",
        name="Portions Today",
        icon="mdi:bowl",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda d, _c: d.portions_today,
    ),
    PetPianoSensorDescription(
        key="grams_today",
        name="Grams Today",
        icon="mdi:weight-gram",
        native_unit_of_measurement="g",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=_grams,
    ),
    PetPianoSensorDescription(
        key="portions_total",
        name="Portions Total",
        icon="mdi:counter",
        state_class=SensorStateClass.TOTAL_INCREASING,
        value_fn=lambda d, _c: d.portions_total,
    ),
    PetPianoSensorDescription(
        key="last_fed",
        name="Last Fed",
        icon="mdi:clock-check-outline",
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=lambda d, _c: d.last_fed,
    ),
    PetPianoSensorDescription(
        key="mode",
        name="Mode",
        icon="mdi:music",
        value_fn=lambda d, _c: p.MODE_NAMES[d.mode],
    ),
    PetPianoSensorDescription(
        key="meal1_time",
        name="Meal 1 Time",
        icon="mdi:clock-time-eight",
        value_fn=_meal_time(1),
    ),
    PetPianoSensorDescription(
        key="meal2_time",
        name="Meal 2 Time",
        icon="mdi:clock-time-twelve",
        value_fn=_meal_time(2),
    ),
    PetPianoSensorDescription(
        key="meal3_time",
        name="Meal 3 Time",
        icon="mdi:clock-time-six",
        value_fn=_meal_time(3),
    ),
    PetPianoSensorDescription(
        key="rtc_time",
        name="Device Time",
        icon="mdi:clock-outline",
        device_class=SensorDeviceClass.TIMESTAMP,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda d, _c: d.rtc,
    ),
    PetPianoSensorDescription(
        key="clock_drift",
        name="Clock Drift",
        icon="mdi:clock-alert-outline",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.SECONDS,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=_drift,
    ),
    PetPianoSensorDescription(
        key="device_portions",
        name="Device Portion Counter",
        icon="mdi:counter",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda d, _c: d.device_portions,
    ),
    PetPianoSensorDescription(
        key="tutor_step",
        name="Tutor Step",
        icon="mdi:stairs",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda d, _c: d.tutor_step,
    ),
    *(
        PetPianoSensorDescription(
            key=f"raw_char{n}",
            name=f"Raw CHAR{n}",
            icon="mdi:bug",
            entity_category=EntityCategory.DIAGNOSTIC,
            entity_registry_enabled_default=False,
            value_fn=lambda d, _c, k=f"c{n}": d.raw.get(k, ""),
        )
        for n in (1, 2, 3, 4)
    ),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator: PetPianoCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(PetPianoSensor(coordinator, d) for d in SENSORS)


class PetPianoSensor(PetPianoEntity, SensorEntity):
    entity_description: PetPianoSensorDescription

    def __init__(self, coordinator: PetPianoCoordinator, description: PetPianoSensorDescription) -> None:
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> str | int | float | datetime | None:
        return self.entity_description.value_fn(self.coordinator.data, self.coordinator)
