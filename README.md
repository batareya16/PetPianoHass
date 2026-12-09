# Pet Piano — Home Assistant Integration

[![hacs_badge](https://img.shields.io/badge/HACS-Custom-orange.svg)](https://github.com/hacs/integration)
[![HA Version](https://img.shields.io/badge/Home%20Assistant-2023.6%2B-blue.svg)](https://www.home-assistant.io/)

A Home Assistant custom integration for the **Pet Piano** (https://thepetpiano.com/) — a smart BLE pet feeder that teaches your cat to play piano keys in exchange for treats.
---

## What is Pet Piano?

Pet Piano is a device that sits in front of your cat. It plays melodies and rewards your cat with food when they press the correct piano keys. You can set up a feeding schedule, control portion sizes, adjust difficulty, and monitor the device — all from Home Assistant.

---

## Features

| Entity | Type | Description |
|---|---|---|
| Battery | Sensor | Battery level %, only while running on batteries (the firmware does not measure it on the adapter) |
| Portions Today | Sensor | Portions dispensed since local midnight, counted by the integration |
| Grams Today | Sensor | Portions Today × grams per portion |
| Portions Total | Sensor | Lifetime counter, survives device resets and HA restarts (`total_increasing`) |
| Last Fed | Sensor | Timestamp of the last dispense |
| Mode | Sensor / Select | Normal / Tutor / Concert |
| Meal 1 / 2 / 3 Time | Sensor / Time | Scheduled time (quarter-hour resolution) |
| Meal 1 / 2 / 3 | Switch | Enable each meal slot |
| Schedule | Switch | Enable / disable all meal slots (remembers which were on) |
| Meal 1 / 2 / 3 Portion Size | Number | Portion size per meal (0–31) |
| Max Portions Per Day | Number | Daily limit (255 = unlimited) |
| Volume | Number | Speaker volume (0–7) |
| Tutor Level | Number | Difficulty (0 = off, 1–7) |
| Song Playback | Select | No custom song / custom song only / all songs |
| Melody Assist, Double Note | Switch | Piano options |
| Pet Birthday | Date | Stored on the device |
| Motor Jam | Binary Sensor | Dispenser motor stuck |
| Wall Power | Binary Sensor | Running on the AC adapter |
| Dispense Now | Button | Dispense one portion |
| Clear Motor Jam | Button | Clears the jam flag (what the app does after you fix it) |
| Sync RTC | Button | Set the feeder clock from Home Assistant |
| Device Time, Clock Drift, Device Portion Counter, Tutor Step, Raw CHAR1–4 | Diagnostic | For troubleshooting |

Every dispense fires a `pet_piano_fed` event (`portions`, `portions_today`, `portions_total`, `mode`) you can use in automations.

### Modes explained

- **Normal** — the piano plays and dispenses food when the cat presses the correct keys
- **Tutor** — the device guides the cat step by step, increasing difficulty as the Tutor Level goes up
- **Concert** — Piano plays only during scheduled 30-minute sessions and stays silent the rest of the time. Requires schedule to be configured in the app or via HA. Recommended for pets who have already mastered the piano.

---

## Requirements

- Home Assistant 2023.6.0 or newer
- A Bluetooth adapter accessible to your HA instance (built-in or USB dongle)
- Pet Piano device powered on and within Bluetooth range (~10 m)

---

## Installation

### Via HACS (recommended)

1. Open **HACS** in your Home Assistant sidebar
2. Go to **Integrations**
3. Click the **⋮** menu in the top right → **Custom repositories**
4. Enter this repository URL, select category **Integration**, click **Add**
5. Find **Pet Piano** in the list and click **Download**
6. Restart Home Assistant

### Manual

1. Download or clone this repository
2. Copy the `custom_components/pet_piano/` folder into your HA config directory:
   ```
   /config/custom_components/pet_piano/
   ```
3. Restart Home Assistant

---

## Setup

1. Make sure your Pet Piano is **turned on** and within Bluetooth range
2. Go to **Settings → Devices & Services → Add Integration**
3. Search for **Pet Piano**
4. If the device is discovered automatically, confirm it — otherwise select it from the list
5. Done! Entities will appear under the **Pet Piano** device

---

## Services and blueprints

**`pet_piano.feed`** dispenses `portions` (1-10) one by one. Each portion is confirmed by the device's own counter before the next is requested, so the firmware's cooldown between releases is respected. It stops on a motor jam or if a portion is not confirmed within 45 s, and returns `{dispensed: N}`.

```yaml
action: pet_piano.feed
data:
  portions: 3
```

**Blueprints** in [`blueprints/automation/pet_piano/`](blueprints/automation/pet_piano) (HACS does not install blueprints; import them via *Settings → Automations → Blueprints → Import* or copy the files):

- `alerts.yaml`: motor jam, and low battery while off the wall adapter
- `not_fed.yaml`: nothing dispensed for N hours

---

## Lovelace Card (optional)

A custom dashboard card is included that shows all important info at a glance with a dispense button and schedule overview.

**Step 1** — after installing the integration and restarting HA, the card is served automatically — no file copying needed.

**Step 2** — register it as a Lovelace resource:
Settings → Dashboards → ⋮ → Resources → Add resource:
```
URL:  /pet_piano/pet-piano-card.js
Type: JavaScript module
```

**Step 3** — add the card to your dashboard via Edit → Add Card → Manual:
```yaml
type: custom:pet-piano-card
entity_prefix: pet_piano
```

---

## How it works

The Pet Piano exposes one BLE GATT service with 4 characteristics, each a big-endian 32-bit word of packed bit-fields (full map in [`docs/protocol.md`](docs/protocol.md), taken from the official Android app). The device has no notifications, so like the app the integration **holds a connection open and reads all four characteristics every 30 s**.

| Characteristic | UUID | Contents |
|---|---|---|
| Settings 1 | `34333333-2222-2222-1111-111100000000` | Mode, volume, daily limit, portion counter, tutor level, meal flags, motor jam |
| Settings 2 | `35333333-2222-2222-1111-111100000000` | Meal sizes, custom song, birthday |
| RTC Clock | `36333333-2222-2222-1111-111100000000` | Device date and time |
| Schedule | `37333333-2222-2222-1111-111100000000` | Three meal times, battery, power source, double note |

Writes are read-modify-write on a fresh read and verified by reading back, so only the bits you change are touched.

**Feeding count.** The device's portion counter is 8-bit and resets on its own. The integration sums the increases between polls (a drop means "reset"), keeps its own per-day and lifetime totals, and stores them across restarts.

**One connection at a time.** While Home Assistant holds the connection, the phone app cannot connect. In **Configure** you can turn off *Keep the Bluetooth connection open*; the integration then connects only for each poll.

---

## Calibrating grams per portion

The **Grams Today** sensor multiplies `portions_today` by a configurable `grams_per_portion` value (default: 5 g).

To calibrate for your food:

1. Place an empty bowl on a kitchen scale and zero it
2. Go to **Settings → Devices & Services → Pet Piano → Configure**
3. Trigger one manual dispense (or let a scheduled meal fire)
4. Weigh the result — that number in grams is your `grams_per_portion`
5. Enter it in the options dialog and save

The integration reloads when you save the options.

Once you have accurate gram data, you can build a separate HA template sensor to track calories:
```yaml
template:
  - sensor:
      - name: "Cat calories today"
        unit_of_measurement: kcal
        state: "{{ states('sensor.pet_piano_grams_today') | float * 3.5 }}"
        # Replace 3.5 with your food's kcal/g value (check the packaging)
```

---

## Troubleshooting

**Device not found during setup**
Make sure the Piano is turned on. The HA Bluetooth scanner needs to see an advertisement from the device before it shows up in the integration list. Try moving the Piano closer to the HA host and waiting 30 seconds.

**Sensors show strange values**
Enable the hidden **Raw CHAR1–4** diagnostic sensors and open an issue with the hex values. *Wall Power* follows the app's logic (power-source bit 1 = running on batteries); if it is inverted on your unit, tell us.

**Frequent disconnections**
Use a Bluetooth proxy (ESPHome) or adapter close to the feeder. If the phone app keeps stealing the connection, or you want the app usable, disable *Keep the Bluetooth connection open* in Configure.

**Motor Jam alert**
Clear any blockage in the food dispenser and power-cycle the device. Press **Clear Motor Jam** afterwards.

---

## Contributing

Pull requests are welcome. If you have a different firmware version and your Raw CHAR values don't decode correctly, please open an issue with the hex bytes and what the correct values should be — it helps improve the bit-field map for everyone.

---

## License

MIT
