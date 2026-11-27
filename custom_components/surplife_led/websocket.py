"""WebSocket commands of the keyframe editor."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.components import websocket_api
from homeassistant.components.light import DOMAIN as LIGHT_DOMAIN
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import CONF_ADDRESS
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er

from ... import protocol
from .animations import DATA_STORE, AnimationError, validate_keyframes
from .const import CONF_SEGMENT_COUNT, DEFAULT_SEGMENT_COUNT, DOMAIN
from .models import SurplifeConfigEntry

ERR_NOT_LOADED = "not_loaded"

_SPEED = vol.All(vol.Coerce(int), vol.Range(min=1, max=100))
_KEYFRAMES = [[str]]


@callback
def async_register_commands(hass: HomeAssistant) -> None:
    """Register the commands of the editor."""
    websocket_api.async_register_command(hass, ws_devices)
    websocket_api.async_register_command(hass, ws_animations)
    websocket_api.async_register_command(hass, ws_save_animation)
    websocket_api.async_register_command(hass, ws_delete_animation)
    websocket_api.async_register_command(hass, ws_preview)


def _segment_count(entry: SurplifeConfigEntry) -> int:
    return int(entry.options.get(CONF_SEGMENT_COUNT, DEFAULT_SEGMENT_COUNT))


@callback
def _get_entry(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> SurplifeConfigEntry | None:
    entry = hass.config_entries.async_get_entry(msg["entry_id"])
    if entry is None or entry.domain != DOMAIN:
        connection.send_error(msg["id"], websocket_api.ERR_NOT_FOUND, "Unknown strip")
        return None
    return entry


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/devices"})
@websocket_api.require_admin
@callback
def ws_devices(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """List the strips with their segment count and light entity."""
    registry = er.async_get(hass)
    devices = []
    for entry in hass.config_entries.async_entries(DOMAIN):
        segment_count = _segment_count(entry)
        devices.append(
            {
                "entry_id": entry.entry_id,
                "title": entry.title,
                "address": entry.data[CONF_ADDRESS],
                "segment_count": segment_count,
                "max_keyframes": protocol.max_keyframes(segment_count),
                "entity_id": registry.async_get_entity_id(
                    LIGHT_DOMAIN, DOMAIN, entry.unique_id or entry.data[CONF_ADDRESS]
                ),
                "loaded": entry.state is ConfigEntryState.LOADED,
            }
        )
    connection.send_result(msg["id"], {"devices": devices})


@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/animations", vol.Required("entry_id"): str}
)
@websocket_api.require_admin
@callback
def ws_animations(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """List the animations of a strip."""
    if (entry := _get_entry(hass, connection, msg)) is None:
        return
    connection.send_result(
        msg["id"], {"animations": hass.data[DATA_STORE].animations(entry.entry_id)}
    )


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/save_animation",
        vol.Required("entry_id"): str,
        vol.Optional("animation_id"): vol.Any(str, None),
        vol.Required("name"): str,
        vol.Required("speed"): _SPEED,
        vol.Required("keyframes"): _KEYFRAMES,
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_save_animation(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Create or update an animation."""
    if (entry := _get_entry(hass, connection, msg)) is None:
        return
    try:
        animation = await hass.data[DATA_STORE].async_save(
            entry.entry_id,
            animation_id=msg.get("animation_id"),
            name=msg["name"],
            speed=msg["speed"],
            keyframes=msg["keyframes"],
            segment_count=_segment_count(entry),
        )
    except AnimationError as err:
        connection.send_error(msg["id"], err.code, str(err))
        return
    connection.send_result(msg["id"], {"animation": animation})


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/delete_animation",
        vol.Required("entry_id"): str,
        vol.Required("animation_id"): str,
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_delete_animation(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Delete an animation."""
    if (entry := _get_entry(hass, connection, msg)) is None:
        return
    try:
        await hass.data[DATA_STORE].async_delete(entry.entry_id, msg["animation_id"])
    except AnimationError as err:
        connection.send_error(msg["id"], err.code, str(err))
        return
    connection.send_result(msg["id"])


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/preview",
        vol.Required("entry_id"): str,
        vol.Required("speed"): _SPEED,
        vol.Required("keyframes"): _KEYFRAMES,
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_preview(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Play keyframes from the editor on the strip without saving them."""
    if (entry := _get_entry(hass, connection, msg)) is None:
        return
    if entry.state is not ConfigEntryState.LOADED or entry.runtime_data.preview is None:
        connection.send_error(
            msg["id"], ERR_NOT_LOADED, "The strip is not connected to Home Assistant"
        )
        return
    try:
        keyframes = validate_keyframes(msg["keyframes"], entry.runtime_data.segment_count)
    except AnimationError as err:
        connection.send_error(msg["id"], err.code, str(err))
        return
    await entry.runtime_data.preview(keyframes, msg["speed"])
    connection.send_result(msg["id"])
