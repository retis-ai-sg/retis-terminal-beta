"""Phemas this Terminal keeps, so an account can open them without asking the App Consultant again.

Each record is one Phema definition with where it came from: `bundled` (a starter Phema that ships in the package's
seed folder), `local` (a Phema a component running on this computer ships, such as Retis MAS Manager's own page) or
`app-consultant` (saved from the catalog, with the catalog key and revision it had then, so the selector can offer
the catalog's newer revision) or `block` (a reusable block, a Phema carrying `phemacast:reusable-phemar`, that an agent
kept for the person through a data request, tagged with that agent). The records are the account's own, in this
Terminal's store; no agent keeps them.
Bundled and local Phemas are added to an account once; one the user removed stays removed. A local Phema whose
component now ships another copy (a newer revision, or other content) is offered as an update; one that calls a program
this Terminal can't see is re-saved from the program it sees that ships the same page (`repoint`). One whose component
is not installed on this computer is marked so (`not_installed`).

Nothing here knows what a Phema shows: it stores, lists, returns and removes definitions.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import secrets
import time
from pathlib import Path

from fastapi import HTTPException, Request

KIND = 'phema-definition'
REMOVED = 'phema-definition-removed'
SEEDS = Path(__file__).with_name('seed_phemas')
TEXT = 300
BLOCK = 'block'
MAX_BLOCKS = 200  # per agent and account
STATUS_KEPT = 30.0     # seconds this Terminal's MAS Manager's list of components is used again
STATUS_WAIT = 3.0      # seconds the chooser's list waits for that MAS Manager
MISSING_KEPT = 600.0   # seconds a page's program stays named as not installed (local_resources.not_answering)


def record_id(key: str) -> str:
    return 'p-' + hashlib.sha256(key.encode()).hexdigest()[:24]


def seeds(folder: Path = SEEDS) -> list[dict]:
    rows = []
    for path in sorted(folder.glob('*.json')) if folder.is_dir() else ():
        value = json.loads(path.read_text(encoding='utf-8'))
        rows.append({'key': 'bundled:' + value['id'], 'name': value['name'], 'description': value.get('description', ''),
                     'revision': int(value.get('revision') or 1), 'phema': value['phema'], 'kind': 'bundled'})
    return rows


def _checked(phema):
    from phemacast.core.composition import validate_composition
    from prompits.core.capabilities import digest
    try:
        value = validate_composition(phema)
    except (ValueError, TypeError, KeyError) as error:
        raise HTTPException(422, 'Not a valid Phema: ' + str(error)[:200]) from error
    return value, digest(value)


def _text(value, limit=TEXT):
    return value.strip()[:limit] if isinstance(value, str) else ''


def save(store, owner, *, phema, key, revision, name, description='', kind='app-consultant'):
    if not isinstance(key, str) or not 1 <= len(key) <= 200:
        raise HTTPException(422, 'A Phema kept here needs the catalog key it came from.')
    if type(revision) is not int or revision < 1:
        raise HTTPException(422, 'A Phema kept here needs its catalog revision.')
    value, fingerprint = _checked(phema)
    payload = {'phema': value, 'name': _text(name) or key, 'description': _text(description),
               'source': {'kind': kind, 'key': key, 'revision': revision, 'digest': fingerprint}}
    store.delete(owner, REMOVED, record_id(key))
    return summary(store.put(owner, KIND, record_id(key), payload))


def _own_text(row):
    """The kept Phema's own description when the record has none (a local Phema is kept with its name only), and its
    own translations of the name and description, as the Phema carries them (`phemacast:ui`). Nothing is rewritten."""
    from phemacast.core.composition import composition
    try:
        document = composition(row['phema'])['presentation']['document']
    except (KeyError, TypeError, ValueError):
        return row.get('description', ''), None
    description = row.get('description') or next((text.strip()[:1000] for text in (document.get('description'),
                                                  (row.get('phema') or {}).get('description')) if isinstance(text, str) and text.strip()), '')
    bundle = (document.get('extensions') or {}).get('phemacast:ui')
    messages = (bundle or {}).get('messages') if isinstance(bundle, dict) and bundle.get('version') == 1 else None
    found = {key: {code: text for code, text in messages[key].items() if isinstance(code, str) and isinstance(text, str) and len(text) <= 1000}
             for key in dict.fromkeys((row.get('name'), description))
             if isinstance(key, str) and key and isinstance(messages, dict) and isinstance(messages.get(key), dict)}
    found = {key: value for key, value in found.items() if value}
    default = bundle.get('defaultLocale') if isinstance(bundle, dict) and isinstance(bundle.get('defaultLocale'), str) else 'en'
    return description, ({'version': 1, 'defaultLocale': default, 'messages': found} if found else None)


def summary(row):
    description, ui = _own_text(row)
    value = {'id': row['id'], 'name': row.get('name'), 'description': description,
             'source': row.get('source'), 'savedAt': row.get('updatedAt')}
    if ui:
        value['extensions'] = {'phemacast:ui': ui}  # the chooser shows its name and description in the viewer's language
    if (row.get('source') or {}).get('kind') == BLOCK and isinstance(row.get('block'), dict):
        value['block'] = row['block']  # its panel kind and tags, for a badge and a search
    return value


# --- blocks an agent keeps for the person (data request item `library-blocks`, phemacast data_requests) ------------
def _own_block(row, agent):
    source = row.get('source') or {}
    return source.get('kind') == BLOCK and source.get('agent') == agent


def blocks(store, owner, agent, query=''):
    """The blocks this agent kept for the account that match `query` (words in the name, description or tags), newest
    first; summaries only."""
    words = [w for w in str(query or '').casefold().split() if w]
    found = []
    for row in store.list(owner, KIND):
        if not _own_block(row, agent):
            continue
        text = ' '.join([str(row.get('name') or ''), str(row.get('description') or ''),
                         *map(str, (row.get('block') or {}).get('tags') or [])]).casefold()
        if all(word in text for word in words):
            found.append(summary(row))
    return sorted(found, key=lambda row: str(row.get('savedAt') or ''), reverse=True)


def block(store, owner, agent, identity):
    row = store.get(owner, KIND, identity)
    if not _own_block(row, agent):
        raise HTTPException(404, 'Record unavailable.')
    return {**summary(row), 'phema': row['phema']}


def keep_block(store, owner, agent, name, phema):
    """Keep one block under `name` for the account; the same agent and name again keeps its newer version."""
    from phemacast.core import reusable_phemar
    from phemacast.core.composition import composition
    value, fingerprint = _checked(phema)
    found = reusable_phemar.read(composition(value).get('extensions'))
    if found is None:
        raise HTTPException(422, 'Only a block (a Phema carrying phemacast:reusable-phemar) is kept this way.')
    name = _text(name, 120)
    key = 'block:' + hashlib.sha256(json.dumps([agent, name.casefold()], ensure_ascii=False).encode()).hexdigest()[:32]
    identity = record_id(key)
    mine = [row for row in store.list(owner, KIND) if _own_block(row, agent)]
    current = next((row for row in mine if row['id'] == identity), None)
    if current is None and len(mine) >= MAX_BLOCKS:
        raise HTTPException(409, f'At most {MAX_BLOCKS} blocks are kept here; remove one first.')
    revision = int((current or {}).get('source', {}).get('revision') or 0) + 1
    payload = {'phema': value, 'name': name, 'description': _text(found.get('description')),
               'source': {'kind': BLOCK, 'key': key, 'revision': revision, 'digest': fingerprint, 'agent': agent},
               'block': {'kind': str(found['panel'].get('kind') or '')[:40], 'tags': [str(t)[:40] for t in found.get('tags') or []][:12]}}
    return summary(store.put(owner, KIND, identity, payload))


def remove_block(store, owner, agent, identity):
    block(store, owner, agent, identity)  # only one of this agent's blocks
    store.delete(owner, KIND, identity)
    return {'removed': identity}


def block_request(store, owner, agent, item):
    """The answer to one `library-blocks` item for the account, from this Terminal's own store."""
    if not isinstance(agent, str) or not agent:
        raise HTTPException(403, 'Only an agent this Terminal is calling keeps blocks here.')
    op = item['op']
    if op == 'list':
        return {'blocks': blocks(store, owner, agent, item.get('query', ''))}
    if op == 'get':
        return {'block': block(store, owner, agent, item['block'])}
    if op == 'keep':
        return {'block': keep_block(store, owner, agent, item['name'], item['phema'])}
    return remove_block(store, owner, agent, item['block'])


