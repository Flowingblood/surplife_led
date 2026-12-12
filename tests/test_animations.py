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

    async def test_christmas_stars_fit_and_encode_for_supported_strip_lengths(self) -> None:
        for segment_count in (1, 20, 50, 100, 233, 500):
            with self.subTest(segment_count=segment_count):
                animation = await self.animation_store.async_seed_gentle_christmas_stars(
                    str(segment_count), segment_count
                )
                frames = animation["keyframes"]
                self.assertEqual(animation["speed"], 1)
                self.assertEqual(len(frames), animations.protocol.max_keyframes(segment_count))
                self.assertTrue(all(len(frame) == segment_count for frame in frames))
                self.assertEqual(animations.validate_keyframes(frames, segment_count), frames)
                encoded = animations.protocol.encode_animation(
                    animations.keyframes_to_hsv(frames, segment_count, (0, 0), 1.0),
                    animation["speed"],
                )
                self.assertLessEqual(len(encoded), animations.protocol.MAX_FILE_SIZE)
                self.assertEqual(
                    len(encoded),
                    animations.protocol.HEADER_SIZE
                    + len(frames) * animations.protocol.keyframe_size(segment_count),
                )
                chunks = animations.protocol.build_upload_messages(encoded)
                self.assertEqual(
                    len(chunks),
                    1 + (len(encoded) + animations.protocol.CHUNK_SIZE - 1)
                    // animations.protocol.CHUNK_SIZE + 2,
                )
                background = "#503318"
                for frame in frames:
                    self.assertTrue(all(color != animations.OFF_COLOR for color in frame))
                    stars = [index for index, color in enumerate(frame) if color != background]
                    self.assertTrue(all(b - a >= 5 for a, b in zip(stars, stars[1:])))
                hsv_frames = animations.keyframes_to_hsv(frames, segment_count, (0, 0), 0.1)
                self.assertTrue(all(color[2] > 0 for frame in hsv_frames for color in frame))

    def test_fifty_segment_limit_uses_full_file_but_not_one_more_keyframe(self) -> None:
        self.assertEqual(animations.protocol.max_keyframes(50), 32)
        largest = animations.protocol.encode_animation([[bytes(3)] * 50] * 32, speed=1)
        self.assertEqual(len(largest), 8045)
        with self.assertRaises(animations.protocol.AnimationTooLargeError):
            animations.protocol.encode_animation([[bytes(3)] * 50] * 33, speed=1)

    async def test_christmas_stars_fade_to_white_over_constant_background(self) -> None:
        animation = await self.animation_store.async_seed_gentle_christmas_stars("entry", 50)
        frames = animation["keyframes"]
        background = "#503318"
        positions = [
            index for index in range(50)
            if any(frame[index] != background for frame in frames)
        ]
        self.assertEqual(positions, list(range(2, 50, 5)))
        self.assertEqual(len(frames), 32)
        self.assertTrue(
            all(9 <= sum(color != background for color in frame) <= 10 for frame in frames)
        )
        for index in range(50):
            reds = [animations.hex_to_rgb(frame[index])[0] for frame in frames]
            if index not in positions:
                self.assertEqual(reds, [80] * len(frames))
                continue
            self.assertIn("#ffffff", [frame[index] for frame in frames])
            self.assertLessEqual(
                max(abs(a - b) for a, b in zip(reds, reds[1:] + reds[:1])), 22
            )
        self.assertEqual(frames[0][2], background)
        self.assertEqual(frames[16][2], "#ffffff")
        self.assertEqual(frames[31][2], "#5b4026")
        self.assertNotEqual(
            [frame[2] for frame in frames], [frame[7] for frame in frames]
        )

    async def test_encoded_star_transitions_keep_the_background(self) -> None:
        for segment_count in (1, 2, 20, 50, 100, 233, 500):
            animation = await self.animation_store.async_seed_gentle_christmas_stars(
                f"encoded-{segment_count}", segment_count
            )
            for brightness in (0.1, 1.0):
                with self.subTest(segment_count=segment_count, brightness=brightness):
                    colors = animations.keyframes_to_hsv(
                        animation["keyframes"], segment_count, (0, 0), brightness
                    )
                    data = animations.protocol.encode_animation(colors, animation["speed"])
                    self.assertEqual(data[10], len(colors))
                    self.assertEqual(data[11], 1)
                    size = animations.protocol.keyframe_size(segment_count)
                    frames = []
                    for index in range(data[10]):
                        offset = animations.protocol.HEADER_SIZE + index * size
                        self.assertEqual(data[offset], index + 1)
                        frames.append([
                            data[offset + 1 + segment * 5 : offset + 4 + segment * 5]
                            for segment in range(segment_count)
                        ])
                    background = animations.protocol.rgb_to_hsv((80, 51, 24), brightness)
                    self.assertGreater(background[2], 0)
                    expected_white = bytes((0, 0, round(brightness * 100)))
                    self.assertTrue(any(expected_white in frame for frame in frames))
                    for left, right in zip(frames, frames[1:] + frames[:1]):
                        active = [
                            index for index, (a, b) in enumerate(zip(left, right))
                            if a != background or b != background
                        ]
                        self.assertTrue(all(b - a >= 5 for a, b in zip(active, active[1:])))
                        for index in active:
                            self.assertGreaterEqual(left[index][2], background[2])
                            self.assertGreaterEqual(right[index][2], background[2])
                            # A linear value blend is a model, not verified strip behavior.
                            for step in range(5):
                                value = (left[index][2] * (4 - step) + right[index][2] * step) / 4
                                self.assertGreaterEqual(value, background[2])

    async def test_migrates_exact_published_stars_and_retains_user_changes(self) -> None:
        published_colors = [
            "#000000", "#0c0804", "#181008", "#24180d",
            "#302011", "#3c2915", "#48311a", "#54391e",
            "#604122", "#54391e", "#48311a", "#3c2915",
            "#302011", "#24180d", "#181008", "#0c0804",
        ]
        published = {
            "id": animations.CHRISTMAS_STARS_ID,
            "name": animations.CHRISTMAS_STARS_NAME,
            "speed": 1,
            "keyframes": [[color] for color in published_colors],
        }
        customized = {**published, "speed": 42}
        self.animation_store._entries["old"] = {published["id"]: published}
        self.animation_store._entries["edited"] = {customized["id"]: customized}

        updated = await self.animation_store.async_seed_gentle_christmas_stars("old", 50)
        self.assertEqual(updated["id"], published["id"])
        self.assertEqual(len(updated["keyframes"][0]), 50)
        self.assertTrue(all("#000000" not in frame for frame in updated["keyframes"]))
        self.assertIs(
            await self.animation_store.async_seed_gentle_christmas_stars("edited", 50),
            customized,
        )
        self.assertIs(
            await self.animation_store.async_seed_gentle_christmas_stars("old", 50),
            updated,
        )
        self.store_factory.return_value.async_save.assert_awaited_once()

    async def test_migrates_unmodified_1_0_12_stars_without_replacing_edits(self) -> None:
        published_colors = [
            "#503318", "#5e3c1c", "#6c4520", "#7b4e25",
            "#895829", "#97612d", "#a66a32", "#b47336",
            "#c27c3a", "#b47336", "#a66a32", "#97612d",
            "#895829", "#7b4e25", "#6c4520", "#5e3c1c",
        ]
        published = {
            "id": animations.CHRISTMAS_STARS_ID,
            "name": animations.CHRISTMAS_STARS_NAME,
            "speed": 1,
            "keyframes": [[color] for color in published_colors],
        }
        customized = {**published, "name": "Meine Sterne"}
        self.animation_store._entries["old"] = {published["id"]: published}
        self.animation_store._entries["edited"] = {customized["id"]: customized}

        updated = await self.animation_store.async_seed_gentle_christmas_stars("old", 50)
        self.assertEqual(updated["id"], published["id"])
        self.assertTrue(any("#ffffff" in frame for frame in updated["keyframes"]))
        self.assertIs(
            await self.animation_store.async_seed_gentle_christmas_stars("edited", 50),
            customized,
        )
        self.assertIs(
            await self.animation_store.async_seed_gentle_christmas_stars("old", 50),
            updated,
        )
        self.store_factory.return_value.async_save.assert_awaited_once()

    async def test_resizes_only_unmodified_new_default(self) -> None:
        await self.animation_store.async_seed_gentle_christmas_stars("entry", 50)
        resized = await self.animation_store.async_seed_gentle_christmas_stars("entry", 500)
        self.assertEqual(len(resized["keyframes"]), 3)
        self.assertTrue(all(len(frame) == 500 for frame in resized["keyframes"]))
        self.assertTrue(all("#000000" not in frame for frame in resized["keyframes"]))
        self.assertEqual(self.store_factory.return_value.async_save.await_count, 2)

    async def test_christmas_stars_preserve_existing_edits_and_name_collision(self) -> None:
        animation = await self.animation_store.async_seed_gentle_christmas_stars("entry", 50)
        animation["name"] = "Eigene Sterne"
        animation["keyframes"][0][0] = "#abcdef"
        result = await self.animation_store.async_seed_gentle_christmas_stars("entry", 100)
        self.assertIs(result, animation)
        self.assertEqual(result["keyframes"][0][0], "#abcdef")
        self.store_factory.return_value.async_save.assert_awaited_once()

        existing = {
            "id": "user-stars",
            "name": animations.CHRISTMAS_STARS_NAME.upper(),
            "speed": 42,
            "keyframes": [["#abcdef"]],
        }
        self.animation_store._entries["other"] = {existing["id"]: existing}
        result = await self.animation_store.async_seed_gentle_christmas_stars("other", 50)
        self.assertIs(result, existing)
        self.assertEqual(self.animation_store.animations("other"), [existing])
        self.store_factory.return_value.async_save.assert_awaited_once()

    async def test_removes_only_exact_legacy_seeded_fade_outs(self) -> None:
        legacy_animations = animations._legacy_seeded_fade_out_animations()
        self.assertEqual(
            [len(animation["keyframes"]) for animation in legacy_animations],
            [32, 17, 5],
        )
        for index, animation in enumerate(legacy_animations):
            user_animation = {
                "id": f"user-animation-{index}",
                "name": "User effect",
                "speed": 42,
                "keyframes": [["#abcdef"]],
            }
            self.animation_store._entries[f"entry-{index}"] = {
                animation["id"]: animation,
                user_animation["id"]: user_animation,
            }

        customized_builtin = {
            **legacy_animations[0],
            "keyframes": [frame.copy() for frame in legacy_animations[0]["keyframes"]],
        }
        customized_builtin["keyframes"][0][0] = "#123456"
        self.animation_store._entries["customized-entry"] = {
            customized_builtin["id"]: customized_builtin
        }
        same_name_user_animation = {
            "id": "user-fade-out",
            "name": "Fade-Out Rechts nach Links",
            "speed": 50,
            "keyframes": [["#123456"]],
        }
        self.animation_store._entries["named-entry"] = {
            same_name_user_animation["id"]: same_name_user_animation
        }

        await self.animation_store.async_remove_legacy_seeded_fade_outs()

        for index in range(len(legacy_animations)):
            self.assertEqual(
                self.animation_store.animations(f"entry-{index}"),
                [
                    {
                        "id": f"user-animation-{index}",
                        "name": "User effect",
                        "speed": 42,
                        "keyframes": [["#abcdef"]],
                    }
                ],
            )
        self.assertIs(
            self.animation_store.get("customized-entry", customized_builtin["id"]),
            customized_builtin,
        )
        self.assertIs(
            self.animation_store.get("named-entry", same_name_user_animation["id"]),
            same_name_user_animation,
        )
        self.store_factory.return_value.async_save.assert_awaited_once_with(
            {"entries": self.animation_store._entries}
        )

    async def test_does_not_rewrite_storage_without_an_exact_legacy_fade_out(self) -> None:
        customized = animations._legacy_seeded_fade_out_animations()[0].copy()
        customized["keyframes"] = [
            frame.copy() for frame in customized["keyframes"]
        ]
        customized["keyframes"][0][0] = "#123456"
        self.animation_store._entries["entry"] = {
            customized["id"]: customized
        }

        await self.animation_store.async_remove_legacy_seeded_fade_outs()

        self.assertIs(
            self.animation_store.get("entry", customized["id"]), customized
        )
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
