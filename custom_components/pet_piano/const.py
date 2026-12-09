"""Pet Piano BLE integration — constants."""

DOMAIN = "pet_piano"
DEVICE_NAME = "PetPiano"

SERVICE_UUID = "60462f12-9543-9999-12c8-58b459a2712d"
CHAR1_UUID = "34333333-2222-2222-1111-111100000000"   # settings / status
CHAR4_UUID = "35333333-2222-2222-1111-111100000000"   # settings 2
CHAR2_UUID = "36333333-2222-2222-1111-111100000000"   # RTC
CHAR3_UUID = "37333333-2222-2222-1111-111100000000"   # schedule + power

# short key -> uuid, in the order the app reads them
CHARS = {"c1": CHAR1_UUID, "c4": CHAR4_UUID, "c2": CHAR2_UUID, "c3": CHAR3_UUID}

CONF_GRAMS = "grams_per_portion"
CONF_PERSISTENT = "persistent_connection"
CONF_POLL_INTERVAL = "poll_interval"
CONF_AUTO_SYNC_TIME = "auto_sync_time"

DEFAULT_GRAMS = 5.0
DEFAULT_PERSISTENT = True
DEFAULT_POLL_INTERVAL = 30   # same cadence as the official app
DEFAULT_AUTO_SYNC_TIME = True

EVENT_FED = f"{DOMAIN}_fed"   # fired whenever the device counter goes up
