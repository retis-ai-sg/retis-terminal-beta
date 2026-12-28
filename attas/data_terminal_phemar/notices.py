"""The notification centre's inbox: every notice this Terminal receives, kept in its own store per account.

Decided by Alvin on 2026-12-08 (gap 10): the Terminal keeps every notice it receives, alerts from agents such as Local
Alerts and its own system notices, shown as list and detail with read and unread, a filter by source and a keeping
time the person sets. The notices live in the Terminal's store; alerts themselves stay with their agents.

Agents hand notices over through phemacast's generic contract (`phemacast/core/notices.py`): the Terminal asks each
program on this computer that offers the `phemacast_notices` operation for what is new since the cursor it last got.
This module only keeps and lists words; it knows nothing of alerts, prices or any agent's meaning.

A scheduled run may also name notices in its results (release 0.3 #2 and T5-4, docs/plans/release-0.3-2-delivery.md,
"The Terminal change, exactly"): the run keeps them here and hands each new one to this computer's Retis MAS Manager
(`deliver`), which shows it, pushes to the person's phones and passes what the run's sources allow (`source_cap`) to
the site's delivery agent. The Terminal copies words only; what they mean stays with the agent that wrote them.

The bell also asks the agents of the window's Plaza that offer the same pulse (`collect_site`): those Plaza's decision
for this account, now, names as the account's own or approved by the Plaza's owner. One directory search narrowed by
the pulse finds them, at most 50. Each is asked as the window's account, so it answers with that account's notices
only. A slow or stopped one never holds back this computer's programs.
"""
import asyncio
import hashlib
import secrets
import time

import httpx
from fastapi import HTTPException, Request

from phemacast.core import notices as contract

KIND, SETTINGS, CURSORS = 'notice', 'notice-settings', 'notice-cursor'
KEEP_DAYS = (1, 7, 30, 90)
DEFAULT_KEEP = 30
MAX_KEPT = 500
TERMINAL = 'terminal'
ASK_EVERY = 20       # seconds: one account asks its programs at most this often
ASK_TIMEOUT = 10     # seconds one program has to answer
SITE_WAIT = 2        # seconds the bell waits for the Plaza's agents; what comes later counts at the next ask
SITE_AGENTS = 50
SITE_SCOPES = ('owner', 'practice')  # Plaza's decision: the account's own agent, or one the Plaza's owner approved
SAME_NOTICE = 10     # seconds: the same Terminal notice again within this is the same one
MANAGER_PULSE, MAS_NOTIFY = 'mas_manager_dispatch', 'mas_notify'
NO_MANAGER = 'Retis MAS Manager is not running on this computer.'
DELIVER_TIMEOUT = 40  # seconds the Manager has to show a notice and hand it on


def record_id(source, notice_id):
    return hashlib.sha256((source + '\n' + notice_id).encode()).hexdigest()[:40]


def keep_days(store, owner):
    try:
        days = store.get(owner, SETTINGS, 'keep').get('keepDays')
    except HTTPException as exc:
        if exc.status_code != 404:
            raise
        return DEFAULT_KEEP
    return days if days in KEEP_DAYS else DEFAULT_KEEP


def shown(row):
    return {**{key: row.get(key) for key in ('id', 'source', 'sourceName', 'title', 'body', 'level', 'at', 'received', 'read')},
            **({'sourceNames': row['sourceNames']} if row.get('sourceNames') else {}),
            **({'translations': row['translations']} if row.get('translations') else {})}


def names_of(value):
    """A source's names in each language, as this computer's Retis MAS Manager gives them (phema_library.resource_names):
    {language: name}, each a short line; {} when there are none."""
    if not isinstance(value, dict):
        return {}
    return {code: text.strip() for code, text in list(value.items())[:8]
            if isinstance(code, str) and len(code) <= 12 and isinstance(text, str) and 1 <= len(text.strip()) <= 80
            and text.strip().isprintable()}


def listing(store, owner, now=None):
    """The account's notices, newest first, after dropping those older than its keeping time."""
    now = time.time() if now is None else now
    days = keep_days(store, owner)
    rows = store.list(owner, KIND)
    old = [row['id'] for row in rows if row.get('received', 0) < now - days * 86400]
    rows = [row for row in rows if row['id'] not in set(old)]
    rows.sort(key=lambda row: (row.get('received', 0), row.get('at', 0)), reverse=True)
    old += [row['id'] for row in rows[MAX_KEPT:]]
    store.delete_ids(owner, KIND, old)
    rows = [shown(row) for row in rows[:MAX_KEPT]]
    sources = {}
    for row in rows:  # newest first: a source's newest notice names it
        sources.setdefault(row['source'], (row['sourceName'], row.get('sourceNames')))
    return {'notices': rows, 'unread': sum(1 for row in rows if not row['read']), 'keepDays': days, 'keepChoices': list(KEEP_DAYS),
            'sources': [{'id': key, 'name': name, **({'names': names} if names else {})} for key, (name, names) in sources.items()]}


