"""Config flow to add a Surplife LED strip by its MAC address."""

from __future__ import annotations

import re
from typing import Any

import voluptuous as vol

from homeassistant.components import bluetooth
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.const import CONF_ADDRESS
from homeassistant.core import callback
from homeassistant.helpers.selector import (
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
)

from .const import CONF_SEGMENT_COUNT, DEFAULT_SEGMENT_COUNT, DOMAIN, MAX_SEGMENT_COUNT

LOCAL_NAME_PREFIX = "IOTBT"

_SEGMENT_COUNT_SELECTOR = NumberSelector(
    NumberSelectorConfig(min=1, max=MAX_SEGMENT_COUNT, step=1, mode=NumberSelectorMode.BOX)
)


def normalize_address(value: str) -> str | None:
    """Return the MAC address as AA:BB:CC:DD:EE:FF, or None if it is invalid."""
    digits = re.sub(r"[\s:-]", "", value).upper()
    if not re.fullmatch(r"[0-9A-F]{12}", digits):
        return None
    return ":".join(digits[index : index + 2] for index in range(0, 12, 2))


class SurplifeConfigFlow(ConfigFlow, domain=DOMAIN):
    """Add a strip."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the MAC address and the number of segments."""
        errors: dict[str, str] = {}
        if user_input is not None:
            address = normalize_address(user_input[CONF_ADDRESS])
            if address is None:
                errors[CONF_ADDRESS] = "invalid_address"
            else:
                await self.async_set_unique_id(address)
                self._abort_if_unique_id_configured()
                if bluetooth.async_ble_device_from_address(
                    self.hass, address, connectable=True
                ) is None:
                    errors["base"] = "device_not_found"
                else:
                    service_info = bluetooth.async_last_service_info(
                        self.hass, address, connectable=True
                    )
                    name = service_info.name if service_info else ""
                    return self.async_create_entry(
                        title=name if name and name != address else f"Surplife {address}",
                        data={CONF_ADDRESS: address},
                        options={CONF_SEGMENT_COUNT: int(user_input[CONF_SEGMENT_COUNT])},
                    )

        configured = self._async_current_ids()
        discovered = [
            SelectOptionDict(value=info.address, label=f"{info.name} ({info.address})")
            for info in bluetooth.async_discovered_service_info(self.hass, connectable=True)
            if info.name.startswith(LOCAL_NAME_PREFIX) and info.address not in configured
        ]
        schema = vol.Schema(
            {
                vol.Required(CONF_ADDRESS): SelectSelector(
                    SelectSelectorConfig(
                        options=discovered,
                        custom_value=True,
                        mode=SelectSelectorMode.DROPDOWN,
                    )
                ),
                vol.Required(
                    CONF_SEGMENT_COUNT, default=DEFAULT_SEGMENT_COUNT
                ): _SEGMENT_COUNT_SELECTOR,
            }
        )
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(schema, user_input or {}),
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> SurplifeOptionsFlow:
        """Options of a strip."""
        return SurplifeOptionsFlow()


class SurplifeOptionsFlow(OptionsFlow):
    """Change the number of segments."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the number of segments."""
        if user_input is not None:
            return self.async_create_entry(
                data={CONF_SEGMENT_COUNT: int(user_input[CONF_SEGMENT_COUNT])}
            )
        schema = vol.Schema({vol.Required(CONF_SEGMENT_COUNT): _SEGMENT_COUNT_SELECTOR})
        return self.async_show_form(
            step_id="init",
            data_schema=self.add_suggested_values_to_schema(
                schema,
                {
                    CONF_SEGMENT_COUNT: self.config_entry.options.get(
                        CONF_SEGMENT_COUNT, DEFAULT_SEGMENT_COUNT
                    )
                },
            ),
        )
