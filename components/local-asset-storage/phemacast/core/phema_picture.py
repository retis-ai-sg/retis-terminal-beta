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

A picture per language (Alvin, 2026-12-27: "A picture per language"): beside the default picture, which is English, a
package may ship one for a language it is drawn in (`<phema id>.<language>.webp`, LANGUAGES), such as
`graph-view.zh-Hant.webp`. The answer then also has `pictures`, `{language: {image}}` (`{image, width, height}` once
checked), for the languages it ships; `image` stays the default, for any other language and for a chooser that reads
only `image`. `pictures` is optional and added beside what was there, so the contract stays
`phemacast:phema-picture/1`.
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
# The languages a package may ship a picture of its own for, as the Terminal names its languages.
LANGUAGES = ('en', 'zh-Hant')


def _media(raw: bytes) -> Optional[str]:
    if raw[:4] == b'RIFF' and raw[8:12] == b'WEBP':
        return 'image/webp'
    if raw[:3] == b'\xff\xd8\xff':
        return 'image/jpeg'
    return None


def path_for(package_folder, phema_id: str, language: str = '') -> Path:
    """Where a package keeps the picture of the Phema `phema_id` it builds: the default one, or with `language` (one of
    LANGUAGES) the one drawn in that language."""
    if language and language not in LANGUAGES:
        raise ValueError(f'A Phema picture is drawn in one of {", ".join(LANGUAGES)}.')
    return Path(package_folder) / FOLDER / (phema_id + ('.' + language if language else '') + '.webp')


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


def in_folder(package_folder, phema_id: str) -> Optional[Dict[str, Any]]:
    """The picture a package ships for `phema_id`, with the ones it ships per language (`pictures`), or None when it
    ships no default picture."""
    found = load(path_for(package_folder, phema_id))
    if found is None:
        return None
    pictures = {}
    for language in LANGUAGES:
        # Only a file it ships is read: a package carries only the files its run reads (check_component_use.py).
        path = path_for(package_folder, phema_id, language)
        drawn = load(path) if path.is_file() else None
        if drawn is not None:
            pictures[language] = {'image': drawn['image']}
    return {**found, 'pictures': pictures} if pictures else found


def beside(module_file, phema_id: str) -> Optional[Dict[str, Any]]:
    """The picture a package ships for `phema_id`, found from one of the package's own files (`__file__`), with its
    pictures per language."""
    return in_folder(Path(module_file).resolve().parent, phema_id)


def _image(image) -> Optional[Dict[str, Any]]:
    """`{image, width, height}` for a WebP or JPEG `data:` URL within the limits, decoded once to be sure it is an
    image; None for anything else."""
    if not isinstance(image, str):
        return None
    head, _, data = image.partition(',')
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
        with Image.open(io.BytesIO(raw), formats=[FORMATS[media]]) as opened:
            width, height = opened.size
            if not (1 <= width <= MAX_SIZE[0] and 1 <= height <= MAX_SIZE[1]):
                return None
            opened.load()
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError):
        return None
    return {'image': image, 'width': width, 'height': height}


def checked(value) -> Optional[Dict[str, Any]]:
    """A picture answer when it is one: a WebP or JPEG `data:` URL within the limits, decoded once to be sure it is
    an image, with its size, and each picture per language that is one too (`pictures`, LANGUAGES only). None for
    anything else (a missing picture included); a picture per language that is not one is left out."""
    if not isinstance(value, dict) or value.get('schema') != SCHEMA:
        return None
    found = _image(value.get('image'))
    if found is None:
        return None
    given = value.get('pictures') if isinstance(value.get('pictures'), dict) else {}
    pictures = {}
    for language in LANGUAGES:
        drawn = _image((given.get(language) or {}).get('image') if isinstance(given.get(language), dict) else None)
        if drawn is not None:
            pictures[language] = drawn
    return {'schema': SCHEMA, **found, **({'pictures': pictures} if pictures else {})}


__all__ = ['FOLDER', 'LANGUAGES', 'MAX_BYTES', 'NONE', 'PICTURE_INPUT', 'SCHEMA', 'beside', 'checked', 'in_folder', 'load',
           'path_for']
