"""Byte protocol of Surplife LED strips with keyframe animations (no I/O).

Reverse engineered from captures of the Surplife app. Integers are big-endian.

Transport, every message is split into writes of at most the packet size:
    first packet:  [ctrl] [seq] [segment u16] [message length u16] [part length + 1] [command id] [part]
    other packets: [ctrl] [seq] [segment u16] [part length] [part]
    ctrl is 0x40 if the message is split, otherwise 0x00.
    segment is the packet index, OR 0x8000 on the last packet.

Animation upload:
    e0 30 [file size u32] ec 12                          reply E030 [status] 00
    e0 31 [chunk length u8] [chunk index u32] [chunk]     reply E031 [status] [chunk index u32]
    e0 1e 00                                              sent twice, no reply
    Status 00 is ok, 01 means an earlier upload is still pending and 02 means
    the file is larger than MAX_FILE_SIZE. A rejected or aborted upload stays
    pending, even across reconnects, until e0 1e 00 ends it.

Animation file:
    ec 12, 8 x 00, [keyframe count], [speed 1-100], [brightness 0-100]
    per keyframe: [keyframe number, from 1] + per segment (H 0-179, S 0-100, V 0-100, 00, 00)

The strip replies on the notify characteristic, framed like requests, with JSON
such as {"code":0,"payload":"E0310000000003"}. Its state reply starts with EA81:
byte 6 is 0x23 when the strip is on and 0x24 when it is off.
"""

from __future__ import annotations

import colorsys
from collections.abc import Sequence
from dataclasses import dataclass
import json

COMMAND_ID = 0x0A
MAX_PACKET_SIZE = 182
MIN_PACKET_SIZE = 9
MAX_FILE_SIZE = 8192
MAX_KEYFRAMES = 255
CHUNK_SIZE = 255
# Picked by eye against a screen with the strip: orange and pink matched best at 4.
COLOR_GAMMA = 4.0

FILE_TYPE = bytes.fromhex("ec 12")
HEADER_SIZE = 13

START_UPLOAD = bytes.fromhex("e0 30")
UPLOAD_CHUNK = bytes.fromhex("e0 31")
FINISH_UPLOAD = bytes.fromhex("e0 1e 00")
POWER_ON = bytes.fromhex("e0 01 00 23") + bytes(10)
POWER_OFF = bytes.fromhex("e0 01 00 24") + bytes(10)
QUERY_STATE = bytes.fromhex("ea 81 8a 8b")

UPLOAD_OK = 0x00
UPLOAD_BUSY = 0x01
UPLOAD_TOO_LARGE = 0x02

_STATE_PREFIX = bytes.fromhex("ea 81")
_POWER_ON_STATE = 0x23

type Rgb = tuple[int, int, int]


class AnimationTooLargeError(ValueError):
    """The animation does not fit into the memory of the strip."""


@dataclass(frozen=True, slots=True)
class Reply:
    """A reply of the strip."""

    code: int
    payload: bytes


@dataclass(frozen=True, slots=True)
class DeviceState:
    """State reported by the strip."""

    is_on: bool
    mode: int
    speed: int


def keyframe_size(segment_count: int) -> int:
    """Bytes one keyframe takes in the animation file."""
    return 1 + 5 * segment_count