def keep(store, owner, source, source_name, notice, now=None, read=False, names=None):
    """Keep one notice unless it is already kept; True when it is new. `names`: its source's names in each language,
    where its program's Retis MAS Manager gives them (names_of)."""
    identity = record_id(source, notice['id'])
    try:
        store.get(owner, KIND, identity)
        return False
    except HTTPException as exc:
        if exc.status_code != 404:
            raise
    names = names_of(names)
    store.put(owner, KIND, identity, {'source': source, 'sourceName': source_name, 'title': notice['title'],
                                      'body': notice.get('body', ''), 'level': notice.get('level', 'info'),
                                      'at': notice['at'], 'received': time.time() if now is None else now, 'read': read,
                                      **({'sourceNames': names} if names else {}),
                                      **({'translations': notice['translations']} if notice.get('translations') else {})})
    return True


async def take(store, owner, key, source, name, call, names=None):
    """Ask one agent for what is new since the cursor it last gave (kept under `key`) and keep it as from `source`
    (named `name`, and `names` in each language where they are known).
    Returns how many were new; an agent that doesn't answer, or answers with something else, gives none."""
    try:
        cursor = store.get(owner, CURSORS, key).get('cursor')
    except HTTPException as exc:
        if exc.status_code != 404:
            raise
        cursor = None
    try:
        value = contract.checked(await asyncio.wait_for(call(contract.ask(cursor)), ASK_TIMEOUT))
    except (asyncio.TimeoutError, HTTPException, httpx.HTTPError, ValueError, OSError):
        return 0
    added = sum(keep(store, owner, source, name[:80], notice, names=names) for notice in value['notices'])
    if value['cursor'] is not None and value['cursor'] != cursor:
        store.put(owner, CURSORS, key, {'cursor': value['cursor']})
    return added


async def collect(store, owner, clients, names=None):
    """Ask each program on this computer that offers notices for what is new; keep it. Returns how many were new.
    `names`: {resource id: {'names'}} as this computer's Retis MAS Manager names its programs (phema_library
    resource_names), so a notice's source reads in the window's language."""
    names = names if isinstance(names, dict) else {}
    if clients is None:
        return 0
    try:
        described = await clients.all_described()
    except Exception:
        return 0
    # Only this computer's own programs: a paired computer's or a relayed one's notices belong to their own Terminal.
    offering = [row for row in described if contract.OPERATION in (row.get('operations') or [])
                and not row.get('paired') and not row.get('relay')]

    return sum(await asyncio.gather(*(
        take(store, owner, row['id'], 'local:' + row['id'], str(row.get('name') or row['id']),
             lambda parameters, row=row: clients.call(row['id'], contract.OPERATION, parameters),
             (names.get(row['id']) or {}).get('names')) for row in offering)))


async def collect_site(store, owner, network, token):
    """Ask the window's Plaza's agents that offer notices, as the window's account. Returns how many were new."""
    try:
        rows = await network.trusted_agents(token, pulse=contract.OPERATION, local=False)
    except (HTTPException, httpx.HTTPError, ValueError, OSError):
        return 0
    rows = [row for row in rows if row.get('_plazaTrusted') is True and row.get('_plazaScope') in SITE_SCOPES]
    return sum(await asyncio.gather(*(
        take(store, owner, 'site:' + row['id'], 'site:' + row['id'],
             str(row.get('displayName') or row.get('name') or row['id']),
             lambda parameters, row=row: network.pulse(row, contract.OPERATION, parameters, token))
        for row in rows[:SITE_AGENTS])))


def manager_of(clients):
    """This computer's Retis MAS Manager as discovery lists it (never a paired or relayed one), or None."""
    try:
        rows = clients.discovery.resources()
    except Exception:
        return None
    return next((row for row in rows if row.get('kind') == 'manager' and not row.get('paired') and not row.get('relay')), None)


