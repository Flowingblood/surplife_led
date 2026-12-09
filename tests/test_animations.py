"""Focused animation storage and playback tests, runnable without Home Assistant."""

from __future__ import annotations

import importlib
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import AsyncMock, patch


def _load_animations_module():
    """Load animations.py with the small Home Assistant surface it imports."""
    root = Path(__file__).resolve().parents[1]
    package_path = root / "custom_components" / "surplife_led"

    custom_components = types.ModuleType("custom_components")
    custom_components.__path__ = [str(root / "custom_components")]
    integration = types.ModuleType("custom_components.surplife_led")
    integration.__path__ = [str(package_path)]

    homeassistant = types.ModuleType("homeassistant")
    homeassistant.__path__ = []
    components = types.ModuleType("homeassistant.components")
    components.__path__ = []
    light = types.ModuleType("homeassistant.components.light")
    light.EFFECT_OFF = "off"
    core = types.ModuleType("homeassistant.core")
    core.HomeAssistant = object
    helpers = types.ModuleType("homeassistant.helpers")
    helpers.__path__ = []
    dispatcher = types.ModuleType("homeassistant.helpers.dispatcher")
    dispatcher.async_dispatcher_send = lambda *args: None
    storage = types.ModuleType("homeassistant.helpers.storage")
    storage.Store = object
    hass_dict = types.ModuleType("homeassistant.util.hass_dict")
    hass_dict.HassKey = lambda value: value
    util = types.ModuleType("homeassistant.util")
    util.__path__ = []

    stubs = {
        "custom_components": custom_components,
        "custom_components.surplife_led": integration,
        "homeassistant": homeassistant,
        "homeassistant.components": components,
        "homeassistant.components.light": light,
        "homeassistant.core": core,
        "homeassistant.helpers": helpers,
        "homeassistant.helpers.dispatcher": dispatcher,
        "homeassistant.helpers.storage": storage,
        "homeassistant.util": util,
        "homeassistant.util.hass_dict": hass_dict,
    }
    with patch.dict(sys.modules, stubs):
        return (
            importlib.import_module("custom_components.surplife_led.animations"),
            importlib.import_module("custom_components.surplife_led.playback"),
        )


animations, playback = _load_animations_module()


class AnimationTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.store_patch = patch.object(animations, "Store")
        self.store_factory = self.store_patch.start()
        self.addCleanup(self.store_patch.stop)
        persisted_store = self.store_factory.return_value
        persisted_store.async_save = AsyncMock()
        self.animation_store = animations.AnimationStore(object())

    async def test_seeds_one_static_50_segment_christmas_animation_once(self) -> None:
        animation = await self.animation_store.async_seed_classic_christmas_lights("entry")
        repeated = await self.animation_store.async_seed_classic_christmas_lights("entry")

        self.assertIs(repeated, animation)
        self.assertEqual(animation["name"], "Classic Christmas Lights")
        self.assertEqual(len(animation["keyframes"]), 1)
        self.assertEqual(
            animation["keyframes"][0],
            [
                ("#ff0000", "#00ff00", "#0000ff", "#ffff00")[index % 4]
                for index in range(50)
            ],
        )
        self.assertEqual(len(self.animation_store.animations("entry")), 1)
        self.store_factory.return_value.async_save.assert_awaited_once()

    async def test_preserves_an_existing_animation_with_the_seed_name(self) -> None:
        existing = {
            "id": "user-animation",
            "name": "classic christmas lights",
            "speed": 42,
            "keyframes": [["#abcdef"]],
        }
        self.animation_store._entries["entry"] = {existing["id"]: existing}

        result = await self.animation_store.async_seed_classic_christmas_lights("entry")

        self.assertIs(result, existing)
        self.assertEqual(self.animation_store.animations("entry"), [existing])
        self.store_factory.return_value.async_save.assert_not_awaited()

    async def test_does_not_duplicate_a_renamed_seeded_animation(self) -> None:
        animation = await self.animation_store.async_seed_classic_christmas_lights("entry")
        animation["name"] = "My Christmas Colors"

        result = await self.animation_store.async_seed_classic_christmas_lights("entry")

        self.assertIs(result, animation)
        self.assertEqual(self.animation_store.animations("entry"), [animation])
        self.store_factory.return_value.async_save.assert_awaited_once()

    async def test_seeds_right_to_left_fade_with_black_loop_tail(self) -> None:
        animation = await self.animation_store.async_seed_fade_out("entry")
        repeated = await self.animation_store.async_seed_fade_out("entry")

        self.assertIs(repeated, animation)
        self.assertEqual(animation["name"], "Fade-Out Rechts nach Links")
        self.assertEqual(animation["speed"], 100)
        self.assertEqual(len(animation["keyframes"]), 5)
        self.assertEqual(
            animation["keyframes"][0],
            ["current"] * animations.FADE_OUT_SEGMENT_COUNT,
        )
        self.assertEqual(
            animation["keyframes"][1],
            ["current"] * 25 + [animations.OFF_COLOR] * 25,
        )
        self.assertTrue(
            all(
                frame == [animations.OFF_COLOR] * 50
                for frame in animation["keyframes"][-3:]
            )
        )
        self.assertLessEqual(
            len(animation["keyframes"]),
            animations.protocol.max_keyframes(50),
        )
        device_keyframes = animations.keyframes_to_hsv(
            animation["keyframes"], 50, (240, 100), 1.0
        )
        file = animations.protocol.encode_animation(device_keyframes, animation["speed"])
        upload_chunks = [
            message
            for message in animations.protocol.build_upload_messages(file)
            if message[:2] == animations.protocol.UPLOAD_CHUNK
        ]
        self.assertEqual(len(file), 1268)
        self.assertEqual(len(upload_chunks), 5)
        full_file_size = animations.protocol.HEADER_SIZE + (
            animations.protocol.max_keyframes(50)
            * animations.protocol.keyframe_size(50)
        )
        full_upload_chunks = (
            full_file_size + animations.protocol.CHUNK_SIZE - 1
        ) // animations.protocol.CHUNK_SIZE
        self.assertEqual(full_upload_chunks, 32)
        self.assertLess(len(upload_chunks), full_upload_chunks)
        self.assertEqual(len(self.animation_store.animations("entry")), 1)
        self.store_factory.return_value.async_save.assert_awaited_once()

    async def test_migrates_exact_legacy_fade_without_overwriting_custom_edits(self) -> None:
        for segments_per_keyframe in (2, 5):
            with self.subTest(segments_per_keyframe=segments_per_keyframe):
                old_animation = animations._legacy_fade_out_animation(
                    segments_per_keyframe
                )
                self.animation_store._entries["entry"] = {
                    old_animation["id"]: old_animation
                }

                migrated = await self.animation_store.async_seed_fade_out("entry")

                self.assertEqual(migrated["keyframes"], animations.fade_out_keyframes())
                self.assertEqual(len(migrated["keyframes"]), 5)
                self.store_factory.return_value.async_save.assert_awaited_once()
                self.store_factory.return_value.async_save.reset_mock()
                self.animation_store._entries.clear()

        customized = animations._legacy_fade_out_animation(5)
        customized["keyframes"][0][0] = "#123456"
        self.animation_store._entries["entry"] = {customized["id"]: customized}

        result = await self.animation_store.async_seed_fade_out("entry")

        self.assertIs(result, customized)
        self.assertEqual(result["keyframes"][0][0], "#123456")
        self.store_factory.return_value.async_save.assert_not_awaited()

    async def test_cold_start_queries_then_powers_on_and_uploads_once(self) -> None:
        events = []

        async def query_is_on() -> bool:
            events.append("query")
            return False

        async def set_power_on() -> None:
            events.append("power")

        async def upload(animation: bytes) -> None:
            events.append(("upload", animation))

        await playback.async_upload_for_playback(
            b"fade",
            state_is_on=None,
            query_is_on=query_is_on,
            set_power_on=set_power_on,
            upload=upload,
        )

        self.assertEqual(events, ["query", "power", ("upload", b"fade")])

    async def test_known_off_state_powers_on_before_single_upload(self) -> None:
        events = []

        async def query_is_on() -> bool:
            events.append("query")
            return False

        async def set_power_on() -> None:
            events.append("power")

        async def upload(animation: bytes) -> None:
            events.append(("upload", animation))

        await playback.async_upload_for_playback(
            b"fade",
            state_is_on=False,
            query_is_on=query_is_on,
            set_power_on=set_power_on,
            upload=upload,
        )

        self.assertEqual(events, ["power", ("upload", b"fade")])

    async def test_preserves_an_existing_animation_named_fade_out(self) -> None:
        existing = {
            "id": "user-fade",
            "name": "fade-out rechts nach links",
            "speed": 42,
            "keyframes": [["#abcdef"]],
        }
        self.animation_store._entries["entry"] = {existing["id"]: existing}

        result = await self.animation_store.async_seed_fade_out("entry")

        self.assertIs(result, existing)
        self.assertEqual(self.animation_store.animations("entry"), [existing])
        self.store_factory.return_value.async_save.assert_not_awaited()

    async def test_does_not_duplicate_a_renamed_fade_out(self) -> None:
        animation = await self.animation_store.async_seed_fade_out("entry")
        animation["name"] = "My Fade"

        result = await self.animation_store.async_seed_fade_out("entry")

        self.assertIs(result, animation)
        self.assertEqual(self.animation_store.animations("entry"), [animation])
        self.store_factory.return_value.async_save.assert_awaited_once()

    async def test_saves_dynamic_color_segments(self) -> None:
        animation = await self.animation_store.async_save(
            "entry",
            animation_id=None,
            name="Dynamic",
            speed=50,
            keyframes=[["CURRENT", "#FF0000"]],
            segment_count=2,
        )

        self.assertEqual(animation["keyframes"], [["current", "#ff0000"]])
        self.store_factory.return_value.async_save.assert_awaited_once()

    def test_resolves_dynamic_color_at_playback_and_keeps_fixed_colors(self) -> None:
        keyframes = [["current", "#ff0000"]]
        first = animations.keyframes_to_hsv(keyframes, 2, (120, 100), 0.5)
        second = animations.keyframes_to_hsv(keyframes, 2, (240, 100), 0.5)

        self.assertEqual(first[0][0], animations.protocol.hs_to_hsv(120, 100, 0.5))
        self.assertEqual(second[0][0], animations.protocol.hs_to_hsv(240, 100, 0.5))
        self.assertNotEqual(first[0][0], second[0][0])
        self.assertEqual(first[0][1], animations.protocol.rgb_to_hsv((255, 0, 0), 0.5))
        self.assertEqual(second[0][1], first[0][1])

    async def test_saved_dynamic_color_uses_each_playback_color_without_baking_it(self) -> None:
        animation = await self.animation_store.async_save(
            "entry",
            animation_id=None,
            name="Dynamic",
            speed=50,
            keyframes=[["current", "#ff0000"]],
            segment_count=2,
        )

        blue_playback = animations.keyframes_to_hsv(
            animation["keyframes"], 2, (240, 100), 1.0
        )
        green_playback = animations.keyframes_to_hsv(
            animation["keyframes"], 2, (120, 100), 1.0
        )

        stored = self.animation_store.get("entry", animation["id"])
        self.assertIsNotNone(stored)
        self.assertEqual(stored["keyframes"][0][0], "current")
        self.assertEqual(blue_playback[0][0], animations.protocol.hs_to_hsv(240, 100))
        self.assertEqual(green_playback[0][0], animations.protocol.hs_to_hsv(120, 100))
        self.assertNotEqual(blue_playback[0][0], green_playback[0][0])
        self.assertEqual(blue_playback[0][1], green_playback[0][1])


if __name__ == "__main__":
    unittest.main()
