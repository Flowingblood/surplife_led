"""Focused tests for the seeded animation, runnable without Home Assistant."""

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
        return importlib.import_module("custom_components.surplife_led.animations")


animations = _load_animations_module()


class AnimationSeedingTests(unittest.IsolatedAsyncioTestCase):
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


if __name__ == "__main__":
    unittest.main()
