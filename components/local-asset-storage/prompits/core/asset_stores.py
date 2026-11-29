"""Stores: where an AssetStore keeps each kind of asset, each store on one prompits pool.

A store is one kind on one backend:

| Kind | Holds | The pool must have | Backends |
|---|---|---|---|
| files | documents, data, archives | BLOB | filesystem, sqlite |
| media | pictures, audio, video | BLOB | filesystem, sqlite |
| database | tables of typed rows | TABLE | sqlite, postgres, supabase |
| vectors | vector sets: embeddings with metadata, nearest search | VECTOR | sqlite, postgres |
| graph | graphs: nodes and edges with labels and properties | GRAPH | sqlite, postgres |

Every kind has a built-in store whose id is the kind's name, so a store works with no setup: files and media on the
AssetStore's own blob pool, database, vectors and graph each in a SQLite file under `collections_root`. Built-in stores
are never removed and never change backend. Added stores (`s-<hex>`) keep their data in a folder (filesystem, sqlite)
or behind a named connection (postgres, supabase). A connection's settings (its address and password) come from the
store's configuration only: they are never taken from a call and never shown, only the connection's name and state.

An added store can change its backend, folder or connection, or be removed, only while it holds nothing. Any store may
be the default of its kind; new assets of that kind go there unless a call names another store of the same kind.

The stores' list is kept in `config_path` (JSON). This module only decides and remembers; who may change stores is the
agent's decision (an AssetStore's owner on a site, this computer's user on a local store).
"""
from __future__ import annotations

import json
import os
import re
import secrets
import shutil
import threading
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Mapping, Optional

from prompits.core.asset_store import AssetError
from prompits.core.pool import Pool, PoolCap

KINDS = ('files', 'media', 'database', 'vectors', 'graph')
NEEDS = {'files': PoolCap.BLOB, 'media': PoolCap.BLOB, 'database': PoolCap.TABLE, 'vectors': PoolCap.VECTOR,
         'graph': PoolCap.GRAPH}
BACKENDS = {'files': ('filesystem', 'sqlite'), 'media': ('filesystem', 'sqlite'),
            'database': ('sqlite', 'postgres', 'supabase'), 'vectors': ('sqlite', 'postgres'), 'graph': ('sqlite', 'postgres')}
CONNECTED = ('postgres', 'supabase')
# The library each database backend needs, and the pool module that uses it: a backend whose library is not installed
# here (Local AssetStorage installs neither) is not offered.
LIBRARIES = {'postgres': ('psycopg', 'prompits.pools.postgres'), 'supabase': ('supabase', 'prompits.pools.supabase')}
BACKEND_NAMES = {'filesystem': 'File store', 'sqlite': 'SQLite', 'postgres': 'PostgreSQL', 'supabase': 'Supabase'}
# The kind of store each asset type goes to.
KIND_OF_TYPE = {'image': 'media', 'audio': 'media', 'video': 'media', 'document': 'files', 'data': 'files',
                'archive': 'files', 'table': 'database', 'vectors': 'vectors', 'graph': 'graph'}
MAX_STORES = 20
STORE_ID = re.compile(r'^s-[0-9a-f]{12}$')
CONNECTION = re.compile(r'^[A-Za-z0-9][A-Za-z0-9 _.-]{0,39}$')
FOLDER = 'Retis AssetStorage'  # an added store's data goes in <folder>/Retis AssetStorage/stores/<id>
RETRY_SECONDS = 30.0


def backend_ready(backend: str) -> bool:
    """Whether this AssetStorage can use `backend`: its library and pool module are installed."""
    if backend not in LIBRARIES:
        return backend in BACKEND_NAMES
    import importlib.util
    try:
        return all(importlib.util.find_spec(name) is not None for name in LIBRARIES[backend])
    except (ImportError, ValueError):
        return False


def _complete(connection: Mapping[str, Any]) -> bool:
    """A connection names everything its pool needs, so a pool never falls back to the process environment."""
    if connection.get('backend') == 'postgres':
        return isinstance(connection.get('dsn'), str) and bool(connection['dsn'].strip())
    return all(isinstance(connection.get(key), str) and connection[key].strip() for key in ('url', 'key'))