def listing(store, owner, folder: Path = SEEDS, local=(), missing=frozenset()):
    """The account's kept Phemas, after adding starters and local Phemas it has not seen.

    `local` lists what components on this computer ship now: {'key', 'name', 'revision', 'digest', 'phema' (or None
    when only its summary was read)}. A new one needs its Phema; one already kept gets `update` when it differs.
    The kept Phemas named in `missing` (`not_installed`) are marked `installed: false`.
    """
    kept = {row['id']: row for row in store.list(owner, KIND)}
    removed = {row['id'] for row in store.list(owner, REMOVED)}
    for seed in seeds(folder):
        identity = record_id(seed['key'])
        if identity not in kept and identity not in removed:
            save(store, owner, phema=seed['phema'], key=seed['key'], revision=seed['revision'], name=seed['name'],
                 description=seed['description'], kind='bundled')
    offered = {}
    for item in local:
        identity = record_id(item['key'])
        offered[identity] = item
        if identity not in kept and identity not in removed and item.get('phema') is not None:
            save(store, owner, phema=item['phema'], key=item['key'], revision=item['revision'], name=item['name'], kind='local')
    # The bundled copy of a Phema a running component now ships itself stays kept, but only the component's shows.
    shipped = {'bundled:' + item['key'].removeprefix('local:') for item in local}
    rows = []
    for row in store.list(owner, KIND):
        if (row.get('source') or {}).get('kind') == 'bundled' and row['source'].get('key') in shipped:
            continue
        value = summary(row)
        item = offered.get(row['id'])
        if item and (row.get('source') or {}).get('kind') == 'local' and differs(row, item):
            value['update'] = {'revision': int(item['revision'])}
        if row['id'] in missing:
            value['installed'] = False
        rows.append(value)
    return rows


