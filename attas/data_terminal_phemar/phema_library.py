"""Phemas this Terminal keeps, so an account can open them without asking the App Consultant again.

Each record is one Phema definition with where it came from: `bundled` (a starter Phema that ships in the package's
seed folder), `local` (a Phema a component running on this computer ships, such as Retis MAS Manager's own page) or
`app-consultant` (saved from the catalog, with the catalog key and revision it had then, so the selector can offer
the catalog's newer revision) or `block` (a reusable block, a Phema carrying `phemacast:reusable-phemar`, that an agent
kept for the person through a data request, tagged with that agent) or `edited` (a page the person saved from Phema
Edit, with the sources and values they chose for it). The records are the account's own, in this
Terminal's store; no agent keeps them.
Bundled and local Phemas are added to an account once; one the user removed stays removed. A local Phema whose
program on this computer now ships another copy (a newer revision, or other content) is re-saved from it when the kept
Phemas are listed (`refresh`); one of another computer is offered as an update. A kept page of this
computer that no program here ships now is marked on its own (`page_marks`): this version doesn't include it, its
component isn't installed, or its component isn't ready, as this Terminal's Retis MAS Manager says; unmarked when that
can't be told.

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
EDITED = 'edited'
MAX_EDITED = 200  # per account
# What a page saved from Phema Edit keeps beside its Phema (browser-phema-model.js keptSettings); a window that opens it
# checks them again, as it does any page's.
SETTINGS = ('fieldBindings', 'refreshOverrides', 'contentOverrides', 'instrumentOverrides', 'parameterValues', 'range', 'layoutTabs')
REFRESH_WAIT = 3.0     # seconds a list of the kept Phemas waits for a program to give its current page
STATUS_KEPT = 30.0     # seconds this Terminal's MAS Manager's list of components is used before it is asked again
STATUS_WAIT = 3.0      # seconds the chooser's list waits for that MAS Manager
STATUS_STALE = 600.0   # seconds its last answer stands in while it is slow or doesn't answer
STATUS_GIVE_UP = 60.0  # seconds one question to it may take before it is asked again
MISSING_KEPT = 600.0   # seconds a page's mark stays named for its programs (local_resources.not_answering)
LANGUAGES = ('en', 'zh-Hant', 'zh-Hans', 'ja', 'es', 'fr')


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


def save_edited(store, owner, body):
    """Keep a page the person edited, under the name they gave it: a new copy, or over one they saved before
    (`replaces`: its id and the revision they saw, so a copy saved again elsewhere is never overwritten unseen)."""
    if not isinstance(body, dict) or set(body) - {'phema', 'name', 'settings', 'replaces'}:
        raise HTTPException(422, 'Send the Phema, its name and its settings.')
    name, settings, replaces = _text(body.get('name'), 80), body.get('settings', {}), body.get('replaces')
    if not name:
        raise HTTPException(422, 'Enter a Phema name.')
    if not isinstance(settings, dict) or set(settings) - set(SETTINGS):
        raise HTTPException(422, 'A saved page keeps its sources, values and display settings only.')
    value, fingerprint = _checked(body.get('phema'))
    if replaces is None:
        if sum((row.get('source') or {}).get('kind') == EDITED for row in store.list(owner, KIND)) >= MAX_EDITED:
            raise HTTPException(409, f'At most {MAX_EDITED} edited Phemas are kept here; remove one first.')
        key, revision, expected = EDITED + ':' + secrets.token_hex(16), 1, 0
    else:
        row = store.get(owner, KIND, str(replaces.get('id')) if isinstance(replaces, dict) else '')
        source = row.get('source') or {}
        if source.get('kind') != EDITED:
            raise HTTPException(409, 'Only a Phema saved from Phema Edit can be saved over.')
        if source.get('revision') != replaces.get('revision'):
            raise HTTPException(409, 'This Phema was saved again in another window. Open Save Phema again.')
        key, revision, expected = source['key'], source['revision'] + 1, row['revision']
    payload = {'phema': value, 'name': name, 'description': '', 'settings': settings,
               'source': {'kind': EDITED, 'key': key, 'revision': revision, 'digest': fingerprint}}
    return summary(store.put(owner, KIND, record_id(key), payload, expected))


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


def listing(store, owner, folder: Path = SEEDS, local=(), marks=None):
    """The account's kept Phemas, after adding starters and local Phemas it has not seen.

    `local` lists what components on this computer ship now: {'key', 'name', 'revision', 'digest', 'phema' (or None
    when only its summary was read)}. A new one needs its Phema; one already kept gets `update` when it differs.
    Each kept Phema `marks` names (`page_marks`) says what it is missing here (`missing`).
    """
    marks = marks or {}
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
        if row['id'] in marks:
            value['missing'] = marks[row['id']]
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


async def refresh(store, owner, network, offers):
    """Re-save each local Phema kept here that differs from the one the program this Terminal sees ships now (the offer
    with the same key), as its Update does. Returns the keys re-saved.

    The views inside a page always come from the program running now, so an earlier copy drew them in a layout that no
    longer fits them, and the chooser found the page by its earlier name only. A program of this computer refreshes
    its pages here. A page of another computer is refreshed only when it calls a program this Terminal can't see: that
    program may now run for another MAS Manager, or be installed again under another id. Otherwise its new version is
    offered (`differs`), as is that of a page whose program doesn't answer now. A window already open keeps its page."""
    clients = getattr(network, 'local_clients', None) if network is not None else None
    if not clients or not offers:
        return []
    discovery = getattr(clients, 'discovery', None)
    visible = {'local-' + row['id'] for row in discovery.resources()} if discovery else None
    by_key = {item['key']: item for item in offers}
    due = []
    for row in store.list(owner, KIND):
        source = row.get('source') or {}
        item = by_key.get(source.get('key'))
        if source.get('kind') != 'local' or item is None or not differs(row, item):
            continue
        if item.get('elsewhere') and (visible is None or not local_callees(row.get('phema')) - visible):
            continue
        due.append((row, item))

    async def renew(row, item):
        try:
            value = await asyncio.wait_for(clients.phema(item['resource'], item['id']), REFRESH_WAIT)
            revision = int(value.get('revision') or item['revision'])
            current = store.get(owner, KIND, row['id'])  # gone when the person removed it meanwhile: it stays removed
            source = current.get('source') or {}
            if (_checked(value['phema'])[1], revision) == (_kept_digest(current), source.get('revision')):
                return None  # the program gives the copy kept here, whatever its description says
            save(store, owner, phema=value['phema'], key=item['key'], revision=revision, name=item['name'], kind='local')
        except (HTTPException, asyncio.TimeoutError):
            return None  # the program did not answer now: the copy stays, offered as an update
        return item['key']
    return [key for key in await asyncio.gather(*(renew(row, item) for row, item in due)) if key]


