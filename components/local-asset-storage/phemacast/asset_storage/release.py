"""The Asset Storage view: its immutable release, its Phema, and where each AssetStorage serves them.

The view (view/asset-storage.js) browses what an AssetStorage keeps (files, media, tables, vector sets, graphs) and, for
whoever manages it, its stores: where each kind is kept, on which prompits pool. It talks to the AssetStorage that
serves it through one reference, `asset-console` (contracts.py). Both its lists are phemacast's list-detail kit (AGENTS.md
"Lists are list and detail"), put before the view's own script. It draws no input fields of its own, so AI apps reach the
same things through the kit's find and open actions and the view's own below.

- Local AssetStorage (scripts/run_local_asset_storage.py) ships the release and the Phema as a local resource
  (`/local/v2/views/`, `/local/v2/phemas/asset-storage`); the Terminal keeps its own copy of the Phema.
- A site's AssetStorage serves the release from its own app (`/api/asset-storage/view-releases/`) and lists it on its
  card once it knows its agent id (`publish_site`).

The release is plain script (the kit's plain script, then the view's) and style, built without esbuild, so it can be
captured on a user's computer.
"""
from __future__ import annotations

from copy import deepcopy
import logging
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

from phemacast.agent_view import list_detail
from phemacast.agent_view.contracts import CAPABILITY
from phemacast.agent_view.release import ViewRelease
from phemacast.core.composition_permissions import KEY as PERMISSIONS
from phemacast.core.layout import GRAMMAR, from_layout
from prompits.core.capabilities import digest

from .contracts import ENVELOPE, PHEMA_ID, PULSE, REFERENCE, VIEW_ID

PACKAGE = Path(__file__).resolve().parent
LOCAL_PREFIX = '/local/v2/views/'
SITE_PREFIX = '/api/asset-storage/view-releases/'
RENDERER = {'id': CAPABILITY['id'], 'version': CAPABILITY['version']}
# A Terminal keeps its own copy of a Phema a component ships and takes a new one only when this goes up.
PHEMA_REVISION = 1
TITLE = 'Asset Storage'
DESCRIPTION = ('Browse the files, media, tables, vector sets and graphs an AssetStorage keeps, and choose where it keeps '
               'each kind.')
MESSAGES = {TITLE: {'zh-Hant': '資產儲存'},
            DESCRIPTION: {'zh-Hant': '瀏覽 AssetStorage 保存的檔案、媒體、資料表、向量集與圖，並選擇每一類存放的位置。'}}
PARAMETERS: dict = {}
CONSOLE_SECONDS = 120


def _action(identity, title, description, effect, properties, required=(), **schema):
    return {'id': identity, 'title': title, 'description': description, 'effect': effect,
            'inputSchema': {'type': 'object', 'additionalProperties': False, 'properties': deepcopy(properties),
                            **({'required': list(required)} if required else {}), **schema},
            'outputSchema': {'type': 'object'}, 'maxPoints': 0, 'confirm': 'auto', 'sourceModes': ['parameters']}


