"""AssetStorage: a pulser that keeps typed files (pictures, audio, video, documents, data, archives) for other agents
and for users who choose to keep their own files, on prompits pools (`prompits.core.asset_store`).

Two modes, set by `asset_storage.mode` in its configuration:

- `site`: one agent on a site, registered with its Plaza. Who is calling comes only from the identity the agent
  runtime verified with Plaza for this call (`_inject_remote_caller_context_for_practice`); anything a request says
  about its caller is dropped. An agent keeps its own assets; a signed-in user keeps assets only on a call made for
  that user and naming `owner: "user"`; site assets belong to agents of this store's own owner account.
- `local`: a component on the user's own computer (scripts/run_local_asset_storage.py). Only programs on this
  computer reach it (phemacast.network.service), so every asset has the one local owner and stays private.

Pulses: asset_put, asset_put_part, asset_get, asset_list, asset_update, asset_delete, asset_usage. Bytes travel as
base64 parts of at most PART_BYTES, so a part fits one JSON request and one Terminal view value.

Stores (prompits.core.asset_stores): each kind (files, media, database, vectors, graph) is kept in a store on a prompits
pool; `asset_stores` lists them and lets this store's owner (on a site) or this computer's user (local) add, change and
remove them. Collections (prompits.core.asset_collections): `asset_put` with asset_type table, vectors or graph makes an
empty one; `asset_rows_put` / `asset_rows_query`, `asset_vectors_put` / `asset_vectors_search` and `asset_graph_put` /
`asset_graph_query` write and read them. `asset_console` is the Asset Storage view's one reference
(phemacast/asset_storage).

In site mode it is also a Phema library (asset_phema_library.py): the Phemas people keep here, listed and opened in
the New Data Browser with Plaza's See / Open / Change parameters lists. `asset_storage.phema_library: false` turns
it off.

On a site, an account Plaza deleted keeps nothing here: at most once an hour, when AssetStorage is used, it asks its
Plaza which of the accounts that keep assets here were deleted (prompits deleted_accounts), never the site owner's, and
removes for good each one's own assets, whatever their visibility, and the assets its agents kept (each record names
the owner account Plaza gave the agent that kept it; Plaza removes those agents with the account), with their
unfinished uploads. Plaza hears at once of the Phemas among them. A Plaza that can't be reached leaves them in place
until the next check.
"""
from __future__ import annotations

import copy
import hashlib
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional

from fastapi import HTTPException

from phemacast.agents.pulser import ConfigInput, Pulser, _read_config
from phemacast.asset_storage.contracts import ENVELOPE, OPERATIONS, PULSE as CONSOLE
from prompits.core import directory_search
from prompits.core.asset_collections import COLLECTIONS
from prompits.core.asset_store import (PART_BYTES, TYPES, AssetError, AssetStore, Limits, Owner, Principal, decode,
                                       encode, public_view)
from prompits.core.asset_stores import BACKEND_NAMES, BACKENDS, KINDS, AssetStores, backend_ready
from prompits.core.deleted_accounts import agent_request
from prompits.core.deleted_accounts_sync import SyncDeletedAccounts, agent_owner

FILE_PULSES = ('asset_put', 'asset_put_part', 'asset_get', 'asset_list', 'asset_update', 'asset_delete', 'asset_usage')
QUERIES = 50  # the most reads one `asset_rows_query` carries (`queries`)
COLLECTION_PULSES = ('asset_rows_put', 'asset_rows_query', 'asset_vectors_put', 'asset_vectors_search', 'asset_graph_put',
                     'asset_graph_query')
PULSES = FILE_PULSES + COLLECTION_PULSES + ('asset_stores', CONSOLE)
# What the view previews inline: a picture the Terminal's confined frame can draw (images.put takes up to 220 KB of
# base64), the start of a text file.
PICTURES = ('image/png', 'image/jpeg', 'image/webp')
PICTURE_BYTES = 160 * 1024
VIEW_LIST_LIMIT = 500  # the view's list filters and sorts what it holds itself, so it takes larger pages
TEXTS = ('text/plain', 'text/markdown', 'text/csv', 'application/json', 'application/geo+json')
TEXT_BYTES = 64 * 1024
DEFAULT_CONFIG = Path(__file__).resolve().parents[1] / 'configs' / 'asset_storage.pulser'
ACCOUNT_SECONDS = 60


