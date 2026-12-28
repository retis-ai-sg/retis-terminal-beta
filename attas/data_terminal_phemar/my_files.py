"""Saved page groups and the side rail's lists: an account's own state, kept only in its Terminal.

Saved page groups (LSEG gaps doc, gap 5, decided 2026-12-08): the person puts a set of open pages (Phema windows) into a
group and saves it under a name. A group keeps each page as a workspace keeps it, with its place, its page values and
its link group, so it reopens together with its pages still linked, and which page filled the workspace, if one did. The pages are checked and kept exactly as a saved
workspace's are (workspace_state.canonical_document): the Phema itself, secured, never a reference that could change.

The side rail (gap 7): Favourites (items the person starred), Recent (items opened lately) and My Files (saved pages,
saved groups and this window's workspaces). Stars and recent items are the account's, across its Terminal windows;
whether the rail is open, which list it shows and its list's places are this window's. Each item is named by its kind
and key only; the rail reads names and details from where each item lives.

Nothing here knows what a page shows: it stores, lists, returns and removes what the person saved.
"""
from __future__ import annotations

import re
import secrets
import time

from fastapi import HTTPException, Request

from phemacast.core.controls import LINK_GROUPS

GROUP = 'page-group'
RAIL = 'side-rail'
VIEW = 'side-rail-view'
ITEMS = 'items'

MAX_GROUPS = 100
MAX_PAGES = 12
MAX_STARS = 200
MAX_RECENT = 30
NAME_LIMIT = 60
KINDS = ('page', 'group', 'workspace')
SECTIONS = ('favourites', 'recent', 'files')
IDENTITY = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.:-]{0,199}')
GROUP_ID = re.compile(r'g-[a-f0-9]{24}')
LIST_KEY = re.compile(r'list-detail\.[a-z0-9_-]{1,60}')
# What a page in a group never keeps: handles to this session's panels and drafts the person was typing.
DROPPED = ('previewId', 'terminalDocumentId', 'opened', 'messages', 'discussionDrafts', 'interactionDrafts', 'commandDraft', 'z')


def _name(value, what='group'):
    if not isinstance(value, str) or not value.strip():
        raise HTTPException(422, f'Name the {what}.')
    name = ' '.join(value.split())
    if len(name) > NAME_LIMIT:
        raise HTTPException(422, f'Use a name of {NAME_LIMIT} characters or fewer.')
    return name


def _link(value):
    if value is None:
        return None
    if value not in LINK_GROUPS:
        raise HTTPException(422, 'Choose one of the link groups.')
    return value


def _get(store, owner, kind, identity):
    try:
        return store.get(owner, kind, identity)
    except HTTPException as error:
        if error.status_code == 404:
            return None
        raise


def _titles(pages):
    titles = []
    for page in pages:
        phema = page.get('phema') or page.get('customLayout') or {}
        titles.append(str(phema.get('name') or page.get('command') or 'Page')[:120])
    return titles


UI_LANGUAGES = ('en', 'zh-Hant', 'zh-Hans', 'ja', 'es', 'fr')


def _title_names(pages):
    """Each page's own translations of its name, as its Phema carries them (`phemacast:ui`), or None: the side rail shows
    a group's pages in the window's language, as their windows do (#814). The pages are read as the Terminal opens them
    (`workspace_state.project`, as `read_group` does), and nothing is rewritten."""
    from .workspace_state import project
    try:
        browsers = project({'workspaces': [{'browsers': pages}]})['workspaces'][0]['browsers']
    except Exception:  # a page the Terminal can't read shows its name as saved
        return [None] * len(pages)
    names = []
    for title, browser in zip(_titles(pages), browsers):
        layout = browser.get('customLayout') if isinstance(browser, dict) else None
        extensions = layout.get('extensions') if isinstance(layout, dict) and isinstance(layout.get('extensions'), dict) else {}
        nested = extensions.get('phemacast:layout') if isinstance(extensions.get('phemacast:layout'), dict) else {}
        bundle = extensions.get('phemacast:ui') or (nested.get('extensions') or {}).get('phemacast:ui')
        messages = bundle.get('messages') if isinstance(bundle, dict) and bundle.get('version') == 1 else None
        found = messages.get(title) if isinstance(messages, dict) else None
        found = {code: text[:120] for code, text in found.items() if code in UI_LANGUAGES and isinstance(text, str) and text.strip()} \
            if isinstance(found, dict) else {}
        names.append(found or None)
    return names + [None] * (len(pages) - len(names))


