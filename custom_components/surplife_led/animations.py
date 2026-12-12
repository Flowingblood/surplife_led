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
from .const import DOMAIN, MAX_SEGMENT_COUNT, STATIC_COLOR_SPEED

STORAGE_KEY = f"{DOMAIN}.animations"
STORAGE_VERSION = 1
MAX_NAME_LENGTH = 50
OFF_COLOR = "#000000"
CURRENT_COLOR = "current"
CHRISTMAS_LIGHTS_ID = "default-classic-christmas-lights"
CHRISTMAS_LIGHTS_NAME = "Classic Christmas Lights"
CHRISTMAS_LIGHTS_SEGMENT_COUNT = 50
CHRISTMAS_LIGHTS_COLORS = ("#ff0000", "#00ff00", "#0000ff", "#ffff00")
CHRISTMAS_STARS_ID = "default-gentle-christmas-stars"
CHRISTMAS_STARS_NAME = "Sanfte Weihnachtssterne"
CHRISTMAS_STARS_SPEED = 1
_LEGACY_SEEDED_FADE_OUT_ID = "default-fade-out-right-to-left"
_LEGACY_SEEDED_FADE_OUT_NAME = "Fade-Out Rechts nach Links"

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


def _legacy_seeded_fade_out_animations() -> tuple[Animation, ...]:
    """Exact built-in Fade-Out records seeded by releases 1.0.7 through 1.0.9."""
    segment_count = 50
    speed = 100
    animations: list[Animation] = []

    for segments_per_keyframe in (2, 5):
        frames = [[CURRENT_COLOR] * segment_count]
        current = frames[0]
        for rightmost in range(segment_count - 1, -1, -segments_per_keyframe):
            frame = current.copy()
            for segment in range(
                rightmost, max(-1, rightmost - segments_per_keyframe), -1
            ):
                frame[segment] = OFF_COLOR
            frames.append(frame)
            current = frame
        frames.extend([[OFF_COLOR] * segment_count for _ in range(6)])
        animations.append(
            Animation(
                id=_LEGACY_SEEDED_FADE_OUT_ID,
                name=_LEGACY_SEEDED_FADE_OUT_NAME,
                speed=speed,
                keyframes=frames,
            )
        )

    animations.append(
        Animation(
            id=_LEGACY_SEEDED_FADE_OUT_ID,
            name=_LEGACY_SEEDED_FADE_OUT_NAME,
            speed=speed,
            keyframes=[
                [CURRENT_COLOR] * segment_count,
                [CURRENT_COLOR] * 25 + [OFF_COLOR] * 25,
                *[[OFF_COLOR] * segment_count for _ in range(3)],
            ],
        )
    )
    return tuple(animations)


