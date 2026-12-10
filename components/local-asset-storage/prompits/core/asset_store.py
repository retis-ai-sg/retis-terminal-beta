"""Assets: files of known types kept in prompits pools for the one agent that owns the store.

The store keeps each asset's metadata as a row in a table pool and its bytes as a blob (`Pool.put_blob`), in the same
pool or a second one. It checks types, sizes, quotas and expiry, and answers who may read or change an asset from a
`Principal` the calling agent has already verified (for a Plaza agent: Plaza's own decision about the caller). It
never authenticates anyone itself and has no HTTP or Plaza code, so any agent can use it.

Owners: `agent` (a calling agent), `user` (a signed-in user, on that user's own call), `site` (the store owner's
own agents), `local` (the one owner of a store on the user's own computer).
Visibility: `private` (the owner), `owner` (agents of the same verified owner account), `site` (any verified caller).

Bytes arrive in parts of PART_BYTES (the last one shorter) so each part fits a JSON request and a Terminal view value.
An upload is checked against its declared size and sha256 when its last part arrives; until then nothing is visible.

Stores (`asset_stores.py`): each asset is kept in one store of its kind, files and media on blob pools, tables, vector
sets and graphs (collections, `asset_collections.py`) on pools with those capabilities. A store built without a stores
list keeps files and media in `blob_pool` and has no collections.
"""
from __future__ import annotations

import base64
import hashlib
import json
import math
import os
import re
import secrets
import shutil
import threading
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Callable, Dict, Iterator, List, Mapping, Optional, Tuple

from prompits.core.pool import Pool
from prompits.core.schema import TableSchema

ASSETS = 'assets'
UPLOADS = 'asset_uploads'
PART_BYTES = 192 * 1024
LIST_LIMIT = 50
MiB = 1024 * 1024

OWNER_KINDS = ('agent', 'user', 'site', 'local')
VISIBILITIES = ('private', 'owner', 'site')


def _text(data: bytes) -> bool:
    """UTF-8 text without NUL; a multi-byte character cut at the end of the sample is allowed."""
    if b'\x00' in data:
        return False
    for cut in range(4):
        try:
            data[:len(data) - cut].decode('utf-8')
            return True
        except UnicodeDecodeError:
            continue
    return False


def _json_text(data: bytes) -> bool:
    return _text(data) and data.lstrip(b'\xef\xbb\xbf \t\r\n')[:1] in (b'{', b'[')


# The first bytes each media type must start with; a caller can't store an executable as a picture.
SIGNATURES: Dict[str, Callable[[bytes], bool]] = {
    'image/png': lambda d: d.startswith(b'\x89PNG\r\n\x1a\n'),
    'image/jpeg': lambda d: d.startswith(b'\xff\xd8\xff'),
    'image/webp': lambda d: d[:4] == b'RIFF' and d[8:12] == b'WEBP',
    'image/gif': lambda d: d[:6] in (b'GIF87a', b'GIF89a'),
    'audio/mpeg': lambda d: d.startswith(b'ID3') or d[:2] in (b'\xff\xfb', b'\xff\xf3', b'\xff\xf2'),
    'audio/wav': lambda d: d[:4] == b'RIFF' and d[8:12] == b'WAVE',
    'audio/ogg': lambda d: d.startswith(b'OggS'),
    'audio/webm': lambda d: d.startswith(b'\x1a\x45\xdf\xa3'),
    'audio/mp4': lambda d: d[4:8] == b'ftyp',
    'video/mp4': lambda d: d[4:8] == b'ftyp',
    'video/webm': lambda d: d.startswith(b'\x1a\x45\xdf\xa3'),
    'application/pdf': lambda d: d.startswith(b'%PDF-'),
    'application/vnd.openxmlformats-officedocument.wordprocessingml.document': lambda d: d.startswith(b'PK\x03\x04'),
    'application/vnd.openxmlformats-officedocument.presentationml.presentation': lambda d: d.startswith(b'PK\x03\x04'),
    'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet': lambda d: d.startswith(b'PK\x03\x04'),
    'text/markdown': _text,
    'text/plain': _text,
    'text/csv': _text,
    'application/json': _json_text,
    'application/geo+json': _json_text,
    'application/vnd.apache.parquet': lambda d: d.startswith(b'PAR1'),
    'application/zip': lambda d: d.startswith(b'PK\x03\x04'),
    'application/gzip': lambda d: d.startswith(b'\x1f\x8b'),
}

# Asset types: the media types each may hold and the largest single asset by default. No SVG or HTML: both can run
# script where they are shown.
TYPES: Dict[str, Dict[str, Any]] = {
    'image': {'media': ('image/png', 'image/jpeg', 'image/webp', 'image/gif'), 'max_bytes': 10 * MiB},
    'audio': {'media': ('audio/mpeg', 'audio/wav', 'audio/ogg', 'audio/webm', 'audio/mp4'), 'max_bytes': 50 * MiB},
    'video': {'media': ('video/mp4', 'video/webm'), 'max_bytes': 500 * MiB},
    'document': {'media': ('application/pdf', 'text/markdown', 'text/plain',
                           'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
                           'application/vnd.openxmlformats-officedocument.presentationml.presentation',
                           'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'), 'max_bytes': 50 * MiB},
    'data': {'media': ('application/json', 'text/csv', 'application/geo+json', 'application/vnd.apache.parquet'),
             'max_bytes': 100 * MiB},
    'archive': {'media': ('application/zip', 'application/gzip'), 'max_bytes': 200 * MiB},
}

# Per owner kind: (bytes, assets). A store's configuration may change any of these.
DEFAULT_QUOTAS = {'user': (200 * MiB, 1000), 'agent': (1024 * MiB, 10000), 'site': (10 * 1024 * MiB, 50000),
                  'local': (20 * 1024 * MiB, 100000)}

DETAILS = ('name', 'description', 'tags', 'labels', 'visibility', 'expires_at', 'source_ref')
TAG = re.compile(r'^[\w .:-]{1,40}$')
LANGUAGE = re.compile(r'^[A-Za-z]{2,3}(-[A-Za-z0-9]{2,8}){0,2}$')
ASSET_ID = re.compile(r'^a-[0-9a-f]{24}$')
UPLOAD_ID = re.compile(r'^u-[0-9a-f]{24}$')
SHA256 = re.compile(r'^[0-9a-f]{64}$')


class AssetError(Exception):
    """A refused request; `status` is the HTTP status an agent should answer with."""

    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status
        self.message = message


@dataclass(frozen=True)
class Owner:
    kind: str
    id: str

    @property
    def key(self) -> str:
        return f'{self.kind}:{self.id}'

    @property
    def namespace(self) -> str:
        """The blob folder for this owner: a digest, so no owner id appears in a path."""
        return hashlib.sha256(self.key.encode()).hexdigest()[:32]


@dataclass(frozen=True)
class Principal:
    """Who is calling, as the agent verified it (never as the request says).

    agent_id: the verified calling agent. user_id: the verified user the call is for. account: the verified owner
    account of the calling agent (or the user's own id). site_owner: the call belongs to the store's own owner.
    local: the caller is this computer (a store on the user's own computer, which has one owner).
    """
    agent_id: str = ''
    user_id: str = ''
    account: str = ''
    site_owner: bool = False
    local: bool = False

    @property
    def verified(self) -> bool:
        return bool(self.agent_id or self.user_id or self.site_owner or self.local)