def unmounted_drive(folder: Path) -> bool:
    """Whether `folder` is under a drive mount point (/Volumes, /media, /mnt) while no drive is mounted there: a folder
    a disconnected drive left behind, which is on this computer's own disk."""
    folder = Path(os.path.realpath(folder))
    if not folder.parts[1:2] or folder.parts[1] not in ('Volumes', 'media', 'mnt'):
        return False
    place = folder
    while place != place.parent and not os.path.ismount(place):
        place = place.parent
    return place == place.parent


# Network file systems: their locking does not suit SQLite, so their folders are not offered.
NETWORK_FILE_SYSTEMS = {'smbfs', 'nfs', 'nfs4', 'afpfs', 'webdav', 'cifs', 'smb3', 'fuse.sshfs', 'sshfs'}


def network_mounts() -> set:
    """The folders where a network share is mounted, from the mount table; none when it cannot be read."""
    import subprocess
    try:
        listed = subprocess.run(['mount'], capture_output=True, text=True, timeout=2, check=False).stdout
    except (OSError, subprocess.SubprocessError):
        return set()
    found = set()
    for line in listed.splitlines():
        # macOS: "//user@host/share on /Volumes/x (smbfs, ...)"; Linux: "host:/x on /mnt/x type nfs4 (...)"
        if ' on ' not in line:
            continue
        place = line.split(' on ', 1)[1]
        kind = place.split(' type ', 1)[1].split()[0] if ' type ' in place else place.rsplit(' (', 1)[-1].split(',')[0].rstrip(')')
        if kind in NETWORK_FILE_SYSTEMS:
            found.add((place.split(' type ', 1)[0] if ' type ' in place else place.rsplit(' (', 1)[0]).strip())
    return found


def connected_drives() -> List[str]:
    """Drives connected to this computer besides its own disk: macOS /Volumes (its own disk is a link there), Linux
    /media/<user>/<drive> and /mnt, Windows drive letters other than C:. Hidden and system entries, folders where
    nothing is mounted now and network shares are left out."""
    found, shared = [], network_mounts()
    for base, depth in (('/Volumes', 1), ('/media', 2), ('/mnt', 1)):
        level = [Path(base)] if Path(base).is_dir() else []
        for _ in range(depth):
            level = [item for folder in level for item in sorted(folder.iterdir())
                     if item.is_dir() and not item.is_symlink() and not item.name.startswith(('.', 'com.apple.'))]
        found += [str(item) for item in level if os.path.ismount(item) and str(item) not in shared]
    if os.name == 'nt':
        found += [f'{letter}:\\' for letter in 'DEFGHIJKLMNOPQRSTUVWXYZ' if Path(f'{letter}:\\').exists()]
    return found[:16]


def _name(value: Any, field: str = 'name') -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > 60 or any(ord(c) < 32 for c in value):
        raise AssetError(422, f'Give the store a {field} of up to 60 characters.')
    return value.strip()


