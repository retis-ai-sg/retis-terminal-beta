"""Local Chat's pictures (Alvin, 2026-12-09, phase 4): a picture a person attaches to a question, checked here before it
is kept or sent to a model.

- What arrives: a PNG, JPEG or WebP picture whose longest side is at most MAX_EDGE pixels, as base64 small enough for one
  view request. The Terminal's own image pick (`pickImage({maxEdge: 1024})`), a pasted or dropped picture, and an AI
  app's `attach_image` all give that; anything else is refused with words the page shows.
- What it is: its kind from its first bytes (never from a name or a stated type) and its size from its header.
- Where it is kept: beside its conversation in Local Chat's own folder (chat.sqlite, owner-only), with its question, and
  deleted with that question or conversation and after the history days (Alvin's choice, "Local Chat's own folder").
- How it reaches a model: an OpenAI-style `image_url` part with a data URL, which Ollama, LM Studio, vLLM, llama.cpp and
  SGLang all take on their OpenAI-compatible endpoint.
- What it costs in the model's context window: about one token for each 28 × 28 pixels, at least PICTURE_LEAST and at
  most PICTURE_MOST (vision models differ; this errs on the larger side).
"""
from __future__ import annotations

import base64
import binascii
import struct
from typing import Dict, Optional, Tuple

MAX_EDGE = 1024  # pixels on the longest side (Alvin's choice, "1024 px")
MOST_CHARS = 290_000  # base64 characters of one picture: under a view request's and a view value's 300,000
MOST_BYTES = MOST_CHARS * 3 // 4
PER_QUESTION = 4
PICTURE_LEAST, PICTURE_MOST = 256, 1600
KINDS = {'image/png': b'\x89PNG\r\n\x1a\n', 'image/jpeg': b'\xff\xd8\xff', 'image/webp': b'RIFF'}
NOT_A_PICTURE = 'Choose a PNG, JPEG or WebP picture.'
TOO_LARGE = f'Choose a picture up to {MAX_EDGE} pixels on its longest side.'
TOO_HEAVY = 'This picture is too large to send. Choose a smaller one.'


class PictureError(ValueError):
    """A picture Local Chat can't take; the message is shown to the person."""


def kind_of(data: bytes) -> str:
    """The picture's media type from its first bytes, or ''."""
    for kind, magic in KINDS.items():
        if data.startswith(magic) and (kind != 'image/webp' or data[8:12] == b'WEBP'):
            return kind
    return ''


def _png_size(data: bytes) -> Optional[Tuple[int, int]]:
    if len(data) >= 24 and data[12:16] == b'IHDR':
        return struct.unpack('>II', data[16:24])
    return None


def _jpeg_size(data: bytes) -> Optional[Tuple[int, int]]:
    at = 2
    while at + 4 <= len(data):
        if data[at] != 0xFF:
            return None
        marker = data[at + 1]
        if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:  # markers without a length
            at += 2
            continue
        if marker == 0xFF:  # fill byte
            at += 1
            continue
        length = struct.unpack('>H', data[at + 2:at + 4])[0]
        # Start of frame (baseline, progressive and the rest), but not DHT (C4), JPG (C8) or DAC (CC).
        if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
            if at + 9 > len(data):
                return None
            height, width = struct.unpack('>HH', data[at + 5:at + 9])
            return width, height
        at += 2 + length
    return None


def _webp_size(data: bytes) -> Optional[Tuple[int, int]]:
    chunk = data[12:16]
    if chunk == b'VP8 ' and len(data) >= 30:
        width, height = struct.unpack('<HH', data[26:30])
        return width & 0x3FFF, height & 0x3FFF
    if chunk == b'VP8L' and len(data) >= 25:
        bits = int.from_bytes(data[21:25], 'little')
        return (bits & 0x3FFF) + 1, ((bits >> 14) & 0x3FFF) + 1
    if chunk == b'VP8X' and len(data) >= 30:
        return int.from_bytes(data[24:27], 'little') + 1, int.from_bytes(data[27:30], 'little') + 1
    return None


def size_of(kind: str, data: bytes) -> Optional[Tuple[int, int]]:
    """(width, height) from the picture's header, or None when it can't be read."""
    return {'image/png': _png_size, 'image/jpeg': _jpeg_size, 'image/webp': _webp_size}[kind](data)


def checked(value) -> Dict[str, object]:
    """A picture given as base64: {data (bytes), kind, width, height}; anything else raises PictureError."""
    if not isinstance(value, str) or not value:
        raise PictureError(NOT_A_PICTURE)
    if len(value) > MOST_CHARS:
        raise PictureError(TOO_HEAVY)
    try:
        data = base64.b64decode(value, validate=True)
    except (binascii.Error, ValueError):
        raise PictureError(NOT_A_PICTURE) from None
    kind = kind_of(data)
    if not kind:
        raise PictureError(NOT_A_PICTURE)
    size = size_of(kind, data)
    if not size or min(size) < 1:
        raise PictureError(NOT_A_PICTURE)
    if max(size) > MAX_EDGE:
        raise PictureError(TOO_LARGE)
    return {'data': data, 'kind': kind, 'width': size[0], 'height': size[1]}


def tokens(width: int, height: int) -> int:
    """About how many tokens a picture takes in a model's context window."""
    return max(PICTURE_LEAST, min(PICTURE_MOST, -(-max(1, width) // 28) * -(-max(1, height) // 28)))


def part(kind: str, data: bytes) -> Dict[str, object]:
    """The picture as an OpenAI-style message part."""
    return {'type': 'image_url', 'image_url': {'url': f'data:{kind};base64,' + base64.b64encode(data).decode('ascii')}}
