"""Pet Piano BLE coordinator.

Mirrors the official app: hold one GATT connection and poll the four
characteristics on an interval (the device has no notifications).  A
non-persistent mode connects only for each poll, so the phone app can still
connect in between.

Every write is read-modify-write on a *fresh* read, touching only the bits we
mean to change, then read back to verify.
"""
from __future__ import annotations

import asyncio
import logging
import time as monotonic_time
from collections.abc import Callable
from contextlib import asynccontextmanager
from datetime import timedelta
from typing import Any

from bleak import BleakClient
from bleak.exc import BleakError
from bleak_retry_connector import BleakClientWithServiceCache, establish_connection

from homeassistant.components.bluetooth import async_ble_device_from_address
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from . import protocol as p
from .const import (
    CHAR1_UUID,
    CHAR2_UUID,
    CHAR3_UUID,
    CHAR4_UUID,
    CHARS,
    CONF_AUTO_SYNC_TIME,
    CONF_GRAMS,
    CONF_PERSISTENT,
    CONF_POLL_INTERVAL,
    DEFAULT_AUTO_SYNC_TIME,
    DEFAULT_PERSISTENT,
    DEFAULT_POLL_INTERVAL,
    DOMAIN,
    EVENT_FED,
)
from .feeding import FeedingTracker

_LOGGER = logging.getLogger(__name__)

BLE_READY_DELAY = 0.6        # device refuses GATT ops (ATT 0x0e) right after connect
READ_RETRIES = 3
READ_RETRY_DELAY = 0.7
MAX_SOFT_FAILURES = 3        # keep last data through this many failed polls
CLOCK_DRIFT_LIMIT = 120      # seconds before the device clock is re-synced
CLOCK_SYNC_COOLDOWN = 600    # never re-sync more often than this
SAVE_DELAY = 10
WRITE_SETTLE = 0.5           # let the device apply the write before reading it back
OP_TIMEOUT = 40              # one BLE operation (connect + I/O) must finish within this
FEED_CONFIRM_TIMEOUT = 45    # seconds to wait for the counter to move after a dispense
FEED_POLL = 1.5
MAX_FEED_PORTIONS = 10

Modifier = Callable[[int], int]


def pet_piano_device_info(address: str) -> DeviceInfo:
    return DeviceInfo(
        identifiers={(DOMAIN, address)},
        name="Pet Piano",
        manufacturer="Pet Piano",
        model="PetPiano BLE",
    )


def fields(*pairs: tuple[p.Field, int]) -> Modifier:
    """Build a modifier that sets the given (field, value) pairs."""

    def apply(word: int) -> int:
        for f, v in pairs:
            word = p.set_field(word, f, v)
        return word

    return apply


