"""Animation startup sequencing for the LED strip."""

from __future__ import annotations

from collections.abc import Awaitable, Callable


async def async_upload_for_playback(
    animation: bytes,
    *,
    state_is_on: bool | None,
    query_is_on: Callable[[], Awaitable[bool | None]],
    set_power_on: Callable[[], Awaitable[None]],
    upload: Callable[[bytes], Awaitable[None]],
) -> None:
    """Wake the strip before uploading, so the animation is transferred only once."""
    if state_is_on is None:
        state_is_on = await query_is_on()
    if state_is_on is False:
        await set_power_on()
    await upload(animation)