def _kept_digest(row):
    from prompits.core.capabilities import digest
    kept = (row.get('source') or {}).get('digest')
    return kept if isinstance(kept, str) and kept else digest(row.get('phema'))


def differs(row, item):
    """The component ships another copy of this local Phema than the one kept here: a higher revision, or the same or a
    lower one with other content (its descriptor's digest). Either is offered as an update."""
    if int(item['revision']) > int(row['source'].get('revision') or 0):
        return True
    return isinstance(item.get('digest'), str) and bool(item['digest']) and item['digest'] != _kept_digest(row)


def local_callees(phema):
    """The programs on this computer a Phema calls: the `local-` agent ids its links name."""
    from phemacast.core.composition import reference_paths, walk_compositions
    try:
        return {agent for _, node in walk_compositions(phema) for ref in reference_paths(node).values()
                if isinstance(agent := (ref.get('target') or {}).get('agentId'), str) and agent.startswith('local-')}
    except (ValueError, TypeError, KeyError, AttributeError):
        return set()


async def repoint(store, owner, network, offers):
    """Re-save each local Phema kept here that calls a program this Terminal can't see, from the program it sees that
    ships the same page now (the offer with the same key). Returns the keys re-saved.

    A copy kept earlier names the program that shipped it then. That program may since run for another MAS Manager,
    which this Terminal does not see, or be installed again under another id; the page then said its program was not
    answering while Retis MAS Manager showed it running. A copy whose programs this Terminal sees
    is left as kept: one that differs is offered as an update instead (`differs`)."""
    clients = getattr(network, 'local_clients', None) if network is not None else None
    discovery = getattr(clients, 'discovery', None)
    if not discovery or not offers:
        return []
    visible = {'local-' + row['id'] for row in discovery.resources()}
    by_key = {item['key']: item for item in offers}
    done = []
    for row in store.list(owner, KIND):
        source = row.get('source') or {}
        item = by_key.get(source.get('key'))
        if source.get('kind') != 'local' or item is None or not differs(row, item):
            continue
        if not local_callees(row.get('phema')) - visible:
            continue
        try:
            value = await clients.phema(item['resource'], item['id'])
            save(store, owner, phema=value['phema'], key=item['key'], revision=int(value.get('revision') or item['revision']),
                 name=item['name'], kind='local')
        except HTTPException:
            continue  # the program did not answer now: the copy stays, offered as an update
        done.append(item['key'])
    return done


