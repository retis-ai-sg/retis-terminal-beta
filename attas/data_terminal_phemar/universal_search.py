"""Universal search for a Terminal window: it asks and lists; owners decide what matches.

Decided by Alvin on 2026-12-08 (LSEG Workspace gaps 1-4). One search box finds pages, instruments, agents, saved
workspaces, recent items and actions. This module is generic container infrastructure:

- `GET /api/search/agents`: the agents this account may use that offer `universal_search` free, from one narrowed
  Plaza search by that pulse (at most 50, Plaza's trust decision) and this computer's programs, each with the kinds
  it answers (phemacast.core.universal_search.record_kinds).
- `POST /api/search`: one of those agents asked one query. An agent that needs data answers with a data request,
  which this Terminal fills as the person, as for any processor (data_requests.run). Answers are kept per account,
  agent and query for SEARCH_TTL seconds, so typing back over a query asks nobody again.
- `GET /api/search/directory?q=`: agents by name, from one narrowed Plaza directory search (`q`, trusted, at most 50,
  the trust view: id, name and type only). Never the whole directory.
- `GET|POST|DELETE /api/search/recent`: what this account opened from search, kept in this Terminal's own store (the
  Terminal keeps user state; no agent does). A recent item is the result as it was chosen, so it reopens the same way.

Saved workspaces and actions are the window's own and are searched in the window (universal-search.js).
"""
from __future__ import annotations

import asyncio
import copy
import hashlib
import json
import logging
import time

import httpx
from fastapi import HTTPException, Request

from phemacast.core import universal_search as search

LOG = logging.getLogger(__name__)
RECENT = 'search-recent'
MAX_RECENT = 20
SEARCH_TTL = 30        # seconds one agent's answer to one query is reused for the same account
AGENT_SECONDS = 25     # the most one agent's answer (with its data request rounds) may take
MIN_DIRECTORY = 2      # a directory search needs at least this many characters
DIRECTORY_SHOWN = 8
CACHE = 512


def offered(entries):
    """[{agentId, name, kinds, local}] of the entries whose `universal_search` record is free, by name."""
    found = {}
    for entry in entries or []:
        if not isinstance(entry, dict) or not isinstance(entry.get('id'), str):
            continue
        for record in (entry.get('meta') or {}).get('supported_pulses') or []:
            kinds = search.record_kinds(record)
            cost = record.get('cost', record.get('cost_points', 0)) if isinstance(record, dict) else None
            if not kinds or (isinstance(cost, (int, float)) and not isinstance(cost, bool) and cost > 0):
                continue  # typing never spends points: a priced search is not asked
            name = str(entry.get('displayName') or entry.get('name') or entry['id']).removesuffix(' (Persona)')[:120]
            found[entry['id']] = {'agentId': entry['id'], 'name': name, 'kinds': kinds, 'local': bool(entry.get('localId'))}
    return sorted(found.values(), key=lambda row: (row['name'].casefold(), row['agentId']))


def directory_results(entries, query):
    """Directory entries as `agent` results, best first, at most DIRECTORY_SHOWN."""
    found = []
    for entry in entries or []:
        if not isinstance(entry, dict) or not isinstance(entry.get('id'), str):
            continue
        name = str(entry.get('displayName') or entry.get('name') or '').removesuffix(' (Persona)').strip()
        if not name:
            continue
        kind = str(entry.get('pit_type') or (entry.get('card') or {}).get('pit_type') or '')
        value = search.score(query, name, keywords=[kind])
        if not value:
            continue
        place = 'This computer' if entry.get('localId') else (entry.get('computer') or '')
        preview = [*([{'label': 'Type', 'value': kind}] if kind else []),
                   *([{'label': 'Where', 'value': place}] if place else []),
                   *([{'label': 'Status', 'value': str(entry['availability'])}] if entry.get('availability') else [])]
        found.append({'kind': 'agent', 'id': 'agent:' + entry['id'], 'title': name, 'subtitle': kind,
                      'preview': preview, 'open': {'agent': entry['id']}, 'score': value})
    return search.answer(found, DIRECTORY_SHOWN)['results']


def recent_rows(store, owner):
    rows = sorted(store.list(owner, RECENT), key=lambda row: str(row.get('updatedAt') or ''), reverse=True)
    return [{**row['result'], 'openedAt': row.get('updatedAt')} for row in rows if isinstance(row.get('result'), dict)][:MAX_RECENT]