async def deliver(clients, account, site, notice, destinations, style, cap):
    """Hand one notice a run made to this computer's Manager (`mas_notify`, sent by `terminal`), for the window's
    account and Plaza. Answers ({destination: state}, None), or ({}, why) when no Manager took it."""
    row = manager_of(clients) if clients is not None else None
    if row is None:
        return {}, NO_MANAGER
    parameters = {'sender': TERMINAL, 'title': notice['title'][:80], 'body': (notice.get('body') or '')[:240],
                  'destinations': list(destinations), 'style': style, 'cap': cap}
    if account:
        parameters['account'] = account
    if site:
        parameters['site'] = site
    brief = contract.brief_of(notice.get('brief'))
    if brief:
        parameters['brief'] = {'title': brief['title'][:80], 'body': brief['body'][:240]}
    envelope = {'operation': MAS_NOTIFY, 'request_key': 'terminal-' + secrets.token_hex(8), 'parameters': parameters}
    try:
        answer = await asyncio.wait_for(clients.call(row['id'], MANAGER_PULSE, envelope), DELIVER_TIMEOUT)
    except Exception as error:  # noqa: BLE001 - the notice stays in the inbox; the run's log says why
        detail = getattr(error, 'detail', None) or str(error) or type(error).__name__
        return {}, str(detail)[:160]
    response = answer.get('response') if isinstance(answer, dict) and isinstance(answer.get('response'), dict) else answer
    states = response.get('destinations') if isinstance(response, dict) and isinstance(response.get('destinations'), dict) else {}
    return {str(key)[:40]: str(value)[:20] for key, value in list(states.items())[:12]}, None


async def linked(clients):
    """The destinations this computer's Manager linked (`mas_notify_destinations`), each id, kind, masked label and
    state; HTTPException 503 when no Manager is here or it can't read them."""
    row = manager_of(clients) if clients is not None else None
    if row is None:
        raise HTTPException(503, NO_MANAGER)
    envelope = {'operation': 'mas_notify_destinations', 'request_key': 'terminal-' + secrets.token_hex(8),
                'parameters': {'sender': TERMINAL}}
    try:
        answer = await asyncio.wait_for(clients.call(row['id'], MANAGER_PULSE, envelope), ASK_TIMEOUT)
    except HTTPException:
        raise
    except Exception as error:  # noqa: BLE001
        raise HTTPException(503, str(getattr(error, 'detail', None) or error)[:160] or NO_MANAGER) from error
    response = answer.get('response') if isinstance(answer, dict) and isinstance(answer.get('response'), dict) else answer
    rows = response.get('destinations') if isinstance(response, dict) else None
    return [{'id': row['id'], 'kind': row['kind'], 'label': str(row.get('label') or '')[:60], 'state': str(row.get('state') or '')[:20]}
            for row in (rows if isinstance(rows, list) else [])[:30]
            if isinstance(row, dict) and contract.DESTINATION_ID.fullmatch(str(row.get('id') or ''))
            and row.get('kind') in contract.DESTINATIONS]


def drawn_ids(results):
    """The agents these results came from: each one's source, and the sources a processor drew it from."""
    ids = set()
    for result in results:
        provenance = result.get('provenance') if isinstance(result, dict) else None
        if not isinstance(provenance, dict):
            continue
        for agent in (provenance.get('agentId'), *(entry.get('agentId') for entry in provenance.get('drawnFrom') or []
                                                   if isinstance(entry, dict))):
            if isinstance(agent, str) and agent:
                ids.add(agent)
    return sorted(ids)


async def source_cap(network, token, provenance):
    """The most of a run's notices that may leave the computer: the strictest of the terms the sources its result came
    from publish on their cards (`data_source.terms`; phemacast/core/notices.py `cap`). An agent whose card names no
    data source (a processor) is not one; a source Plaza doesn't answer for, or a result that says nothing of where it
    came from, keeps it on the computer."""
    ids = drawn_ids([{'provenance': provenance}])[:50]
    if not ids:
        return 'none'
    try:
        rows = await network.directory(token, id=ids, view='meta', key='data_source')
    except Exception:  # noqa: BLE001 - discovery down: nothing leaves
        return 'none'
    found = {row['id']: row for row in rows or [] if isinstance(row, dict) and isinstance(row.get('id'), str)}
    terms = []
    for agent in ids:
        if agent not in found:
            terms.append(None)
            continue
        source = (found[agent].get('meta') or {}).get('data_source')
        if isinstance(source, dict):
            terms.append(source.get('terms'))
    return contract.cap(terms)


def ids_of(body):
    ids = body.get('ids') if isinstance(body, dict) else None
    if body.get('all') is True:
        return None
    if not isinstance(ids, list) or not 1 <= len(ids) <= MAX_KEPT or any(not isinstance(i, str) or len(i) != 40 for i in ids):
        raise HTTPException(422, 'Choose notices, or all of them.')
    return ids


def mark_read(store, owner, ids, read):
    """Mark the notices named (None: every one) read or unread; answers the listing."""
    for row in store.list(owner, KIND):
        if (ids is None or row['id'] in ids) and row.get('read') is not read:
            store.put(owner, KIND, row['id'], {**{k: v for k, v in row.items() if k not in ('id', 'revision', 'updatedAt')},
                                               'read': read})
    return listing(store, owner)