async def every_component_listed(network, token):
    """Whether every component this Terminal's own MAS Manager installed runs now and is listed here by its component
    id (the program's description names it when that MAS Manager started it). Then a page of this computer that no
    program here ships, and whose programs this Terminal never saw, is one whose component is not installed on this
    computer. The MAS Manager doesn't say which pages a component ships, so a component that is
    stopped, starting, being installed or not listed yet leaves it unknown: False, and nothing is marked. False too
    when this computer has no MAS Manager for this Terminal, or it doesn't answer in time."""
    clients = getattr(network, 'local_clients', None) if network is not None else None
    if clients is None:
        return False
    now, kept = time.monotonic(), getattr(network, 'manager_components', None)
    if kept and kept[0] > now:
        rows = kept[1]
    else:
        from .notices import MANAGER_PULSE, manager_of
        manager, rows = manager_of(clients), None
        if manager is not None:
            caller = network.local_caller(token) if callable(getattr(network, 'local_caller', None)) else None
            envelope = {'operation': 'mas_status', 'request_key': 'terminal-' + secrets.token_hex(8), 'parameters': {'language': 'en'}}
            try:
                answer = await asyncio.wait_for(clients.call(manager['id'], MANAGER_PULSE, envelope, caller=caller), STATUS_WAIT)
            except Exception:  # noqa: BLE001 - not known now: nothing is marked
                answer = None
            response = answer.get('response') if isinstance(answer, dict) and isinstance(answer.get('response'), dict) else answer
            components = response.get('components') if isinstance(response, dict) else None
            if isinstance(components, list) and all(isinstance(row, dict) for row in components):
                rows = [(str(row.get('id') or ''), str(row.get('state') or '')) for row in components]
        network.manager_components = (now + STATUS_KEPT, rows)
    if rows is None:
        return False
    try:
        described = await clients.all_described()
    except HTTPException:
        return False
    listed = {row['caller']['component'] for row in described
              if not row.get('paired') and not row.get('relay') and isinstance(row.get('caller'), dict) and row['caller'].get('component')}
    return all(state == 'not_installed' or (state == 'running' and component in listed) for component, state in rows)


def not_installed(store, owner, network, offers):
    """The kept Phemas of this computer whose component is not installed here, once every component this Terminal's
    MAS Manager installed is listed (`every_component_listed`): no program here ships the page now, and this Terminal
    never saw a program it calls. A page of another computer (`local:<computer>:<id>`) is never one. The programs those
    pages call are named on `network` for a while, so a panel that opens one says so (local_resources.not_answering)."""
    clients = network.local_clients
    offered = {item['key'] for item in offers}
    visible = {'local-' + row['id'] for row in clients.discovery.resources()}
    missing, programs = set(), set()
    for row in store.list(owner, KIND):
        source = row.get('source') or {}
        key = source.get('key')
        if source.get('kind') != 'local' or not isinstance(key, str) or key.count(':') != 1 or key in offered:
            continue
        callees = local_callees(row.get('phema'))
        if not callees or callees & visible or any(clients.last_known(callee.removeprefix('local-')) for callee in callees):
            continue
        missing.add(row['id'])
        programs |= callees
    now = time.monotonic()
    named = {program: until for program, until in (getattr(network, 'missing_programs', None) or {}).items() if until > now}
    named.update(dict.fromkeys(programs, now + MISSING_KEPT))
    network.missing_programs = named
    return missing


