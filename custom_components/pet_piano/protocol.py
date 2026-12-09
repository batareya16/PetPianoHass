"""Pet Piano wire protocol — pure codec, no Home Assistant imports.

Bit layout taken from the official Android app (utils/CharacteristicAttribute,
utils/ExtensionsKt, utils/BLEManager).  The app keeps every characteristic as a
32-char MSB-first binary string and addresses fields as [start, end) slices of
it, so a field at slice [start, end) is `Field(shift=32 - end, width=end - start)`.

Every characteristic is one big-endian uint32.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, time, tzinfo
from typing import NamedTuple


class Field(NamedTuple):
    shift: int
    width: int

    @property
    def max(self) -> int:
        return (1 << self.width) - 1

    @property
    def mask(self) -> int:
        return self.max << self.shift


def bytes_to_int(data: bytes) -> int:
    return int.from_bytes(data[:4], byteorder="big")


def int_to_bytes(value: int) -> bytes:
    return (value & 0xFFFFFFFF).to_bytes(4, byteorder="big")


def get_field(value: int, f: Field) -> int:
    return (value >> f.shift) & f.max


def set_field(value: int, f: Field, new: int) -> int:
    new = max(0, min(int(new), f.max))
    return (value & ~f.mask) | (new << f.shift)


# ── CHAR1 (34333333) — settings / live status ──────────────────────────────
C1_MODE = Field(0, 2)             # 0 normal, 1 concert (schedule-only play)
C1_MELODY_ASSIST = Field(2, 1)
C1_VOLUME = Field(3, 3)           # 0-7
C1_MAX_PORTIONS = Field(6, 8)     # per day, 255 = unlimited
C1_PORTIONS = Field(14, 8)        # portions dispensed (device counter)
C1_TUTOR_STEP = Field(22, 2)
C1_TUTOR_LEVEL = Field(24, 3)     # >0 means tutor mode
C1_MEAL1_ENABLED = Field(27, 1)
C1_MEAL2_ENABLED = Field(28, 1)
C1_MEAL3_ENABLED = Field(29, 1)
C1_MOTOR_JAM = Field(30, 1)
C1_MANUAL_DISPENSE = Field(31, 1)

# ── CHAR4 (35333333) — settings 2 ──────────────────────────────────────────
C4_BIRTH_DAY = Field(0, 5)
C4_BIRTH_MONTH = Field(5, 4)
C4_BIRTH_YEAR = Field(9, 6)       # years since 2000
C4_CUSTOM_SONG = Field(15, 2)
C4_MEAL1_SIZE = Field(17, 5)
C4_MEAL2_SIZE = Field(22, 5)
C4_MEAL3_SIZE = Field(27, 5)

# ── CHAR2 (36333333) — RTC ─────────────────────────────────────────────────
C2_SECOND = Field(0, 6)
C2_MINUTE = Field(6, 6)
C2_HOUR = Field(12, 4)            # 1-12
C2_PM = Field(16, 1)
C2_DAY = Field(17, 5)
C2_MONTH = Field(22, 4)
C2_YEAR = Field(26, 6)            # years since 2000

# ── CHAR3 (37333333) — schedule + power ────────────────────────────────────
C3_MEAL1_MINUTE = Field(0, 2)     # quarter hours
C3_MEAL1_HOUR = Field(2, 4)       # 0-11 (java Calendar.HOUR)
C3_MEAL1_PM = Field(6, 1)
C3_MEAL2_MINUTE = Field(7, 2)
C3_MEAL2_HOUR = Field(9, 4)
C3_MEAL2_PM = Field(13, 1)
C3_MEAL3_MINUTE = Field(14, 2)
C3_MEAL3_HOUR = Field(16, 4)
C3_MEAL3_PM = Field(20, 1)
C3_BATTERY = Field(21, 7)         # 0-100
C3_POWER_SOURCE = Field(28, 1)    # app: 1 -> "using batteries"
C3_DOUBLE_NOTE = Field(29, 1)


class MealSlot(NamedTuple):
    minute: Field
    hour: Field
    pm: Field
    enabled: Field
    size: Field


MEALS: dict[int, MealSlot] = {
    1: MealSlot(C3_MEAL1_MINUTE, C3_MEAL1_HOUR, C3_MEAL1_PM, C1_MEAL1_ENABLED, C4_MEAL1_SIZE),
    2: MealSlot(C3_MEAL2_MINUTE, C3_MEAL2_HOUR, C3_MEAL2_PM, C1_MEAL2_ENABLED, C4_MEAL2_SIZE),
    3: MealSlot(C3_MEAL3_MINUTE, C3_MEAL3_HOUR, C3_MEAL3_PM, C1_MEAL3_ENABLED, C4_MEAL3_SIZE),
}

MODE_NORMAL = 0
MODE_TUTOR = 1
MODE_CONCERT = 2
MODE_NAMES = {MODE_NORMAL: "Normal", MODE_TUTOR: "Tutor", MODE_CONCERT: "Concert"}

QUARTERS = (0, 15, 30, 45)


# ── conversions ────────────────────────────────────────────────────────────
def hour24_to_12(hour24: int) -> tuple[int, int]:
    """24h -> (1-12, pm) as stored in the RTC."""
    return (hour24 % 12) or 12, int(hour24 >= 12)


def nearest_quarter(minute: int) -> int:
    """Index 0-3 of the closest quarter hour (never rolls into the next hour)."""
    return min(range(4), key=lambda i: abs(QUARTERS[i] - minute))


def meal_time_fields(t: time) -> tuple[int, int, int]:
    """time -> (quarter index, hour 0-11, pm) as stored in the schedule."""
    return nearest_quarter(t.minute), t.hour % 12, int(t.hour >= 12)


# ── decoded state ──────────────────────────────────────────────────────────
@dataclass
class PetPianoState:
    # raw words by short name ("c1".."c4"), kept for diagnostics
    raw: dict[str, str] = field(default_factory=dict)

    # CHAR1
    mode: int = MODE_NORMAL
    melody_assist: bool = False
    volume: int = 0
    max_portions: int = 0
    device_portions: int = 0
    tutor_step: int = 0
    tutor_level: int = 0
    meal_enabled: dict[int, bool] = field(default_factory=lambda: dict.fromkeys(MEALS, False))
    motor_jam: bool = False

    # CHAR4
    birth_day: int = 0
    birth_month: int = 0
    birth_year: int = 0
    custom_song: int = 0
    meal_size: dict[int, int] = field(default_factory=lambda: dict.fromkeys(MEALS, 0))

    # CHAR2
    rtc: datetime | None = None

    # CHAR3
    meal_time: dict[int, time] = field(default_factory=lambda: dict.fromkeys(MEALS, time(0, 0)))
    battery: int = 0
    battery_powered: bool = False
    double_note: bool = False

    # derived by the coordinator (feeding tracker)
    portions_today: int = 0
    portions_total: int = 0
    last_fed: datetime | None = None

    @property
    def schedule_active(self) -> bool:
        return any(self.meal_enabled.values())

    @property
    def birthday(self):
        from datetime import date

        try:
            return date(2000 + self.birth_year, self.birth_month, self.birth_day)
        except ValueError:
            return None


def decode_rtc(c2: int, tz: tzinfo | None) -> datetime | None:
    pm = get_field(c2, C2_PM)
    hour = get_field(c2, C2_HOUR)
    try:
        return datetime(
            2000 + get_field(c2, C2_YEAR),
            get_field(c2, C2_MONTH),
            get_field(c2, C2_DAY),
            (hour % 12) + 12 * pm,
            get_field(c2, C2_MINUTE),
            get_field(c2, C2_SECOND),
            tzinfo=tz,
        )
    except ValueError:
        return None  # never-set clock (month/day 0) or garbage


def decode_state(words: dict[str, int], tz: tzinfo | None = None) -> PetPianoState:
    """Decode the four characteristic words (keys c1..c4) into a state."""
    c1, c2, c3, c4 = words["c1"], words["c2"], words["c3"], words["c4"]
    s = PetPianoState(raw={k: f"{v:08x}" for k, v in words.items()})

    level = get_field(c1, C1_TUTOR_LEVEL)
    if level > 0:
        s.mode = MODE_TUTOR
    elif get_field(c1, C1_MODE) == 1:
        s.mode = MODE_CONCERT
    s.melody_assist = bool(get_field(c1, C1_MELODY_ASSIST))
    s.volume = get_field(c1, C1_VOLUME)
    s.max_portions = get_field(c1, C1_MAX_PORTIONS)
    s.device_portions = get_field(c1, C1_PORTIONS)
    s.tutor_step = get_field(c1, C1_TUTOR_STEP)
    s.tutor_level = level
    s.motor_jam = bool(get_field(c1, C1_MOTOR_JAM))

    s.birth_day = get_field(c4, C4_BIRTH_DAY)
    s.birth_month = get_field(c4, C4_BIRTH_MONTH)
    s.birth_year = get_field(c4, C4_BIRTH_YEAR)
    s.custom_song = get_field(c4, C4_CUSTOM_SONG)

    s.rtc = decode_rtc(c2, tz)

    s.battery = min(get_field(c3, C3_BATTERY), 100)
    s.battery_powered = bool(get_field(c3, C3_POWER_SOURCE))
    s.double_note = bool(get_field(c3, C3_DOUBLE_NOTE))

    for n, slot in MEALS.items():
        s.meal_enabled[n] = bool(get_field(c1, slot.enabled))
        s.meal_size[n] = get_field(c4, slot.size)
        hour = (get_field(c3, slot.hour) % 12) + 12 * get_field(c3, slot.pm)
        s.meal_time[n] = time(hour, QUARTERS[get_field(c3, slot.minute)])
    return s