ASSET = {'type': 'string', 'minLength': 1, 'maxLength': 200, 'description': 'An asset, by its name as the list shows it.'}
STORE = {'type': 'string', 'minLength': 1, 'maxLength': 120, 'description': 'A store, by its name as the Stores list shows it.'}
KINDS = ['files', 'media', 'database', 'vectors', 'graph']
KIND_WORDS = 'files, media, database (Tables), vectors or graph (Graphs)'
OFFSET = {'type': 'integer', 'minimum': 0}
LIMIT = {'type': 'integer', 'minimum': 1, 'maximum': 200}
# What an AI app may ask this view to do (manifest extension phemacast:ai-actions). The view's own code runs each with
# the steps a click takes, so the AssetStorage answers as it does for the person. Everything here reads or only changes
# what the view shows, except Make default (Undo makes the earlier default the default again) and Add a store (no key,
# password or sign-in: it uses a folder or a connection the AssetStorage already has; the Terminal asks the person
# first, since removing a store stays in the window). Never declared: deleting an asset and removing a store.
AI_ACTIONS = (
    _action('describe', 'Describe the Asset Storage',
            'Reads AssetStorage again and tells how much is kept against the quota, how many assets each kind holds, '
            'the stores (kind, backend, default, state; for whoever manages them where each is and what it holds), '
            'the open asset and tab, the Kind shown, and what Add a store offers. Nothing changes.', 'read', {}),
    _action('refresh', 'Refresh the Asset Storage',
            'Reads the overview and the assets list again, as the Refresh button does, and answers as describe does.',
            'read', {}),
    *list_detail.ai_actions('assets', 'assets', sorts=('name', 'size', 'updated')),
    _action('show_kind', 'Show one kind of asset',
            'Shows only one kind in the assets list, as its Kind menu does: all, ' + KIND_WORDS + '. Answers how many '
            'are shown and the first 50 names.', 'view', {'kind': {'enum': ['all', *KINDS]}}, ['kind']),
    _action('read_asset', 'Read an asset',
            'Reads the open asset, or one named, as its detail shows it: kind, type, size, store, when it changed, '
            'description, tags and structure; and its contents: a text file\'s text, a JSON file as fields, a '
            'picture\'s type and size, a table\'s first 20 rows, a vector set\'s first 20 vectors or a graph\'s first '
            '20 nodes, by the names similar, neighbors and path take. Text stops at 20000 characters.', 'read',
            {'asset': ASSET}),
    _action('rows', 'Read table rows',
            'Reads a page of a table\'s rows. filters are {column, op, value} (op: eq, ne, lt, le, gt, ge, contains); '
            'order_by is a column.', 'read',
            {'asset': ASSET, 'filters': {'type': 'array', 'maxItems': 10, 'items': {
                'type': 'object', 'additionalProperties': False, 'required': ['column'],
                'properties': {'column': {'type': 'string', 'maxLength': 40},
                               'op': {'enum': ['eq', 'ne', 'lt', 'le', 'gt', 'ge', 'contains']},
                               'value': {'type': ['string', 'number', 'boolean', 'null']}}}},
             'order_by': {'type': 'string', 'maxLength': 40}, 'descending': {'type': 'boolean'},
             'offset': OFFSET, 'limit': LIMIT},
            ['asset']),
    _action('vectors', 'Read a vector set',
            'Reads a page of a vector set\'s vectors in order, as its list shows them: each one\'s name and metadata, '
            'with the total and the next offset.', 'read', {'asset': ASSET, 'offset': OFFSET, 'limit': LIMIT}, ['asset']),
    _action('similar', 'Find similar vectors',
            'Finds the vectors in a vector set nearest the one named, best first, with their scores, as Find similar '
            'does.', 'read',
            {'asset': ASSET, 'item': {'type': 'string', 'minLength': 1, 'maxLength': 200,
                                      'description': 'A vector, by its name as vectors and read_asset give it.'},
             'limit': {'type': 'integer', 'minimum': 1, 'maximum': 100}}, ['asset', 'item']),
    _action('graph', 'Read a graph',
            'Reads a page of a graph\'s nodes (name, labels, properties) or edges (from, to, label), as its Nodes and '
            'Edges lists show them, with the next offset.', 'read',
            {'asset': ASSET, 'list': {'enum': ['nodes', 'edges']}, 'offset': OFFSET, 'limit': LIMIT}, ['asset']),
    _action('neighbors', 'Read a node\'s neighbors',
            'Reads the nodes a graph node is linked to and the edges between them, as opening a node does.', 'read',
            {'asset': ASSET, 'node': {'type': 'string', 'minLength': 1, 'maxLength': 200,
                                      'description': 'A node, by its name as graph and read_asset give it.'},
             'direction': {'enum': ['out', 'in', 'both']}}, ['asset', 'node']),
    _action('path', 'Find a path in a graph',
            'Finds the shortest path from one node to another within 4 steps, as Path from here and Path to here do.',
            'read', {'asset': ASSET, 'from': {'type': 'string', 'minLength': 1, 'maxLength': 200, 'description': 'The node it starts at.'},
                     'to': {'type': 'string', 'minLength': 1, 'maxLength': 200, 'description': 'The node it ends at.'}},
            ['asset', 'from', 'to']),
    _action('open_tab', 'Open a tab', 'Opens the Assets or the Stores tab, as its button does.', 'view',
            {'tab': {'enum': ['assets', 'stores']}}, ['tab']),
    *list_detail.ai_actions('stores', 'stores', sorts=('name', 'state', 'assets', 'bytes')),
    _action('make_default', 'Make a store the default',
            'Makes a store the default for its kind, as Make default does: new assets of that kind are kept there. '
            'Only whoever manages the stores. Undo makes the earlier default the default again.', 'edit', {'store': STORE},
            ['store']),
    {**_action('add_store', 'Add a store',
               'Adds a store, as Add a store does: what it keeps (' + KIND_WORDS + '), the backend it is kept in, the '
               'folder or connection (describe lists them; with one, it may be left out), and whether it becomes the '
               'default. It names the store itself. Only whoever manages the stores; the Terminal asks first.', 'edit',
               {'kind': {'enum': KINDS}, 'kept_in': {'type': 'string', 'minLength': 1, 'maxLength': 60,
                                                     'description': 'The backend, by its name as describe gives it.'},
                'place': {'type': 'string', 'minLength': 1, 'maxLength': 400,
                          'description': 'The folder by its name or path, or the connection by its name.'},
                'default': {'type': 'boolean'}}, ['kind', 'kept_in']),
     'confirm': 'always'},
)