@dataclass(frozen=True)
class Limits:
    quotas: Mapping[str, Tuple[int, int]]
    type_max: Mapping[str, int]
    max_total_bytes: int = 4 * 1024 * MiB
    min_free_bytes: int = 2 * 1024 * MiB
    upload_seconds: int = 1800
    uploads_per_owner: int = 4

    @classmethod
    def from_config(cls, config: Optional[Mapping[str, Any]] = None) -> 'Limits':
        """Limits from a store's configuration: `quotas` {kind: {bytes, assets}}, `type_max_bytes` {type: bytes},
        `max_total_bytes`, `min_free_bytes`, `upload_seconds`, `uploads_per_owner`."""
        config = dict(config or {})
        quotas = dict(DEFAULT_QUOTAS)
        for kind, value in dict(config.get('quotas') or {}).items():
            if kind not in OWNER_KINDS or not isinstance(value, Mapping):
                raise ValueError(f'Unknown quota owner kind: {kind}')
            quotas[kind] = (_whole(value.get('bytes', quotas[kind][0]), 'quota bytes'),
                            _whole(value.get('assets', quotas[kind][1]), 'quota assets'))
        type_max = {name: spec['max_bytes'] for name, spec in TYPES.items()}
        for name, value in dict(config.get('type_max_bytes') or {}).items():
            if name not in TYPES:
                raise ValueError(f'Unknown asset type: {name}')
            type_max[name] = _whole(value, 'type size')
        return cls(quotas=quotas, type_max=type_max,
                   max_total_bytes=_whole(config.get('max_total_bytes', cls.max_total_bytes), 'max_total_bytes'),
                   min_free_bytes=_whole(config.get('min_free_bytes', cls.min_free_bytes), 'min_free_bytes'),
                   upload_seconds=max(60, _whole(config.get('upload_seconds', cls.upload_seconds), 'upload_seconds')),
                   uploads_per_owner=max(1, _whole(config.get('uploads_per_owner', cls.uploads_per_owner),
                                                   'uploads_per_owner')))


def _whole(value: Any, field: str) -> int:
    if type(value) is not int or value < 0:
        raise ValueError(f'{field} must be a whole number.')
    return value


def _iso(seconds: float) -> str:
    return datetime.fromtimestamp(seconds, timezone.utc).replace(microsecond=0).isoformat().replace('+00:00', 'Z')


def _table(name: str) -> TableSchema:
    columns = {key: {'type': 'string'} for key in ('id', 'owner_key', 'visibility', 'status', 'asset_type', 'record')}
    return TableSchema({'name': name, 'description': f'Asset store {name}.', 'primary_key': ['id'],
                        'rowSchema': columns})


def _short_text(value: Any, field: str, limit: int, *, required: bool = False) -> str:
    if value is None and not required:
        return ''
    if not isinstance(value, str) or len(value) > limit or any(ord(c) < 32 for c in value):
        raise AssetError(422, f'Invalid {field}.')
    value = value.strip()
    if required and not value:
        raise AssetError(422, f'Provide a {field}.')
    return value


def _tags(value: Any) -> List[str]:
    if value is None:
        return []
    if not isinstance(value, list) or len(value) > 20 or not all(isinstance(t, str) and TAG.fullmatch(t) for t in value):
        raise AssetError(422, 'Tags are up to 20 short words.')
    return sorted(set(value))


def _labels(value: Any) -> Dict[str, str]:
    if value is None:
        return {}
    if not isinstance(value, Mapping) or len(value) > 8:
        raise AssetError(422, 'Labels are up to 8 titles by language.')
    labels = {}
    for language, title in value.items():
        if not isinstance(language, str) or not LANGUAGE.fullmatch(language):
            raise AssetError(422, 'Invalid label language.')
        labels[language] = _short_text(title, 'label', 200, required=True)
    return labels