def _names(row):
    """A component's names in the languages a window shows, as its MAS Manager row gives them; its English name alone
    from a row that gives only one."""
    given = row.get('names') if isinstance(row.get('names'), dict) else {}
    # A name a sentence can carry: short, printable and with no markup.
    # (No braces either: the window shows it in a sentence that takes it as an argument.)
    shown = lambda text: (isinstance(text, str) and 1 <= len(text.strip()) <= 80 and text.strip().isprintable()
                          and not any(mark in text for mark in '<>&{}'))
    names = {code: text.strip() for code, text in given.items() if code in LANGUAGES and shown(text)}
    if 'en' not in names and shown(row.get('name')):
        names['en'] = row['name'].strip()
    return names


def _port(row):
    """The port a running component's program was given (its `--port`), as its MAS Manager row says; None otherwise."""
    port = (row.get('ports') if isinstance(row.get('ports'), dict) else {}).get('--port')
    return port if isinstance(port, int) and not isinstance(port, bool) and 1024 <= port <= 65535 else None


def _components(answer):
    """The components a MAS Manager's `mas_status` lists: [{'id', 'state', 'available', 'names', 'pages', 'port'}],
    `pages` the ids of the pages the component's program serves, or None where its row doesn't say (a component installed
    before rows named them, or a parts list from before); `port` where its program listens while it runs. None for a MAS
    Manager whose rows name no pages (one from before) or that lists no component."""
    response = answer.get('response') if isinstance(answer, dict) and isinstance(answer.get('response'), dict) else answer
    rows = response.get('components') if isinstance(response, dict) else None
    if not isinstance(rows, list) or not rows or not all(isinstance(row, dict) and 'pages' in row for row in rows):
        return None
    return [{'id': str(row.get('id') or ''), 'state': str(row.get('state') or ''),
             'available': row.get('available_here') is not False, 'names': _names(row),
             'pages': frozenset(page for page in row['pages'] if isinstance(page, str))
             if isinstance(row['pages'], list) else None, 'port': _port(row)} for row in rows]


