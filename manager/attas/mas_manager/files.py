"""Files between the owner's paired computers (Alvin, 2026-12-15: "Build, both ways preset, and make file transfer
allowed", then "Sessions and the page" and "assigned assetstorage"; docs/plans/agents-across-computers.md, "Both ways and
files").

A paired computer's Manager sends a file to this one in parts (computers.py `send_file`): from the owner's page here, or
for a program here that declares it sends files (`meta.sends_files`), such as a coding consultant carrying a session's
message. That computer's door takes it only from a paired computer its owner lets send files there (`devices.files_from`,
on by default when pairing another computer's Manager), on its network or through Pipeline on the owner's own account,
and puts each part straight into the AssetStorage its owner chose there (`devices.files_to`), which checks the file's type
and size as for any file it keeps. Neither Manager keeps any of it: AssetStorage keeps the file, and an upload it never
finishes ends there.

What AssetStorage keeps decides what goes: pictures, audio, video, documents and text, data files and archives. A page
or a drawing that can run script where it is shown (HTML, SVG) never goes, and a program goes only inside an archive.
"""
from __future__ import annotations

import re
import unicodedata
from pathlib import PurePath

# The largest file sent at once: AssetStorage's largest document, and more than a session's attachments need.
MAX_FILE = 50 * 1024 * 1024
# A message beside a file, which the receiving computer keeps as the file's description.
MAX_NOTE = 500
# Files one paired computer sends at once here, and all of them together, so the owner's own uploads to AssetStorage
# (4 at once for this computer) always have room; an unfinished one ends after this long.
OPEN_PER_DEVICE = 2
OPEN_AT_MOST = 2
TRANSFER_SECONDS = 1800
# A part of a file, as AssetStorage takes them (prompits.core.asset_store.PART_BYTES); the receiving AssetStorage says
# its own, within these.
PART_LEAST, PART_MOST = 64 * 1024, 512 * 1024
SHA256 = re.compile(r'^[0-9a-f]{64}$')

# By extension: (asset type, media type), as AssetStorage keeps them (prompits.core.asset_store.TYPES).
KINDS = {
    '.png': ('image', 'image/png'), '.jpg': ('image', 'image/jpeg'), '.jpeg': ('image', 'image/jpeg'),
    '.webp': ('image', 'image/webp'), '.gif': ('image', 'image/gif'),
    '.mp3': ('audio', 'audio/mpeg'), '.wav': ('audio', 'audio/wav'), '.ogg': ('audio', 'audio/ogg'),
    '.m4a': ('audio', 'audio/mp4'), '.weba': ('audio', 'audio/webm'),
    '.mp4': ('video', 'video/mp4'), '.mov': ('video', 'video/mp4'), '.webm': ('video', 'video/webm'),
    '.pdf': ('document', 'application/pdf'), '.md': ('document', 'text/markdown'),
    '.markdown': ('document', 'text/markdown'), '.txt': ('document', 'text/plain'),
    '.docx': ('document', 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'),
    '.pptx': ('document', 'application/vnd.openxmlformats-officedocument.presentationml.presentation'),
    '.xlsx': ('document', 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'),
    '.json': ('data', 'application/json'), '.csv': ('data', 'text/csv'), '.geojson': ('data', 'application/geo+json'),
    '.parquet': ('data', 'application/vnd.apache.parquet'),
    '.zip': ('archive', 'application/zip'), '.gz': ('archive', 'application/gzip'), '.tgz': ('archive', 'application/gzip'),
}
# Never sent: a page or drawing that can run script where it is shown (AssetStorage keeps neither).
REFUSED = {'.html', '.htm', '.xhtml', '.shtml', '.svg', '.svgz', '.mhtml', '.hta'}
KIND_VALUES = set(KINDS.values()) | {('document', 'text/plain')}
NOT_KEPT = ('AssetStorage keeps pictures, audio, video, documents and text, data files and archives. Put anything else '
            'in a zip file first.')


class FileError(ValueError):
    """Why a file can't go, in words for the person or program that asked."""


def clean_name(value) -> str:
    """A file's own name as the other computer keeps it: no folder, one line, no control or formatting characters, at
    most 200 characters; FileError when nothing is left."""
    text = PurePath(str(value or '').replace('\\', '/')).name
    text = ''.join(c for c in unicodedata.normalize('NFC', text) if c.isprintable() and unicodedata.category(c) != 'Cf')
    text = ' '.join(text.split()).strip(' .')[:200]
    if not text:
        raise FileError('Name the file.')
    return text


def _text(head: bytes) -> bool:
    if b'\x00' in head:
        return False
    try:
        head.decode('utf-8')
        return True
    except UnicodeDecodeError as error:  # a character cut at the end of what was read is still text
        return error.start >= len(head) - 3


def kind_of(name: str, head: bytes) -> tuple[str, str]:
    """(asset type, media type) for a file by its name, and for one whose kind isn't known, by whether `head` (its first
    bytes) is text: plain text. FileError for a kind AssetStorage doesn't keep."""
    suffix = PurePath(name).suffix.lower()
    if suffix in REFUSED:
        raise FileError(f'{name} is a page or drawing that can run script where it is shown; it is never sent. ' + NOT_KEPT)
    if suffix in KINDS:
        return KINDS[suffix]
    if _text(head):
        return 'document', 'text/plain'
    raise FileError(f"{name} isn't a kind AssetStorage keeps. " + NOT_KEPT)


def tag_for(computer: str) -> str:
    """The tag that says which computer sent a file (AssetStorage tags: letters, digits, space and . : - _)."""
    kept = ''.join(c for c in str(computer or '') if c.isalnum() or c in ' .:-_')
    return ('from ' + ' '.join(kept.split()))[:40].strip() or 'from another computer'


__all__ = ['FileError', 'KINDS', 'KIND_VALUES', 'MAX_FILE', 'MAX_NOTE', 'NOT_KEPT', 'OPEN_AT_MOST', 'OPEN_PER_DEVICE',
           'PART_LEAST', 'PART_MOST', 'REFUSED', 'SHA256', 'TRANSFER_SECONDS', 'clean_name', 'kind_of', 'tag_for']