class AssetStore:
    """Asset metadata in `meta_pool`'s tables and bytes in `blob_pool` (default: the same pool)."""

    def __init__(self, meta_pool: Pool, blob_pool: Optional[Pool] = None, *, limits: Optional[Limits] = None,
                 clock: Callable[[], float] = time.time, stores: Any = None):
        from prompits.core.asset_stores import AssetStores
        self.meta = meta_pool
        self.blobs = blob_pool or meta_pool
        if not self.blobs.supports_blobs():
            raise ValueError(f'{self.blobs.__class__.__name__} does not store blobs.')
        self.limits = limits or Limits.from_config()
        self.clock = clock
        self.lock = threading.RLock()
        # Where each kind of asset is kept; uploads are always staged in `blob_pool` (the built-in files store).
        self.stores = stores or AssetStores(files_pool=self.blobs)
        if self.stores.files_pool is not self.blobs:
            raise ValueError("The stores' built-in files pool must be this store's blob pool.")
        for name in (ASSETS, UPLOADS):
            if not self.meta._TableExists(name):
                self.meta._CreateTable(name, _table(name))

    # ---- rows ------------------------------------------------------------------------------------------------

    def _rows(self, table: str, where: Any = None) -> List[Dict[str, Any]]:
        """Decoded records; `where` is a row id (one row read) or an equality filter."""
        records = []
        for row in self.meta._GetTableData(table, where or None) or []:
            record = row.get('record')
            if isinstance(record, str):  # SQLitePool hands JSON text back already decoded; FileSystemPool does not
                try:
                    record = json.loads(record)
                except ValueError:
                    record = None
            if isinstance(record, dict):
                records.append(record)
        return records

    def _save(self, table: str, record: Dict[str, Any]) -> None:
        row = {'id': record['id'], 'owner_key': record['owner_key'], 'visibility': record.get('visibility', ''),
               'status': record.get('status', ''), 'asset_type': record.get('asset_type', ''),
               'record': json.dumps(record, sort_keys=True, separators=(',', ':'))}
        if not self.meta._Insert(table, row):
            raise AssetError(503, 'The asset store could not save its records.')

    def record(self, asset_id: Any) -> Optional[Dict[str, Any]]:
        """The stored record of an asset, without any access check."""
        if not isinstance(asset_id, str) or not ASSET_ID.fullmatch(asset_id):
            return None
        rows = self._rows(ASSETS, asset_id)
        return rows[0] if rows else None

    def upload(self, upload_id: Any) -> Optional[Dict[str, Any]]:
        """The stored record of an unfinished upload, without any access check."""
        return self._upload(upload_id)

    def _upload(self, upload_id: Any) -> Optional[Dict[str, Any]]:
        if not isinstance(upload_id, str) or not UPLOAD_ID.fullmatch(upload_id):
            return None
        rows = self._rows(UPLOADS, upload_id)
        return rows[0] if rows else None

    @staticmethod
    def _blob_key(record: Mapping[str, Any]) -> str:
        return f"assets/{record['owner_ns']}/{record['sha256']}"

    @staticmethod
    def store_of(record: Mapping[str, Any]) -> str:
        """The store an asset is kept in; records from before stores are in their kind's built-in store."""
        from prompits.core.asset_stores import KIND_OF_TYPE
        return record.get('store') or KIND_OF_TYPE.get(record.get('asset_type'), 'files')

    def _pool_of(self, record: Mapping[str, Any]) -> Pool:
        return self.stores.pool(self.store_of(record))

    @staticmethod
    def is_collection(record: Mapping[str, Any]) -> bool:
        from prompits.core.asset_collections import COLLECTIONS
        return record.get('asset_type') in COLLECTIONS

    # ---- access ----------------------------------------------------------------------------------------------

    @staticmethod
    def owner_for(principal: Principal, kind: str) -> Owner:
        """The owner a new asset of `kind` gets for this caller; refused when the caller can't own that kind."""
        if principal.local:
            return Owner('local', 'local')
        if kind == 'agent' and principal.agent_id:
            return Owner('agent', principal.agent_id)
        if kind == 'user' and principal.user_id:
            return Owner('user', principal.user_id)
        if kind == 'site' and principal.site_owner:
            return Owner('site', 'site')
        raise AssetError(403, f'This caller cannot keep {kind} assets.')

    @staticmethod
    def is_owner(record: Mapping[str, Any], principal: Principal) -> bool:
        kind, owner_id = record['owner']['kind'], record['owner']['id']
        return ((kind == 'agent' and bool(principal.agent_id) and principal.agent_id == owner_id)
                or (kind == 'user' and bool(principal.user_id) and principal.user_id == owner_id)
                or (kind == 'site' and principal.site_owner)
                or (kind == 'local' and principal.local))

    def may_read(self, record: Mapping[str, Any], principal: Principal) -> bool:
        if self.is_owner(record, principal):
            return True
        visibility = record.get('visibility')
        if visibility == 'site':
            return principal.verified
        if visibility == 'owner':
            return bool(record.get('account')) and record.get('account') == principal.account
        return False

    def may_change(self, record: Mapping[str, Any], principal: Principal) -> bool:
        return self.is_owner(record, principal)

    def may_delete(self, record: Mapping[str, Any], principal: Principal) -> bool:
        """The owner, or the store's own owner (to take anything down)."""
        return self.is_owner(record, principal) or principal.site_owner

    def readable(self, asset_id: Any, principal: Principal) -> Dict[str, Any]:
        """The record when this caller may read it; one answer (404) whether it is missing or not theirs."""
        record = self.record(asset_id)
        if not record or record.get('status') != 'ready' or self._expired(record) or not self.may_read(record, principal):
            raise AssetError(404, 'No such asset.')
        return record

    def _expired(self, record: Mapping[str, Any]) -> bool:
        expires = record.get('expires_at')
        return isinstance(expires, (int, float)) and expires <= self.clock()

    # ---- checks ----------------------------------------------------------------------------------------------

    def _check_fields(self, fields: Mapping[str, Any], *, local: bool) -> Dict[str, Any]:
        asset_type = fields.get('asset_type')
        if asset_type not in TYPES:
            raise AssetError(422, 'Choose an asset type: ' + ', '.join(TYPES) + '.')
        media_type = fields.get('media_type')
        if media_type not in TYPES[asset_type]['media']:
            raise AssetError(422, f'A {asset_type} asset is one of: ' + ', '.join(TYPES[asset_type]['media']) + '.')
        size = fields.get('size')
        if type(size) is not int or not 1 <= size <= self.limits.type_max[asset_type]:
            raise AssetError(413 if type(size) is int and size > 0 else 422,
                             f'A {asset_type} asset is 1 to {self.limits.type_max[asset_type]} bytes.')
        digest = fields.get('sha256')
        if not isinstance(digest, str) or not SHA256.fullmatch(digest):
            raise AssetError(422, 'Provide the sha256 of the whole file in lowercase hex.')
        return {'asset_type': asset_type, 'media_type': media_type, 'size': size, 'sha256': digest,
                **self._check_details(fields, local=local, creating=True)}

    def _check_details(self, fields: Mapping[str, Any], *, local: bool, creating: bool) -> Dict[str, Any]:
        details: Dict[str, Any] = {}
        if creating or 'name' in fields:
            details['name'] = _short_text(fields.get('name'), 'name', 200, required=True)
        if creating or 'description' in fields:
            details['description'] = _short_text(fields.get('description'), 'description', 1000)
        if creating or 'tags' in fields:
            details['tags'] = _tags(fields.get('tags'))
        if creating or 'labels' in fields:
            details['labels'] = _labels(fields.get('labels'))
        if creating or 'source_ref' in fields:
            details['source_ref'] = _short_text(fields.get('source_ref'), 'source reference', 200)
        if creating or 'visibility' in fields:
            visibility = fields.get('visibility', 'private') or 'private'
            if visibility not in VISIBILITIES or (local and visibility != 'private'):
                raise AssetError(422, 'Visibility is private' + ('' if local else ', owner or site') + '.')
            details['visibility'] = visibility
        if creating or 'expires_at' in fields:
            expires = fields.get('expires_at')
            if expires is not None and (type(expires) is not int or not self.clock() < expires
                                        <= self.clock() + 3650 * 86400):
                raise AssetError(422, 'expires_at is a time in the next ten years, in whole seconds.')
            details['expires_at'] = expires
        return details

    def _disk_free(self) -> Optional[int]:
        place = getattr(self.blobs, 'root_path', None) or os.path.dirname(os.path.abspath(
            str(getattr(self.blobs, 'db_path', '') or ''))) or None
        if not place or not os.path.isdir(place):
            return None
        return shutil.disk_usage(place).free

    def usage(self, owner: Owner) -> Dict[str, int]:
        """What `owner` keeps now, open uploads included, and its quota."""
        records = [r for r in self._rows(ASSETS, {'owner_key': owner.key}) if r.get('status') == 'ready']
        uploads = [u for u in self._rows(UPLOADS, {'owner_key': owner.key}) if u.get('expires', 0) > self.clock()]
        quota_bytes, quota_assets = self.limits.quotas[owner.kind]
        return {'bytes': sum(r['size'] for r in records) + sum(u['size'] for u in uploads),
                'assets': len(records), 'uploads': len(uploads),
                'quota_bytes': quota_bytes, 'quota_assets': quota_assets}

    def _check_room(self, owner: Owner, size: int, replacing: Optional[Mapping[str, Any]], store: Optional[str] = None,
                    *, upload: bool = True, new_asset: Optional[bool] = None) -> None:
        """Refuse a write of `size` more bytes that would go over the owner's quota, the store's total, or the free
        space kept on the disk that holds `store` (the built-in files store when None)."""
        used = self.usage(owner)
        freed = replacing['size'] if replacing else 0
        new_asset = not replacing if new_asset is None else new_asset
        if upload and used['uploads'] >= self.limits.uploads_per_owner:
            raise AssetError(429, 'Finish or wait out your other uploads first.')
        if used['bytes'] - freed + size > used['quota_bytes'] or (new_asset and used['assets'] >= used['quota_assets']):
            raise AssetError(507, 'This would go over your storage quota.')
        total = sum(r['size'] for r in self._rows(ASSETS) if r.get('status') == 'ready')
        total += sum(u['size'] for u in self._rows(UPLOADS) if u.get('expires', 0) > self.clock())
        if total - freed + size > self.limits.max_total_bytes:
            raise AssetError(507, 'The asset store is full.')
        free = self.stores.free_bytes(store) if store else self._disk_free()
        if free is not None and free - size < self.limits.min_free_bytes:
            raise AssetError(507, 'The disk is too full to keep this asset.')

    # ---- writing ---------------------------------------------------------------------------------------------

    def begin(self, principal: Principal, fields: Mapping[str, Any]) -> Dict[str, Any]:
        """Start an upload: `fields` has asset_type, media_type, size, sha256, name and optional description, tags,
        labels, visibility, expires_at, source_ref, owner ('agent', 'user' or 'site'), store (a store of the type's
        kind; its kind's default otherwise) and replace (an asset id). Returns {upload_id, part_bytes, parts,
        expires_at}."""
        from prompits.core.asset_stores import KIND_OF_TYPE
        with self.lock:
            replacing = None
            if fields.get('replace') is not None:
                replacing = self.record(fields.get('replace'))
                if (not replacing or replacing.get('status') != 'ready' or self.is_collection(replacing)
                        or not self.may_change(replacing, principal)):
                    raise AssetError(404, 'No such asset.')
                owner = Owner(**replacing['owner'])
                # A new file for the same asset keeps its name, labels and sharing unless the call changes them.
                fields = {**{k: replacing.get(k) for k in DETAILS}, **fields}
            else:
                owner = self.owner_for(principal, str(fields.get('owner') or 'agent'))
            checked = self._check_fields(fields, local=principal.local)
            if checked['visibility'] == 'owner' and not principal.account:
                raise AssetError(503, 'Your owner account could not be confirmed; choose private or site.')
            wanted = fields.get('store')
            if wanted is None and replacing and KIND_OF_TYPE[replacing['asset_type']] == KIND_OF_TYPE[checked['asset_type']]:
                wanted = self.store_of(replacing)  # a new file for an asset stays in its store
            store = self.stores.for_type(checked['asset_type'], wanted)
            self.stores.pool(store)  # a store that cannot be reached now is said before any part is sent
            self._check_room(owner, checked['size'], replacing, store)
            now = self.clock()
            upload = {
                'id': 'u-' + secrets.token_hex(12), 'owner_key': owner.key,
                'owner': {'kind': owner.kind, 'id': owner.id}, 'owner_ns': owner.namespace,
                'writer_agent_id': principal.agent_id, 'account': principal.account if owner.kind != 'user' else owner.id,
                'replace': replacing['id'] if replacing else None, 'received': [],
                'parts': max(1, math.ceil(checked['size'] / PART_BYTES)), 'created': now,
                'expires': now + self.limits.upload_seconds, 'store': store, **checked,
            }
            self._save(UPLOADS, upload)
            return {'upload_id': upload['id'], 'part_bytes': PART_BYTES, 'parts': upload['parts'],
                    'expires_at': _iso(upload['expires'])}

    def put_part(self, principal: Principal, upload_id: Any, index: Any, data: bytes) -> Dict[str, Any]:
        """Store one part. The last missing part checks the whole file and makes the asset ready."""
        with self.lock:
            upload = self._upload(upload_id)
            if not upload or upload['expires'] <= self.clock() or not self._same_writer(upload, principal):
                raise AssetError(404, 'No such upload.')
            if type(index) is not int or not 0 <= index < upload['parts']:
                raise AssetError(422, 'Invalid part number.')
            expected = PART_BYTES if index < upload['parts'] - 1 else upload['size'] - PART_BYTES * (upload['parts'] - 1)
            if len(data) != expected:
                raise AssetError(422, f'Part {index} must be {expected} bytes.')
            if index == 0 and not SIGNATURES[upload['media_type']](data[:65536]):
                self._drop_upload(upload)
                raise AssetError(415, f"The file is not {upload['media_type']}.")
            self.blobs.put_blob(f"uploads/{upload['id']}/{index:05d}", [data])
            upload['received'] = sorted(set(upload['received']) | {index})
            if len(upload['received']) < upload['parts']:
                self._save(UPLOADS, upload)
                return {'upload_id': upload['id'], 'received': len(upload['received']), 'parts': upload['parts']}
            return {'upload_id': upload['id'], 'received': upload['parts'], 'parts': upload['parts'],
                    'asset': self._finish(upload)}

    def put(self, principal: Principal, fields: Mapping[str, Any], data: bytes) -> Dict[str, Any]:
        """Keep a whole file in one call (any size the parts allow); returns the asset record."""
        fields = {**fields, 'size': len(data), 'sha256': hashlib.sha256(data).hexdigest()}
        started = self.begin(principal, fields)
        result: Dict[str, Any] = {}
        for index in range(started['parts']):
            result = self.put_part(principal, started['upload_id'], index, data[index * PART_BYTES:(index + 1) * PART_BYTES])
        return result['asset']

    @staticmethod
    def _same_writer(upload: Mapping[str, Any], principal: Principal) -> bool:
        owner = upload['owner']
        if owner['kind'] == 'local':
            return principal.local
        if owner['kind'] == 'user':
            return principal.user_id == owner['id']
        return bool(principal.agent_id) and principal.agent_id == upload['writer_agent_id'] or (
            owner['kind'] == 'site' and principal.site_owner)

    def _parts(self, upload: Mapping[str, Any]) -> Iterator[bytes]:
        for index in range(upload['parts']):
            part = self.blobs.read_blob(f"uploads/{upload['id']}/{index:05d}")
            if part is None:
                raise AssetError(409, 'A part of the upload is missing; start again.')
            yield part

    def _drop_upload(self, upload: Mapping[str, Any]) -> None:
        for key in self.blobs.list_blobs(f"uploads/{upload['id']}/"):
            self.blobs.delete_blob(key)
        self.meta.delete_row(UPLOADS, upload['id'])

    def _finish(self, upload: Dict[str, Any]) -> Dict[str, Any]:
        digest, size = hashlib.sha256(), 0
        for part in self._parts(upload):
            digest.update(part)
            size += len(part)
        if size != upload['size'] or digest.hexdigest() != upload['sha256']:
            self._drop_upload(upload)
            raise AssetError(422, 'The file does not match its size and sha256; start again.')
        key = f"assets/{upload['owner_ns']}/{upload['sha256']}"
        store = upload.get('store') or self.store_of(upload)
        pool = self.stores.pool(store)
        if pool.blob_size(key) != size:
            pool.put_blob(key, self._parts(upload))
        now = self.clock()
        old = self.record(upload['replace']) if upload.get('replace') else None
        record = {
            'id': old['id'] if old else 'a-' + secrets.token_hex(12),
            'revision': old['revision'] + 1 if old else 1,
            'created_at': old['created_at'] if old else now, 'updated_at': now, 'status': 'ready', 'store': store,
            **{k: upload[k] for k in ('owner_key', 'owner', 'owner_ns', 'writer_agent_id', 'account', 'asset_type',
                                      'media_type', 'size', 'sha256', 'name', 'description', 'tags', 'labels',
                                      'source_ref', 'visibility', 'expires_at')},
        }
        self._save(ASSETS, record)
        self._drop_upload(upload)
        if old and (old['sha256'] != record['sha256'] or self.store_of(old) != store):
            self._release_blob(old)
        return record

    def _release_blob(self, record: Mapping[str, Any]) -> None:
        """Remove a record's bytes unless another asset of the same owner holds the same file in the same store. A store
        that cannot be reached now keeps them; the sweep removes them once it can."""
        store = self.store_of(record)
        others = [r for r in self._rows(ASSETS, {'owner_key': record['owner_key']})
                  if r['id'] != record['id'] and r.get('sha256') == record['sha256'] and self.store_of(r) == store]
        if not others:
            try:
                self.stores.pool(store).delete_blob(self._blob_key(record))
            except AssetError:
                pass

    def update(self, principal: Principal, asset_id: Any, changes: Mapping[str, Any]) -> Dict[str, Any]:
        """Change name, description, tags, labels, visibility, expires_at or source_ref."""
        allowed = set(DETAILS)
        if not changes or set(changes) - allowed:
            raise AssetError(422, 'Change only: ' + ', '.join(sorted(allowed)) + '.')
        with self.lock:
            record = self.readable(asset_id, principal)
            if not self.may_change(record, principal):
                raise AssetError(403, 'Only the owner changes an asset.')
            details = self._check_details(changes, local=principal.local, creating=False)
            if details.get('visibility') == 'owner' and not record.get('account'):
                raise AssetError(422, "This asset's owner account is unknown; choose private or site.")
            record.update(details, updated_at=self.clock())
            self._save(ASSETS, record)
            return record

    def delete(self, principal: Principal, asset_id: Any) -> bool:
        """Remove an asset and, when nothing else holds them, its bytes. Nothing of it is kept."""
        with self.lock:
            record = self.record(asset_id)
            if not record or not self.may_delete(record, principal):
                raise AssetError(404, 'No such asset.')
            if self.is_collection(record):
                self._drop_collection(record)  # its store must be reachable: a table left behind would hold its rows
            self.meta.delete_row(ASSETS, record['id'])
            if not self.is_collection(record):
                self._release_blob(record)
            return True

    # ---- reading ---------------------------------------------------------------------------------------------

    def read(self, principal: Principal, asset_id: Any, offset: Any = 0, length: Any = PART_BYTES) -> Tuple[Dict[str, Any], bytes]:
        """The record and up to `length` (≤ PART_BYTES) bytes from `offset`."""
        if type(offset) is not int or offset < 0 or type(length) is not int or not 0 < length <= PART_BYTES:
            raise AssetError(422, f'Read 1 to {PART_BYTES} bytes from a non-negative offset.')
        record = self.readable(asset_id, principal)
        if self.is_collection(record):
            raise AssetError(422, f"A {record['asset_type']} has no file to read; query it instead.")
        if offset > record['size']:
            raise AssetError(416, 'The offset is past the end of the asset.')
        data = self._pool_of(record).read_blob(self._blob_key(record), offset, length)
        if data is None:
            raise AssetError(503, "The asset's bytes are unavailable.")
        return record, data

    def list(self, principal: Principal, *, scope: str, owner: str = 'agent', asset_type: Optional[str] = None,
             tag: Optional[str] = None, name: Optional[str] = None, limit: int = 20, cursor: Optional[str] = None,
             kind: Optional[str] = None, store: Optional[str] = None, maximum: int = LIST_LIMIT) -> Dict[str, Any]:
        """Assets in `scope`: 'mine' (what this caller owns as `owner`) or 'site' (shared with the whole site), at
        most LIST_LIMIT at a time, newest first. `kind` (files, media, database, vectors, graph) and `store` (a store
        id) narrow it to one kind of store or one store."""
        from prompits.core.asset_collections import COLLECTIONS
        from prompits.core.asset_stores import KIND_OF_TYPE, KINDS
        if type(limit) is not int or not 1 <= limit <= maximum:
            raise AssetError(422, f'List 1 to {maximum} assets at a time.')
        if asset_type is not None and asset_type not in TYPES and asset_type not in COLLECTIONS:
            raise AssetError(422, 'Unknown asset type.')
        if kind is not None and kind not in KINDS:
            raise AssetError(422, 'Unknown kind of store.')
        if store is not None:
            self.stores.get(store)
        if tag is not None and (not isinstance(tag, str) or not TAG.fullmatch(tag)):
            raise AssetError(422, 'Invalid tag.')
        name = _short_text(name, 'name filter', 200).lower() if name is not None else ''
        try:
            start = int(cursor or 0)
        except (TypeError, ValueError):
            raise AssetError(422, 'Invalid cursor.') from None
        if scope == 'mine':
            rows = self._rows(ASSETS, {'owner_key': self.owner_for(principal, owner).key})
        elif scope == 'site' and principal.verified and not principal.local:
            rows = self._rows(ASSETS, {'visibility': 'site'})
        else:
            raise AssetError(422, "Scope is 'mine'" + ("" if principal.local else " or 'site'") + '.')
        rows = [r for r in rows if r.get('status') == 'ready' and not self._expired(r) and self.may_read(r, principal)
                and (asset_type is None or r['asset_type'] == asset_type) and (tag is None or tag in r['tags'])
                and (not name or name in r['name'].lower())
                and (kind is None or KIND_OF_TYPE.get(r['asset_type']) == kind)
                and (store is None or self.store_of(r) == store)]
        rows.sort(key=lambda r: (-r['updated_at'], r['id']))
        page = rows[start:start + limit]
        following = start + limit if start + limit < len(rows) else None
        return {'assets': page, 'next_cursor': str(following) if following is not None else None}

    def tagged(self, tag: str, *, asset_type: Optional[str] = None, owner_kind: Optional[str] = None) -> List[Dict[str, Any]]:
        """Every ready, unexpired asset carrying `tag`, of every owner, newest first, without any access check (like
        record()). For the store's own agent when it decides itself who may see each one, as AssetStorage's Phema
        library does with Plaza's lists; a caller is shown only what that decision allows, through public_view."""
        if not isinstance(tag, str) or not TAG.fullmatch(tag):
            raise AssetError(422, 'Invalid tag.')
        rows = [r for r in self._rows(ASSETS, {'asset_type': asset_type} if asset_type else None)
                if r.get('status') == 'ready' and not self._expired(r) and tag in (r.get('tags') or [])
                and (owner_kind is None or r['owner']['kind'] == owner_kind)]
        rows.sort(key=lambda r: (-r['updated_at'], r['id']))
        return rows

    def content(self, record: Mapping[str, Any], limit: int) -> bytes:
        """The whole file of an asset record of at most `limit` bytes, without any access check (see tagged())."""
        if self.is_collection(record):
            raise AssetError(422, f"A {record['asset_type']} has no file to read.")
        if record['size'] > limit:
            raise AssetError(413, f'The asset is larger than {limit} bytes.')
        data = self._pool_of(record).read_blob(self._blob_key(record), 0, record['size'])
        if data is None or len(data) != record['size']:
            raise AssetError(503, "The asset's bytes are unavailable.")
        return data

    # ---- collections: tables, vector sets, graphs ------------------------------------------------------------

    def create_collection(self, principal: Principal, fields: Mapping[str, Any]) -> Dict[str, Any]:
        """Make an empty table (`columns`), vector set (`dimensions`, `metric`) or graph, with the details a file has
        (name, description, tags, labels, visibility, expires_at, source_ref), an `owner` and a `store`."""
        from prompits.core import asset_collections as C
        asset_type = fields.get('asset_type')
        if asset_type not in C.COLLECTIONS:
            raise AssetError(422, 'A collection is a table, vectors or graph.')
        allowed = {'asset_type', 'owner', 'store', 'columns', 'dimensions', 'metric', *DETAILS}
        if set(fields) - allowed:
            raise AssetError(422, 'Unexpected fields: ' + ', '.join(sorted(set(fields) - allowed)) + '.')
        with self.lock:
            owner = self.owner_for(principal, str(fields.get('owner') or 'agent'))
            details = self._check_details(fields, local=principal.local, creating=True)
            if details['visibility'] == 'owner' and not principal.account:
                raise AssetError(503, 'Your owner account could not be confirmed; choose private or site.')
            spec: Dict[str, Any] = {}
            if asset_type == 'table':
                spec['columns'] = C.check_columns(fields.get('columns'))
            elif asset_type == 'vectors':
                dimensions, metric = fields.get('dimensions'), fields.get('metric', 'cosine')
                if type(dimensions) is not int or not 1 <= dimensions <= 4096:
                    raise AssetError(422, 'A vector set has 1 to 4096 dimensions.')
                if metric not in C.METRICS:
                    raise AssetError(422, 'The metric is one of: ' + ', '.join(C.METRICS) + '.')
                spec.update(dimensions=dimensions, metric=metric)
            elif set(fields) & {'columns', 'dimensions', 'metric'}:
                raise AssetError(422, 'A graph has no columns or dimensions.')
            store = self.stores.for_type(asset_type, fields.get('store'))
            pool = self.stores.pool(store)
            self._check_room(owner, 0, None, store, upload=False)
            now = self.clock()
            record = {
                'id': 'a-' + secrets.token_hex(12), 'revision': 1, 'created_at': now, 'updated_at': now,
                'status': 'ready', 'store': store, 'owner_key': owner.key, 'owner': {'kind': owner.kind, 'id': owner.id},
                'owner_ns': owner.namespace, 'writer_agent_id': principal.agent_id,
                'account': principal.account if owner.kind != 'user' else owner.id, 'asset_type': asset_type,
                'media_type': C.COLLECTIONS[asset_type]['media'], 'size': 0, 'sha256': '', 'items': 0,
                **spec, **details,
            }
            name = C.physical(record)
            if asset_type == 'table':
                made = self._collection_call(pool._CreateTable, name, C.table_schema(record))
                if made is False:
                    raise AssetError(503, 'The store could not make the table.')
            elif asset_type == 'vectors':
                self._collection_call(pool.vector_create, name, spec['dimensions'], spec['metric'])
            else:
                self._collection_call(pool.graph_create, name)
            self._save(ASSETS, record)
            return record

    @staticmethod
    def _collection_call(fn: Callable, *args: Any, **kwargs: Any) -> Any:
        """A pool operation on a collection, its refusals as AssetErrors."""
        try:
            return fn(*args, **kwargs)
        except AssetError:
            raise
        except NotImplementedError:
            raise AssetError(501, "This store's backend cannot do that.") from None
        except KeyError:
            raise AssetError(409, 'The collection is missing from its store.') from None
        except ValueError as exc:
            raise AssetError(422, str(exc)[:300]) from None
        except Exception as exc:  # a database that stopped answering
            raise AssetError(503, 'The store did not answer: ' + str(exc)[:160]) from None

    def _collection(self, principal: Principal, asset_id: Any, asset_type: str, *, write: bool) -> Dict[str, Any]:
        record = self.readable(asset_id, principal)
        if record['asset_type'] != asset_type:
            raise AssetError(422, f'That asset is not a {asset_type}.')
        if write and not self.may_change(record, principal):
            raise AssetError(403, 'Only the owner changes an asset.')
        return record

    def _wrote(self, record: Dict[str, Any], written: List[Any], items: int, **counts: int) -> None:
        from prompits.core.asset_collections import grow
        grow(record, written, items)
        record.update(counts, revision=record['revision'] + 1, updated_at=self.clock())
        self._save(ASSETS, record)

    def rows_put(self, principal: Principal, asset_id: Any, rows: Any = None, delete: Any = None) -> Dict[str, Any]:
        """Write rows (a row with an existing id replaces it) and delete rows by id."""
        from prompits.core import asset_collections as C
        with self.lock:
            record = self._collection(principal, asset_id, 'table', write=True)
            rows, ids = C.check_rows(record['columns'], rows or []), C.check_ids(delete, 'rows')
            pool, name = self._pool_of(record), C.physical(record)
            if self._collection_call(pool.count_rows, name) + len(rows) > C.MAX_ROWS:
                raise AssetError(507, f'A table holds up to {C.MAX_ROWS} rows.')
            self._check_room(Owner(**record['owner']), C.estimate(record, rows), None, self.store_of(record),
                             upload=False, new_asset=False)
            if rows and self._collection_call(pool._InsertMany, name, rows) is False:
                raise AssetError(503, 'The store could not write the rows.')
            deleted = sum(1 for row_id in ids if self._collection_call(pool.delete_row, name, row_id))
            items = self._collection_call(pool.count_rows, name)
            self._wrote(record, rows, items)
            return {'written': len(rows), 'deleted': deleted, 'items': items, 'asset': record}

    def rows_query(self, principal: Principal, asset_id: Any, *, filters: Any = None, order_by: Any = None,
                   descending: Any = False, offset: Any = None, limit: Any = None) -> Dict[str, Any]:
        """A page of rows matching every filter ({column, op, value}), sorted by `order_by`, with the total."""
        from prompits.core import asset_collections as C
        record = self._collection(principal, asset_id, 'table', write=False)
        checked = C.check_filters(record['columns'], filters)
        if order_by is not None and order_by not in {c['name'] for c in record['columns']} | {'id'}:
            raise AssetError(422, 'Sort by one of the columns.')
        if type(descending) is not bool:
            raise AssetError(422, 'descending is true or false.')
        offset, limit = C.page(offset, 0, 10 ** 9, 'offset'), max(1, C.page(limit, 50, C.QUERY_LIMIT, 'limit'))
        pool, name = self._pool_of(record), C.physical(record)
        rows = self._collection_call(pool.select_rows, name, filters=checked, order_by=order_by, descending=descending,
                                     offset=offset, limit=limit)
        total = self._collection_call(pool.count_rows, name, filters=checked)
        following = offset + len(rows)
        return {'columns': [dict(c) for c in record['columns']], 'rows': [C.decode_row(record, r) for r in rows],
                'total': total, 'next_offset': following if following < total else None, 'asset': record}

    def vectors_put(self, principal: Principal, asset_id: Any, items: Any = None, delete: Any = None) -> Dict[str, Any]:
        """Write vectors ({id, vector, metadata}; an existing id is replaced) and delete vectors by id."""
        from prompits.core import asset_collections as C
        with self.lock:
            record = self._collection(principal, asset_id, 'vectors', write=True)
            items, ids = C.check_vector_items(items or [], record['dimensions']), C.check_ids(delete, 'vectors')
            pool, name = self._pool_of(record), C.physical(record)
            self._check_room(Owner(**record['owner']), C.estimate(record, items), None, self.store_of(record),
                             upload=False, new_asset=False)
            written = self._collection_call(pool.vector_put, name, items) if items else 0
            deleted = self._collection_call(pool.vector_delete, name, ids) if ids else 0
            info = self._collection_call(pool.vector_info, name) or {}
            self._wrote(record, items, int(info.get('count', 0)))
            return {'written': written, 'deleted': deleted, 'items': record['items'], 'asset': record}

    def vectors_search(self, principal: Principal, asset_id: Any, *, vector: Any = None, like: Any = None,
                       where: Any = None, limit: Any = None, offset: Any = None) -> Dict[str, Any]:
        """The vectors nearest `vector`, or nearest the vector `like` names (itself left out), best first; with neither,
        a page of the set in id order with its total. `where` keeps those whose metadata has these values."""
        from prompits.core import asset_collections as C
        record = self._collection(principal, asset_id, 'vectors', write=False)
        pool, name = self._pool_of(record), C.physical(record)
        if where is not None and (not isinstance(where, Mapping) or len(where) > 10 or any(
                isinstance(v, (dict, list)) for v in where.values())):
            raise AssetError(422, 'where is up to 10 metadata values to match.')
        if vector is None and like is None:
            offset, limit = C.page(offset, 0, 10 ** 9, 'offset'), max(1, C.page(limit, 50, C.QUERY_LIMIT, 'limit'))
            items = self._collection_call(pool.vector_list, name, offset=offset, limit=limit)
            total = int((self._collection_call(pool.vector_info, name) or {}).get('count', 0))
            following = offset + len(items)
            return {'items': items, 'total': total, 'next_offset': following if following < total else None,
                    'asset': record}
        limit = max(1, C.page(limit, 10, 100, 'limit'))
        if like is not None:
            if not isinstance(like, str) or not C.ROW_ID.fullmatch(like):
                raise AssetError(422, 'like names a vector by its id.')
            found = self._collection_call(pool.vector_get, name, [like])
            if not found:
                raise AssetError(404, 'No such vector.')
            vector = found[0]['vector']
        query = C.check_vector(vector, record['dimensions'])
        hits = self._collection_call(pool.vector_search, name, query, limit=min(100, limit + (1 if like else 0)),
                                     where=dict(where) if where else None)
        hits = [hit for hit in hits if hit['id'] != like][:limit]
        return {'items': hits, 'metric': record['metric'], 'asset': record}

    def graph_put(self, principal: Principal, asset_id: Any, *, nodes: Any = None, edges: Any = None,
                  delete_nodes: Any = None, delete_edges: Any = None) -> Dict[str, Any]:
        """Write nodes, then edges between existing nodes; delete edges, then nodes (with their edges), by id."""
        from prompits.core import asset_collections as C
        with self.lock:
            record = self._collection(principal, asset_id, 'graph', write=True)
            nodes, edges = C.check_nodes(nodes), C.check_edges(edges)
            node_ids, edge_ids = C.check_ids(delete_nodes, 'nodes'), C.check_ids(delete_edges, 'edges')
            pool, name = self._pool_of(record), C.physical(record)
            self._check_room(Owner(**record['owner']), C.estimate(record, nodes + edges), None, self.store_of(record),
                             upload=False, new_asset=False)
            written = (self._collection_call(pool.graph_put_nodes, name, nodes) if nodes else 0) + (
                self._collection_call(pool.graph_put_edges, name, edges) if edges else 0)
            deleted = (self._collection_call(pool.graph_delete_edges, name, edge_ids) if edge_ids else 0) + (
                self._collection_call(pool.graph_delete_nodes, name, node_ids) if node_ids else 0)
            info = self._collection_call(pool.graph_info, name) or {}
            counts = {'nodes': int(info.get('nodes', 0)), 'edges': int(info.get('edges', 0))}
            self._wrote(record, nodes + edges, counts['nodes'] + counts['edges'], **counts)
            return {'written': written, 'deleted': deleted, 'items': record['items'], 'asset': record}

    def graph_query(self, principal: Principal, asset_id: Any, query: Any, *, label: Any = None, node: Any = None,
                    source: Any = None, target: Any = None, direction: Any = 'both', max_depth: Any = 4,
                    offset: Any = None, limit: Any = None) -> Dict[str, Any]:
        """`nodes` (by label) or `edges` (by label, touching `node`), a page in id order; `neighbors` of `node`
        (direction out, in or both; edges with `label`); or the shortest `path` from `source` to `target`."""
        from prompits.core import asset_collections as C
        record = self._collection(principal, asset_id, 'graph', write=False)
        pool, name = self._pool_of(record), C.physical(record)
        label = C.optional_text(label, 'label')
        if query in ('nodes', 'edges'):
            offset, limit = C.page(offset, 0, 10 ** 9, 'offset'), max(1, C.page(limit, 50, C.QUERY_LIMIT, 'limit'))
            if query == 'nodes':
                items = self._collection_call(pool.graph_nodes, name, label=label, offset=offset, limit=limit)
            else:
                node = C.optional_text(node, 'node', 200)
                items = self._collection_call(pool.graph_edges, name, label=label, node=node, offset=offset, limit=limit)
            return {query: items, 'next_offset': offset + len(items) if len(items) == limit else None, 'asset': record}
        if query == 'neighbors':
            if direction not in ('out', 'in', 'both'):
                raise AssetError(422, 'direction is out, in or both.')
            found = self._collection_call(pool.graph_neighbors, name, C.optional_text(node, 'node', 200) or '',
                                          direction=direction, label=label, limit=max(1, C.page(limit, 100, 500, 'limit')))
            return {**found, 'asset': record}
        if query == 'path':
            if type(max_depth) is not int or not 1 <= max_depth <= 6:
                raise AssetError(422, 'max_depth is 1 to 6.')
            path = self._collection_call(pool.graph_path, name, C.optional_text(source, 'source', 200) or '',
                                         C.optional_text(target, 'target', 200) or '', max_depth=max_depth, label=label)
            return {'path': path, 'asset': record}
        raise AssetError(422, 'query is nodes, edges, neighbors or path.')

    def _drop_collection(self, record: Mapping[str, Any]) -> None:
        from prompits.core.asset_collections import physical
        pool, name = self._pool_of(record), physical(record)
        drop = {'table': 'drop_table', 'vectors': 'vector_drop', 'graph': 'graph_drop'}[record['asset_type']]
        self._collection_call(getattr(pool, drop), name)

    def store_in_use(self, store_id: str) -> int:
        """How many assets and open uploads a store holds."""
        assets = sum(1 for r in self._rows(ASSETS) if self.store_of(r) == store_id)
        return assets + sum(1 for u in self._rows(UPLOADS) if u.get('store') == store_id and u.get('expires', 0) > self.clock())

    def kind_counts(self, owner: Owner) -> Dict[str, int]:
        """How many ready assets `owner` keeps in each kind of store."""
        from prompits.core.asset_stores import KIND_OF_TYPE, KINDS
        counts = {kind: 0 for kind in KINDS}
        for record in self._rows(ASSETS, {'owner_key': owner.key}):
            if record.get('status') == 'ready' and not self._expired(record):
                counts[KIND_OF_TYPE.get(record['asset_type'], 'files')] += 1
        return counts

    def store_usage(self) -> Dict[str, Dict[str, int]]:
        """Assets and bytes in each store, every owner together."""
        used: Dict[str, Dict[str, int]] = {}
        for record in self._rows(ASSETS):
            if record.get('status') == 'ready':
                row = used.setdefault(self.store_of(record), {'assets': 0, 'bytes': 0})
                row['assets'] += 1
                row['bytes'] += int(record.get('size') or 0)
        return used

    # ---- housekeeping ----------------------------------------------------------------------------------------

    def owners(self, kind: str) -> List[str]:
        """The ids of every owner of `kind` that keeps an asset or an upload here."""
        found = {str((r.get('owner') or {}).get('id') or '') for r in self._rows(ASSETS) if (r.get('owner') or {}).get('kind') == kind}
        found |= {str((u.get('owner') or {}).get('id') or '') for u in self._rows(UPLOADS) if (u.get('owner') or {}).get('kind') == kind}
        return sorted(found - {''})

    def agent_accounts(self) -> List[str]:
        """The owner accounts recorded for the agents that keep assets or uploads here (each record keeps the account
        its agent's Plaza named when it was kept)."""
        found = {str(r.get('account') or '') for table in (ASSETS, UPLOADS) for r in self._rows(table)
                 if (r.get('owner') or {}).get('kind') == 'agent'}
        return sorted(found - {''})

    def forget_owner(self, owner: Owner) -> List[Dict[str, Any]]:
        """Remove everything `owner` keeps here, whatever its visibility: its assets (a collection's table dropped, a
        file's bytes released) and its uploads. Returns the records removed. A collection whose store cannot be reached
        now stays; asked again, this removes it once it can."""
        with self.lock:
            return self._forget(self._rows(ASSETS, {'owner_key': owner.key}), self._rows(UPLOADS, {'owner_key': owner.key}))

    def forget_agents_of(self, account: str) -> List[Dict[str, Any]]:
        """Remove, as forget_owner does, every asset and upload an agent kept here for `account`: those whose record
        names it as their agent's owner account. Assets of agents whose account was not known stay."""
        if not account:
            return []

        def theirs(record):
            return (record.get('owner') or {}).get('kind') == 'agent' and record.get('account') == account
        with self.lock:
            return self._forget([r for r in self._rows(ASSETS) if theirs(r)], [u for u in self._rows(UPLOADS) if theirs(u)])

    def _forget(self, assets, uploads) -> List[Dict[str, Any]]:
        removed = []
        for record in assets:
            if self.is_collection(record):
                try:
                    self._drop_collection(record)
                except AssetError:
                    continue
            self.meta.delete_row(ASSETS, record['id'])
            if not self.is_collection(record):
                self._release_blob(record)
            removed.append(record)
        for upload in uploads:
            self._drop_upload(upload)
        return removed

    def sweep(self) -> Dict[str, int]:
        """Remove expired assets, abandoned uploads and bytes no asset holds any more."""
        removed = {'assets': 0, 'uploads': 0, 'blobs': 0}
        with self.lock:
            now = self.clock()
            for record in self._rows(ASSETS):
                if self._expired(record):
                    if self.is_collection(record):
                        try:
                            self._drop_collection(record)
                        except AssetError:
                            continue  # its store is not reachable now: the next sweep tries again
                    self.meta.delete_row(ASSETS, record['id'])
                    if not self.is_collection(record):
                        self._release_blob(record)
                    removed['assets'] += 1
            open_uploads = set()
            for upload in self._rows(UPLOADS):
                if upload.get('expires', 0) <= now:
                    self._drop_upload(upload)
                    removed['uploads'] += 1
                else:
                    open_uploads.add(upload['id'])
            # Bytes no asset holds, in each blob pool made so far (stores sharing a pool are swept together).
            records = [r for r in self._rows(ASSETS) if not self.is_collection(r)]
            pools: Dict[int, Tuple[Pool, set]] = {}
            for store_id, pool in self.stores.opened().items():
                if pool.supports_blobs():
                    pools.setdefault(id(pool), (pool, set()))[1].add(store_id)
            for pool, store_ids in pools.values():
                held = {self._blob_key(r) for r in records if self.store_of(r) in store_ids}
                for key in pool.list_blobs('assets/'):
                    if key not in held:
                        pool.delete_blob(key)
                        removed['blobs'] += 1
            for key in self.blobs.list_blobs('uploads/'):
                if key.split('/')[1] not in open_uploads:
                    self.blobs.delete_blob(key)
                    removed['blobs'] += 1
        return removed