def keep_recent(store, owner, value):
    """Keep one chosen result as this account's most recent; the oldest beyond MAX_RECENT leave."""
    chosen = search.result(value)
    if chosen is None or chosen['kind'] == 'recent':
        raise HTTPException(422, 'A recent item is one search result as it was chosen.')
    chosen.pop('score', None)
    identity = 'r-' + hashlib.sha256((chosen['kind'] + '\n' + chosen['id']).encode()).hexdigest()[:24]
    store.put(owner, RECENT, identity, {'result': chosen})
    rows = sorted(store.list(owner, RECENT), key=lambda row: str(row.get('updatedAt') or ''), reverse=True)
    for row in rows[MAX_RECENT:]:
        store.delete(owner, RECENT, row['id'])
    return chosen


def install_universal_search_routes(app, store, principal, network):
    answers = {}

    async def agents_for(user):
        rows = await network.trusted_agents(user.get('token', ''), pulse=search.PULSE, view='pulse')
        return offered(rows)

    @app.get('/api/search/agents')
    async def search_agents(request: Request):
        user = await principal(request)
        try:
            return {'agents': await agents_for(user)}
        except httpx.HTTPError:
            # Plaza is not answering: only this window's own kinds (workspaces, recent, actions) are searched.
            return {'agents': [], 'note': 'Plaza is not answering, so only this window is searched.'}

    @app.post('/api/search')
    async def search_one(request: Request):
        user = await principal(request)
        body = await request.json()
        if not isinstance(body, dict) or not isinstance(body.get('agent'), str):
            raise HTTPException(422, 'Name the agent to ask and the query.')
        try:
            checked = search.request({k: v for k, v in body.items() if k in ('query', 'kinds', 'limit', 'language', 'takes')})
        except ValueError as error:
            raise HTTPException(422, str(error)) from None
        params = {k: v for k, v in checked.items() if v is not None}
        scope = hashlib.sha256(json.dumps([user['id'], body['agent'], params], sort_keys=True).encode()).hexdigest()
        hit = answers.get(scope)
        if hit and time.monotonic() - hit[0] < SEARCH_TTL:
            return copy.deepcopy(hit[1])
        # An exact id lookup: the agent Plaza trusts for this account now that offers the pulse free.
        rows = await network.trusted_agents(user.get('token', ''), id=body['agent'], pulse=search.PULSE, view='pulse')
        agent = next((row for row in rows if row.get('id') == body['agent']), None)
        if agent is None or not offered([agent]):
            raise HTTPException(404, 'That agent does not offer a free search to this account now.')
        from .data_requests import run
        try:
            result = await asyncio.wait_for(_ask(network, store, user, agent, params, run), AGENT_SECONDS)
        except asyncio.TimeoutError:
            raise HTTPException(504, 'The agent did not answer in time.') from None
        value = {'agent': body['agent'], 'results': search.results_of(result), **({'note': n} if (n := search.note_of(result)) else {})}
        if len(answers) >= CACHE:
            now = time.monotonic()
            for key in [key for key, kept in answers.items() if now - kept[0] >= SEARCH_TTL]:
                answers.pop(key, None)
            while len(answers) >= CACHE:
                answers.pop(next(iter(answers)))
        answers[scope] = (time.monotonic(), value)
        return copy.deepcopy(value)

    @app.get('/api/search/directory')
    async def search_directory(request: Request):
        user = await principal(request)
        query = ' '.join(str(request.query_params.get('q', '')).split())[:search.MAX_QUERY]
        if len(query) < MIN_DIRECTORY:
            return {'results': []}
        # One narrowed search (q, trusted for this account), at most 50, in the trust view: never the directory.
        try:
            rows = await network.trusted_agents(user.get('token', ''), q=query)
        except httpx.HTTPError:
            return {'results': [], 'note': 'Plaza is not answering.'}
        return {'results': directory_results(rows, query)}

    @app.get('/api/search/recent')
    async def search_recent(request: Request):
        user = await principal(request)
        return {'results': recent_rows(store, user['id'])}

    @app.post('/api/search/recent')
    async def search_keep_recent(request: Request):
        user = await principal(request)
        body = await request.json()
        return {'kept': keep_recent(store, user['id'], (body or {}).get('result') if isinstance(body, dict) else None)}

    @app.delete('/api/search/recent')
    async def search_clear_recent(request: Request):
        user = await principal(request)
        for row in store.list(user['id'], RECENT):
            store.delete(user['id'], RECENT, row['id'])
        return {'results': []}


async def _ask(network, store, user, agent, params, run):
    result = await network.execute(agent, search.PULSE, params, user, store)
    if isinstance(result, dict):
        result.pop('_billing', None)
    return await run(network, store, user, agent, search.PULSE, params, result)


__all__ = ['directory_results', 'install_universal_search_routes', 'keep_recent', 'offered', 'recent_rows']
