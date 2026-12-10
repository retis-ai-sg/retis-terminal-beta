"""The notification centre's inbox: every notice this Terminal receives, kept in its own store per account.

Decided by Alvin on 2026-12-08 (gap 10): the Terminal keeps every notice it receives, alerts from agents such as Local
Alerts and its own system notices, shown as list and detail with read and unread, a filter by source and a keeping
time the person sets. The notices live in the Terminal's store; alerts themselves stay with their agents.

Agents hand notices over through phemacast's generic contract (`phemacast/core/notices.py`): the Terminal asks each
program on this computer that offers the `phemacast_notices` operation for what is new since the cursor it last got.
This module only keeps and lists words; it knows nothing of alerts, prices or any agent's meaning.
"""
import asyncio
import hashlib
import time

from fastapi import HTTPException, Request

from phemacast.core import notices as contract

KIND, SETTINGS, CURSORS = 'notice', 'notice-settings', 'notice-cursor'
KEEP_DAYS = (1, 7, 30, 90)
DEFAULT_KEEP = 30
MAX_KEPT = 500
TERMINAL = 'terminal'
ASK_EVERY = 20       # seconds: one account asks its programs at most this often
ASK_TIMEOUT = 10     # seconds one program has to answer
SAME_NOTICE = 10     # seconds: the same Terminal notice again within this is the same one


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
    return {key: row.get(key) for key in ('id', 'source', 'sourceName', 'title', 'body', 'level', 'at', 'received', 'read')}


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
    for row in rows:
        sources.setdefault(row['source'], row['sourceName'])
    return {'notices': rows, 'unread': sum(1 for row in rows if not row['read']), 'keepDays': days, 'keepChoices': list(KEEP_DAYS),
            'sources': [{'id': key, 'name': name} for key, name in sources.items()]}


def keep(store, owner, source, source_name, notice, now=None, read=False):
    """Keep one notice unless it is already kept; True when it is new."""
    identity = record_id(source, notice['id'])
    try:
        store.get(owner, KIND, identity)
        return False
    except HTTPException as exc:
        if exc.status_code != 404:
            raise
    store.put(owner, KIND, identity, {'source': source, 'sourceName': source_name, 'title': notice['title'],
                                      'body': notice.get('body', ''), 'level': notice.get('level', 'info'),
                                      'at': notice['at'], 'received': time.time() if now is None else now, 'read': read})
    return True


async def collect(store, owner, clients):
    """Ask each program on this computer that offers notices for what is new; keep it. Returns how many were new."""
    if clients is None:
        return 0
    try:
        described = await clients.all_described()
    except Exception:
        return 0
    # Only this computer's own programs: a paired computer's or a relayed one's notices belong to their own Terminal.
    offering = [row for row in described if contract.OPERATION in (row.get('operations') or [])
                and not row.get('paired') and not row.get('relay')]

    async def one(row):
        try:
            cursor = store.get(owner, CURSORS, row['id']).get('cursor')
        except HTTPException as exc:
            if exc.status_code != 404:
                raise
            cursor = None
        try:
            value = await asyncio.wait_for(clients.call(row['id'], contract.OPERATION, contract.ask(cursor)), ASK_TIMEOUT)
            value = contract.checked(value)
        except (asyncio.TimeoutError, HTTPException, ValueError, OSError):
            return 0
        added = sum(keep(store, owner, 'local:' + row['id'], str(row.get('name') or row['id'])[:80], notice)
                    for notice in value['notices'])
        if value['cursor'] is not None and value['cursor'] != cursor:
            store.put(owner, CURSORS, row['id'], {'cursor': value['cursor']})
        return added

    return sum(await asyncio.gather(*(one(row) for row in offering)))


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
    said = {}   # account -> (title, when) of its last Terminal notice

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
        """One of the Terminal's own notices (what its short pop-ups say), kept beside the agents' ones. It was on screen
        when it was said, so it is kept as read; only agents' notices wait unread."""
        account, value = await owner(request), await body(request)
        title = contract.words(value.get('title'), 1, 200)
        if not title or set(value) - {'title', 'level'}:
            raise HTTPException(422, 'A Terminal notice is a short line of text.')
        now = time.time()
        last = said.get(account)
        if last and last[0] == title and now - last[1] < SAME_NOTICE:
            return {'added': False}
        said[account] = (title, now)
        level = value.get('level') if value.get('level') in contract.LEVELS else 'info'
        identity = hashlib.sha256(f'{title}\n{now}'.encode()).hexdigest()[:32]
        keep(store, account, TERMINAL, 'Retis Terminal', {'id': identity, 'title': title, 'body': '', 'level': level, 'at': now}, now, read=True)
        return {'added': True}

    @app.post('/api/notices/collect')
    async def ask(request: Request):
        account = await owner(request)
        now = time.monotonic()
        if now - asked.get(account, -ASK_EVERY) < ASK_EVERY:
            return {'added': 0, **{k: v for k, v in listing(store, account).items() if k == 'unread'}}
        asked[account] = now
        added = await collect(store, account, getattr(network, 'local_clients', None))
        return {'added': added, 'unread': listing(store, account)['unread']}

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
