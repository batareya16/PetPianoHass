# Pet Piano BLE protocol

Source: Android app `appinventor.ai_vfxbro.PetPiano_Final` 1.0.3 (native Kotlin; BLE in
`utils/BLEManager`, `utils/CharacteristicAttribute`, `utils/ExtensionsKt`).
Checked against real captures from a device (see `tests/test_protocol.py`).

## Link

- Advertises as `PetPiano`; the app filters scan results on service UUID `00001811-…` in the advert.
- GATT service `60462f12-9543-9999-12c8-58b459a2712d`, four characteristics.
- No notifications/indications are used anywhere. The app connects (`autoConnect=false`), keeps the
  GATT open, and polls: motor jam / tutor level / portions every 30 s, power source / battery every 40 s.
- Writes use write-with-response. One central at a time.
- The phone app also pushes its saved settings on connect (clock, schedule, sizes).

## Word format

Each characteristic is one **big-endian uint32**. The app treats it as a 32-char MSB-first
binary string and addresses fields as `[start, end)` slices, i.e. `shift = 32 - end`, `width = end - start`.
Writes are read-modify-write of the whole word.

## CHAR1 `34333333-2222-2222-1111-111100000000` — settings / live status

| Bits | Field | Notes |
|---|---|---|
| 0–1 | Mode | 0 normal, 1 concert (schedule-only play). Tutor = tutor level > 0 |
| 2 | Melody assist | |
| 3–5 | Volume | 0–7 |
| 6–13 | Max portions per day | 255 = unlimited |
| 14–21 | Portions dispensed | device counter, 8 bit, resets by itself |
| 22–23 | Tutor step | |
| 24–26 | Tutor level | 0 = off |
| 27 / 28 / 29 | Meal 1 / 2 / 3 enabled | |
| 30 | Motor jam | app writes 0 to clear |
| 31 | Manual dispense | write 1 |

## CHAR4 `35333333-…` — settings 2

| Bits | Field |
|---|---|
| 0–4 | Birthday day |
| 5–8 | Birthday month |
| 9–14 | Birthday year (since 2000) |
| 15–16 | Song playback: app writes 1 = custom song only, 2 = all library songs; 0 = no custom song recorded (firmware default 2) |
| 17–21 / 22–26 / 27–31 | Meal 1 / 2 / 3 portion size (0–31) |

## CHAR2 `36333333-…` — RTC

| Bits | Field |
|---|---|
| 0–5 | Second |
| 6–11 | Minute |
| 12–15 | Hour, 1–12 |
| 16 | PM |
| 17–21 | Day |
| 22–25 | Month |
| 26–31 | Year (since 2000) |

## CHAR3 `37333333-…` — schedule and power

| Bits | Field |
|---|---|
| 0–1, 2–5, 6 | Meal 1 minute (quarter index 0–3), hour (0–11), PM |
| 7–8, 9–12, 13 | Meal 2 minute, hour, PM |
| 14–15, 16–19, 20 | Meal 3 minute, hour, PM |
| 21–27 | Battery level 0–100 (0 while on the adapter) |
| 28 | Power source — app shows "using batteries" when 1 |
| 29 | Double note |

Meal hours are Java `Calendar.HOUR` (0–11) plus the PM bit, so 12:00 PM is stored as hour 0 + PM
(the RTC uses 1-12; decode both with `hour % 12`).

## Firmware (main.bin, built 2024-11-21)

ESP32 (Xtensa), ESP-IDF v5.1.1, git `8d06dec-dirty`, BLE via NimBLE peripheral (`BLE.c`, `gatt_svr.c`),
FreeRTOS tasks: MainLogic, BLE, Motor, Audio, RTC, Keyboard (MCP23017 over I2C), Battery (ADC), Led, SDCard, OTA.

- **GATT table** (parsed from the image): standard GAP, GATT and Alert Notification (`0x1811`, the UUID the app
  scans for), plus our service with exactly four characteristics. All four are `READ|WRITE`, **no notify/indicate**,
  no encryption flags, one shared access callback. So polling is the only option.
