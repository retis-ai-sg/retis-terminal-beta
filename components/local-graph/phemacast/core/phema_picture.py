"""A Phema's picture: what it shows, made by its publisher from its own view with sample data, for a chooser to show
before anyone opens it (generic: any agent or component that publishes Phemas).

The picture is a small WebP or JPEG file the owning package keeps beside the code that builds the Phema
(`<package>/previews/<phema id>.webp`). It is never part of the Phema itself, so opening, keeping or saving a Phema
never carries it. Who serves it:

- a component on the person's computer hands it out with its Phema (`/local/v2/phemas/<id>` answers `picture`);
- a Phema library answers it through an optional third reference of its selection (`phemacast:selection`
  `pictureReference`, input `PICTURE_INPUT`), read only when a person chooses that item.

Either way the answer is `{schema, image, width, height}`, `image` a `data:` URL, or `{schema, image: None}`.
A picture holds no personal data, no account names and no identifiers: it is the same for every viewer.
"""
from __future__ import annotations

import base64
import binascii
import io
from pathlib import Path
from typing import Any, Dict, Optional

SCHEMA = 'phemacast:phema-picture/1'
FOLDER = 'previews'
MAX_BYTES = 120_000
MAX_SIZE = (1600, 1000)
FORMATS = {'image/webp': 'WEBP', 'image/jpeg': 'JPEG'}
# What a library's picture reference takes: the catalog item, as its catalog listed it.
PICTURE_INPUT = {'type': 'object', 'properties': {'key': {'type': 'string', 'minLength': 1, 'maxLength': 200},
                                                  'revision': {'type': 'integer', 'minimum': 1}},
                 'required': ['key', 'revision'], 'additionalProperties': False}
NONE = {'schema': SCHEMA, 'image': None}


def _media(raw: bytes) -> Optional[str]:
    if raw[:4] == b'RIFF' and raw[8:12] == b'WEBP':
        return 'image/webp'
    if raw[:3] == b'\xff\xd8\xff':
        return 'image/jpeg'
    return None


def path_for(package_folder, phema_id: str) -> Path:
    """Where a package keeps the picture of the Phema `phema_id` it builds."""
    return Path(package_folder) / FOLDER / (phema_id + '.webp')


def load(path) -> Optional[Dict[str, Any]]:
    """The picture in `path` as served, or None when the package ships none. Reads the bytes only (no image library:
    a component may run without one); whoever shows it checks it (`checked`)."""
    try:
        raw = Path(path).read_bytes()
    except OSError:
        return None
    media = _media(raw)
    if media is None or len(raw) > MAX_BYTES:
        raise ValueError(f'{path}: a Phema picture is a WebP or JPEG file of at most {MAX_BYTES // 1000} KB.')
    return {'schema': SCHEMA, 'image': f'data:{media};base64,' + base64.b64encode(raw).decode('ascii')}


def beside(module_file, phema_id: str) -> Optional[Dict[str, Any]]:
    """The picture a package ships for `phema_id`, found from one of the package's own files (`__file__`)."""
    return load(path_for(Path(module_file).resolve().parent, phema_id))


def checked(value) -> Optional[Dict[str, Any]]:
    """A picture answer when it is one: a WebP or JPEG `data:` URL within the limits, decoded once to be sure it is
    an image, with its size. None for anything else (a missing picture included)."""
    if not isinstance(value, dict) or value.get('schema') != SCHEMA or not isinstance(value.get('image'), str):
        return None
    head, _, data = value['image'].partition(',')
    media = head.removeprefix('data:').removesuffix(';base64') if head.startswith('data:') and head.endswith(';base64') else ''
    if media not in FORMATS or len(data) > MAX_BYTES * 4 // 3 + 4:
        return None
    try:
        raw = base64.b64decode(data, validate=True)
    except (binascii.Error, ValueError):
        return None
    if len(raw) > MAX_BYTES or _media(raw) != media:
        return None
    from PIL import Image, UnidentifiedImageError
    try:
        # Only this format's decoder looks at the bytes (as the Terminal's own screenshots are read).
        with Image.open(io.BytesIO(raw), formats=[FORMATS[media]]) as image:
            width, height = image.size
            if not (1 <= width <= MAX_SIZE[0] and 1 <= height <= MAX_SIZE[1]):
                return None
            image.load()
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError):
        return None
    return {'schema': SCHEMA, 'image': value['image'], 'width': width, 'height': height}


__all__ = ['FOLDER', 'MAX_BYTES', 'NONE', 'PICTURE_INPUT', 'SCHEMA', 'beside', 'checked', 'load', 'path_for']