# --- saved page groups ---------------------------------------------------------------------------------------------
def group_summary(row):
    pages = row.get('pages') or []
    return {'id': row['id'], 'name': row.get('name'), 'linkGroup': row.get('linkGroup'), 'pages': len(pages),
            'titles': _titles(pages), 'titleNames': _title_names(pages), 'maximized': row.get('maximized'), 'savedAt': row.get('savedAt'), 'updatedAt': row.get('updatedAt')}


def list_groups(store, owner):
    rows = [group_summary(row) for row in store.list(owner, GROUP)]
    return sorted(rows, key=lambda row: str(row.get('name') or '').lower())


def read_group(store, owner, identity):
    from .workspace_state import project
    row = _get(store, owner, GROUP, identity) if GROUP_ID.fullmatch(identity or '') else None
    if row is None:
        raise HTTPException(404, 'That group is no longer saved.')
    pages = project({'workspaces': [{'browsers': row.get('pages') or []}]})['workspaces'][0]['browsers']
    return {**group_summary(row), 'pages': pages}


async def save_group(store, owner, identity, body):
    """Save a new group (`identity` None) or rename one: {name, pages?, linkGroup?, maximized?}. A new group needs its pages;
    `maximized` is the place among them of the page that filled the workspace, or null."""
    from .workspace_state import canonical_document
    if not isinstance(body, dict) or set(body) - {'name', 'pages', 'linkGroup', 'maximized'}:
        raise HTTPException(422, 'Send the group name, and its pages and link group when saving it.')
    name = _name(body.get('name'))
    current = None
    if identity is not None:
        if not GROUP_ID.fullmatch(identity):
            raise HTTPException(404, 'That group is no longer saved.')
        current = _get(store, owner, GROUP, identity)
        if current is None:
            raise HTTPException(404, 'That group is no longer saved.')
    pages = body.get('pages')
    if current is None and pages is None:
        raise HTTPException(422, 'Choose the pages to save in the group.')
    if pages is not None:
        if not isinstance(pages, list) or not 1 <= len(pages) <= MAX_PAGES or not all(isinstance(page, dict) for page in pages):
            raise HTTPException(422, f'A group holds 1–{MAX_PAGES} pages.')
        pages = [{k: v for k, v in page.items() if k not in DROPPED} for page in pages]
        for page in pages:
            if page.get('linkGroup') is not None and page['linkGroup'] not in LINK_GROUPS:
                raise HTTPException(422, 'Choose one of the link groups.')
        document = await canonical_document({'version': 2, 'workspaces': [{'id': 'group', 'name': name, 'browsers': pages}]})
        pages = document['workspaces'][0]['browsers']
    kept = pages if pages is not None else current['pages']
    maximized = body.get('maximized', None if pages is not None else current.get('maximized'))
    if maximized is not None and (type(maximized) is not int or not 0 <= maximized < len(kept)):
        raise HTTPException(422, 'Name the maximized page by its place in the group.')
    others = [row for row in store.list(owner, GROUP) if row['id'] != identity]
    if any(str(row.get('name') or '').lower() == name.lower() for row in others):
        raise HTTPException(409, 'A group with this name is already saved.')
    if current is None and len(others) >= MAX_GROUPS:
        raise HTTPException(409, f'This Terminal keeps up to {MAX_GROUPS} groups. Delete one first.')
    now = int(time.time() * 1000)
    identity = identity or 'g-' + secrets.token_hex(12)
    record = {'name': name, 'linkGroup': _link(body.get('linkGroup', (current or {}).get('linkGroup'))),
              'pages': kept, 'maximized': maximized,
              'savedAt': (current or {}).get('savedAt') or now, 'updatedAt': now}
    store.put(owner, GROUP, identity, record)
    rename(store, owner, 'group', identity, name)
    return group_summary({'id': identity, **record})