- **Mode** is 0 or 1 on the wire (firmware: "MODE can be 0 or 1. It remains unchanged"), matching normal/concert.
- **OTA is SD card only**: at boot, if `/sdcard/firmware.bin` exists it is flashed and renamed. Version string `1.0.1`.
  There is no BLE OTA/DFU and no firmware version characteristic.
- **Settings live on the SD card** in `/sdcard/config.pp` (`[SavedVariables]` mirror the BLE fields) and a custom melody in
  `cs.pp`. `[SystemDefinitions]` holds tunables that are **not reachable over BLE**:
  `level_reset_time`, `step_reset_time` (tutor level/step fall back to 1 after this many seconds),
  `cooldown_time` (minimum seconds between meal releases), `max_time_between_notes`,
  `food_drop_delay_factor`, `max_number_of_attempts` (failed attempts before dispensing and lowering the level).
- Audio is read from the card (`SFX/<category>/<n>/*.wav`). With no card the log says "No SD card ... reset the device".
- Motor jam: log messages show it first tries to free the rotor ("MOTOR JAM: FIXING"), then stops ("MOTOR JAMMED! Check the rotor and reset the device!").
- The daily meal count is capped by `max_portion_daily`; further requests log "Number of meals exceeded".
- Log message "Concert mode is active and it is currently not the feeding window": concert mode gates play to a feeding window (inferred from the message only).

## Firmware internals (Ghidra, `main.bin`)

Decompiled with Ghidra 12 (Xtensa); the image is wrapped into an ELF by segment first.
Everything below comes from the code, not from log strings.

- **Layout confirmed.** The read handler (`0x400dcd94`) packs CHAR1/CHAR4/CHAR2/CHAR3 from the device state with
  exactly the shifts in this document (including meal flags at bits 27-29, jam 30, dispense 31, battery 21-27,
  power 28, double note 29).
- **Writes are diffs.** A write is XOR-ed with the word stored at the last read/write and the firmware acts only on
  the *changed* bits (`FUN_400dbd88`). Always read, change your bits, write back. A manual-dispense bit that is
  still 1 in the last read does nothing when written as 1 again: clear it first.
- **Writes always answer ATT error 0x0d.** The handler assembles the big-endian value from the received bytes and applies it
  first, then returns "invalid attribute value length" because it expects 1 byte. The official app logs
  "Failed to Write characteristic" and carries on; a client must treat the error as success and verify by reading back.
  Write-without-response avoids the error (the characteristic does not advertise it, but the ATT server accepts it).
- **RTC writes** replace the whole clock (`FUN_400da2c0`); the hour is kept as 1-12 plus the PM bit.
- **Power source.** The battery task samples a GPIO (pin 4): low -> power-source bit = 1 ("on batteries") and the ADC
  battery level is measured; high -> bit = 0 and the level is **not** updated (stale or 0 after boot).
- **Portion counter** increments when the food-drop timer fires, i.e. per portion actually released, in every mode.
  It is reset when the device clock reads **12:00 AM** (checked once per tick), so the device clock must be right.
- **cs.pp** (custom melody): text file, one decimal note value per line, at most 25 lines, read with `atoi`.
  Default melody: `8 5 1 5 8 13 17 15 13 5 7 8 8 8 17 15 13 12 10 12 13 13 8 5 1`. The pitch mapping of the values is
  not decoded. `tools/make_cs_pp.py` writes a valid file.
- **Config defaults** are in `[SavedVariables]` of `config.pp` (volume 4, custom_song 2, meals at 06:00 / 12:00 PM / 06:00 PM, size 1).

## What earlier notes got wrong

- Battery / power source live in CHAR3, not CHAR1.
- Volume, melody assist, max portions and the meal enabled flags live in CHAR1, not CHAR4/CHAR3.
- CHAR4 is meal sizes / song / birthday only; there is no "schedule enable" bit.
- The app is native Kotlin, not App Inventor YAIL.