class AssetStores:
    """The stores of one AssetStore and their pools.

    files_pool: the blob pool the built-in files and media stores use (the AssetStore's own).
    collections_root: the folder of the built-in database, vectors and graph stores (one SQLite file each).
    config_path: where the list of stores is kept (None: only the built-in stores, nothing can be added).
    connections: {name: {'backend': 'postgres', 'dsn': ..., 'schema': ...} or {'backend': 'supabase', 'url', 'key'}}.
    allowed_roots: the folders added stores may use (a site's own state folder); None allows any existing folder.
    """

    def __init__(self, *, files_pool: Pool, collections_root: Optional[Path] = None,
                 config_path: Optional[Path] = None, connections: Optional[Mapping[str, Mapping[str, Any]]] = None,
                 allowed_roots: Optional[List[Path]] = None,
                 pool_factory: Optional[Callable[[Mapping[str, Any]], Pool]] = None):
        self.files_pool = files_pool
        self.collections_root = Path(collections_root).expanduser() if collections_root else None
        self.config_path = Path(config_path).expanduser() if config_path else None
        self.connections = {str(k): dict(v) for k, v in dict(connections or {}).items()
                            if isinstance(v, Mapping) and v.get('backend') in CONNECTED and CONNECTION.fullmatch(str(k))
                            and _complete(v)}
        self.allowed_roots = [Path(p).expanduser().resolve() for p in allowed_roots] if allowed_roots is not None else None
        self.pool_factory = pool_factory or make_pool
        self.lock = threading.RLock()
        self._pools: Dict[str, Pool] = {}
        self._failed: Dict[str, tuple] = {}
        self.added: List[Dict[str, Any]] = []
        self.defaults: Dict[str, str] = {}
        self._read()

    # ---- the list -------------------------------------------------------------------------------------------

    def _read(self) -> None:
        if not self.config_path or not self.config_path.is_file():
            return
        try:
            document = json.loads(self.config_path.read_text(encoding='utf-8'))
        except (OSError, ValueError) as exc:
            raise ValueError(f'The stores file {self.config_path.name} cannot be read: {exc}') from None
        self.added = [dict(row) for row in document.get('stores') or [] if isinstance(row, Mapping)
                      and STORE_ID.fullmatch(str(row.get('id') or '')) and row.get('kind') in KINDS]
        known = {row['id']: row['kind'] for row in self.added}
        self.defaults = {kind: store for kind, store in dict(document.get('defaults') or {}).items()
                         if kind in KINDS and known.get(store) == kind}

    def _write(self) -> None:
        if not self.config_path:
            raise AssetError(501, 'This AssetStorage keeps only its own stores.')
        self.config_path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        temporary = self.config_path.with_name(self.config_path.name + '.tmp')
        temporary.write_text(json.dumps({'version': 1, 'stores': self.added, 'defaults': self.defaults},
                                        indent=2, sort_keys=True), encoding='utf-8')
        os.chmod(temporary, 0o600)
        os.replace(temporary, self.config_path)

    def builtin(self) -> List[Dict[str, Any]]:
        rows = []
        for kind in KINDS:
            if kind in ('files', 'media'):
                place = getattr(self.files_pool, 'root_path', None) or getattr(self.files_pool, 'db_path', None)
                backend = 'filesystem' if getattr(self.files_pool, 'root_path', None) else 'sqlite'
                rows.append({'id': kind, 'name': kind.capitalize(), 'kind': kind, 'backend': backend,
                             'location': str(place or ''), 'builtin': True})
            elif self.collections_root is not None:
                rows.append({'id': kind, 'name': kind.capitalize(), 'kind': kind, 'backend': 'sqlite',
                             'location': str(self.collections_root), 'builtin': True})
        return rows

    def rows(self) -> List[Dict[str, Any]]:
        """Every store's settings, built-in first (a connection is named, never described)."""
        return [dict(row, builtin=bool(row.get('builtin')), default=self.default(row['kind']) == row['id'])
                for row in [*self.builtin(), *self.added]]

    def get(self, store_id: Any) -> Dict[str, Any]:
        for row in self.rows():
            if row['id'] == store_id:
                return row
        raise AssetError(404, 'No such store.')

    def default(self, kind: str) -> Optional[str]:
        chosen = self.defaults.get(kind)
        if chosen:
            return chosen
        return kind if any(row['id'] == kind for row in self.builtin()) else None

    def for_type(self, asset_type: str, store_id: Any = None) -> str:
        """The store a new asset of `asset_type` goes to: `store_id` when it is a store of the right kind."""
        kind = KIND_OF_TYPE.get(asset_type)
        if kind is None:
            raise AssetError(422, 'Unknown asset type.')
        if store_id in (None, ''):
            chosen = self.default(kind)
            if not chosen:
                raise AssetError(501, f'This AssetStorage has no {kind} store.')
            return chosen
        row = self.get(store_id)
        if row['kind'] != kind:
            raise AssetError(422, f"A {asset_type} asset goes in a {kind} store; that store keeps {row['kind']}.")
        return row['id']

    # ---- pools ----------------------------------------------------------------------------------------------

    def _spec(self, row: Mapping[str, Any]) -> Dict[str, Any]:
        """How to build the pool of a store that is not the AssetStore's own blob pool."""
        kind, backend = row['kind'], row['backend']
        name = f"asset_{kind}_{row['id'].replace('-', '_')}"
        if row.get('builtin'):
            return {'type': 'SQLitePool', 'name': name, 'db_path': str(self.collections_root / f'{kind}.sqlite')}
        if backend in CONNECTED:
            connection = self.connections.get(row.get('connection') or '')
            if not connection or connection.get('backend') != backend:
                raise AssetError(503, f"The connection {row.get('connection')} is not set up on this AssetStorage.")
            return {**connection, 'type': {'postgres': 'PostgresPool', 'supabase': 'SupabasePool'}[backend], 'name': name}
        folder = Path(row['location']) / FOLDER / 'stores' / row['id']
        if backend == 'filesystem':
            return {'type': 'FileSystemPool', 'name': name, 'root_path': str(folder)}
        return {'type': 'SQLitePool', 'name': name, 'db_path': str(folder / f'{kind}.sqlite')}

    def available(self, row: Mapping[str, Any]) -> str:
        """'' when the store's folder can be used now, else why not."""
        if row.get('builtin') or row['backend'] in CONNECTED:
            return ''
        folder = Path(row['location'])
        if not folder.is_dir() or unmounted_drive(folder):
            return f"The folder {row['location']} is not available. Connect its drive, or change the store."
        return ''

    def pool(self, store_id: str) -> Pool:
        """The store's pool, made and connected the first time it is used. A store that cannot be reached is said
        (503) and tried again after RETRY_SECONDS."""
        row = self.get(store_id)
        if row.get('builtin') and row['kind'] in ('files', 'media'):
            return self.files_pool
        with self.lock:
            if store_id in self._pools:
                return self._pools[store_id]
            failed = self._failed.get(store_id)
            if failed and failed[1] > time.monotonic():
                raise AssetError(503, failed[0])
            problem = self.available(row)
            if problem:
                raise AssetError(503, problem)
            try:
                if not row.get('builtin') and row['backend'] not in CONNECTED:
                    (Path(row['location']) / FOLDER / 'stores' / row['id']).mkdir(parents=True, exist_ok=True, mode=0o700)
                pool = self.pool_factory(self._spec(row))
                if NEEDS[row['kind']] not in (pool.capabilities or []):
                    raise AssetError(422, f"{BACKEND_NAMES[row['backend']]} cannot keep {row['kind']}.")
            except AssetError as exc:
                self._failed[store_id] = (exc.message, time.monotonic() + RETRY_SECONDS)
                raise
            except Exception as exc:  # a database that does not answer, a folder that cannot be written
                message = f"The store {row['name']} cannot be reached: {str(exc)[:160]}"
                self._failed[store_id] = (message, time.monotonic() + RETRY_SECONDS)
                raise AssetError(503, message) from None
            self._pools[store_id] = pool
            self._failed.pop(store_id, None)
            return pool

    def state(self, store_id: str) -> Dict[str, Any]:
        """{'state': 'ready' | 'unavailable', 'reason', 'free_bytes'} without making a pool that is not made yet,
        unless it is a built-in one."""
        row = self.get(store_id)
        problem = self.available(row)
        if not problem and row['backend'] in CONNECTED and store_id not in self._pools:
            failed = self._failed.get(store_id)
            problem = failed[0] if failed else ''
        return {'state': 'unavailable' if problem else 'ready', 'reason': problem, 'free_bytes': self.free_bytes(store_id)}

    def free_bytes(self, store_id: str) -> Optional[int]:
        row = self.get(store_id)
        if row['backend'] in CONNECTED:
            return None
        place = Path(row['location']) if row['location'] else None
        while place is not None and not place.is_dir() and place != place.parent:
            place = place.parent
        if place is None or not place.is_dir():
            return None
        try:
            return shutil.disk_usage(place).free
        except OSError:
            return None

    def opened(self) -> Dict[str, Pool]:
        """The pools made so far, by store id (the built-in blob pool under 'files' and 'media')."""
        with self.lock:
            return {'files': self.files_pool, 'media': self.files_pool, **self._pools}

    # ---- changes --------------------------------------------------------------------------------------------

    def _check_place(self, kind: str, backend: Any, fields: Mapping[str, Any]) -> Dict[str, Any]:
        if backend not in BACKENDS[kind]:
            raise AssetError(422, f'A {kind} store is kept in: ' + ', '.join(BACKEND_NAMES[b] for b in BACKENDS[kind]) + '.')
        if not backend_ready(backend):
            raise AssetError(422, f'{BACKEND_NAMES[backend]} needs the {LIBRARIES[backend][0]} library, which this '
                                  'AssetStorage does not have.')
        if backend in CONNECTED:
            connection = fields.get('connection')
            known = self.connections.get(connection) if isinstance(connection, str) else None
            if not known or known.get('backend') != backend:
                offered = sorted(name for name, c in self.connections.items() if c.get('backend') == backend)
                raise AssetError(422, f'Choose a {BACKEND_NAMES[backend]} connection set up on this AssetStorage'
                                      + (': ' + ', '.join(offered) + '.' if offered else '; none is set up.'))
            return {'backend': backend, 'connection': connection, 'location': ''}
        location = fields.get('location')
        if not isinstance(location, str) or not location.strip() or len(location) > 1000:
            raise AssetError(422, 'Choose a folder for the store.')
        folder = Path(location.strip()).expanduser()
        if not folder.is_absolute():
            raise AssetError(422, 'Give the folder as a full path.')
        folder = folder.resolve()
        if not folder.is_dir() or unmounted_drive(folder):
            raise AssetError(422, f'The folder {folder} is not available.')
        if not os.access(folder, os.W_OK):
            raise AssetError(422, f'The folder {folder} cannot be written.')
        if self.allowed_roots is not None and not any(folder == root or folder.is_relative_to(root) for root in self.allowed_roots):
            raise AssetError(422, 'On this site a store stays in the AssetStorage folder.')
        return {'backend': backend, 'connection': '', 'location': str(folder)}

    def add(self, fields: Mapping[str, Any]) -> Dict[str, Any]:
        allowed = {'name', 'kind', 'backend', 'location', 'connection', 'default'}
        if set(fields) - allowed:
            raise AssetError(422, 'A store has: ' + ', '.join(sorted(allowed)) + '.')
        kind = fields.get('kind')
        if kind not in KINDS:
            raise AssetError(422, 'Choose what the store keeps: ' + ', '.join(KINDS) + '.')
        with self.lock:
            if len(self.added) >= MAX_STORES:
                raise AssetError(422, f'Keep up to {MAX_STORES} added stores.')
            name = _name(fields.get('name'))
            if any(row['name'].lower() == name.lower() for row in self.rows()):
                raise AssetError(422, 'Another store has that name.')
            row = {'id': 's-' + secrets.token_hex(6), 'name': name, 'kind': kind,
                   **self._check_place(kind, fields.get('backend'), fields), 'created_at': int(time.time())}
            self.added.append(row)
            if fields.get('default') is True:
                self.defaults[kind] = row['id']
            self._write()
            return self.get(row['id'])

    def change(self, store_id: Any, fields: Mapping[str, Any], *, empty: bool) -> Dict[str, Any]:
        """Rename a store, make it its kind's default (or not), or, while it is empty, move it to another backend,
        folder or connection. A built-in store changes only whether it is the default."""
        allowed = {'name', 'backend', 'location', 'connection', 'default'}
        if not fields or set(fields) - allowed:
            raise AssetError(422, 'Change only: ' + ', '.join(sorted(allowed)) + '.')
        with self.lock:
            row = self.get(store_id)
            if row.get('builtin') and set(fields) - {'default'}:
                raise AssetError(422, 'A built-in store changes only whether it is the default.')
            stored = next((r for r in self.added if r['id'] == store_id), None)
            if stored is not None and 'name' in fields:
                name = _name(fields['name'])
                if any(r['name'].lower() == name.lower() and r['id'] != store_id for r in self.rows()):
                    raise AssetError(422, 'Another store has that name.')
                stored['name'] = name
            if stored is not None and {'backend', 'location', 'connection'} & set(fields):
                place = {k: fields.get(k, row.get(k)) for k in ('backend', 'location', 'connection')}
                checked = self._check_place(row['kind'], place['backend'], place)
                if any(checked[k] != (row.get(k) or '') for k in checked):
                    if not empty:
                        raise AssetError(409, 'This store holds assets; it moves only while it is empty.')
                    stored.update(checked)
                    self._pools.pop(store_id, None)
                    self._failed.pop(store_id, None)
            if 'default' in fields:
                if fields['default'] is True:
                    self.defaults[row['kind']] = row['id']
                elif fields['default'] is False and self.defaults.get(row['kind']) == row['id']:
                    self.defaults.pop(row['kind'])
            self._write()
            return self.get(store_id)

    def remove(self, store_id: Any, *, empty: bool) -> bool:
        with self.lock:
            row = self.get(store_id)
            if row.get('builtin'):
                raise AssetError(422, 'A built-in store stays.')
            if not empty:
                raise AssetError(409, 'This store holds assets; delete them first.')
            self.added = [r for r in self.added if r['id'] != store_id]
            if self.defaults.get(row['kind']) == store_id:
                self.defaults.pop(row['kind'])
            pool = self._pools.pop(store_id, None)
            self._failed.pop(store_id, None)
            if pool is not None:
                try:
                    pool.disconnect()
                except Exception:
                    pass
            self._write()
            return True

    def connection_rows(self) -> List[Dict[str, Any]]:
        """The connections set up here, by name and backend only."""
        return [{'name': name, 'backend': c['backend']} for name, c in sorted(self.connections.items())]

    def places(self, drives: Optional[Callable[[], List[str]]] = None) -> List[Dict[str, str]]:
        """The folders a new store may be put in, {path, name}: on a site its allowed folders; on this computer the
        store's own data folder and every drive connected now."""
        if self.allowed_roots is not None:
            return [{'path': str(root), 'name': root.name or str(root)} for root in self.allowed_roots if root.is_dir()]
        found = []
        home = self.collections_root.parent if self.collections_root else None
        if home is not None and home.is_dir():
            found.append({'path': str(home), 'name': 'Data folder'})
        try:
            for drive in (drives or connected_drives)():
                found.append({'path': drive, 'name': Path(drive).name or drive})
        except OSError:
            pass
        return found


def make_pool(spec: Mapping[str, Any]) -> Pool:
    """A prompits pool from a store's pool spec."""
    kind, name = spec.get('type'), str(spec.get('name') or 'asset_pool')
    description = 'AssetStorage store'
    if kind == 'FileSystemPool':
        from prompits.pools.filesystem import FileSystemPool
        return FileSystemPool(name, description, str(spec['root_path']))
    if kind == 'SQLitePool':
        from prompits.pools.sqlite import SQLitePool
        return SQLitePool(name, description, str(spec['db_path']))
    if kind == 'PostgresPool':
        from prompits.pools.postgres import PostgresPool
        pool = PostgresPool(name, description, dsn=str(spec.get('dsn') or ''), schema=str(spec.get('schema') or 'public'),
                            sslmode=str(spec.get('sslmode') or ''))
        pool.connect()
        return pool
    if kind == 'SupabasePool':
        from prompits.pools.supabase import SupabasePool
        pool = SupabasePool(name, str(spec.get('url') or ''), str(spec.get('key') or ''), description)
        pool.connect()
        return pool
    raise ValueError(f'Unknown pool type {kind}.')