def _pool(config: Mapping[str, Any], default_name: str):
    """A blob-capable pool from configuration: FileSystemPool (root_path) or SQLitePool (db_path)."""
    kind = config.get('type')
    name = str(config.get('name') or default_name)
    description = str(config.get('description') or 'AssetStorage pool')
    if kind == 'FileSystemPool' and config.get('root_path'):
        from prompits.pools.filesystem import FileSystemPool
        return FileSystemPool(name, description, str(Path(config['root_path']).expanduser()))
    if kind == 'SQLitePool' and config.get('db_path'):
        from prompits.pools.sqlite import SQLitePool
        return SQLitePool(name, description, str(Path(config['db_path']).expanduser()))
    raise ValueError(f'AssetStorage {default_name} must be a FileSystemPool with root_path or a SQLitePool with db_path.')


class AssetStoragePulser(Pulser):
    """Keeps assets in its own metadata and blob pools; see the module docstring."""

    def __init__(self, config: Optional[ConfigInput] = None, *, store: Optional[AssetStore] = None, **kwargs: Any):
        settings = copy.deepcopy(_read_config(config if config is not None else DEFAULT_CONFIG))
        if isinstance(config, (str, Path)):
            kwargs.setdefault('config_path', config)
        if not settings.get('supported_pulses'):
            defaults = _read_config(DEFAULT_CONFIG)
            settings['supported_pulses'] = copy.deepcopy(defaults['supported_pulses'])
        # The view's envelope is the contract's (contracts.py), whatever operations the configuration lists.
        for pulse in settings['supported_pulses']:
            if isinstance(pulse, dict) and pulse.get('name') == CONSOLE:
                pulse['input_schema'] = copy.deepcopy(ENVELOPE)
        options = dict(settings.get('asset_storage') or {})
        self.asset_mode = options.get('mode', 'site')
        if self.asset_mode not in ('site', 'local'):
            raise ValueError("asset_storage.mode is 'site' or 'local'.")
        self.settings_place = str(options.get('settings_place') or '')
        # On a site, where it captures the Asset Storage view's release once it knows its agent id (publish_site).
        self.view_releases = str(options.get('view_releases') or '') if options.get('mode', 'site') == 'site' else ''
        self.view_manifest = None
        self.asset_store = store or self._make_store(options)
        self._asset_marker = object()
        self._accounts: Dict[str, tuple] = {}
        self._accounts_lock = threading.Lock()
        self.phema_library = None
        self.deleted_accounts: Optional[SyncDeletedAccounts] = None
        for key in ('name', 'host', 'port', 'plaza_url'):
            if key in settings and key not in kwargs:
                kwargs[key] = settings[key]
        # Register only once the card says what this store keeps: Pulser registers inside __init__, and Plaza
        # keeps the card it was sent until the next registration.
        register = kwargs.pop('auto_register', True)
        super().__init__(config=settings, auto_register=False, **kwargs)
        self._advertise_asset_storage()
        if self.asset_mode == 'site' and options.get('phema_library', True) is not False:
            self._install_phema_library(options)
        self._sweep_stop = threading.Event()
        sweep_seconds = options.get('sweep_seconds', 3600)
        if sweep_seconds:
            threading.Thread(target=self._sweep_loop, args=(int(sweep_seconds),), daemon=True,
                             name='asset-storage-sweep').start()
        if self.plaza_url and register:
            self.register()

    def _make_store(self, options: Mapping[str, Any]) -> AssetStore:
        """The asset store and its stores. Unless the configuration names them, the built-in collections stores and the
        stores' list live beside the asset records (`collections/`, `stores.json`); on a site, added stores stay in that
        folder (`allowed_roots`)."""
        meta = _pool(options.get('metadata_pool') or {}, 'metadata_pool')
        blobs = _pool(options['blob_pool'], 'blob_pool') if options.get('blob_pool') else meta
        records = Path(getattr(meta, 'db_path', '') or getattr(meta, 'root_path', '') or '.').expanduser()
        home = records.parent if getattr(meta, 'db_path', None) else records
        roots = options.get('allowed_roots')
        stores = AssetStores(
            files_pool=blobs, collections_root=Path(options.get('collections_root') or home / 'collections').expanduser(),
            config_path=Path(options.get('stores_file') or home / 'stores.json').expanduser(),
            connections=options.get('connections') or {},
            allowed_roots=[Path(p) for p in roots] if isinstance(roots, list) else (None if self.asset_mode == 'local' else [home]))
        return AssetStore(meta, blobs, limits=Limits.from_config(options.get('limits')), stores=stores)

    def _advertise_asset_storage(self) -> None:
        """Put the store's mode, part size, types and kinds of store in the card's meta."""
        meta = self.agent_card.setdefault('meta', {})
        meta['asset_storage'] = {
            'mode': self.asset_mode, 'part_bytes': PART_BYTES,
            'types': {name: {'media_types': list(spec['media']), 'max_bytes': self.asset_store.limits.type_max[name]}
                      for name, spec in TYPES.items()},
            'collections': {name: {'kind': spec['kind']} for name, spec in COLLECTIONS.items()},
            'kinds': {kind: {'backends': [b for b in BACKENDS[kind] if backend_ready(b)]} for kind in KINDS},
        }

    def apply_pulser_config(self, config_data, *args: Any, **kwargs: Any) -> None:
        """A configuration reload (Pulser.register runs one) keeps the asset_storage block and the Phema library in
        the card."""
        super().apply_pulser_config(config_data, *args, **kwargs)
        if getattr(self, 'asset_store', None) is not None:
            self._advertise_asset_storage()
        if getattr(self, 'phema_library', None) is not None:
            self.phema_library.advertise()
        if getattr(self, 'view_manifest', None):
            from phemacast.asset_storage.release import SITE_PREFIX, release
            release(SITE_PREFIX).advertise(self.agent_card, self.view_manifest)

    # ---- the Phema library (site mode) -----------------------------------------------------------------------

    def _install_phema_library(self, options: Mapping[str, Any]) -> None:
        from phemacast.pulsers.asset_phema_library import AssetPhemaLibrary, state_dir
        place = state_dir(options)
        if place is None:
            self.logger.warning('AssetStorage keeps no Phema library: name asset_storage.library_state_dir.')
            return
        self.phema_library = AssetPhemaLibrary(self, place)
        # A saved Plaza identity names the library's contracts before the first registration; a new one after it.
        self._load_plaza_credentials_from_pool()
        self.phema_library.ensure()

    def register(self, **kwargs: Any):
        """Plaza keeps the card a registration sends. A first registration gives this agent the identity its library's
        contracts name, so the card goes once more with them."""
        response = super().register(**kwargs)
        library = getattr(self, 'phema_library', None)
        again = library is not None and self.plaza_token and library.ensure()
        if self.view_releases and self.view_manifest is None and getattr(self, 'agent_id', None):
            # The Asset Storage view, served from this agent's app and listed on the card the next registration sends.
            from phemacast.asset_storage.release import publish_site
            self.view_manifest = publish_site(self, Path(self.view_releases).expanduser())
            again = again or bool(self.view_manifest)
        if again:
            self._force_plaza_register_once = True
            response = super().register(**kwargs)
        return response

    def _phema_changed(self, *records: Optional[Mapping[str, Any]]) -> None:
        """Plaza hears at once of a Phema kept, changed or removed here, so its owner can set its lists."""
        if self.phema_library is not None:
            self.phema_library.touched(*records)

    # ---- who is calling --------------------------------------------------------------------------------------

    def _inject_remote_caller_context_for_practice(self, **kwargs):
        """Attach the runtime's verified identity with a marker a request can't forge (it is not JSON)."""
        content = kwargs['content']
        if isinstance(content, dict):
            content = copy.deepcopy(content)
            content.pop('_caller', None)
            for key in ('params', 'input_data'):
                if isinstance(content.get(key), dict):
                    content[key].pop('_caller', None)
        result = super()._inject_remote_caller_context_for_practice(**{**kwargs, 'content': content})
        if kwargs['practice_id'] != 'get_pulse_data' or not isinstance(result, dict):
            return result
        verified = kwargs['verified']
        for item in (result, result.get('params'), result.get('input_data')):
            if isinstance(item, dict) and isinstance(item.get('_caller'), dict):
                item['_caller']['_asset_verified'] = self._asset_marker
                item['_caller']['_asset_delegation'] = copy.deepcopy(verified.get('delegation') or {})
                # The name Plaza gave the caller, never the request's sender (a named agent's quota, recognize).
                item['_caller']['_asset_agent_name'] = str(verified.get('agent_name') or '')
        return result

    def _owner_account(self) -> str:
        return str(self._configuration_owner_id() or '')

    def _agent_account(self, agent_id: str, delegation: Mapping[str, Any]) -> str:
        """The calling agent's owner account as Plaza recorded it; '' when Plaza can't say (never from the request)."""
        claims = (delegation.get('authority') or {}) if isinstance(delegation, Mapping) else {}
        if isinstance(claims, Mapping) and claims.get('serviceOwnerId'):
            return str(claims['serviceOwnerId'])
        # An account agent (prompits account_agents.py) is its account's own: Plaza names that account in its grant.
        if isinstance(delegation, Mapping) and delegation.get('child') == agent_id and delegation.get('child_owner'):
            return str(delegation['child_owner'])
        now = time.monotonic()
        with self._accounts_lock:
            known = self._accounts.get(agent_id)
            if known and known[1] > now:
                return known[0]
        account = ''
        try:
            # The owner Plaza stamped at registration, from two meta-view searches of that exact id: never the
            # agent's record (AGENTS.md, Plaza directory search).
            source = self._agent_meta_section(agent_id, 'owner_source')
            if source is not None:
                from prompits.core.agent_suspension import verified_owner
                owner = self._agent_meta_section(agent_id, 'owner_user_id')
                account = verified_owner({'meta': {'owner_source': source, 'owner_user_id': owner}}) or ''
        except Exception as exc:  # Plaza unreachable: the caller simply has no account here
            self.logger.debug(f'Owner account of {agent_id} unavailable: {exc}')
        with self._accounts_lock:
            self._accounts[agent_id] = (account, now + ACCOUNT_SECONDS)
        return account

    def _agent_meta_section(self, agent_id: str, key: str) -> Any:
        """One meta section of exactly this agent, from Plaza's meta view; None when Plaza shows no such agent."""
        response = self._plaza_request('get', directory_search.PATH, timeout=5, retries=0,
                                       params=directory_search.params(ids=[agent_id], view='meta', key=key, limit=1))
        if response.status_code != 200:
            return None
        rows = [row for row in (response.json().get('agents') or [])
                if isinstance(row, dict) and row.get('agent_id') == agent_id]
        meta = rows[0].get('meta') if len(rows) == 1 and isinstance(rows[0].get('meta'), dict) else {}
        return meta.get(key) if rows else None

    def _principal(self, caller: Any) -> Principal:
        if self.asset_mode == 'local':
            return Principal(local=True)
        if not isinstance(caller, dict) or caller.get('_asset_verified') is not self._asset_marker:
            raise HTTPException(401, 'AssetStorage answers only callers Plaza has verified.')
        agent_id = str(caller.get('agent_id') or '')
        user_id = str((caller.get('user') or {}).get('id') or '')
        owner = self._owner_account()
        account = self._agent_account(agent_id, caller.get('_asset_delegation') or {}) if agent_id else ''
        if not account and user_id:
            account = user_id
        site_owner = bool(owner) and (account == owner or user_id == owner) or caller.get('auth_mode') == 'direct'
        principal = Principal(agent_id=agent_id, user_id=user_id, account=account, site_owner=site_owner,
                              agent_name=str(caller.get('_asset_agent_name') or '')[:80] if agent_id else '')
        recognize = getattr(self.asset_store, 'recognize', None)
        if callable(recognize):
            recognize(principal)
        return principal

    # ---- pulses ----------------------------------------------------------------------------------------------

    def get_pulse_data(self, input_data=None, pulse_name=None, pulse_address=None, output_schema=None):
        return self._pulse_data(input_data, pulse_name, pulse_address, output_schema, None)

    def local_pulse_data(self, input_data, pulse_name, asked):
        """A pulse this computer's local resource runs (phemacast/network/pulser.py), with who asked: this computer, or
        the account or device Retis MAS Manager's signed note names (phemacast/network/service.py)."""
        return self._pulse_data(input_data, pulse_name, None, None, asked)

    def _pulse_data(self, input_data, pulse_name, pulse_address, output_schema, asked):
        name = pulse_name or next((p.get('name') for p in self.supported_pulses
                                   if pulse_address and p.get('pulse_address') == pulse_address), None)
        if self.phema_library is not None and name in self.phema_library.operations:
            # The library's operations run only with their exact operation grant, on their own route.
            raise HTTPException(404, 'Open the Phema library from the New Data Browser.')
        if name not in PULSES:
            return super().get_pulse_data(input_data, pulse_name, pulse_address, output_schema)
        data = dict(input_data or {})
        caller = data.pop('_caller', None)
        if self.asset_mode == 'local' and caller is not None:
            raise HTTPException(422, 'Caller details are not accepted.')
        self._forget_deleted_accounts()
        if name == CONSOLE:
            return self._console(caller, data, asked)
        principal = self._principal(caller)
        with self._track_pulser_work(f'{name} request', f'Serving {name}.'):
            if name == 'asset_rows_query' and 'queries' in data:
                return self._asset_rows_queries(principal, data, asked)
            try:
                return getattr(self, '_' + name)(principal, dict(data))
            except AssetError as exc:
                raise HTTPException(exc.status, exc.message) from None

    @staticmethod
    def _only(data: Mapping[str, Any], allowed: set) -> None:
        extra = set(data) - allowed
        if extra:
            raise AssetError(422, 'Unexpected fields: ' + ', '.join(sorted(extra)) + '.')

    def _asset_put(self, principal: Principal, data: Dict[str, Any]) -> Dict[str, Any]:
        if data.get('asset_type') in COLLECTIONS:
            record = self.asset_store.create_collection(principal, data)
            return {'asset': public_view(record, principal)}
        self._only(data, {'asset_type', 'media_type', 'name', 'description', 'tags', 'labels', 'visibility',
                          'expires_at', 'source_ref', 'owner', 'replace', 'size', 'sha256', 'content_base64', 'store'})
        if 'content_base64' in data:
            # A file of one part in one call; a declared size or sha256 must match it.
            content = decode(data.pop('content_base64'))
            if data.pop('size', len(content)) != len(content):
                raise AssetError(422, 'The size does not match the content.')
            if data.pop('sha256', None) not in (None, hashlib.sha256(content).hexdigest()):
                raise AssetError(422, 'The sha256 does not match the content.')
            record = self.asset_store.put(principal, data, content)
            self._phema_changed(record)
            return {'asset': public_view(record, principal)}
        return self.asset_store.begin(principal, data)

    def _asset_put_part(self, principal: Principal, data: Dict[str, Any]) -> Dict[str, Any]:
        self._only(data, {'upload_id', 'index', 'content_base64'})
        result = self.asset_store.put_part(principal, data.get('upload_id'), data.get('index'),
                                           decode(data.get('content_base64')))
        if 'asset' in result:
            self._phema_changed(result['asset'])
            result['asset'] = public_view(result['asset'], principal)
        return result

    def _asset_get(self, principal: Principal, data: Dict[str, Any]) -> Dict[str, Any]:
        self._only(data, {'asset_id', 'offset', 'length', 'metadata_only'})
        if data.get('metadata_only') is True:
            return {'asset': public_view(self.asset_store.readable(data.get('asset_id'), principal), principal)}
        offset = data.get('offset', 0)
        record, content = self.asset_store.read(principal, data.get('asset_id'), offset, data.get('length', PART_BYTES))
        following = offset + len(content)
        return {'asset': public_view(record, principal), 'offset': offset, 'content_base64': encode(content),
                'next_offset': following if following < record['size'] else None}

    def _asset_list(self, principal: Principal, data: Dict[str, Any]) -> Dict[str, Any]:
        self._only(data, {'scope', 'owner', 'asset_type', 'tag', 'name', 'limit', 'cursor', 'kind', 'store'})
        page = self.asset_store.list(principal, scope=data.get('scope', 'mine'), owner=data.get('owner', 'agent'),
                                     asset_type=data.get('asset_type'), tag=data.get('tag'), name=data.get('name'),
                                     limit=data.get('limit', 20), cursor=data.get('cursor'), kind=data.get('kind'),
                                     store=data.get('store'))
        return {'assets': [public_view(r, principal) for r in page['assets']], 'next_cursor': page['next_cursor']}

    def _asset_update(self, principal: Principal, data: Dict[str, Any]) -> Dict[str, Any]:
        self._only(data, {'asset_id', 'changes'})
        changes = data.get('changes')
        if not isinstance(changes, dict):
            raise AssetError(422, 'Send the changes as an object.')
        before = self.asset_store.record(data.get('asset_id'))
        record = self.asset_store.update(principal, data.get('asset_id'), changes)
        self._phema_changed(before, record)
        return {'asset': public_view(record, principal)}

    def _asset_delete(self, principal: Principal, data: Dict[str, Any]) -> Dict[str, Any]:
        self._only(data, {'asset_id'})
        before = self.asset_store.record(data.get('asset_id'))
        deleted = self.asset_store.delete(principal, data.get('asset_id'))
        self._phema_changed(before)
        return {'deleted': deleted, 'asset_id': data.get('asset_id')}

    def _asset_usage(self, principal: Principal, data: Dict[str, Any]) -> Dict[str, Any]:
        self._only(data, {'owner'})
        return self.asset_store.usage(self.asset_store.owner_for(principal, data.get('owner', 'agent')))

    # ---- collections -----------------------------------------------------------------------------------------

    def _written(self, result: Dict[str, Any], principal: Principal) -> Dict[str, Any]:
        return {**result, 'asset': public_view(result['asset'], principal)}

    def _asset_rows_put(self, principal: Principal, data: Dict[str, Any]) -> Dict[str, Any]:
        self._only(data, {'asset_id', 'rows', 'delete'})
        return self._written(self.asset_store.rows_put(principal, data.get('asset_id'), data.get('rows'),
                                                       data.get('delete')), principal)

    def _asset_rows_queries(self, principal: Principal, data: Dict[str, Any], asked: Any) -> Dict[str, Any]:
        """Several reads in one call (`queries`), each run, checked and recorded as its own `asset_rows_query`, so an
        agent whose answer takes thirty small reads makes one call with one Plaza grant. One that is refused refuses
        the call."""
        try:
            self._only(data, {'queries'})
            queries = data['queries']
            if not isinstance(queries, list) or not 1 <= len(queries) <= QUERIES or \
                    not all(isinstance(query, dict) for query in queries):
                raise AssetError(422, f'queries is 1 to {QUERIES} reads.')
            answers = []
            for query in queries:
                answers.append(self._asset_rows_query(principal, dict(query)))
        except AssetError as exc:
            raise HTTPException(exc.status, exc.message) from None
        return {'answers': answers}

    def _asset_rows_query(self, principal: Principal, data: Dict[str, Any]) -> Dict[str, Any]:
        self._only(data, {'asset_id', 'filters', 'order_by', 'descending', 'offset', 'limit'})
        found = self.asset_store.rows_query(principal, data.pop('asset_id', None), **data)
        return self._written(found, principal)

    def _asset_vectors_put(self, principal: Principal, data: Dict[str, Any]) -> Dict[str, Any]:
        self._only(data, {'asset_id', 'items', 'delete'})
        return self._written(self.asset_store.vectors_put(principal, data.get('asset_id'), data.get('items'),
                                                          data.get('delete')), principal)

    def _asset_vectors_search(self, principal: Principal, data: Dict[str, Any]) -> Dict[str, Any]:
        self._only(data, {'asset_id', 'vector', 'like', 'where', 'offset', 'limit'})
        return self._written(self.asset_store.vectors_search(principal, data.pop('asset_id', None), **data), principal)

    def _asset_graph_put(self, principal: Principal, data: Dict[str, Any]) -> Dict[str, Any]:
        self._only(data, {'asset_id', 'nodes', 'edges', 'delete_nodes', 'delete_edges'})
        return self._written(self.asset_store.graph_put(principal, data.pop('asset_id', None), **data), principal)

    def _asset_graph_query(self, principal: Principal, data: Dict[str, Any]) -> Dict[str, Any]:
        self._only(data, {'asset_id', 'query', 'label', 'node', 'source', 'target', 'direction', 'max_depth', 'offset',
                          'limit'})
        asset_id, query = data.pop('asset_id', None), data.pop('query', None)
        return self._written(self.asset_store.graph_query(principal, asset_id, query, **data), principal)

    # ---- stores ----------------------------------------------------------------------------------------------

    def may_manage(self, principal: Principal) -> bool:
        """Who changes the stores: this computer's user on a local store, the store's own owner on a site."""
        return principal.local or principal.site_owner

    def _store_rows(self, principal: Principal) -> list:
        """Every store with its state and what it holds; only those who manage the stores see where each one is."""
        stores, manage = self.asset_store.stores, self.may_manage(principal)
        used = self.asset_store.store_usage() if manage else {}
        rows = []
        for row in stores.rows():
            shown = {k: row[k] for k in ('id', 'name', 'kind', 'backend', 'builtin', 'default')}
            shown['backend_name'] = BACKEND_NAMES[row['backend']]
            if manage:
                shown.update(location=row.get('location', ''), connection=row.get('connection', ''),
                             **stores.state(row['id']), **used.get(row['id'], {'assets': 0, 'bytes': 0}))
            rows.append(shown)
        return rows

    def _asset_stores(self, principal: Principal, data: Dict[str, Any]) -> Dict[str, Any]:
        self._only(data, {'operation', 'store_id', 'fields'})
        operation, stores = data.get('operation', 'list'), self.asset_store.stores
        if operation == 'list':
            return {'stores': self._store_rows(principal),
                    'connections': stores.connection_rows() if self.may_manage(principal) else []}
        if not self.may_manage(principal):
            raise AssetError(403, "Only this AssetStorage's owner changes its stores.")
        fields = data.get('fields') if isinstance(data.get('fields'), dict) else {}
        with self.asset_store.lock:
            if operation == 'add':
                store = stores.add(fields)
            elif operation == 'change':
                store_id = data.get('store_id')
                store = stores.change(store_id, fields, empty=self.asset_store.store_in_use(str(store_id)) == 0)
            elif operation == 'remove':
                store_id = str(data.get('store_id') or '')
                stores.remove(store_id, empty=self.asset_store.store_in_use(store_id) == 0)
                store = {'id': store_id, 'removed': True}
            else:
                raise AssetError(422, 'operation is list, add, change or remove.')
        return {'store': store, 'stores': self._store_rows(principal)}

    # ---- the Asset Storage view ------------------------------------------------------------------------------

    def _console(self, caller: Any, data: Dict[str, Any], asked: Any = None) -> Dict[str, Any]:
        """The view's one reference: {operation, parameters, request_key} -> {response | error, channel_receipt}."""
        receipt = data.get('request_key') if isinstance(data.get('request_key'), str) else None
        receipt_part = {'channel_receipt': receipt} if receipt else {}
        valid = set(data) == {'operation', 'parameters', 'request_key'} and data.get('operation') in OPERATIONS \
            and isinstance(data.get('parameters'), dict) and bool(receipt) and len(receipt) <= 200
        operation, params = (data['operation'], dict(data['parameters'])) if valid else ('', {})

        def perform():
            if not valid:
                raise AssetError(422, 'Choose an Asset Storage operation.')
            principal = self._principal(caller)
            with self._track_pulser_work(f'{CONSOLE} {operation}', 'Serving the Asset Storage view.'):
                return getattr(self, '_view_' + operation)(principal, dict(params))
        try:
            answer = perform()
            return {'response': answer, **receipt_part}
        except AssetError as exc:
            return {'error': exc.message, **receipt_part}
        except HTTPException as exc:
            return {'error': str(exc.detail), **receipt_part}

    def _view_owner(self, principal: Principal) -> str:
        return 'local' if principal.local else ('user' if principal.user_id else 'agent')

    def _view_overview(self, principal: Principal, params: Dict[str, Any]) -> Dict[str, Any]:
        """What the view opens with: the caller's own use against the quota, how many of their assets each kind holds,
        the stores, the connections, the store's limits and where the rest of its settings are changed."""
        self._only(params, set())
        store, owner = self.asset_store, self._view_owner(principal)
        mine = store.owner_for(principal, owner)
        manage = self.may_manage(principal)
        return {'mode': self.asset_mode, 'manage': manage, 'owner': owner,
                'usage': store.usage(mine), 'counts': store.kind_counts(mine),
                'stores': self._store_rows(principal), 'connections': store.stores.connection_rows() if manage else [],
                'places': store.stores.places() if manage else [],
                'kinds': {kind: {'backends': [{'id': b, 'name': BACKEND_NAMES[b]} for b in BACKENDS[kind] if backend_ready(b)]}
                          for kind in KINDS},
                'limits': {'max_total_bytes': store.limits.max_total_bytes, 'min_free_bytes': store.limits.min_free_bytes}
                if manage else {}, 'settings_place': self.settings_place, 'part_bytes': PART_BYTES}

    def _view_list(self, principal: Principal, params: Dict[str, Any]) -> Dict[str, Any]:
        self._only(params, {'kind', 'store', 'asset_type', 'tag', 'name', 'cursor', 'limit', 'scope'})
        scope = params.get('scope', 'mine')
        page = self.asset_store.list(principal, scope=scope, owner=self._view_owner(principal),
                                     asset_type=params.get('asset_type'), tag=params.get('tag'),
                                     name=params.get('name') or None, limit=params.get('limit', 50),
                                     cursor=params.get('cursor'), kind=params.get('kind'), store=params.get('store'),
                                     maximum=VIEW_LIST_LIMIT)
        return {'assets': [public_view(r, principal) for r in page['assets']], 'next_cursor': page['next_cursor']}

    def _view_get(self, principal: Principal, params: Dict[str, Any]) -> Dict[str, Any]:
        """An asset's details and, for a small picture or a text file, what the view shows of it."""
        self._only(params, {'asset_id'})
        record = self.asset_store.readable(params.get('asset_id'), principal)
        answer: Dict[str, Any] = {'asset': public_view(record, principal), 'preview': None}
        media = record.get('media_type')
        if media in PICTURES and record['size'] <= PICTURE_BYTES:
            _, content = self.asset_store.read(principal, record['id'], 0, record['size'])
            answer['preview'] = {'kind': 'image', 'media_type': media, 'content_base64': encode(content)}
        elif media in TEXTS:
            _, content = self.asset_store.read(principal, record['id'], 0, min(record['size'], TEXT_BYTES))
            answer['preview'] = {'kind': 'text', 'text': content.decode('utf-8', 'replace'),
                                 'truncated': record['size'] > TEXT_BYTES}
        return answer

    def _view_rows(self, principal: Principal, params: Dict[str, Any]) -> Dict[str, Any]:
        return self._asset_rows_query(principal, params)

    def _view_vectors(self, principal: Principal, params: Dict[str, Any]) -> Dict[str, Any]:
        return self._asset_vectors_search(principal, params)

    def _view_graph(self, principal: Principal, params: Dict[str, Any]) -> Dict[str, Any]:
        return self._asset_graph_query(principal, params)

    def _view_update(self, principal: Principal, params: Dict[str, Any]) -> Dict[str, Any]:
        self._only(params, {'asset_id', 'changes'})
        changes = params.get('changes')
        if not isinstance(changes, dict) or set(changes) - {'name', 'description', 'tags'}:
            raise AssetError(422, 'Change the name, description or tags.')
        return self._asset_update(principal, params)

    def _view_delete(self, principal: Principal, params: Dict[str, Any]) -> Dict[str, Any]:
        record = self.asset_store.readable(params.get('asset_id'), principal)
        if not self.asset_store.may_change(record, principal):
            raise AssetError(403, 'Only the owner deletes an asset.')
        return self._asset_delete(principal, params)

    def _view_store_add(self, principal: Principal, params: Dict[str, Any]) -> Dict[str, Any]:
        self._only(params, {'fields'})
        return self._asset_stores(principal, {'operation': 'add', 'fields': params.get('fields')})

    def _view_store_change(self, principal: Principal, params: Dict[str, Any]) -> Dict[str, Any]:
        self._only(params, {'store_id', 'fields'})
        return self._asset_stores(principal, {'operation': 'change', **params})

    def _view_store_remove(self, principal: Principal, params: Dict[str, Any]) -> Dict[str, Any]:
        self._only(params, {'store_id'})
        return self._asset_stores(principal, {'operation': 'remove', **params})

    # ---- housekeeping ----------------------------------------------------------------------------------------

    def _forget_deleted_accounts(self) -> List[str]:
        """On a site, at most once an hour: the assets of accounts Plaza deleted leave (module docstring). Never fails
        the caller's pulse."""
        if self.asset_mode != 'site':
            return []
        if self.deleted_accounts is None:
            self.deleted_accounts = SyncDeletedAccounts(agent_request(self), self._held_accounts, self._forget_account,
                                                    keep=lambda: agent_owner(self))
        return self.deleted_accounts.maybe_forget()

    def _held_accounts(self) -> List[str]:
        return sorted(set(self.asset_store.owners('user')) | set(self.asset_store.agent_accounts()))

    def _forget_account(self, account: str) -> int:
        """Remove every asset and upload one deleted account and its agents keep here; how many assets went."""
        removed = self.asset_store.forget_owner(Owner('user', account)) + self.asset_store.forget_agents_of(account)
        if removed:
            self.logger.info(f'AssetStorage removed {len(removed)} assets of a deleted Plaza account')
            self._phema_changed(*removed)
        return len(removed)

    def _sweep_loop(self, seconds: int) -> None:
        while not self._sweep_stop.wait(seconds):
            try:
                removed = self.asset_store.sweep()
                if any(removed.values()):
                    self.logger.info(f'AssetStorage sweep removed {removed}')
            except Exception as exc:
                self.logger.warning(f'AssetStorage sweep failed: {exc}')
