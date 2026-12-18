"""Recently closed (最近關閉): the Phemas closed in one Terminal window, kept so they reopen as they were.

Every close of a Phema (its × on the canvas, its window's own Close, its separate window's ×) takes it out of the
workspace and into this list, with its parameters, so whatever it kept in its window comes back with it.
The list belongs to the account and the Terminal window and is kept in the Terminal's store,
never in browser storage: the newest 10 Phemas, each for 7 days (Alvin, 2026-12-14, D2). Reopening one takes it out.

Container infrastructure only: an entry is a Browser as the workspace saves it, held as it came; nothing here reads
what it holds. Reopening it puts it back in the workspace, whose own save checks it as any saved Browser is checked.
"""
import json
import secrets
import time

from fastapi import HTTPException, Request

from .window_sessions import state_key

KIND = 'recently-closed'
KEEP = 10
DAYS = 7
# One Browser as the workspace saves it. A workspace of 12 is kept in one 5 MB record, so one Browser fits in one of these
# (the Strategy Monitor alone keeps up to about 285,000 characters in its parameters).
MAX_ENTRY = 4_500_000
TITLE, TICKER = 160, 40


def _text(value, limit):
    text = ' '.join(str(value or '').split())[:limit]
    return text if text.isprintable() else ''


def _id(value):
    """An entry's own id (digits only, so the store lists a window's entries without reading them), or None."""
    return value if isinstance(value, str) and value.isdigit() and 12 <= len(value) <= 32 else None


def prune(store, owner, key, now=None):
    """Drop entries older than 7 days and all but the newest 10; answers the ids kept, newest first, with their times."""
    now = time.time() if now is None else now
    rows = sorted(store.revision_times(owner, KIND, key), key=lambda row: (row[2], row[1]), reverse=True)
    fresh = [row for row in rows if now - row[2] < DAYS * 86400]
    kept, gone = fresh[:KEEP], fresh[KEEP:] + [row for row in rows if row not in fresh]
    store.delete_ids(owner, KIND, [record_id for record_id, _, _ in gone])
    return [(record_id[len(key) + 1:], stamp) for record_id, _, stamp in kept]


def prune_all(store, now=None):
    """Windows not opened again still drop what they no longer keep."""
    for owner, key in store.revision_keys(KIND):
        prune(store, owner, key, now)


def listing(store, owner, key, now=None):
    items = []
    for entry, stamp in prune(store, owner, key, now):
        try:
            record = store.get(owner, KIND, key + ':' + entry)
        except HTTPException as exc:
            if exc.status_code == 404:
                continue  # removed meanwhile
            raise
        items.append({'id': entry, 'title': record.get('title') or '', 'ticker': record.get('ticker') or '',
                      'closedAt': record.get('closedAt') or stamp})
    return items


def keep(store, owner, key, body, now=None):
    if not isinstance(body, dict) or not isinstance(body.get('snapshot'), dict):
        raise HTTPException(422, 'Send the closed Phema as the workspace saves it.')
    entry = {'snapshot': body['snapshot'], 'title': _text(body.get('title'), TITLE), 'ticker': _text(body.get('ticker'), TICKER),
             'closedAt': time.time() if now is None else now}
    try:
        size = len(json.dumps(entry, allow_nan=False, separators=(',', ':')))
    except (TypeError, ValueError) as exc:
        raise HTTPException(422, 'Send plain JSON values only.') from exc
    if size > MAX_ENTRY:
        raise HTTPException(413, 'This Phema is too large to keep in Recently closed.')
    # Digits only: milliseconds, then a few random digits so two closes in the same millisecond stay apart.
    entry_id = str(int(entry['closedAt'] * 1000)) + str(secrets.randbelow(10 ** 6)).zfill(6)
    store.put(owner, KIND, key + ':' + entry_id, entry)
    prune(store, owner, key, now)
    return {'id': entry_id, 'closedAt': entry['closedAt']}


def install_recently_closed_routes(app, store, principal):
    @app.get('/api/recently-closed')
    async def recently_closed(request: Request):
        user = await principal(request)
        return {'items': listing(store, user['id'], state_key(user))}

    @app.post('/api/recently-closed')
    async def keep_closed(request: Request):
        user = await principal(request)
        return keep(store, user['id'], state_key(user), await request.json())

    @app.get('/api/recently-closed/{entry}')
    async def closed_entry(entry: str, request: Request):
        user = await principal(request)
        if not _id(entry):
            raise HTTPException(404, 'This closed Phema is no longer kept.')
        try:
            record = store.get(user['id'], KIND, state_key(user) + ':' + entry)
        except HTTPException as exc:
            if exc.status_code == 404:
                raise HTTPException(404, 'This closed Phema is no longer kept.') from exc
            raise
        if time.time() - (record.get('closedAt') or 0) >= DAYS * 86400:
            store.delete(user['id'], KIND, state_key(user) + ':' + entry)
            raise HTTPException(404, 'This closed Phema is no longer kept.')
        return {'id': entry, 'title': record.get('title') or '', 'ticker': record.get('ticker') or '',
                'closedAt': record.get('closedAt'), 'snapshot': record.get('snapshot')}

    @app.delete('/api/recently-closed/{entry}')
    async def drop_closed(entry: str, request: Request):
        user = await principal(request)
        if _id(entry):
            store.delete(user['id'], KIND, state_key(user) + ':' + entry)
        return {'id': entry, 'deleted': True}