async def _ask_manager(network, clients, manager, token, state):
    """Ask this Terminal's MAS Manager once for its components, with this Terminal's note, and keep what it tells."""
    from .notices import MANAGER_PULSE
    caller = network.local_caller(token) if callable(getattr(network, 'local_caller', None)) else None
    envelope = {'operation': 'mas_status', 'request_key': 'terminal-' + secrets.token_hex(8), 'parameters': {'language': 'en'}}
    try:
        rows = _components(await asyncio.wait_for(clients.call(manager['id'], MANAGER_PULSE, envelope, caller=caller),
                                                  STATUS_GIVE_UP))
    except Exception:  # noqa: BLE001 - not told now: what it told before stands in
        return None
    if rows is not None:
        state.update(rows=rows, at=time.monotonic())
    return rows


async def manager_components(network, token):
    """The components this Terminal's own Retis MAS Manager lists (`_components`), or None when that can't be told now:
    no MAS Manager for this Terminal, one from before its rows named pages, or no answer yet.

    It is asked at most every STATUS_KEPT seconds, and the chooser's lists wait at most STATUS_WAIT from when it was
    asked, together: a MAS Manager that never answers holds one list at a time, not every list. An answer that comes
    later is kept for the next list, and while it is slow or doesn't answer its last answer stands in for up to
    STATUS_STALE seconds: its slowness leaves unmarked only what it never told, never every page."""
    clients = getattr(network, 'local_clients', None) if network is not None else None
    if clients is None:
        return None
    from .notices import manager_of
    manager = manager_of(clients)
    if manager is None:
        return None
    state = getattr(network, 'manager_status', None)
    if not isinstance(state, dict) or state.get('manager') != manager['id']:
        state = network.manager_status = {'manager': manager['id'], 'rows': None, 'at': None, 'asked': None, 'task': None}
    loop, now = asyncio.get_running_loop(), time.monotonic()
    task = state['task']
    if task is not None and (task.done() or task.get_loop() is not loop):
        task = state['task'] = None
    fresh = state['at'] is not None and now - state['at'] < STATUS_KEPT
    asking = task is None and not fresh and (state['asked'] is None or now - state['asked'] >= STATUS_KEPT)
    if asking:
        state['asked'] = now
        task = state['task'] = loop.create_task(_ask_manager(network, clients, manager, token, state))
    # A list waits for the question it asked, and one that comes while that question is young and nothing was told yet
    # waits with it, up to STATUS_WAIT from when it was asked; never again and again for a MAS Manager that is silent.
    if asking:
        wait = STATUS_WAIT
    elif task is not None and state['rows'] is None:
        wait = STATUS_WAIT - (now - state['asked'])
    else:
        wait = 0
    if task is not None and wait > 0:
        try:
            await asyncio.wait_for(asyncio.shield(task), wait)
        except Exception:  # noqa: BLE001 - still asking: its answer is kept for the next list
            pass
    if state['rows'] is None or time.monotonic() - state['at'] > STATUS_STALE:
        return None
    return state['rows']


def _port_of(url):
    """The port of a program's address on this computer (http://127.0.0.1:<port>), or None."""
    from urllib.parse import urlsplit
    try:
        return urlsplit(url).port if isinstance(url, str) else None
    except ValueError:
        return None