def delete_group(store, owner, identity):
    if not GROUP_ID.fullmatch(identity or '') or _get(store, owner, GROUP, identity) is None:
        raise HTTPException(404, 'That group is no longer saved.')
    store.delete(owner, GROUP, identity)
    forget(store, owner, 'group', identity)
    return {'status': 'deleted'}


# --- the side rail's stars and recent items -------------------------------------------------------------------------
def _item(value):
    if not isinstance(value, dict) or set(value) - {'kind', 'key', 'name', 'at'}:
        raise HTTPException(422, 'An item is its kind, its key and its name.')
    if value.get('kind') not in KINDS:
        raise HTTPException(422, 'An item is a page, a group or a workspace.')
    if not isinstance(value.get('key'), str) or not IDENTITY.fullmatch(value['key']):
        raise HTTPException(422, 'Name the item by its key.')
    at = value.get('at')
    if at is not None and (type(at) is not int or at < 0):
        raise HTTPException(422, 'When is a time in milliseconds.')
    return {'kind': value['kind'], 'key': value['key'], 'name': _name(value.get('name'), 'item'), 'at': at or int(time.time() * 1000)}


def items(store, owner):
    row = _get(store, owner, RAIL, ITEMS) or {}
    return {'stars': list(row.get('stars') or []), 'recent': list(row.get('recent') or [])}


def _write(store, owner, stars, recent):
    store.put(owner, RAIL, ITEMS, {'stars': stars[:MAX_STARS], 'recent': recent[:MAX_RECENT]})
    return {'stars': stars[:MAX_STARS], 'recent': recent[:MAX_RECENT]}


def star(store, owner, value, on):
    item = _item(value)
    kept = items(store, owner)
    stars = [s for s in kept['stars'] if (s['kind'], s['key']) != (item['kind'], item['key'])]
    if on:
        if len(stars) >= MAX_STARS:
            raise HTTPException(409, f'Favourites hold up to {MAX_STARS} items. Remove one first.')
        stars.insert(0, item)
    return _write(store, owner, stars, kept['recent'])


def opened(store, owner, value):
    item = _item(value)
    kept = items(store, owner)
    recent = [item, *[r for r in kept['recent'] if (r['kind'], r['key']) != (item['kind'], item['key'])]]
    # A starred item takes the name it was opened under now: a page starred under its Phema's own English name reads in
    # the window's language once it opens again.
    # It takes the time it was opened too, so Favourites and Recent show the same time (#814).
    stars = [{**s, 'name': item['name'], 'at': item['at']} if (s['kind'], s['key']) == (item['kind'], item['key']) else s
             for s in kept['stars']]
    return _write(store, owner, stars, recent)


def remove_recent(store, owner, value):
    item = _item(value)
    kept = items(store, owner)
    return _write(store, owner, kept['stars'], [r for r in kept['recent'] if (r['kind'], r['key']) != (item['kind'], item['key'])])


def rename(store, owner, kind, key, name):
    kept = items(store, owner)
    if not any(i['kind'] == kind and i['key'] == key for i in kept['stars'] + kept['recent']):
        return
    fix = lambda rows: [{**i, 'name': name} if (i['kind'], i['key']) == (kind, key) else i for i in rows]
    _write(store, owner, fix(kept['stars']), fix(kept['recent']))


def forget(store, owner, kind, key):
    kept = items(store, owner)
    keep = lambda rows: [i for i in rows if (i['kind'], i['key']) != (kind, key)]
    if keep(kept['stars']) != kept['stars'] or keep(kept['recent']) != kept['recent']:
        _write(store, owner, keep(kept['stars']), keep(kept['recent']))


# --- this window's view of the rail ---------------------------------------------------------------------------------
def _window(user):
    return str(user.get('terminalWindow') or 'default')


def view(store, user):
    row = _get(store, user['id'], VIEW, _window(user)) or {}
    width = row.get('width')
    return {'open': row.get('open') is True, 'section': row.get('section') if row.get('section') in SECTIONS else 'files',
            'width': width if type(width) in (int, float) else None,
            'lists': row.get('lists') if isinstance(row.get('lists'), dict) else {}}


