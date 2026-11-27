"""Bluetooth connection to a Surplife LED strip."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
import logging
from typing import Any

from bleak.backends.characteristic import BleakGATTCharacteristic
from bleak.backends.device import BLEDevice
from bleak.exc import BleakError
from bleak_retry_connector import (
    BLEAK_RETRY_EXCEPTIONS,
    BleakClientWithServiceCache,
    establish_connection,
)

from ... import protocol

_LOGGER = logging.getLogger(__name__)

WRITE_UUID = "0000ff01-0000-1000-8000-00805f9b34fb"
NOTIFY_UUID = "0000ff02-0000-1000-8000-00805f9b34fb"

REPLY_TIMEOUT = 5.0
# Stay connected for follow-up commands, then free the strip for the phone app.
IDLE_TIMEOUT = 30.0
ATTEMPTS = 2

type StateCallback = Callable[[protocol.DeviceState], None]


class SurplifeError(Exception):
    """Communication with the strip failed."""


class ReplyTimeoutError(SurplifeError):
    """The strip did not reply in time."""


class UploadRejectedError(SurplifeError):
    """The strip rejected an upload."""

    def __init__(self, status: int) -> None:
        """Store the status the strip replied with."""
        super().__init__(f"The strip rejected the upload with status {status}")
        self.status = status


class SurplifeDevice:
    """Commands for one Surplife LED strip."""

    def __init__(self, ble_device: BLEDevice, idle_timeout: float = IDLE_TIMEOUT) -> None:
        """Prepare the connection; it is opened on the first command."""
        self._ble_device = ble_device
        self._idle_timeout = idle_timeout
        self._client: BleakClientWithServiceCache | None = None
        self._characteristic: BleakGATTCharacteristic | None = None
        self._packet_size = protocol.MAX_PACKET_SIZE
        self._sequence = 0
        self._lock = asyncio.Lock()
        self._assembler = protocol.ReplyAssembler()
        self._replies: asyncio.Queue[protocol.Reply] = asyncio.Queue()
        self._idle_timer: asyncio.TimerHandle | None = None
        self._idle_task: asyncio.Task[None] | None = None
        self._state_callbacks: list[StateCallback] = []
        self.state: protocol.DeviceState | None = None

    @property
    def address(self) -> str:
        """Bluetooth address of the strip."""
        return self._ble_device.address

    def set_ble_device(self, ble_device: BLEDevice) -> None:
        """Use the latest BLEDevice, for example from a closer adapter or proxy."""
        self._ble_device = ble_device

    def register_state_callback(self, callback: StateCallback) -> Callable[[], None]:
        """Call back with every state the strip reports."""
        self._state_callbacks.append(callback)

        def remove() -> None:
            self._state_callbacks.remove(callback)

        return remove

    async def upload_animation(self, animation: bytes) -> None:
        """Upload an animation file and play it."""
        await self._run(self._upload, animation)

    async def set_power(self, on: bool) -> protocol.DeviceState:
        """Switch the strip on or off; the strip keeps its animation."""
        message = protocol.POWER_ON if on else protocol.POWER_OFF
        return await self._run(self._request_state, message, on)

    async def query_state(self) -> protocol.DeviceState:
        """Read the current state of the strip."""
        return await self._run(self._request_state, protocol.QUERY_STATE, None)

    async def disconnect(self) -> None:
        """Close the connection."""
        self._cancel_idle_timer()
        async with self._lock:
            await self._disconnect()

    async def _run[T](self, operation: Callable[..., Awaitable[T]], *args: Any) -> T:
        self._cancel_idle_timer()
        async with self._lock:
            try:
                for attempt in range(1, ATTEMPTS + 1):
                    try:
                        await self._ensure_connected()
                    except BLEAK_RETRY_EXCEPTIONS as err:
                        raise SurplifeError(f"Could not connect: {err}") from err
                    try:
                        return await operation(*args)
                    except ReplyTimeoutError:
                        await self._disconnect()
                        if attempt == ATTEMPTS:
                            raise
                    except BLEAK_RETRY_EXCEPTIONS as err:
                        await self._disconnect()
                        if attempt == ATTEMPTS:
                            raise SurplifeError(f"Bluetooth error: {err}") from err
                    _LOGGER.debug("%s: retrying command", self.address)
                raise AssertionError("unreachable")
            finally:
                self._schedule_idle_disconnect()

    async def _ensure_connected(self) -> None:
        if self._client is not None and self._client.is_connected:
            return
        _LOGGER.debug("%s: connecting", self.address)
        client = await establish_connection(
            BleakClientWithServiceCache,
            self._ble_device,
            self._ble_device.name or self.address,
            disconnected_callback=self._on_disconnected,
            ble_device_callback=lambda: self._ble_device,
        )
        try:
            characteristic = client.services.get_characteristic(WRITE_UUID)
            if characteristic is None:
                raise SurplifeError("The strip has no Surplife write characteristic")
            self._packet_size = min(
                protocol.MAX_PACKET_SIZE,
                max(protocol.MIN_PACKET_SIZE, characteristic.max_write_without_response_size),
            )
            self._assembler = protocol.ReplyAssembler()
            self._replies = asyncio.Queue()
            await client.start_notify(NOTIFY_UUID, self._on_notification)
        except BaseException:
            await client.disconnect()
            raise
        self._client = client
        self._characteristic = characteristic

    def _on_disconnected(self, client: BleakClientWithServiceCache) -> None:
        if client is self._client:
            _LOGGER.debug("%s: disconnected", self.address)
            self._client = None
            self._characteristic = None

    def _on_notification(self, _sender: Any, data: bytearray) -> None:
        reply = self._assembler.feed(bytes(data))
        if reply is None:
            return
        if (state := protocol.parse_state(reply.payload)) is not None:
            self.state = state
            for callback in list(self._state_callbacks):
                callback(state)
        self._replies.put_nowait(reply)

    async def _send(self, message: bytes) -> None:
        client, characteristic = self._client, self._characteristic
        if client is None or characteristic is None:
            raise BleakError("Not connected")
        self._sequence = (self._sequence + 1) % 256
        for packet in protocol.split_message(self._sequence, message, self._packet_size):
            await client.write_gatt_char(characteristic, packet, response=False)

    def _drain_replies(self) -> None:
        while not self._replies.empty():
            self._replies.get_nowait()

    async def _wait_for_reply(
        self, matches: Callable[[protocol.Reply], bool]
    ) -> protocol.Reply:
        try:
            async with asyncio.timeout(REPLY_TIMEOUT):
                while not matches(reply := await self._replies.get()):
                    pass
        except TimeoutError as err:
            raise ReplyTimeoutError("The strip did not reply") from err
        return reply

    async def _upload(self, animation: bytes) -> None:
        self._drain_replies()
        start, *messages = protocol.build_upload_messages(animation)
        status = await self._start_upload(start)
        if status == protocol.UPLOAD_BUSY:
            # An unfinished upload blocks the strip until it is ended.
            await self._end_upload()
            status = await self._start_upload(start)
        if status != protocol.UPLOAD_OK:
            await self._end_upload()
            raise UploadRejectedError(status)
        for message in messages:
            await self._send(message)
            if message[:2] != protocol.UPLOAD_CHUNK:
                continue
            # The strip needs time to store each chunk; its reply paces the upload.
            reply = await self._wait_for_reply(
                lambda reply, sent=message: protocol.is_reply_to(reply, sent)
            )
            if (status := protocol.upload_status(reply)) != protocol.UPLOAD_OK:
                await self._end_upload()
                raise UploadRejectedError(status)

    async def _start_upload(self, message: bytes) -> int:
        await self._send(message)
        reply = await self._wait_for_reply(lambda reply: protocol.is_reply_to(reply, message))
        return protocol.upload_status(reply)

    async def _end_upload(self) -> None:
        await self._send(protocol.FINISH_UPLOAD)
        await self._send(protocol.FINISH_UPLOAD)

    async def _request_state(
        self, message: bytes, expected_on: bool | None
    ) -> protocol.DeviceState:
        self._drain_replies()
        await self._send(message)

        def matches(reply: protocol.Reply) -> bool:
            state = protocol.parse_state(reply.payload)
            return state is not None and expected_on in (None, state.is_on)

        reply = await self._wait_for_reply(matches)
        state = protocol.parse_state(reply.payload)
        assert state is not None
        return state

    def _schedule_idle_disconnect(self) -> None:
        self._cancel_idle_timer()
        if self._client is not None:
            self._idle_timer = asyncio.get_running_loop().call_later(
                self._idle_timeout, self._on_idle
            )

    def _cancel_idle_timer(self) -> None:
        if self._idle_timer is not None:
            self._idle_timer.cancel()
            self._idle_timer = None

    def _on_idle(self) -> None:
        self._idle_timer = None
        self._idle_task = asyncio.get_running_loop().create_task(self._disconnect_when_idle())

    async def _disconnect_when_idle(self) -> None:
        if self._lock.locked():
            return
        async with self._lock:
            await self._disconnect()

    async def _disconnect(self) -> None:
        self._cancel_idle_timer()
        client, self._client = self._client, None
        self._characteristic = None
        if client is None:
            return
        _LOGGER.debug("%s: disconnecting", self.address)
        try:
            await client.disconnect()
        except BLEAK_RETRY_EXCEPTIONS as err:
            _LOGGER.debug("%s: disconnect failed: %s", self.address, err)