async def resource_names(network, token):
    """This computer's own programs as its Retis MAS Manager names them: {resource id: {'names', 'state'}}, `names` in
    each language its entry gives (`_names`) and `state` the MAS Manager's word (running, stopped, starting…). A program
    Bonjour lists is its component when it listens at the port the MAS Manager gave that component's start: the port it
    gives now, or the one it gave while this Terminal last saw it running, since a stopped component's row gives none and
    Bonjour keeps listing a stopped program for a while. Empty when no MAS Manager answers for this Terminal
    (`manager_components`); a program it doesn't run (the MAS Manager itself, one started by hand) isn't named.
    Notices' sources (notices.py), This device's list (local_resources.py) and Find an agent (agent_access_view.py) read
    it, so a program keeps one name in the window's language everywhere."""
    components = await manager_components(network, token)
    if not components:
        return {}
    seen = getattr(network, 'component_ports', None)
    if not isinstance(seen, dict):
        seen = network.component_ports = {}
    for row in components:
        if row['port'] is not None:
            seen[row['port']] = row['id']  # in memory only: the last component seen listening there
    while len(seen) > 256:
        seen.pop(next(iter(seen)))
    by_id = {row['id']: row for row in components}
    by_port = {row['port']: row for row in components if row['port'] is not None}
    clients = getattr(network, 'local_clients', None)
    try:
        listed = clients.discovery.resources() if clients is not None else []
    except Exception:  # noqa: BLE001 - nothing listed now: nothing named
        return {}
    named = {}
    for resource in listed:
        if not isinstance(resource, dict) or resource.get('paired') or resource.get('relay') or resource.get('kind') == 'manager':
            continue
        port = _port_of(resource.get('url'))
        row = by_port.get(port) or by_id.get(seen.get(port))
        if row is not None and isinstance(resource.get('id'), str):
            named[resource['id']] = {'names': dict(row['names']), 'state': row['state']}
    return named


async def program_names(network, token):
    """`resource_names`, or {} when that can't be told now: names are a nicety, and what asks for them goes on without.
    The MAS Manager is asked at most every STATUS_KEPT seconds and waited for at most STATUS_WAIT."""
    if network is None or getattr(network, 'local_clients', None) is None:
        return {}
    try:
        return await resource_names(network, token or '')
    except Exception:  # noqa: BLE001
        return {}


def _mark(page, components):
    """What a kept page of this computer, which no program here ships now, is missing here, by the components this
    Terminal's MAS Manager lists: {'reason': 'not-offered'} when none offers it; {'reason': 'not-here'} when those that
    offer it are not for this computer; {'reason': 'not-installed', 'names'} when the one that offers it isn't
    installed; {'reason': 'not-ready', 'names', 'state'} when it is installed but not running. None when it runs (as
    before), or when that can't be told: a component that doesn't say which pages it serves may serve it."""
    told = [row for row in components if row['pages'] is not None]
    untold = [row for row in components if row['pages'] is None]
    offering = [row for row in told if page in row['pages']]
    installed = [row for row in offering if row['state'] != 'not_installed']
    if any(row['state'] == 'running' for row in installed):
        return None
    # A component is named by a name it gave that a sentence can carry; one with none leaves the page unmarked.
    if installed:
        return {'reason': 'not-ready', 'names': installed[0]['names'], 'state': installed[0]['state']} \
            if installed[0]['names'] else None
    if any(row['state'] != 'not_installed' for row in untold):
        return None
    here = [row for row in offering if row['available']]
    if here:
        return {'reason': 'not-installed', 'names': here[0]['names']} if here[0]['names'] else None
    if untold:
        return None
    return {'reason': 'not-here'} if offering else {'reason': 'not-offered'}


