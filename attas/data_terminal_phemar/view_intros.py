"""Which views' first-open intros an account has seen, kept in this Terminal's store (Alvin, 2026-12-08, gap 11).

A view's owner writes its intro (phemacast's `phemacast:intro` manifest extension); the container's host names each
intro version with a key (`phemacast/agent_view/host.py`, operation `intro`). The Terminal shows an intro once per
account and remembers here that it was seen, as an opaque key and the time: nothing of the intro itself.
"""
import re
import time

from fastapi import HTTPException, Request

KIND = 'view-intro-seen'
KEY = re.compile(r'^[a-f0-9]{64}$')


def install_view_intro_routes(app, principal, store):
    def checked(key):
        if not KEY.fullmatch(key or ''):
            raise HTTPException(422, 'Name an intro by its key.')
        return key

    @app.get('/api/view-intros/{key}')
    async def seen(key: str, request: Request):
        user = await principal(request)
        try:
            store.get(user['id'], KIND, checked(key))
        except HTTPException as exc:
            if exc.status_code != 404:
                raise
            return {'seen': False}
        return {'seen': True}

    @app.put('/api/view-intros/{key}')
    async def saw(key: str, request: Request):
        user = await principal(request)
        store.put(user['id'], KIND, checked(key), {'seenAt': time.time()})
        return {'seen': True}