class PetPianoCoordinator(DataUpdateCoordinator[p.PetPianoState]):
    """Owns the BLE link, the decoded state and the feeding counters."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        opts = entry.options
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=timedelta(seconds=opts.get(CONF_POLL_INTERVAL, DEFAULT_POLL_INTERVAL)),
        )
        self.address: str = entry.data["address"]
        self.grams_per_portion: float | None = opts.get(CONF_GRAMS)
        self._persistent: bool = opts.get(CONF_PERSISTENT, DEFAULT_PERSISTENT)
        self._auto_sync: bool = opts.get(CONF_AUTO_SYNC_TIME, DEFAULT_AUTO_SYNC_TIME)

        self._client: BleakClient | None = None
        self._lock = asyncio.Lock()
        self._words: dict[str, int] = {}
        self._failures = 0
        self._last_clock_sync = 0.0
        self._last_tutor_level = 1
        self._remembered_meals: set[int] = set()

        self._store: Store[dict[str, Any]] = Store(hass, 1, f"{DOMAIN}.{entry.entry_id}")
        self._tracker = FeedingTracker()
        self.gatt_dump: dict[str, Any] | None = None

    # ── lifecycle ──────────────────────────────────────────────────────────

    async def async_load(self) -> None:
        self._tracker = FeedingTracker(await self._store.async_load())

    async def async_shutdown(self) -> None:
        await super().async_shutdown()
        await self._drop()

    # ── connection ─────────────────────────────────────────────────────────

    def _ble_device(self):
        return async_ble_device_from_address(self.hass, self.address, connectable=True)

    def _on_disconnect(self, client: BleakClient) -> None:
        _LOGGER.debug("Pet Piano %s disconnected", self.address)
        if client is self._client:
            self._client = None

    async def _connect(self) -> BleakClient:
        if self._client is not None and self._client.is_connected:
            return self._client
        device = self._ble_device()
        if device is None:
            raise UpdateFailed(f"Pet Piano {self.address} not seen by any Bluetooth adapter")
        client = await establish_connection(
            BleakClientWithServiceCache,
            device,
            device.name or self.address,
            self._on_disconnect,
            max_attempts=3,
            ble_device_callback=self._ble_device,
        )
        await asyncio.sleep(BLE_READY_DELAY)
        self._client = client
        return client

    async def _drop(self) -> None:
        client, self._client = self._client, None
        if client is not None:
            try:
                await client.disconnect()
            except Exception as err:  # noqa: BLE001 - device may already have closed the link
                _LOGGER.debug("Disconnect error ignored: %s", err)

    @asynccontextmanager
    async def _session(self):
        """Serialised connected client; drops the link on error (and when not persistent)."""
        async with self._lock:
            client = await self._connect()
            try:
                yield client
            except BaseException:
                await self._drop()
                raise
            if not self._persistent:
                await self._drop()

    # ── GATT primitives ────────────────────────────────────────────────────

    async def _read_char(self, client: BleakClient, uuid: str) -> int:
        for attempt in range(1, READ_RETRIES + 1):
            try:
                return p.bytes_to_int(bytes(await client.read_gatt_char(uuid)))
            except BleakError as err:
                if attempt == READ_RETRIES:
                    raise
                _LOGGER.debug("Read %s attempt %d failed: %s", uuid[:8], attempt, err)
                await asyncio.sleep(READ_RETRY_DELAY)
        raise AssertionError("unreachable")

    async def _read_all(self, client: BleakClient) -> dict[str, int]:
        return {key: await self._read_char(client, uuid) for key, uuid in CHARS.items()}

    async def _write_char(self, client: BleakClient, uuid: str, value: int) -> None:
        """Write one word.

        The firmware applies every write, but its handler answers a 4 byte value
        with ATT error 0x0d (it checks for length 1 *after* acting on the data).
        The official app ignores that status, and so must we: send without
        response first (what the original integration did), and if the stack
        refuses that, send with response and swallow the error.  Whether the
        write took effect is decided by the read-back in `_modify`.
        """
        data = p.int_to_bytes(value)
        try:
            await client.write_gatt_char(uuid, data, response=False)
            return
        except BleakError as err:
            _LOGGER.debug("Write without response to %s refused (%s), retrying with response", uuid[:8], err)
        try:
            await client.write_gatt_char(uuid, data, response=True)
        except BleakError as err:
            _LOGGER.debug("Write with response to %s answered with an error (expected 0x0d): %s", uuid[:8], err)

    async def _modify(
        self, client: BleakClient, uuid: str, modifier: Modifier, *, dispense: bool = False
    ) -> int:
        """Fresh read -> modify -> write -> read back.  Returns the read-back word."""
        current = await self._read_char(client, uuid)
        if uuid == CHAR1_UUID and not dispense:
            # never re-send a still-latched dispense request
            current = p.set_field(current, p.C1_MANUAL_DISPENSE, 0)
        new = modifier(current)
        if dispense:
            if p.get_field(current, p.C1_MANUAL_DISPENSE):
                # still latched from an earlier request: drop it first so the 0->1 edge is seen
                await self._write_char(client, uuid, p.set_field(current, p.C1_MANUAL_DISPENSE, 0))
                await asyncio.sleep(0.3)
            new = p.set_field(new, p.C1_MANUAL_DISPENSE, 1)
        if new == current and not dispense:
            return current
        await self._write_char(client, uuid, new)
        await asyncio.sleep(WRITE_SETTLE)
        back = await self._read_char(client, uuid)
        _LOGGER.info("Pet Piano write %s: %08x -> wrote %08x, read back %08x", uuid[:8], current, new, back)
        # only the bits we changed count: the clock ticks and the counters move on their own
        changed = (new ^ current) & 0xFFFFFFFF
        if uuid == CHAR1_UUID:
            changed &= ~p.C1_MANUAL_DISPENSE.mask
        if uuid != CHAR2_UUID and (back ^ new) & changed:
            raise HomeAssistantError(
                f"Pet Piano did not apply the write to {uuid[:8]}: wrote {new:08x}, read back {back:08x}"
            )
        return back

    # ── state ──────────────────────────────────────────────────────────────

    def _ingest(self, words: dict[str, int]) -> p.PetPianoState:
        self._words = dict(words)
        now = dt_util.now()
        state = p.decode_state(words, dt_util.DEFAULT_TIME_ZONE)

        delta = self._tracker.update(state.device_portions, now)
        state.portions_today = self._tracker.today
        state.portions_total = self._tracker.total
        state.last_fed = self._tracker.last_fed
        if state.tutor_level > 0:
            self._last_tutor_level = state.tutor_level
        self._store.async_delay_save(self._tracker.as_dict, SAVE_DELAY)

        if delta > 0:
            _LOGGER.debug("Fed %d portion(s); today=%d total=%d", delta, self._tracker.today, self._tracker.total)
            self.hass.bus.async_fire(
                EVENT_FED,
                {
                    "address": self.address,
                    "portions": delta,
                    "portions_today": self._tracker.today,
                    "portions_total": self._tracker.total,
                    "mode": p.MODE_NAMES[state.mode],
                },
            )
        return state

    def _clock_needs_sync(self, state: p.PetPianoState) -> bool:
        if not self._auto_sync:
            return False
        if monotonic_time.monotonic() - self._last_clock_sync < CLOCK_SYNC_COOLDOWN:
            return False
        if state.rtc is None:
            return True
        return abs((state.rtc - dt_util.now()).total_seconds()) > CLOCK_DRIFT_LIMIT

    @staticmethod
    def _rtc_modifier() -> Modifier:
        now = dt_util.now()
        hour12, pm = p.hour24_to_12(now.hour)
        return fields(
            (p.C2_SECOND, now.second),
            (p.C2_MINUTE, now.minute),
            (p.C2_HOUR, hour12),
            (p.C2_PM, pm),
            (p.C2_DAY, now.day),
            (p.C2_MONTH, now.month),
            (p.C2_YEAR, now.year - 2000),
        )

    async def _sync_clock(self, client: BleakClient) -> None:
        self._last_clock_sync = monotonic_time.monotonic()
        self._words["c2"] = await self._modify(client, CHAR2_UUID, self._rtc_modifier())
        _LOGGER.info("Pet Piano clock synced to %s", dt_util.now().isoformat(timespec="seconds"))

    # ── polling ────────────────────────────────────────────────────────────

    async def _async_update_data(self) -> p.PetPianoState:
        try:
            async with asyncio.timeout(OP_TIMEOUT), self._session() as client:
                words = await self._read_all(client)
                state = self._ingest(words)
                if self._clock_needs_sync(state):
                    await self._sync_clock(client)
                    state = self._ingest(self._words)
        except (BleakError, TimeoutError, UpdateFailed) as err:
            self._failures += 1
            if self.data is not None and self._failures < MAX_SOFT_FAILURES:
                _LOGGER.debug("Poll failed (%d/%d), keeping last data: %s", self._failures, MAX_SOFT_FAILURES, err)
                return self.data
            raise UpdateFailed(f"Pet Piano unreachable: {err}") from err
        self._failures = 0
        return state

    # ── writes ─────────────────────────────────────────────────────────────

    async def _async_write(self, uuid: str, modifier: Modifier, *, dispense: bool = False) -> None:
        try:
            async with asyncio.timeout(OP_TIMEOUT), self._session() as client:
                back = await self._modify(client, uuid, modifier, dispense=dispense)
        except (BleakError, TimeoutError, UpdateFailed) as err:
            raise UpdateFailed(f"Pet Piano write failed: {err}") from err
        key = next(k for k, u in CHARS.items() if u == uuid)
        self.async_set_updated_data(self._ingest({**self._words, key: back}))

    async def async_dispense_now(self) -> None:
        await self._async_write(CHAR1_UUID, lambda w: w, dispense=True)

    async def async_feed(self, portions: int) -> int:
        """Dispense `portions` one by one, confirming each via the device counter.

        The firmware enforces its own cooldown between releases, so we only
        request the next portion after the counter proved the last one dropped.
        Returns the number confirmed; raises if one is not confirmed in time.
        """
        portions = max(1, min(int(portions), MAX_FEED_PORTIONS))
        done = 0
        try:
            async with self._session() as client:
                for _ in range(portions):
                    word = await self._read_char(client, CHAR1_UUID)
                    if p.get_field(word, p.C1_MOTOR_JAM):
                        raise HomeAssistantError(f"Motor jam, {done} of {portions} portions dispensed")
                    before = p.get_field(word, p.C1_PORTIONS)
                    await self._modify(client, CHAR1_UUID, lambda w: w, dispense=True)
                    deadline = monotonic_time.monotonic() + FEED_CONFIRM_TIMEOUT
                    while True:
                        await asyncio.sleep(FEED_POLL)
                        word = await self._read_char(client, CHAR1_UUID)
                        if p.get_field(word, p.C1_MOTOR_JAM):
                            raise HomeAssistantError(f"Motor jam, {done} of {portions} portions dispensed")
                        if p.get_field(word, p.C1_PORTIONS) != before:
                            break
                        if monotonic_time.monotonic() > deadline:
                            raise HomeAssistantError(
                                f"Portion not confirmed by the device, {done} of {portions} dispensed"
                            )
                    done += 1
                    self.async_set_updated_data(self._ingest({**self._words, "c1": word}))
        except (BleakError, TimeoutError, UpdateFailed) as err:
            raise UpdateFailed(f"Pet Piano feed failed after {done} of {portions}: {err}") from err
        return done

    async def async_clear_motor_jam(self) -> None:
        await self._async_write(CHAR1_UUID, fields((p.C1_MOTOR_JAM, 0)))

    async def async_sync_rtc(self) -> None:
        await self._async_write(CHAR2_UUID, self._rtc_modifier())

    async def async_set_volume(self, volume: int) -> None:
        await self._async_write(CHAR1_UUID, fields((p.C1_VOLUME, volume)))

    async def async_set_max_portions(self, value: int) -> None:
        await self._async_write(CHAR1_UUID, fields((p.C1_MAX_PORTIONS, value)))

    async def async_set_melody_assist(self, on: bool) -> None:
        await self._async_write(CHAR1_UUID, fields((p.C1_MELODY_ASSIST, int(on))))

    async def async_set_double_note(self, on: bool) -> None:
        await self._async_write(CHAR3_UUID, fields((p.C3_DOUBLE_NOTE, int(on))))

    async def async_set_custom_song(self, song: int) -> None:
        await self._async_write(CHAR4_UUID, fields((p.C4_CUSTOM_SONG, song)))

    async def async_set_tutor_level(self, level: int) -> None:
        await self._async_write(CHAR1_UUID, fields((p.C1_TUTOR_LEVEL, level)))

    async def async_set_mode(self, mode: int) -> None:
        def apply(word: int) -> int:
            level = p.get_field(word, p.C1_TUTOR_LEVEL)
            if level > 0:
                self._last_tutor_level = level
            if mode == p.MODE_TUTOR:
                return fields((p.C1_MODE, 0), (p.C1_TUTOR_LEVEL, max(1, self._last_tutor_level)))(word)
            if mode == p.MODE_CONCERT:
                return fields((p.C1_MODE, 1), (p.C1_TUTOR_LEVEL, 0))(word)
            return fields((p.C1_MODE, 0), (p.C1_TUTOR_LEVEL, 0))(word)

        await self._async_write(CHAR1_UUID, apply)

    async def async_set_meal_enabled(self, meal: int, on: bool) -> None:
        await self._async_write(CHAR1_UUID, fields((p.MEALS[meal].enabled, int(on))))

    async def async_set_schedule_enabled(self, on: bool) -> None:
        """Aggregate switch: off remembers which meals were on, on restores them."""

        def apply(word: int) -> int:
            if on:
                meals = self._remembered_meals or set(p.MEALS)
                return fields(*((p.MEALS[n].enabled, int(n in meals)) for n in p.MEALS))(word)
            self._remembered_meals = {n for n in p.MEALS if p.get_field(word, p.MEALS[n].enabled)}
            return fields(*((p.MEALS[n].enabled, 0) for n in p.MEALS))(word)

        await self._async_write(CHAR1_UUID, apply)

    async def async_set_meal_time(self, meal: int, value) -> None:
        minute, hour, pm = p.meal_time_fields(value)
        slot = p.MEALS[meal]
        await self._async_write(
            CHAR3_UUID, fields((slot.minute, minute), (slot.hour, hour), (slot.pm, pm))
        )

    async def async_set_meal_size(self, meal: int, size: int) -> None:
        await self._async_write(CHAR4_UUID, fields((p.MEALS[meal].size, size)))

    async def async_set_birthday(self, day) -> None:
        await self._async_write(
            CHAR4_UUID,
            fields(
                (p.C4_BIRTH_DAY, day.day),
                (p.C4_BIRTH_MONTH, day.month),
                (p.C4_BIRTH_YEAR, day.year - 2000),
            ),
        )

    # ── diagnostics ────────────────────────────────────────────────────────

    async def async_dump_gatt(self) -> dict[str, Any]:
        """Enumerate every service/characteristic (and read the readable ones)."""
        dump: dict[str, Any] = {}
        async with self._session() as client:
            for service in client.services:
                chars: dict[str, Any] = {}
                for char in service.characteristics:
                    info: dict[str, Any] = {"properties": list(char.properties)}
                    if "read" in char.properties:
                        try:
                            info["value"] = bytes(await client.read_gatt_char(char)).hex()
                        except (BleakError, TimeoutError) as err:
                            info["read_error"] = str(err)
                    chars[char.uuid] = info
                dump[service.uuid] = chars
        self.gatt_dump = dump
        _LOGGER.info("Pet Piano GATT table: %s", dump)
        return dump
