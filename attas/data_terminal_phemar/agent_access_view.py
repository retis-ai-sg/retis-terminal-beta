"""The agents this account may see and use, its owners' See and Use lists and the requests to use an agent: Plaza's
answers, shown in Settings, Connections (Alvin, 2026-12-01; prompits/core/agent_access.py).

Generic container infrastructure: the Terminal passes the window's own Plaza session to Plaza and back, and keeps
nothing. Plaza decides every list, request and call; owners stay unnamed, as everywhere in Plaza.
"""
import re
from urllib.parse import quote

import httpx
from fastapi import HTTPException

RIGHTS = ('see', 'use')
MODES = ('everyone', 'owner', 'roles')
SHOWS = ('all', 'mine', 'use', 'granted', 'requested')
REQUEST_ID = re.compile(r'^req-[0-9a-f]{32}$')
AGENT_ID = re.compile(r'^[A-Za-z0-9][A-Za-z0-9._:@-]{0,199}$')


async def _plaza(network, user, method, path, *, params=None, body=None):
    try:
        response = await network.client.request(method, network.plaza + path, headers={'Authorization': 'Bearer ' + user['token']},
                                                params=params, json=body, timeout=30)
    except httpx.RequestError:
        raise HTTPException(502, 'Plaza is temporarily unavailable. Try again.') from None
    if response.status_code in (401, 403):
        raise HTTPException(401, 'Your Plaza session expired. Sign in again.')
    if response.status_code in (404, 409, 422, 429) and method != 'GET':
        detail = None
        if response.headers.get('content-type', '').startswith('application/json'):
            detail = (response.json() or {}).get('detail')
        raise HTTPException(response.status_code, str(detail or 'Plaza refused this.'))
    return response


def _available(response) -> bool:
    """False on a Plaza that keeps no agent lists yet (an older release)."""
    return response.status_code not in (404, 405)


def _ok(response):
    if not response.is_success:
        raise HTTPException(502, 'Plaza is temporarily unavailable. Try again.')
    return response.json() or {}


def _agent_id(value) -> str:
    if not isinstance(value, str) or not AGENT_ID.match(value):
        raise HTTPException(422, 'Name the agent by its id.')
    return value


def _request_id(value) -> str:
    if not isinstance(value, str) or not REQUEST_ID.match(value):
        raise HTTPException(422, 'Name the request by its id.')
    return value


async def agents(network, user, *, show='all', query=''):
    """The agents this account may see, narrowed by `show` and a name or type, after this computer's own programs that
    match it (`local_matches`)."""
    show = show if show in SHOWS else 'all'
    local = await local_matches(network, user, query) if show in ('all', 'mine', 'use') else []
    response = await _plaza(network, user, 'GET', '/api/access/visible', params={'show': show, 'q': str(query or '')[:80]})
    if not _available(response):
        return {'available': False, 'agents': local, 'more': False}
    value = _ok(response)
    keys = ('agent_id', 'name', 'description', 'type', 'mine', 'site', 'can_use', 'manages', 'granted_by', 'requested', 'online')
    return {'available': True, 'agents': local + [{**{k: row.get(k) for k in keys}, **_where(row)} for row in value.get('agents') or []],
            'more': bool(value.get('more'))}


async def local_matches(network, user, query):
    """This computer's own programs (Retis MAS Manager and the components it runs, never a paired or relayed one) whose
    name, kind or names in Retis MAS Manager hold every word of `query`. They are the person's own and work at once, with
    no access list (AGENTS.md, local resources), so each is listed as theirs to use (`local`), with its names in each
    language and its state there (phema_library.resource_names)."""
    words = [word for word in str(query or '').casefold().split() if word][:8]
    clients = getattr(network, 'local_clients', None)
    if not words or clients is None:
        return []
    try:
        listed = [row for row in clients.discovery.resources()
                  if isinstance(row, dict) and isinstance(row.get('id'), str) and not row.get('paired') and not row.get('relay')]
    except Exception:  # noqa: BLE001 - discovery not ready: Plaza's agents still come
        return []
    if not listed:
        return []
    from .phema_library import program_names
    names = await program_names(network, (user or {}).get('token'))
    found = []
    for row in listed:
        named = names.get(row['id']) or {}
        text = ' '.join([str(row.get('name') or ''), str(row.get('kind') or ''), *named.get('names', {}).values()]).casefold()
        if all(word in text for word in words):
            found.append({'agent_id': 'local-' + row['id'], 'name': str(row.get('name') or row['id'])[:80],
                          'type': str(row.get('kind') or '')[:48], 'mine': True, 'can_use': True, 'local': True,
                          **({'names': named['names']} if named.get('names') else {}),
                          **({'state': named['state']} if named.get('state') else {})})
    return found[:50]