def set_keep_days(store, owner, days):
    """How long the inbox keeps notices: 1, 7, 30 or 90 days."""
    if days not in KEEP_DAYS or type(days) is not int:
        raise HTTPException(422, 'Keep notices for 1, 7, 30 or 90 days.')
    store.put(owner, SETTINGS, 'keep', {'keepDays': days})


def install_notice_routes(app, principal, store, network):
    """The inbox's routes for this Terminal window's account."""
    asked = {}  # account -> when it last asked its programs
    late = {}   # account -> its ask of the Plaza's agents, when that took longer than SITE_WAIT
    said = {}   # account -> (title, body, when) of its last Terminal notice

    async def owner(request):
        user = await principal(request)
        return user['id']

    async def body(request):
        if len(await request.body()) > 20_000:
            raise HTTPException(413, 'Notice request is too large.')
        try:
            value = await request.json()
        except ValueError as exc:
            raise HTTPException(422, 'Send a JSON object.') from exc
        if not isinstance(value, dict):
            raise HTTPException(422, 'Send a JSON object.')
        return value

    @app.get('/api/notices')
    async def notices(request: Request):
        return listing(store, await owner(request))

    @app.post('/api/notices')
    async def add(request: Request):
        """One of the Terminal's own notices (what its short pop-ups say, and any detail), kept beside the agents' ones.
        It was on screen when it was said, so it is kept as read; only agents' notices wait unread."""
        account, value = await owner(request), await body(request)
        title, detail = contract.words(value.get('title'), 1, 200), contract.words(value.get('body', ''), 0, contract.BODY_CHARS)
        if not title or detail is None or set(value) - {'title', 'body', 'level'}:
            raise HTTPException(422, 'A Terminal notice is a short line of text.')
        now = time.time()
        last = said.get(account)
        if last and last[:2] == (title, detail) and now - last[2] < SAME_NOTICE:
            return {'added': False}
        said[account] = (title, detail, now)
        level = value.get('level') if value.get('level') in contract.LEVELS else 'info'
        identity = hashlib.sha256(f'{title}\n{detail}\n{now}'.encode()).hexdigest()[:32]
        keep(store, account, TERMINAL, 'Retis Terminal', {'id': identity, 'title': title, 'body': detail, 'level': level, 'at': now}, now, read=True)
        return {'added': True}

    @app.post('/api/notices/collect')
    async def ask(request: Request):
        user = await principal(request)
        account, token = user['id'], user.get('token')
        now = time.monotonic()
        if now - asked.get(account, -ASK_EVERY) < ASK_EVERY:
            return {'added': 0, **{k: v for k, v in listing(store, account).items() if k == 'unread'}}
        asked[account] = now
        # The Plaza's agents are asked at the same time. The last ask, when it took longer, is counted now instead.
        site = late.pop(account, None)
        if site is None and token and network is not None:
            site = asyncio.ensure_future(collect_site(store, account, network, token))
        from .phema_library import program_names
        added = await collect(store, account, getattr(network, 'local_clients', None), await program_names(network, token))
        if site is not None:
            done, _ = await asyncio.wait({site}, timeout=SITE_WAIT)
            if not done:
                late[account] = site
            elif not site.cancelled() and site.exception() is None:
                added += site.result()
        return {'added': added, 'unread': listing(store, account)['unread']}

    @app.get('/api/notices/destinations')
    async def destinations(request: Request):
        """The destinations this computer's Manager has linked at the site's delivery agent (id, kind, masked label and
        state), so a view offers only those for a run's notices. Read-only; the Manager reads them through its link."""
        await owner(request)
        return {'destinations': await linked(getattr(network, 'local_clients', None))}

    @app.post('/api/notices/mark')
    async def mark(request: Request):
        account, value = await owner(request), await body(request)
        if type(value.get('read')) is not bool:
            raise HTTPException(422, 'Mark notices read or unread.')
        return mark_read(store, account, ids_of(value), value['read'])

    @app.post('/api/notices/delete')
    async def delete(request: Request):
        account, value = await owner(request), await body(request)
        ids = ids_of(value)
        store.delete_ids(account, KIND, [row['id'] for row in store.list(account, KIND) if ids is None or row['id'] in ids])
        return listing(store, account)

    @app.put('/api/notices/settings')
    async def settings(request: Request):
        account, value = await owner(request), await body(request)
        if set(value) != {'keepDays'}:
            raise HTTPException(422, 'Keep notices for 1, 7, 30 or 90 days.')
        set_keep_days(store, account, value['keepDays'])
        return listing(store, account)