def save_view(store, user, body):
    if not isinstance(body, dict) or set(body) - {'open', 'section', 'width', 'lists'}:
        raise HTTPException(422, 'Send whether the rail is open, its list, its width and its list places.')
    current = view(store, user)
    if 'open' in body:
        if not isinstance(body['open'], bool):
            raise HTTPException(422, 'The rail is open or closed.')
        current['open'] = body['open']
    if 'section' in body:
        if body['section'] not in SECTIONS:
            raise HTTPException(422, 'Choose Favourites, Recent or My Files.')
        current['section'] = body['section']
    if 'width' in body:
        if type(body['width']) not in (int, float) or not 280 <= body['width'] <= 1600:
            raise HTTPException(422, 'The rail is 280–1,600 pixels wide.')
        current['width'] = round(body['width'])
    if 'lists' in body:
        lists = body['lists']
        if not isinstance(lists, dict) or len(lists) > 8 or not all(isinstance(k, str) and LIST_KEY.fullmatch(k) for k in lists):
            raise HTTPException(422, 'Name each list place by its list.')
        for key, place in lists.items():
            current['lists'][key] = _place(place)
    store.put(user['id'], VIEW, _window(user), current)
    return current


def _place(value):
    """One list's kept places, as phemacast's list-detail kit writes them: bar widths, the fold, the sort, the choice."""
    if not isinstance(value, dict) or set(value) - {'list', 'secondary', 'folded', 'sort', 'selected'}:
        raise HTTPException(422, 'A list keeps its widths, sort and choice only.')
    for key in ('list', 'secondary'):
        if value.get(key) is not None and (type(value[key]) not in (int, float) or not 0 <= value[key] <= 4000):
            raise HTTPException(422, 'A width is a number of pixels.')
    sort = value.get('sort')
    if sort is not None and (not isinstance(sort, dict) or set(sort) - {'key', 'descending'}
                             or not isinstance(sort.get('key'), str) or len(sort['key']) > 40):
        raise HTTPException(422, 'A sort names its column.')
    selected = value.get('selected')
    if selected is not None and (not isinstance(selected, str) or len(selected) > 220):
        raise HTTPException(422, 'The chosen item is named by its key.')
    return {k: value[k] for k in ('list', 'secondary', 'folded', 'sort', 'selected') if k in value}


def install_my_files_routes(app, store, principal):
    @app.get('/api/page-groups')
    async def page_groups(request: Request):
        user = await principal(request)
        return {'groups': list_groups(store, user['id'])}

    @app.get('/api/page-groups/{identity}')
    async def page_group(identity: str, request: Request):
        user = await principal(request)
        return read_group(store, user['id'], identity)

    @app.post('/api/page-groups')
    async def new_page_group(request: Request):
        user = await principal(request)
        return await save_group(store, user['id'], None, await request.json())

    @app.put('/api/page-groups/{identity}')
    async def change_page_group(identity: str, request: Request):
        user = await principal(request)
        return await save_group(store, user['id'], identity, await request.json())

    @app.delete('/api/page-groups/{identity}')
    async def remove_page_group(identity: str, request: Request):
        user = await principal(request)
        return delete_group(store, user['id'], identity)

    @app.get('/api/side-rail')
    async def side_rail(request: Request):
        user = await principal(request)
        return {'view': view(store, user), **items(store, user['id'])}

    @app.put('/api/side-rail/view')
    async def side_rail_view(request: Request):
        user = await principal(request)
        return save_view(store, user, await request.json())

    @app.post('/api/side-rail/{action}')
    async def side_rail_item(action: str, request: Request):
        user = await principal(request)
        body = await request.json()
        if action == 'star':
            return star(store, user['id'], body, True)
        if action == 'unstar':
            return star(store, user['id'], body, False)
        if action == 'opened':
            return opened(store, user['id'], body)
        if action == 'forget':
            return remove_recent(store, user['id'], body)
        raise HTTPException(404)