class PlainRelease(ViewRelease):
    """A release of plain script: the view file as it is, so no build tools are needed where it is captured."""

    def build(self, dependencies, directory):
        entry = Path(self.sources) / self.entry
        return (list_detail.plain_script() + '\n' + entry.read_text(encoding='utf-8')).encode('utf-8'), \
            [list_detail.SCRIPT, entry]


def release(prefix: str = LOCAL_PREFIX) -> PlainRelease:
    return PlainRelease(view_id=VIEW_ID, sources=PACKAGE / 'view', entry='asset-storage.js',
                        styles=(str(list_detail.STYLE), str(PACKAGE / 'view/asset-storage.css')), prefix=prefix,
                        html='<main id="asset-storage"></main>', owner='AssetStorage',
                        bindings=({'id': REFERENCE, 'schemaDigest': digest(ENVELOPE)},),
                        implementation=(str(PACKAGE / 'release.py'), str(PACKAGE / 'contracts.py')),
                        ai_actions=AI_ACTIONS)


def phema(publisher: str, view: Optional[PlainRelease] = None, owner: str = '') -> Dict[str, Any]:
    """The Asset Storage Phema: the view, as tall as its window."""
    view = view or release()
    references = [{'id': REFERENCE, 'kind': 'pulse', 'target': {'agentId': publisher, 'pulse': PULSE}, 'inputs': {},
                   'interaction': {'inputSchema': deepcopy(ENVELOPE)}, 'refresh': {'trigger': 'manual'},
                   'maxAgeSeconds': 0, 'timeoutSeconds': CONSOLE_SECONDS, 'onFailure': 'retain'}]
    document = {'id': PHEMA_ID, 'name': TITLE, 'description': DESCRIPTION,
                'extensions': {'phemacast:ui': {'version': 1, 'defaultLocale': 'en', 'messages': deepcopy(MESSAGES)}},
                'design': {'schemaVersion': GRAMMAR, 'id': PHEMA_ID, 'title': TITLE, 'params': deepcopy(PARAMETERS),
                           'dataRequirements': [],
                           # The rows stretch with the window (snapToGrid), so the view reaches its bottom edge.
                           'layout': {'id': 'asset-storage-layout', 'type': 'grid', 'columns': 12, 'snapToGrid': True, 'children': [
                               {'id': 'asset-storage', 'title': TITLE, 'renderer': deepcopy(RENDERER),
                                'position': {'column': 1, 'row': 1, 'columnSpan': 12, 'rowSpan': 1},
                                'media': view.reference(publisher)}]}}}
    permissions = {'version': '1', 'references': [{'id': REFERENCE, 'effect': 'action', 'classification': 'private',
                                                   'maxPoints': 0}],
                   'dataFlows': [], 'mediaOrigins': [], 'localOrigins': [], 'requirements': [], 'privateFields': [],
                   'plugins': [], 'childAuthority': {}}
    return from_layout(document, owner=owner, references=references, capabilities=[{'id': PERMISSIONS, 'version': '1.0.0'}],
                       extensions={'phemacast:source_mode': 'parameters', PERMISSIONS: permissions})


def local_publication(pulser: Any, config: Dict[str, Any], folder: Path) -> Tuple[Dict[str, Path], Dict[str, Any]]:
    """For a Local AssetStorage: capture the release in `folder` (outside the checkout), list it on the card, and give
    the views and Phemas install_pulser_local serves. The publisher is the local resource's own id."""
    from phemacast.network.service import endpoint
    publisher = 'local-' + config['resourceId']
    view = release(LOCAL_PREFIX)
    directory, manifest = view.capture(publisher, endpoint(config)['url'].rstrip('/'), Path(folder), dependencies=None)
    view.advertise(pulser.agent_card, manifest)
    return ({manifest['release']: directory},
            {PHEMA_ID: {'name': TITLE, 'revision': PHEMA_REVISION, 'phema': phema(publisher, view)}})


def publish_site(agent: Any, folder: Path) -> Optional[Dict[str, Any]]:
    """For a site's AssetStorage: capture the release, serve it on the agent's app and list it on its card. Before the
    agent knows its id it starts without the view."""
    agent_id = str(getattr(agent, 'agent_id', '') or '')
    if not agent_id:
        logging.getLogger(__name__).info('Asset Storage view not published: no agent id yet.')
        return None
    origin = str(agent.agent_card.get('address') or agent._resolve_advertised_address()).rstrip('/')
    view = release(SITE_PREFIX)
    try:
        directory, manifest = view.capture(agent_id, origin, Path(folder), dependencies=None)
    except (OSError, ValueError) as exc:
        logging.getLogger(__name__).warning('Asset Storage view not published: %s', exc)
        return None
    view.serve(agent.app, directory, manifest['release'])
    view.advertise(agent.agent_card, manifest)
    return manifest