def public_view(record: Mapping[str, Any], principal: Principal) -> Dict[str, Any]:
    """What a caller sees of an asset: never the owner's id, the account or storage paths. `store` is the store's id
    and `kind` its kind; a table, vector set or graph also says what it holds (asset_collections.describe)."""
    from prompits.core.asset_collections import describe
    from prompits.core.asset_stores import KIND_OF_TYPE
    view = {
        'asset_id': record['id'], 'asset_type': record['asset_type'], 'media_type': record['media_type'],
        'name': record['name'], 'description': record.get('description', ''), 'tags': list(record.get('tags') or []),
        'labels': dict(record.get('labels') or {}), 'size': record['size'], 'sha256': record.get('sha256', ''),
        'revision': record['revision'], 'visibility': record['visibility'], 'owner_kind': record['owner']['kind'],
        'mine': AssetStore.is_owner(record, principal), 'source_ref': record.get('source_ref', ''),
        'created_at': _iso(record['created_at']), 'updated_at': _iso(record['updated_at']),
        'expires_at': _iso(record['expires_at']) if record.get('expires_at') else None,
        'store': AssetStore.store_of(record), 'kind': KIND_OF_TYPE.get(record['asset_type'], 'files'),
    }
    if AssetStore.is_collection(record):
        view.update(describe(record))
    return view


def encode(data: bytes) -> str:
    return base64.b64encode(data).decode('ascii')


def decode(text: Any, limit: int = PART_BYTES) -> bytes:
    """Base64 text to bytes, at most `limit` of them."""
    if not isinstance(text, str) or len(text) > 4 * math.ceil(limit / 3):
        raise AssetError(413, f'A part is at most {limit} bytes.')
    try:
        return base64.b64decode(text, validate=True)
    except (ValueError, TypeError):
        raise AssetError(422, 'Send the part as base64.') from None
