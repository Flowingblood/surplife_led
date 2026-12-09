"""Keyframe animations from the editor, stored per strip."""

from __future__ import annotations

from collections.abc import Sequence
import re
from typing import Any, TypedDict
from uuid import uuid4

from homeassistant.components.light import EFFECT_OFF
from homeassistant.core import HomeAssistant
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.storage import Store
from homeassistant.util.hass_dict import HassKey

from . import protocol
from .const import DOMAIN, STATIC_COLOR_SPEED

STORAGE_KEY = f"{DOMAIN}.animations"
STORAGE_VERSION = 1
MAX_NAME_LENGTH = 50
OFF_COLOR = "#000000"
CURRENT_COLOR = "current"
CHRISTMAS_LIGHTS_ID = "default-classic-christmas-lights"
CHRISTMAS_LIGHTS_NAME = "Classic Christmas Lights"
CHRISTMAS_LIGHTS_SEGMENT_COUNT = 50
CHRISTMAS_LIGHTS_COLORS = ("#ff0000", "#00ff00", "#0000ff", "#ffff00")
FADE_OUT_ID = "default-fade-out-right-to-left"
FADE_OUT_NAME = "Fade-Out Rechts nach Links"
FADE_OUT_SEGMENT_COUNT = 50
FADE_OUT_BLACK_KEYFRAMES = 3
FADE_OUT_SPEED = 100
_LEGACY_FADE_OUT_SEGMENTS_PER_KEYFRAME = (2, 5)
_LEGACY_FADE_OUT_TRAILING_BLACK_KEYFRAMES = 6

_COLOR = re.compile(r"#[0-9a-f]{6}")


class Animation(TypedDict):
    """An animation as stored and sent to the editor."""

    id: str
    name: str
    speed: int
    keyframes: list[list[str]]


class AnimationError(ValueError):
    """An animation from the editor is invalid."""

    def __init__(self, code: str, message: str) -> None:
        """Store an error code the editor can translate."""
        super().__init__(message)
        self.code = code


def signal_animations_updated(entry_id: str) -> str:
    """Dispatcher signal sent when the animations of a strip change."""
    return f"{DOMAIN}_{entry_id}_animations_updated"


def validate_keyframes(
    keyframes: Sequence[Sequence[str]], segment_count: int
) -> list[list[str]]:
    """Return the keyframes with lowercase colors, or raise AnimationError."""
    limit = protocol.max_keyframes(segment_count)
    if not keyframes:
        raise AnimationError("no_keyframes", "An animation needs at least one keyframe")
    if len(keyframes) > limit:
        raise AnimationError(
            "too_many_keyframes",
            f"The strip stores at most {limit} keyframes of {segment_count} segments",
        )
    normalized = []
    for number, colors in enumerate(keyframes, start=1):
        if len(colors) != segment_count:
            raise AnimationError(
                "wrong_segment_count",
                f"Keyframe {number} has {len(colors)} instead of {segment_count} segments",
            )
        frame = [color.lower() for color in colors]
        if not all(color == CURRENT_COLOR or _COLOR.fullmatch(color) for color in frame):
            raise AnimationError(
                "invalid_color", f"Keyframe {number} has a color that is not #rrggbb"
            )
        normalized.append(frame)
    return normalized


def fit_keyframes(
    keyframes: Sequence[Sequence[str]], segment_count: int
) -> list[list[str]]:
    """Cut keyframes to the segment count, or pad them with segments that are off."""
    return [
        [*colors[:segment_count], *[OFF_COLOR] * (segment_count - len(colors))]
        for colors in keyframes
    ]


def hex_to_rgb(color: str) -> protocol.Rgb:
    """RGB tuple of a #rrggbb color."""
    return int(color[1:3], 16), int(color[3:5], 16), int(color[5:7], 16)


def keyframes_to_hsv(
    keyframes: Sequence[Sequence[str]],
    segment_count: int,
    hs_color: tuple[float, float],
    brightness: float,
) -> list[list[bytes]]:
    """Resolve dynamic colors against the light color at playback time."""
    current_color = protocol.hs_to_hsv(*hs_color, brightness)
    return [
        [
            current_color
            if color == CURRENT_COLOR
            else protocol.rgb_to_hsv(hex_to_rgb(color), brightness)
            for color in colors
        ]
        for colors in fit_keyframes(keyframes, segment_count)
    ]


def fade_out_keyframes() -> list[list[str]]:
    """Fade the right half of the 50-segment strip, with a black loop tail."""
    midpoint = FADE_OUT_SEGMENT_COUNT // 2
    frames = [
        [CURRENT_COLOR] * FADE_OUT_SEGMENT_COUNT,
        [CURRENT_COLOR] * midpoint + [OFF_COLOR] * (FADE_OUT_SEGMENT_COUNT - midpoint),
    ]
    frames.extend(
        [[OFF_COLOR] * FADE_OUT_SEGMENT_COUNT for _ in range(FADE_OUT_BLACK_KEYFRAMES)]
    )
    return validate_keyframes(frames, FADE_OUT_SEGMENT_COUNT)


def _legacy_fade_out_animation(segments_per_keyframe: int) -> Animation:
    """Exact Fade-Out seeds shipped before 1.0.9, for safe upgrade migration."""
    frames = [[CURRENT_COLOR] * FADE_OUT_SEGMENT_COUNT]
    current = frames[0]
    for rightmost in range(FADE_OUT_SEGMENT_COUNT - 1, -1, -segments_per_keyframe):
        frame = current.copy()
        for segment in range(
            rightmost, max(-1, rightmost - segments_per_keyframe), -1
        ):
            frame[segment] = OFF_COLOR
        frames.append(frame)
        current = frame
    frames.extend(
        [
            [OFF_COLOR] * FADE_OUT_SEGMENT_COUNT
            for _ in range(_LEGACY_FADE_OUT_TRAILING_BLACK_KEYFRAMES)
        ]
    )
    return Animation(
        id=FADE_OUT_ID,
        name=FADE_OUT_NAME,
        speed=FADE_OUT_SPEED,
        keyframes=validate_keyframes(frames, FADE_OUT_SEGMENT_COUNT),
    )


