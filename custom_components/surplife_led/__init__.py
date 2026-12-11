"""Surplife LED strips with keyframe animations."""

from __future__ import annotations

from homeassistant.components import bluetooth
from homeassistant.const import CONF_ADDRESS, EVENT_HOMEASSISTANT_STOP, Platform
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryNotReady
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.typing import ConfigType

from . import panel, websocket
from .animations import DATA_STORE, AnimationStore
from .const import CONF_SEGMENT_COUNT, DEFAULT_SEGMENT_COUNT, DOMAIN
from .device import SurplifeDevice
from .models import SurplifeConfigEntry, SurplifeData

PLATFORMS = [Platform.LIGHT]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Set up the animation storage and the editor."""
    store = AnimationStore(hass)
    await store.async_load()
    await store.async_remove_legacy_seeded_fade_outs()
    hass.data[DATA_STORE] = store
    websocket.async_register_commands(hass)
    await panel.async_register_panel(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: SurplifeConfigEntry) -> bool:
    """Set up a strip."""
    # The editor also works while the strip is out of range.
    await panel.async_register_panel(hass)
    store = hass.data[DATA_STORE]
    await store.async_seed_classic_christmas_lights(entry.entry_id)
    segment_count = int(entry.options.get(CONF_SEGMENT_COUNT, DEFAULT_SEGMENT_COUNT))
    await store.async_seed_gentle_christmas_stars(entry.entry_id, segment_count)

    address: str = entry.data[CONF_ADDRESS]
    ble_device = bluetooth.async_ble_device_from_address(hass, address, connectable=True)
    if ble_device is None:
        raise ConfigEntryNotReady(
            translation_domain=DOMAIN,
            translation_key="device_not_found",
            translation_placeholders={"address": address},
        )
    device = SurplifeDevice(ble_device)

    @callback
    def _async_update_ble_device(
        service_info: bluetooth.BluetoothServiceInfoBleak,
        change: bluetooth.BluetoothChange,
    ) -> None:
        device.set_ble_device(service_info.device)

    entry.async_on_unload(
        bluetooth.async_register_callback(
            hass,
            _async_update_ble_device,
            bluetooth.BluetoothCallbackMatcher(address=address, connectable=True),
            bluetooth.BluetoothScanningMode.PASSIVE,
        )
    )

    async def _async_stop(event: Event) -> None:
        await device.disconnect()

    entry.async_on_unload(hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, _async_stop))

    entry.runtime_data = SurplifeData(
        device=device,
        store=hass.data[DATA_STORE],
        segment_count=segment_count,
    )
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_update_listener))
    return True


async def _async_update_listener(hass: HomeAssistant, entry: SurplifeConfigEntry) -> None:
    """Apply a changed segment count."""
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: SurplifeConfigEntry) -> bool:
    """Unload a strip."""
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        await entry.runtime_data.device.disconnect()
    return unloaded


async def async_remove_entry(hass: HomeAssistant, entry: SurplifeConfigEntry) -> None:
    """Delete the animations of a removed strip."""
    if (store := hass.data.get(DATA_STORE)) is not None:
        await store.async_remove_entry(entry.entry_id)
    if not any(
        other.entry_id != entry.entry_id for other in hass.config_entries.async_entries(DOMAIN)
    ):
        panel.async_unregister_panel(hass)