def _where(row):
    """Where Plaza says an agent runs (its computer and location) and what a computer's Manager shares, as plain text."""
    text = lambda value, limit: str(value or '')[:limit] if isinstance(value, str) else ''
    out = {}
    computer = row.get('computer') if isinstance(row.get('computer'), dict) else None
    if computer and text(computer.get('name'), 80):
        out['computer'] = {'name': text(computer.get('name'), 80), 'location': text(computer.get('location'), 40)}
    shares = row.get('shares') if isinstance(row.get('shares'), list) else None
    if shares:
        out['shares'] = [{'component': text(item.get('component'), 63), 'name': text(item.get('name'), 80)}
                         for item in shares[:64] if isinstance(item, dict)]
    return out


async def requests(network, user):
    """`incoming`: requests to use the agents this account manages; `outgoing`: its own."""
    response = await _plaza(network, user, 'GET', '/api/access/requests')
    if not _available(response):
        return {'available': False, 'incoming': [], 'outgoing': [], 'waiting': 0}
    value = _ok(response)
    incoming = [{'id': r.get('id'), 'agentId': r.get('agent_id'), 'agentName': r.get('agent_name'),
                 'requester': {'username': (r.get('requester') or {}).get('username') or '',
                               'displayName': (r.get('requester') or {}).get('display_name') or ''},
                 'note': r.get('note') or '', 'status': r.get('status'), 'created': r.get('created'),
                 'decided': r.get('decided'), 'role': r.get('role') or ''} for r in value.get('incoming') or []]
    outgoing = [{'id': r.get('id'), 'agentId': r.get('agent_id'), 'agentName': r.get('agent_name'), 'note': r.get('note') or '',
                 'status': r.get('status'), 'created': r.get('created'), 'decided': r.get('decided')} for r in value.get('outgoing') or []]
    return {'available': True, 'incoming': incoming, 'outgoing': outgoing, 'waiting': int(value.get('waiting') or 0)}


async def ask(network, user, agent_id, value):
    note = (value or {}).get('note') if isinstance(value, dict) else ''
    if note is not None and not isinstance(note, str):
        raise HTTPException(422, 'Write the note as text.')
    response = await _plaza(network, user, 'POST', '/api/access/agents/' + quote(_agent_id(agent_id), safe='') + '/requests',
                            body={'note': (note or '')[:300]})
    return {'request': _ok(response).get('request') or {}}


async def decide(network, user, request_id, value):
    if not isinstance(value, dict):
        raise HTTPException(422, 'Send a JSON object.')
    body = {'approve': bool(value.get('approve'))}
    if body['approve']:
        if isinstance(value.get('roleId'), str) and value['roleId']:
            body['role_id'] = value['roleId'][:64]
        elif isinstance(value.get('newRole'), str) and value['newRole'].strip():
            body['new_role'] = value['newRole'].strip()[:64]
        else:
            raise HTTPException(422, 'Choose one of your roles, or name a new one.')
    response = await _plaza(network, user, 'POST', '/api/access/requests/' + _request_id(request_id) + '/decide', body=body)
    return {'request': _ok(response).get('request') or {}}


async def withdraw(network, user, request_id):
    response = await _plaza(network, user, 'POST', '/api/access/requests/' + _request_id(request_id) + '/withdraw', body={})
    return {'request': _ok(response).get('request') or {}}


async def lists(network, user):
    """The agents this account manages, each with its See and Use lists, and its own roles to choose from."""
    response = await _plaza(network, user, 'GET', '/api/access/agent-lists')
    if not _available(response):
        return {'available': False, 'agents': [], 'roles': []}
    value = _ok(response)
    roles = await _plaza(network, user, 'GET', '/api/access/roles')
    mine = [{'id': str(r.get('id') or ''), 'name': str(r.get('name') or '')} for r in (roles.json() or {}).get('roles') or []] \
        if roles.is_success else []

    def shown(item):
        return {'mode': (item or {}).get('mode', 'owner'),
                'roles': [{'id': str(r.get('id') or ''), 'name': str(r.get('name') or '')} for r in (item or {}).get('roles') or []]}
    rows = [{'agentId': row.get('agent_id'), 'name': row.get('name') or '', 'type': row.get('type') or '', 'site': bool(row.get('site')),
             'lists': {right: shown((row.get('lists') or {}).get(right)) for right in RIGHTS}} for row in value.get('agents') or []]
    return {'available': True, 'agents': rows, 'roles': mine}


def _list(value):
    if not isinstance(value, dict) or value.get('mode') not in MODES:
        raise HTTPException(422, 'Choose everyone, only you, or roles for each list.')
    roles = value.get('roles') or []
    if not isinstance(roles, list) or len(roles) > 20 or not all(isinstance(r, str) and 0 < len(r) <= 64 for r in roles):
        raise HTTPException(422, 'Choose at most 20 roles for a list.')
    return {'mode': value['mode'], 'roles': roles}


async def set_lists(network, user, agent_id, value):
    if not isinstance(value, dict):
        raise HTTPException(422, 'Send a JSON object.')
    body = {right: _list(value.get(right)) for right in RIGHTS}
    response = await _plaza(network, user, 'PUT', '/api/access/agents/' + quote(_agent_id(agent_id), safe='') + '/lists', body=body)
    return {'lists': _ok(response).get('lists') or {}}