async def local_offers(network, token, kept=frozenset(), removed=frozenset()):
    """The Phemas components on this computer ship now, then those of components paired computers share (kept under
    their computer, `local:<computer>:<id>`, so one never hides another); the Phema itself is read only for ones this
    account lacks."""
    clients = getattr(network, 'local_clients', None) if network is not None else None
    if not clients:
        return []
    offers, seen = [], set()
    for entry in await network.local_entries(token):
        for item in entry.get('phemas') or []:
            phema_id = item.get('id')
            if not isinstance(phema_id, str):
                continue
            # Another computer's component (paired, or shared through Plaza) keeps its Phemas under that computer.
            elsewhere = entry.get('paired') or entry.get('relay')
            key = 'local:' + (elsewhere + ':' if elsewhere else '') + phema_id
            if key in seen:
                continue
            seen.add(key)
            name = _text(item.get('name')) or phema_id
            if elsewhere and entry.get('computer'):
                name = f"{name} · {_text(entry['computer'])}"
            offer = {'key': key, 'name': name, 'revision': int(item.get('revision') or 1),
                     'resource': entry['localId'], 'id': phema_id, 'phema': None,
                     # What it ships now, so a kept copy that differs is offered as an update (`differs`).
                     'digest': item['digest'] if isinstance(item.get('digest'), str) else None}
            identity = record_id(key)
            if identity not in kept and identity not in removed:
                try:offer['phema'] = (await clients.phema(entry['localId'], phema_id))['phema']
                except HTTPException:continue
            offers.append(offer)
    return offers


def chooser_preference(value):
    """What the Phema chooser remembers for this window: the storages left out of its search (each by the identity the
    chooser gave it), whether opening a Phema in a new Data Browser arranges the windows, the list's order (`opened` or
    `name`) and when this window last opened each Phema from it (newest 100, milliseconds). Nothing here knows which
    storages exist."""
    if not isinstance(value, dict) or set(value) - {'excluded', 'arrange', 'sort', 'opened'}:
        raise HTTPException(422, 'The Phema chooser keeps only the storages left out, whether to arrange windows, its order and recent openings.')
    if 'sort' in value and value['sort'] not in ('opened', 'name'):
        raise HTTPException(422, 'Sort the Phema list by last opened or by name.')
    opened = value.get('opened', [])
    text = lambda item: isinstance(item, str) and 1 <= len(item) <= 200
    if (not isinstance(opened, list) or len(opened) > 100
            or any(not isinstance(row, dict) or set(row) != {'storage', 'key', 'at'} or not text(row['storage']) or not text(row['key'])
                   or type(row['at']) is not int or not 0 < row['at'] < 10 ** 14 for row in opened)
            or len({(row['storage'], row['key']) for row in opened}) != len(opened)):
        raise HTTPException(422, 'List each opened Phema once, with its storage, key and time.')
    excluded = value.get('excluded', [])
    if (not isinstance(excluded, list) or len(excluded) > 50 or len(set(map(str, excluded))) != len(excluded)
            or any(not isinstance(item, str) or not 1 <= len(item) <= 200 for item in excluded)):
        raise HTTPException(422, 'List each storage left out once, by its identity.')
    if 'arrange' in value and not isinstance(value['arrange'], bool):
        raise HTTPException(422, 'Arrange windows is on or off.')
    return {k: value[k] for k in ('excluded', 'arrange', 'sort', 'opened') if k in value}