def max_keyframes(segment_count: int) -> int:
    """Most keyframes that fit into the animation memory of the strip."""
    return min(MAX_KEYFRAMES, (MAX_FILE_SIZE - HEADER_SIZE) // keyframe_size(segment_count))


def _scaled_value(value: float, brightness: float) -> int:
    scaled = round(value * brightness * 100)
    # Keep dimmed colors visible instead of rounding them to off.
    return max(1, scaled) if value > 0 and brightness > 0 else 0


def _corrected_hue_saturation(rgb: Rgb) -> tuple[float, float]:
    """Hue (0-1) and saturation (0-1) that make the strip show the color of a screen.

    The strip drives its LEDs linearly while screens apply a gamma curve, so the
    channels are linearized first. Otherwise mixed colors such as orange turn yellowish.
    """
    hue, saturation, _ = colorsys.rgb_to_hsv(*((channel / 255) ** COLOR_GAMMA for channel in rgb))
    return hue, saturation


def rgb_to_hsv(rgb: Rgb, brightness: float = 1.0) -> bytes:
    """Device color for an RGB color, with its value scaled by brightness (0-1)."""
    hue, saturation = _corrected_hue_saturation(rgb)
    value = max(rgb) / 255
    return bytes(
        (
            round(hue * 180) % 180,
            round(saturation * 100),
            _scaled_value(value, brightness),
        )
    )


def hs_to_hsv(hue: float, saturation: float, brightness: float = 1.0) -> bytes:
    """Device color for a hue (0-360) and saturation (0-100) at a brightness (0-1)."""
    rgb = colorsys.hsv_to_rgb(hue % 360 / 360, min(max(saturation, 0), 100) / 100, 1.0)
    return rgb_to_hsv(tuple(round(channel * 255) for channel in rgb), brightness)


def encode_animation(
    keyframes: Sequence[Sequence[bytes]], speed: int, brightness: int = 100
) -> bytes:
    """Build the animation file from keyframes of 3-byte device colors."""
    if not keyframes:
        raise ValueError("An animation needs at least one keyframe")
    segment_count = len(keyframes[0])
    if segment_count == 0 or any(len(colors) != segment_count for colors in keyframes):
        raise ValueError("All keyframes need the same, non-zero number of segments")
    if len(keyframes) > max_keyframes(segment_count):
        raise AnimationTooLargeError(
            f"{len(keyframes)} keyframes do not fit, the strip stores at most "
            f"{max_keyframes(segment_count)} keyframes of {segment_count} segments"
        )
    if not 1 <= speed <= 100 or not 0 <= brightness <= 100:
        raise ValueError("Speed must be 1-100 and brightness 0-100")

    animation = bytearray(FILE_TYPE + bytes(8))
    animation += bytes((len(keyframes), speed, brightness))
    for number, colors in enumerate(keyframes, start=1):
        animation.append(number)
        for color in colors:
            animation += color + bytes(2)
    return bytes(animation)


def build_upload_messages(animation: bytes) -> list[bytes]:
    """Messages that upload an animation file and start it."""
    messages = [START_UPLOAD + len(animation).to_bytes(4, "big") + FILE_TYPE]
    for index, offset in enumerate(range(0, len(animation), CHUNK_SIZE)):
        chunk = animation[offset : offset + CHUNK_SIZE]
        messages.append(
            UPLOAD_CHUNK + bytes((len(chunk),)) + index.to_bytes(4, "big") + chunk
        )
    return [*messages, FINISH_UPLOAD, FINISH_UPLOAD]


def split_message(
    sequence: int,
    message: bytes,
    packet_size: int = MAX_PACKET_SIZE,
    command_id: int = COMMAND_ID,
) -> list[bytes]:
    """Split a message into transport packets of at most packet_size bytes."""
    if packet_size < MIN_PACKET_SIZE:
        raise ValueError(f"packet_size must be at least {MIN_PACKET_SIZE}")
    first_size = packet_size - 8
    other_size = packet_size - 5
    parts = [message[:first_size]]
    parts += [
        message[offset : offset + other_size]
        for offset in range(first_size, len(message), other_size)
    ]

    control = 0x40 if len(parts) > 1 else 0x00
    packets = []
    for index, part in enumerate(parts):
        segment = index | (0x8000 if index == len(parts) - 1 else 0)
        header = bytes((control, sequence % 256)) + segment.to_bytes(2, "big")
        if index == 0:
            header += len(message).to_bytes(2, "big") + bytes((len(part) + 1, command_id))
        else:
            header += bytes((len(part),))
        packets.append(header + part)
    return packets


def parse_reply(body: bytes) -> Reply | None:
    """Parse the JSON body of a reply."""
    try:
        data = json.loads(body)
        return Reply(int(data["code"]), bytes.fromhex(data.get("payload", "")))
    except (AttributeError, KeyError, TypeError, ValueError):
        return None


class ReplyAssembler:
    """Reassemble notification packets into replies."""

    def __init__(self) -> None:
        """Start without a pending reply."""
        self._body = bytearray()

    def feed(self, packet: bytes) -> Reply | None:
        """Add a packet and return the reply once it is complete."""
        if len(packet) < 5:
            return None
        segment = int.from_bytes(packet[2:4], "big")
        if segment & 0x7FFF == 0:
            self._body = bytearray(packet[8:])
        else:
            self._body += packet[5:]
        if not segment & 0x8000:
            return None
        return parse_reply(bytes(self._body))


def is_reply_to(reply: Reply, message: bytes) -> bool:
    """Whether the reply answers an upload message."""
    if reply.payload[:2] != message[:2]:
        return False
    return message[:2] != UPLOAD_CHUNK or reply.payload[3:7] == message[3:7]


def upload_status(reply: Reply) -> int:
    """Status of an upload reply, UPLOAD_OK if the strip accepted the message."""
    if reply.code != 0 or len(reply.payload) < 3:
        return -1
    return reply.payload[2]


def parse_state(payload: bytes) -> DeviceState | None:
    """State from an EA81 reply payload."""
    if len(payload) < 10 or payload[:2] != _STATE_PREFIX:
        return None
    return DeviceState(
        is_on=payload[6] == _POWER_ON_STATE, mode=payload[7], speed=payload[9]
    )
