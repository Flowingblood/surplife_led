"""Runtime data of the Surplife LED integration."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from homeassistant.config_entries import ConfigEntry

from .animations import AnimationStore
from .device import SurplifeDevice

type PreviewHandler = Callable[[list[list[str]], int], Awaitable[None]]


@dataclass
class SurplifeData:
    """Objects the light and the editor of one strip share."""

    device: SurplifeDevice
    store: AnimationStore
    segment_count: int
    preview: PreviewHandler | None = None


type SurplifeConfigEntry = ConfigEntry[SurplifeData]