async def page_marks(store, owner, network, offers, components):
    """{kept record id: what it is missing here (`_mark`)} for the account's kept pages of this computer that no
    program here ships now, each on its own; {} when `components` is None (it can't be told now). A page of another
    computer (`local:<computer>:<id>`) is never marked.

    A component whose row doesn't say which pages it serves, but whose program runs here and names it, serves the pages
    its program describes. A page whose program this Terminal saw since it started is never one this version doesn't
    include, nor one that isn't for this computer. Each marked page's mark is named on `network` for the programs it
    calls, for a while, so a panel of that page says so (local_resources.not_answering); another page calling the same
    programs never reads it. A page a program here ships now, or one no longer marked, loses its mark at once."""
    clients = network.local_clients
    if components is not None:
        try:
            described = await clients.all_described()
        except HTTPException:
            described = []
        serving = {}
        for row in described:
            caller = row.get('caller') if isinstance(row.get('caller'), dict) else {}
            if caller.get('component') and not row.get('paired') and not row.get('relay'):
                serving.setdefault(caller['component'], set()).update(
                    item['id'] for item in row.get('phemas') or () if isinstance(item, dict) and isinstance(item.get('id'), str))
        components = [{**row, 'pages': frozenset(serving[row['id']])} if row['pages'] is None and row['id'] in serving
                      else row for row in components]
    from .local_resources import page_of
    offered = {item['key'] for item in offers}
    # What runs here now, read only when a page may be marked.
    visible = {'local-' + row['id'] for row in clients.discovery.resources()} if components is not None else set()
    now = time.monotonic()
    marks, named, cleared = {}, {}, set()
    for row in store.list(owner, KIND):
        source = row.get('source') or {}
        key = source.get('key')
        if source.get('kind') != 'local' or not isinstance(key, str) or key.count(':') != 1:
            continue
        callees, page = local_callees(row.get('phema')), page_of(row.get('phema'))
        pairs = {(page, callee) for callee in callees} if page else set()
        mark = None if key in offered or components is None else _mark(key.split(':', 1)[1], components)
        if mark and mark['reason'] in ('not-offered', 'not-here') and (
                callees & visible or any(clients.last_known(callee.removeprefix('local-')) for callee in callees)):
            mark = None  # a program it calls ran for this Terminal: that program may still serve it
        if mark is None:
            if key in offered or components is not None:
                cleared |= pairs
            continue
        marks[row['id']] = mark
        # Whether this Terminal had seen each program when the page was marked: one seen only since speaks for itself.
        named.update({pair: (now + MISSING_KEPT, mark, bool(clients.last_known(pair[1].removeprefix('local-'))))
                      for pair in pairs})
    kept = {pair: value for pair, value in (getattr(network, 'missing_pages', None) or {}).items()
            if value[0] > now and pair not in cleared}
    kept.update(named)
    network.missing_pages = kept
    return marks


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
                     'resource': entry['localId'], 'id': phema_id, 'phema': None, 'elsewhere': bool(elsewhere),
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
        # Phema Edit's Save Phema needs only the copies saved from Phema Edit: read from the store alone, with no local
        # discovery, MAS Manager or page marks, so its dialog opens at once (#1142).
        if request.query_params.get('kind') == EDITED:
            return {'phemas': [summary(row) for row in store.list(user['id'], KIND) if (row.get('source') or {}).get('kind') == EDITED]}
        kept = {row['id'] for row in store.list(user['id'], KIND)}
        removed = {row['id'] for row in store.list(user['id'], REMOVED)}
        try:
            local, answered = await local_offers(network, user.get('token', ''), kept, removed), True
        except HTTPException:
            local, answered = [], False  # the library still lists what it keeps when local discovery can't answer
        await refresh(store, user['id'], network, local)
        # What each kept page of this computer that no program here ships now is missing, each on its own, when what
        # runs here could be read and this Terminal's MAS Manager told which pages its components serve.
        # A page a program here ships now loses its earlier mark even when the MAS Manager can't tell now.
        marks = {}
        if answered and getattr(network, 'local_clients', None) is not None:
            components = await manager_components(network, user.get('token', ''))
            marks = await page_marks(store, user['id'], network, local, components)
        return {'phemas': listing(store, user['id'], folder, local, marks)}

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
        return {**summary(row), 'phema': row['phema'], **({'settings': row['settings']} if row.get('settings') else {})}

    @app.post('/api/kept-phemas')
    async def keep_edited(request: Request):
        user = await principal(request)
        return save_edited(store, user['id'], await request.json())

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
