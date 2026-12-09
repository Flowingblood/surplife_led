"""Light entity of a Surplife LED strip."""

from __future__ import annotations

from dataclasses import dataclass
import logging
from typing import TYPE_CHECKING, Any

from homeassistant.components import bluetooth
from homeassistant.components.light import (
    ATTR_BRIGHTNESS,
    ATTR_EFFECT,
    ATTR_HS_COLOR,
    EFFECT_OFF,
    ColorMode,
    LightEntity,
    LightEntityFeature,
)
from homeassistant.const import CONF_ADDRESS, STATE_OFF, STATE_ON
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.restore_state import ExtraStoredData, RestoreEntity

from . import protocol
from .animations import Animation, keyframes_to_hsv, signal_animations_updated
from .const import DOMAIN, STATIC_COLOR_SPEED
from .device import SurplifeError, UploadRejectedError
from .models import SurplifeConfigEntry
from .playback import async_upload_for_playback

if TYPE_CHECKING:
    from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

_LOGGER = logging.getLogger(__name__)

PARALLEL_UPDATES = 1


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SurplifeConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the light of a strip."""
    async_add_entities([SurplifeLight(entry)])


@dataclass
class SurplifeLightExtraData(ExtraStoredData):
    """Light settings that are kept while the light is off."""

    brightness: int
    hs_color: tuple[float, float]
    animation_id: str | None

    def as_dict(self) -> dict[str, Any]:
        """Return the settings as JSON."""
        return {
            "brightness": self.brightness,
            "hs_color": list(self.hs_color),
            "animation_id": self.animation_id,
        }


class SurplifeLight(LightEntity, RestoreEntity):
    """A Surplife LED strip with a solid color or a keyframe animation as effect."""

    _attr_has_entity_name = True
    _attr_name = None
    _attr_should_poll = False
    _attr_color_mode = ColorMode.HS
    _attr_supported_color_modes = {ColorMode.HS}
    _attr_supported_features = LightEntityFeature.EFFECT

    def __init__(self, entry: SurplifeConfigEntry) -> None:
        """Create the light of a strip."""
        self._entry = entry
        self._data = entry.runtime_data
        self._address: str = entry.data[CONF_ADDRESS]
        self._attr_unique_id = entry.unique_id or self._address
        self._attr_device_info = DeviceInfo(
            connections={(dr.CONNECTION_BLUETOOTH, self._address)},
            manufacturer="Surplife",
            model="LED strip with keyframe animations",
            name=entry.title,
        )
        self._attr_is_on = None
        self._attr_brightness = 255
        self._attr_hs_color = (0.0, 0.0)
        self._animation_id: str | None = None
        self._dark = False

    @property
    def effect_list(self) -> list[str]:
        """EFFECT_OFF for a solid color, followed by the animations of the strip."""
        return [
            EFFECT_OFF,
            *(animation["name"] for animation in self._data.store.animations(self._entry.entry_id)),
        ]

    @property
    def effect(self) -> str:
        """Name of the animation that plays."""
        if (animation := self._active_animation()) is not None:
            return animation["name"]
        return EFFECT_OFF

    @property
    def extra_restore_state_data(self) -> SurplifeLightExtraData:
        """Settings to restore after a restart."""
        return SurplifeLightExtraData(
            self._attr_brightness or 255,
            self._attr_hs_color or (0.0, 0.0),
            self._animation_id,
        )

    async def async_added_to_hass(self) -> None:
        """Restore the settings and follow the strip."""
        await super().async_added_to_hass()
        if (last_state := await self.async_get_last_state()) is not None and (
            last_state.state in (STATE_ON, STATE_OFF)
        ):
            self._attr_is_on = last_state.state == STATE_ON
            self._dark = not self._attr_is_on
        if (extra := await self.async_get_last_extra_data()) is not None:
            self._restore(extra.as_dict())

        self.async_on_remove(
            async_dispatcher_connect(
                self.hass,
                signal_animations_updated(self._entry.entry_id),
                self.async_write_ha_state,
            )
        )
        self.async_on_remove(self._data.device.register_state_callback(self._handle_state))
        self._data.preview = self.async_show_preview
        self.async_on_remove(self._remove_preview)
        self.async_on_remove(
            bluetooth.async_track_unavailable(
                self.hass, self._handle_unavailable, self._address, connectable=True
            )
        )
        self.async_on_remove(
            bluetooth.async_register_callback(
                self.hass,
                self._handle_advertisement,
                bluetooth.BluetoothCallbackMatcher(address=self._address, connectable=True),
                bluetooth.BluetoothScanningMode.PASSIVE,
            )
        )
        self._entry.async_create_background_task(
            self.hass, self._async_read_state(), f"{DOMAIN} read state {self._address}"
        )

    def _restore(self, data: dict[str, Any]) -> None:
        if isinstance(brightness := data.get("brightness"), int) and 0 < brightness <= 255:
            self._attr_brightness = brightness
        if isinstance(hs_color := data.get("hs_color"), list) and len(hs_color) == 2:
            self._attr_hs_color = (float(hs_color[0]), float(hs_color[1]))
        if isinstance(animation_id := data.get("animation_id"), str):
            self._animation_id = animation_id

    @callback
    def _remove_preview(self) -> None:
        self._data.preview = None

    @callback
    def _handle_state(self, state: protocol.DeviceState) -> None:
        if not state.is_on:
            self._dark = False
        elif self._dark:
            # The strip is powered but dark, which is how this light is off.
            return
        if state.is_on != self._attr_is_on:
            self._attr_is_on = state.is_on
            self.async_write_ha_state()

    @callback
    def _handle_unavailable(self, service_info: bluetooth.BluetoothServiceInfoBleak) -> None:
        self._attr_available = False
        self.async_write_ha_state()

    @callback
    def _handle_advertisement(
        self,
        service_info: bluetooth.BluetoothServiceInfoBleak,
        change: bluetooth.BluetoothChange,
    ) -> None:
        if not self._attr_available:
            self._attr_available = True
            self.async_write_ha_state()

    async def _async_read_state(self) -> None:
        try:
            await self._data.device.query_state()
        except SurplifeError as err:
            _LOGGER.debug("Could not read the state of %s: %s", self._address, err)

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Switch the strip on and always send its color or animation again."""
        brightness: int = kwargs.get(ATTR_BRIGHTNESS, self._attr_brightness or 255)
        hs_color: tuple[float, float] = kwargs.get(ATTR_HS_COLOR, self._attr_hs_color or (0.0, 0.0))
        animation = self._active_animation()
        if ATTR_HS_COLOR in kwargs:
            animation = None
        if (effect := kwargs.get(ATTR_EFFECT)) is not None:
            animation = self._animation_for_effect(effect)

        factor = brightness / 255
        if animation is None:
            color = protocol.hs_to_hsv(*hs_color, factor)
            file = self._encode([[color] * self._data.segment_count], STATIC_COLOR_SPEED)
        else:
            file = self._encode(
                self._colors(animation["keyframes"], factor, hs_color), animation["speed"]
            )

        # The power command lights the strip white before any color, so the strip stays powered
        # and only shows its color: that way a switched-on strip starts with the right color.
        await self._async_play(file)

        self._attr_brightness = brightness
        self._attr_hs_color = hs_color
        self._animation_id = animation["id"] if animation is not None else None
        self._dark = False
        self._attr_is_on = True
        self.async_write_ha_state()

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Switch the strip dark; it keeps its color or animation in Home Assistant."""
        state = self._data.device.state
        if state is None or state.is_on:
            await self._async_upload(
                self._encode([[bytes(3)] * self._data.segment_count], STATIC_COLOR_SPEED)
            )
            self._dark = True
        self._attr_is_on = False
        self.async_write_ha_state()

    async def async_show_preview(self, keyframes: list[list[str]], speed: int) -> None:
        """Play keyframes from the editor at the current brightness."""
        factor = (self._attr_brightness or 255) / 255
        file = self._encode(self._colors(keyframes, factor, self._attr_hs_color), speed)
        await self._async_play(file)
        self._animation_id = None
        self._dark = False
        self._attr_is_on = True
        self.async_write_ha_state()

    def _active_animation(self) -> Animation | None:
        if self._animation_id is None:
            return None
        return self._data.store.get(self._entry.entry_id, self._animation_id)

    def _animation_for_effect(self, effect: str) -> Animation | None:
        if effect == EFFECT_OFF:
            return None
        if (animation := self._data.store.find(self._entry.entry_id, effect)) is None:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="unknown_effect",
                translation_placeholders={"effect": effect},
            )
        return animation

    def _colors(
        self, keyframes: list[list[str]], factor: float, hs_color: tuple[float, float]
    ) -> list[list[bytes]]:
        return keyframes_to_hsv(keyframes, self._data.segment_count, hs_color, factor)

    def _encode(self, keyframes: list[list[bytes]], speed: int) -> bytes:
        try:
            return protocol.encode_animation(keyframes, speed)
        except protocol.AnimationTooLargeError as err:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="animation_too_large",
                translation_placeholders={
                    "count": str(len(keyframes)),
                    "limit": str(protocol.max_keyframes(self._data.segment_count)),
                },
            ) from err

    async def _async_play(self, file: bytes) -> None:
        async def _query_is_on() -> bool | None:
            try:
                return (await self._data.device.query_state()).is_on
            except SurplifeError:
                return None

        async def _set_power_on() -> None:
            await self._async_set_power(True)

        state = self._data.device.state
        await async_upload_for_playback(
            file,
            state_is_on=state.is_on if state is not None else None,
            query_is_on=_query_is_on,
            set_power_on=_set_power_on,
            upload=self._async_upload,
        )

    async def _async_upload(self, file: bytes) -> None:
        try:
            await self._data.device.upload_animation(file)
        except UploadRejectedError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="upload_rejected",
                translation_placeholders={"status": str(err.status)},
            ) from err
        except SurplifeError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="communication_failed",
                translation_placeholders={"error": str(err)},
            ) from err

    async def _async_set_power(self, on: bool) -> None:
        try:
            await self._data.device.set_power(on)
        except SurplifeError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="communication_failed",
                translation_placeholders={"error": str(err)},
            ) from err