class AnimationStore:
    """Animations of all strips, persisted in the Home Assistant storage."""

    def __init__(self, hass: HomeAssistant) -> None:
        """Create the store; call async_load before use."""
        self._hass = hass
        self._store: Store[dict[str, Any]] = Store(hass, STORAGE_VERSION, STORAGE_KEY)
        self._entries: dict[str, dict[str, Animation]] = {}

    async def async_load(self) -> None:
        """Load the stored animations."""
        data = await self._store.async_load()
        self._entries = data["entries"] if data else {}

    def animations(self, entry_id: str) -> list[Animation]:
        """Animations of a strip, in the order they were created."""
        return list(self._entries.get(entry_id, {}).values())

    def get(self, entry_id: str, animation_id: str) -> Animation | None:
        """Animation by id."""
        return self._entries.get(entry_id, {}).get(animation_id)

    def find(self, entry_id: str, name: str) -> Animation | None:
        """Animation by name, ignoring case."""
        key = name.casefold()
        return next(
            (item for item in self.animations(entry_id) if item["name"].casefold() == key),
            None,
        )

    async def async_seed_classic_christmas_lights(self, entry_id: str) -> Animation:
        """Add the default Christmas effect without replacing existing animations."""
        if (existing := self.get(entry_id, CHRISTMAS_LIGHTS_ID)) is not None:
            return existing
        if (existing := self.find(entry_id, CHRISTMAS_LIGHTS_NAME)) is not None:
            return existing

        keyframe = [
            CHRISTMAS_LIGHTS_COLORS[index % len(CHRISTMAS_LIGHTS_COLORS)]
            for index in range(CHRISTMAS_LIGHTS_SEGMENT_COUNT)
        ]
        animation = Animation(
            id=CHRISTMAS_LIGHTS_ID,
            name=CHRISTMAS_LIGHTS_NAME,
            speed=STATIC_COLOR_SPEED,
            keyframes=validate_keyframes([keyframe], CHRISTMAS_LIGHTS_SEGMENT_COUNT),
        )
        self._entries.setdefault(entry_id, {})[animation["id"]] = animation
        await self._async_write(entry_id)
        return animation

    async def async_seed_fade_out(self, entry_id: str) -> Animation:
        """Add or safely upgrade the built-in fade effect."""
        existing = self.get(entry_id, FADE_OUT_ID)
        if existing is not None:
            if any(
                existing == _legacy_fade_out_animation(step)
                for step in _LEGACY_FADE_OUT_SEGMENTS_PER_KEYFRAME
            ):
                animation = Animation(
                    id=FADE_OUT_ID,
                    name=FADE_OUT_NAME,
                    speed=FADE_OUT_SPEED,
                    keyframes=fade_out_keyframes(),
                )
                self._entries[entry_id][FADE_OUT_ID] = animation
                await self._async_write(entry_id)
                return animation
            return existing
        if (existing := self.find(entry_id, FADE_OUT_NAME)) is not None:
            return existing

        animation = Animation(
            id=FADE_OUT_ID,
            name=FADE_OUT_NAME,
            speed=FADE_OUT_SPEED,
            keyframes=fade_out_keyframes(),
        )
        self._entries.setdefault(entry_id, {})[animation["id"]] = animation
        await self._async_write(entry_id)
        return animation

    async def async_save(
        self,
        entry_id: str,
        *,
        animation_id: str | None,
        name: str,
        speed: int,
        keyframes: Sequence[Sequence[str]],
        segment_count: int,
    ) -> Animation:
        """Create an animation, or replace it when animation_id is given."""
        animations = self._entries.setdefault(entry_id, {})
        if animation_id is not None and animation_id not in animations:
            raise AnimationError("not_found", "The animation does not exist")
        name = name.strip()
        # The light uses "off" as the effect for a solid color.
        if not name or len(name) > MAX_NAME_LENGTH or name.casefold() == EFFECT_OFF:
            raise AnimationError(
                "invalid_name",
                f"The name must have 1 to {MAX_NAME_LENGTH} characters and not be '{EFFECT_OFF}'",
            )
        existing = self.find(entry_id, name)
        if existing is not None and existing["id"] != animation_id:
            raise AnimationError("duplicate_name", f"There is already an animation named {name}")

        animation = Animation(
            id=animation_id or uuid4().hex,
            name=name,
            speed=speed,
            keyframes=validate_keyframes(keyframes, segment_count),
        )
        animations[animation["id"]] = animation
        await self._async_write(entry_id)
        return animation

    async def async_delete(self, entry_id: str, animation_id: str) -> None:
        """Delete an animation."""
        if self._entries.get(entry_id, {}).pop(animation_id, None) is None:
            raise AnimationError("not_found", "The animation does not exist")
        await self._async_write(entry_id)

    async def async_remove_entry(self, entry_id: str) -> None:
        """Delete all animations of a strip."""
        if self._entries.pop(entry_id, None) is not None:
            await self._store.async_save({"entries": self._entries})

    async def _async_write(self, entry_id: str) -> None:
        await self._store.async_save({"entries": self._entries})
        async_dispatcher_send(self._hass, signal_animations_updated(entry_id))


DATA_STORE: HassKey[AnimationStore] = HassKey(f"{DOMAIN}_animations")
