"""Devices on Plaza: the devices that use this account's agents through Plaza's relay, as Plaza decides them
(docs/spec/pipeline-access.md), shown from Settings, Connections (approved by Alvin on 2026-12-06).

Generic container infrastructure: the Terminal passes the window's own Plaza session to Plaza's owner routes and back,
checks the shape of what it sends, and keeps nothing. Plaza decides every state, seat and limit; the Terminal works none
of them out. An AI app the person allowed reads the list through the Terminal tool plaza_devices (mcp_access.py, with
`agents` and `agent` only; Alvin, 2026-12-10: "Build the read"). Deciding about a device is a trust decision, so no AI
action reaches set_limit, set_device or remove.
"""
import re
from urllib.parse import quote

import httpx
from fastapi import HTTPException


STATES = ('waiting', 'allowed', 'blocked')
AGENT_ID = re.compile(r'^[A-Za-z0-9][A-Za-z0-9._:@-]{0,199}$')
HANDLE = re.compile(r'^[0-9a-f]{32}$')
MAX_SEATS = 1000
UNAVAILABLE = 'Plaza is temporarily unavailable. Try again.'


async def _plaza(network, user, method, path, *, body=None):
    try:
        response = await network.client.request(method, network.plaza + path, headers={'Authorization': 'Bearer ' + user['token']},
                                                json=body, timeout=30)
    except httpx.RequestError:
        raise HTTPException(502, UNAVAILABLE) from None
    if response.status_code == 401:
        raise HTTPException(401, 'Your Plaza session expired. Sign in again.')
    # A refusal (not this account's agent, no free seat) shows as Plaza words it; it never signs the window out.
    if response.status_code in (403, 404, 409, 413, 422, 429):
        detail = None
        if response.headers.get('content-type', '').startswith('application/json'):
            detail = (response.json() or {}).get('detail')
        raise HTTPException(response.status_code, str(detail) if isinstance(detail, str) and detail else 'Plaza refused this.')
    if not response.is_success:
        raise HTTPException(502, UNAVAILABLE)
    value = response.json()
    return value if isinstance(value, dict) else {}


def _agent_id(value) -> str:
    if not isinstance(value, str) or not AGENT_ID.match(value):
        raise HTTPException(422, 'Name the agent by its id.')
    return value


def _handle(value) -> str:
    if not isinstance(value, str) or not HANDLE.match(value):
        raise HTTPException(422, 'Name the device as Plaza does.')
    return value


def _text(value, limit) -> str:
    return value[:limit] if isinstance(value, str) else ''


def _number(value):
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def _counts(value) -> dict:
    value = value if isinstance(value, dict) else {}
    return {state: int(_number(value.get(state)) or 0) for state in STATES}


def _seats(value, keys=('seats', 'set', 'default', 'used', 'limits')) -> dict:
    value = value if isinstance(value, dict) else {}
    return {key: (bool(value.get(key)) if key == 'set' else _number(value.get(key))) for key in keys if key in value}


def _device(row) -> dict:
    account = row.get('account') if isinstance(row.get('account'), dict) else {}
    out = {'device': _text(row.get('device'), 32), 'name': _text(row.get('name'), 80), 'computer': _text(row.get('computer'), 80),
           'state': row.get('state') if row.get('state') in STATES else 'waiting', 'own': bool(row.get('own')),
           'account': {'username': _text(account.get('username'), 80), 'displayName': _text(account.get('display_name'), 120)}}
    for key in ('asked', 'allowed', 'used', 'ends', 'frees'):
        if _number(row.get(key)) is not None:
            out[key] = row[key]
    return out


async def agents(network, user):
    """The account's own agents that keep a device list, each by name and computer with its counts and seats, and the
    account's allowance. A Plaza without the relay keeps no device lists."""
    try:
        value = await _plaza(network, user, 'GET', '/api/pipeline/access')
    except HTTPException as error:
        if error.status_code in (404, 405):
            return {'available': False, 'agents': [], 'more': False}
        raise
    rows = [{'agent': row['agent'], 'name': _text(row.get('name'), 120), 'computer': _text(row.get('computer'), 130),
             'counts': _counts(row.get('counts')), 'limit': _seats(row.get('limit'), ('seats', 'set', 'used'))}
            for row in (value.get('agents') or [])[:50]
            if isinstance(row, dict) and isinstance(row.get('agent'), str) and AGENT_ID.match(row['agent'])]
    answer = {'available': True, 'agents': rows, 'more': bool(value.get('more')), 'allowance': _seats(value.get('allowance'))}
    return answer


def _view(value) -> dict:
    """One agent's answer: its name, seats, counts and devices."""
    agent = value.get('agent') if isinstance(value.get('agent'), dict) else {}
    devices = [row for row in (value.get('devices') or [])[:50] if isinstance(row, dict)]
    answer = {'agent': {'name': _text(agent.get('name'), 120), 'exempt': bool(agent.get('exempt'))},
              'limit': _seats(value.get('limit'), ('seats', 'set', 'default', 'used')), 'allowance': _seats(value.get('allowance')),
              'counts': _counts(value.get('counts')), 'devices': [_device(row) for row in devices], 'more': bool(value.get('more'))}
    return answer


def _path(agent_id, handle=None) -> str:
    path = '/api/pipeline/access/' + quote(_agent_id(agent_id), safe='')
    return path + '/devices/' + _handle(handle) if handle is not None else path


async def agent(network, user, agent_id):
    return _view(await _plaza(network, user, 'GET', _path(agent_id)))


async def set_limit(network, user, agent_id, value):
    seats = (value or {}).get('limit') if isinstance(value, dict) else None
    if not isinstance(seats, int) or isinstance(seats, bool) or not 0 <= seats <= MAX_SEATS:
        raise HTTPException(422, f'Choose a limit from 0 to {MAX_SEATS} devices.')
    return _view(await _plaza(network, user, 'PUT', _path(agent_id), body={'limit': seats}))


async def set_device(network, user, agent_id, handle, value):
    """{state}: allow, block or send back to waiting. Plaza checks seats."""
    if not isinstance(value, dict):
        raise HTTPException(422, 'Send a JSON object.')
    body = {}
    if 'state' in value:
        if value['state'] not in STATES:
            raise HTTPException(422, 'Choose waiting, allowed or blocked.')
        body['state'] = value['state']
    if not body:
        raise HTTPException(422, 'Choose what to change.')
    return _view(await _plaza(network, user, 'PUT', _path(agent_id, handle), body=body))


async def remove(network, user, agent_id, handle):
    return _view(await _plaza(network, user, 'DELETE', _path(agent_id, handle)))
