"""Config flow for Pet Piano."""
from __future__ import annotations

import voluptuous as vol

from homeassistant.components.bluetooth import (
    BluetoothServiceInfoBleak,
    async_discovered_service_info,
)
from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import callback

from .const import (
    CONF_AUTO_SYNC_TIME,
    CONF_GRAMS,
    CONF_PERSISTENT,
    CONF_POLL_INTERVAL,
    DEFAULT_AUTO_SYNC_TIME,
    DEFAULT_GRAMS,
    DEFAULT_PERSISTENT,
    DEFAULT_POLL_INTERVAL,
    DEVICE_NAME,
    DOMAIN,
    SERVICE_UUID,
)


class PetPianoOptionsFlow(OptionsFlow):
    async def async_step_init(self, user_input=None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(data=user_input)
        o = self.config_entry.options
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_GRAMS, default=o.get(CONF_GRAMS, DEFAULT_GRAMS)): vol.All(
                        vol.Coerce(float), vol.Range(min=0.1, max=500.0)
                    ),
                    vol.Required(
                        CONF_PERSISTENT, default=o.get(CONF_PERSISTENT, DEFAULT_PERSISTENT)
                    ): bool,
                    vol.Required(
                        CONF_POLL_INTERVAL, default=o.get(CONF_POLL_INTERVAL, DEFAULT_POLL_INTERVAL)
                    ): vol.All(vol.Coerce(int), vol.Range(min=10, max=600)),
                    vol.Required(
                        CONF_AUTO_SYNC_TIME, default=o.get(CONF_AUTO_SYNC_TIME, DEFAULT_AUTO_SYNC_TIME)
                    ): bool,
                }
            ),
        )


class PetPianoConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    def __init__(self) -> None:
        self._address: str | None = None

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> PetPianoOptionsFlow:
        return PetPianoOptionsFlow()

    async def async_step_bluetooth(self, discovery_info: BluetoothServiceInfoBleak) -> ConfigFlowResult:
        await self.async_set_unique_id(discovery_info.address)
        self._abort_if_unique_id_configured()
        self._address = discovery_info.address
        return await self.async_step_confirm()

    async def async_step_confirm(self, user_input=None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(
                title=f"Pet Piano ({self._address})", data={"address": self._address}
            )
        self._set_confirm_only()
        return self.async_show_form(
            step_id="confirm", description_placeholders={"address": self._address}
        )

    async def async_step_user(self, user_input=None) -> ConfigFlowResult:
        if user_input is not None:
            address = user_input["address"]
            await self.async_set_unique_id(address)
            self._abort_if_unique_id_configured()
            return self.async_create_entry(title=f"Pet Piano ({address})", data={"address": address})

        found = {
            info.address: info.name or DEVICE_NAME
            for info in async_discovered_service_info(self.hass, connectable=True)
            if SERVICE_UUID in info.service_uuids
            or (info.name and DEVICE_NAME.lower() in info.name.lower())
        }
        if not found:
            return self.async_abort(reason="no_devices_found")
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {vol.Required("address"): vol.In({a: f"{n} ({a})" for a, n in found.items()})}
            ),
        )