def _legacy_christmas_stars(segment_count: int) -> Animation:
    """Reconstruct the exact default shipped in 1.0.11."""
    frame_count = min(16, protocol.max_keyframes(segment_count))
    palette = ((96, 65, 34), (96, 80, 57))
    frames = []
    for frame_index in range(frame_count):
        frame = []
        for segment in range(segment_count):
            if segment % 5:
                frame.append(OFF_COLOR)
                continue
            star = segment // 5
            phase = (frame_index + star * (frame_count // 3)) % frame_count
            level = min(phase, frame_count - phase) / (frame_count // 2)
            rgb = palette[star % len(palette)]
            frame.append("#" + "".join(f"{round(channel * level):02x}" for channel in rgb))
        frames.append(frame)
    return Animation(
        id=CHRISTMAS_STARS_ID,
        name=CHRISTMAS_STARS_NAME,
        speed=1,
        keyframes=frames,
    )


def _legacy_warm_christmas_stars(segment_count: int) -> Animation:
    """Reconstruct the exact default shipped in 1.0.12."""
    limit = min(16, protocol.max_keyframes(segment_count))
    star_count = 2 if segment_count > 1 and limit >= 8 else 1
    frames_per_star = limit // star_count
    base = (80, 51, 24)
    peak = (194, 124, 58)
    base_color = "#" + "".join(f"{channel:02x}" for channel in base)
    positions = (
        [segment_count // 3, 2 * segment_count // 3]
        if star_count == 2
        else [segment_count // 2]
    )
    frames = []
    for position in positions:
        for phase in range(frames_per_star):
            level = min(phase, frames_per_star - phase) / (frames_per_star // 2)
            rgb = (
                round(start + (end - start) * level)
                for start, end in zip(base, peak)
            )
            frame = [base_color] * segment_count
            frame[position] = "#" + "".join(f"{channel:02x}" for channel in rgb)
            frames.append(frame)
    return Animation(
        id=CHRISTMAS_STARS_ID,
        name=CHRISTMAS_STARS_NAME,
        speed=1,
        keyframes=validate_keyframes(frames, segment_count),
    )


def _legacy_white_christmas_stars(segment_count: int) -> Animation:
    """Reconstruct the 16-keyframe default shipped in version 1.0.13."""
    frame_count = min(16, protocol.max_keyframes(segment_count))
    base = (80, 51, 24)
    base_color = "#" + "".join(f"{channel:02x}" for channel in base)
    first_star = 2 if segment_count >= 3 else 0
    positions = range(first_star, segment_count, 5)
    frames = []
    for frame_index in range(frame_count):
        frame = [base_color] * segment_count
        for star, position in enumerate(positions):
            phase = (frame_index + (star % 4) * frame_count // 4) % frame_count
            level = min(phase, frame_count - phase) / (frame_count // 2)
            rgb = (round(channel + (255 - channel) * level) for channel in base)
            frame[position] = "#" + "".join(f"{channel:02x}" for channel in rgb)
        frames.append(frame)
    return Animation(
        id=CHRISTMAS_STARS_ID,
        name=CHRISTMAS_STARS_NAME,
        speed=CHRISTMAS_STARS_SPEED,
        keyframes=validate_keyframes(frames, segment_count),
    )


def _gentle_christmas_stars(segment_count: int) -> Animation:
    """Use every supported keyframe to smoothly brighten spaced stars to white."""
    frame_count = protocol.max_keyframes(segment_count)
    base = (80, 51, 24)
    base_color = "#" + "".join(f"{channel:02x}" for channel in base)
    first_star = 2 if segment_count >= 3 else 0
    positions = range(first_star, segment_count, 5)
    star_count = len(positions)
    frames = []
    for frame_index in range(frame_count):
        frame = [base_color] * segment_count
        for star, position in enumerate(positions):
            phase = (frame_index + star * frame_count // star_count) % frame_count
            level = min(phase, frame_count - phase) / (frame_count // 2)
            rgb = (round(channel + (255 - channel) * level) for channel in base)
            frame[position] = "#" + "".join(f"{channel:02x}" for channel in rgb)
        frames.append(frame)
    return Animation(
        id=CHRISTMAS_STARS_ID,
        name=CHRISTMAS_STARS_NAME,
        speed=CHRISTMAS_STARS_SPEED,
        keyframes=validate_keyframes(frames, segment_count),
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

    async def async_seed_gentle_christmas_stars(
        self, entry_id: str, segment_count: int
    ) -> Animation:
        """Seed or upgrade the unmodified default, preserving user edits."""
        if (existing := self.get(entry_id, CHRISTMAS_STARS_ID)) is not None:
            frames = existing["keyframes"]
            old_count = len(frames[0]) if frames else 0
            if not 1 <= old_count <= MAX_SEGMENT_COUNT:
                return existing
            if (
                existing != _legacy_christmas_stars(old_count)
                and existing != _legacy_warm_christmas_stars(old_count)
                and existing != _legacy_white_christmas_stars(old_count)
                and (
                    old_count == segment_count
                    or existing != _gentle_christmas_stars(old_count)
                )
            ):
                return existing
        elif (existing := self.find(entry_id, CHRISTMAS_STARS_NAME)) is not None:
            return existing

        animation = _gentle_christmas_stars(segment_count)
        self._entries.setdefault(entry_id, {})[animation["id"]] = animation
        await self._async_write(entry_id)
        return animation

    async def async_remove_legacy_seeded_fade_outs(self) -> None:
        """Remove only exact built-in Fade-Out records from storage."""
        legacy_animations = _legacy_seeded_fade_out_animations()
        changed = False
        for entry_animations in self._entries.values():
            animation = entry_animations.get(_LEGACY_SEEDED_FADE_OUT_ID)
            if animation is not None and animation in legacy_animations:
                del entry_animations[_LEGACY_SEEDED_FADE_OUT_ID]
                changed = True
        if changed:
            await self._store.async_save({"entries": self._entries})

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