def install_phema_library_routes(app, store, principal, folder: Path = SEEDS, network=None):
    async def offers(user):
        kept = {row['id'] for row in store.list(user['id'], KIND)}
        removed = {row['id'] for row in store.list(user['id'], REMOVED)}
        try:
            return await local_offers(network, user.get('token', ''), kept, removed)
        except HTTPException:
            return []  # the library still lists what it keeps when local discovery can't answer

    @app.get('/api/kept-phemas')
    async def library(request: Request):
        user = await principal(request)
        kept = {row['id'] for row in store.list(user['id'], KIND)}
        removed = {row['id'] for row in store.list(user['id'], REMOVED)}
        try:
            local, answered = await local_offers(network, user.get('token', ''), kept, removed), True
        except HTTPException:
            local, answered = [], False  # the library still lists what it keeps when local discovery can't answer
        await repoint(store, user['id'], network, local)
        # Which kept pages of this computer have no component installed here: only when what runs
        # here could be read.
        missing = not_installed(store, user['id'], network, local) \
            if answered and await every_component_listed(network, user.get('token', '')) else set()
        return {'phemas': listing(store, user['id'], folder, local, missing)}

    @app.post('/api/kept-phemas/{identity}/update')
    async def update(identity: str, request: Request):
        """Take the newer revision a component on this computer ships for a local Phema kept here."""
        user = await principal(request)
        row = store.get(user['id'], KIND, identity)
        source = row.get('source') or {}
        if source.get('kind') != 'local':
            raise HTTPException(409, 'Only a Phema from a component on this computer updates here.')
        item = next((o for o in await offers(user) if o['key'] == source.get('key')), None)
        if item is None:
            raise HTTPException(404, 'The component that ships this Phema is not running on this computer.')
        value = await network.local_clients.phema(item['resource'], item['id'])
        return save(store, user['id'], phema=value['phema'], key=item['key'], revision=int(value.get('revision') or item['revision']),
                    name=item['name'], kind='local')

    @app.get('/api/kept-phemas/{identity}/picture')
    async def picture(identity: str, request: Request):
        """The picture of what a Phema kept here shows (phemacast.core.phema_picture), for the chooser: read from the
        component on this computer that ships it, each time, never kept. None for any other Phema, or when the
        component ships none or is not running."""
        from phemacast.core.phema_picture import checked
        user = await principal(request)
        source = store.get(user['id'], KIND, identity).get('source') or {}
        if source.get('kind') != 'local':
            return {'picture': None}
        item = next((o for o in await offers(user) if o['key'] == source.get('key')), None)
        if item is None:
            return {'picture': None}
        try:
            value = await network.local_clients.phema(item['resource'], item['id'])
        except HTTPException:
            return {'picture': None}
        return {'picture': checked(value.get('picture'))}

    @app.get('/api/kept-phemas/{identity}')
    async def kept(identity: str, request: Request):
        user = await principal(request)
        row = store.get(user['id'], KIND, identity)
        return {**summary(row), 'phema': row['phema']}

    @app.put('/api/kept-phemas')
    async def keep(request: Request):
        user = await principal(request)
        body = await request.json()
        if not isinstance(body, dict) or set(body) - {'phema', 'key', 'revision', 'name', 'description'}:
            raise HTTPException(422, 'Send the Phema, its catalog key and revision, and its name.')
        return save(store, user['id'], phema=body.get('phema'), key=body.get('key'), revision=body.get('revision'),
                    name=body.get('name'), description=body.get('description', ''))

    @app.delete('/api/kept-phemas/{identity}')
    async def remove(identity: str, request: Request):
        user = await principal(request)
        row = store.get(user['id'], KIND, identity)
        store.delete(user['id'], KIND, identity)
        if (row.get('source') or {}).get('kind') in ('bundled', 'local'):
            store.put(user['id'], REMOVED, identity, {'removed': True})  # a removed starter or local Phema is not added again
        return {'status': 'removed'}
