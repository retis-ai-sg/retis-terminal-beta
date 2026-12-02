"""Delete this window's Plaza account from the Terminal, then what this Terminal kept for it (Alvin approved T1/T4,
2026-12-01; App Review 5.1.1(v)). The same on every platform.

Settings → Plaza account → Delete account… asks Plaza for its deletion page with the window's own session and opens it
the way the sign-in page opens (on iPhone and iPad, in the app's sheet). The person confirms there with their password:
the Terminal never sees it, and an app's session can't delete an account itself. The panel then checks here until Plaza
says the account was deleted. The window is signed out and this Terminal removes the account's data on this device:
its documents (workspaces, settings, vendor keys, scheduled runs), budgets, sign-in bindings, remembered logins, kept
results, AI-app approvals, the windows' memory of its name, and this Terminal's access request it made (Plaza removed
that request; the next account asks anew). Closing the page without deleting changes nothing.

It also passes on the Plaza's privacy policy, terms and support pages (Plaza's `legal_links`), which the account panel
and the sign-in form link to.
"""
import json
import re
import time

import httpx
from fastapi import HTTPException, Request

from .window_sessions import window_scope

KIND = 'account-deletion'
LIFETIME = 15 * 60
REQUEST = re.compile(r'[A-Za-z0-9_-]{20,128}')
LINKS_KEPT = 600
LINK = re.compile(r'(?:https://[^\s"<>]+|http://(?:127\.0\.0\.1|localhost)(?::\d+)?(?:/[^\s"<>]*)?)')


def forget_account(store, owner, *, results=None, mcp_hub=None):
    """Remove what this Terminal keeps for one Plaza account; the number of records removed, by kind."""
    owner = str(owner)
    removed = {}
    with store.connect() as db:
        db.execute('BEGIN IMMEDIATE')
        tables = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        sessions = {row[0] for row in db.execute('SELECT session_id FROM terminal_logins WHERE owner=?', (owner,))}
        for table in ('remembered_logins', 'browser_handoffs'):
            if table in tables:
                sessions |= {row[0] for row in db.execute(f'SELECT session_id FROM {table} WHERE owner=?', (owner,))}
                removed[table] = db.execute(f'DELETE FROM {table} WHERE owner=?', (owner,)).rowcount
        removed['sign_ins'] = db.execute('DELETE FROM terminal_logins WHERE owner=?', (owner,)).rowcount
        for session in sessions - {'', None}:
            db.execute('DELETE FROM terminal_browsers WHERE session_id=?', (session,))
            db.execute('DELETE FROM sessions WHERE id=?', (session,))
        removed['documents'] = db.execute('DELETE FROM documents WHERE owner=?', (owner,)).rowcount
        removed['budgets'] = db.execute('DELETE FROM budgets WHERE owner=?', (owner,)).rowcount
        # Signed-out windows that last used the account no longer offer its name.
        named = 0
        for row in db.execute("SELECT id,payload FROM documents WHERE owner='_installation' AND kind='window-last-account'").fetchall():
            try:
                account = str((json.loads(row['payload']) or {}).get('account') or '')
            except ValueError:
                account = ''
            if account == owner:
                named += db.execute("DELETE FROM documents WHERE owner='_installation' AND kind='window-last-account' AND id=?",
                                    (row['id'],)).rowcount
        removed['window_names'] = named
    if results is not None:
        removed['kept_results'] = results.forget_owner(owner)
    auth = getattr(mcp_hub, 'auth', None)
    if auth is not None:
        approvals = auth.approvals(lambda grant: str((grant or {}).get('owner') or '') == owner)
        removed['ai_apps'] = sum(1 for approval in approvals if auth.revoke(approval['id']))
    return removed


def legal_links(config):
    """Plaza's privacy policy, terms and support addresses from its /api/ui_auth/config answer: only https (or
    loopback, for a local site) addresses."""
    links = (config or {}).get('legal_links') if isinstance(config, dict) else None
    links = links if isinstance(links, dict) else {}
    return {name: links[name] for name in ('privacy', 'terms', 'support')
            if isinstance(links.get(name), str) and LINK.fullmatch(links[name])}


def install_account_deletion(app, *, principal, store, client, plaza_url, terminal_scope, window_context, accounts=None):
    plaza_url = plaza_url.rstrip('/')
    links = {'until': 0.0, 'value': {}}

    def results():
        """The kept results store (workspace_previews.py), only when this Terminal has one."""
        path = store.path.parent / 'composition-results.sqlite'
        if not path.exists():
            return None
        from phemacast.core.composition_resolution import ResolutionStore
        return ResolutionStore(path)

    @app.get('/api/account/legal-links')
    async def legal(request: Request):
        """The Plaza's privacy policy, terms and support pages, read from Plaza at most every ten minutes."""
        if links['until'] <= time.monotonic():
            try:
                response = await client.get(plaza_url + '/api/ui_auth/config')
                value = legal_links(response.json()) if response.is_success else {}
            except (httpx.RequestError, ValueError):
                value = links['value']  # keep the last answer while Plaza can't be asked
            links.update(value=value, until=time.monotonic() + (LINKS_KEPT if value else 60))
        return {'links': links['value']}

    @app.post('/api/account/deletion')
    async def start(request: Request):
        """Ask Plaza for this window's account deletion page. Nothing is deleted until the person confirms there."""
        user = await principal(request)
        if user.get('authentication'):
            raise HTTPException(409, 'Sign in to a Plaza account to delete it.')
        try:
            response = await client.post(plaza_url + '/api/ui_auth/account/deletion', json={},
                                         headers={'Authorization': 'Bearer ' + user['token']})
        except httpx.RequestError:
            raise HTTPException(502, 'Plaza is not answering. Try again in a moment.') from None
        if response.status_code in (404, 405):
            raise HTTPException(409, 'This Plaza does not offer account deletion yet.')
        if response.status_code == 401:
            raise HTTPException(401, 'Plaza session expired. Sign in again.')
        if not response.is_success:
            raise HTTPException(502, 'Plaza could not open the account deletion page.')
        try:
            body = response.json() or {}
        except ValueError:
            body = {}
        request_id = body.get('request')
        if not isinstance(request_id, str) or not REQUEST.fullmatch(request_id):
            raise HTTPException(502, 'Plaza could not open the account deletion page.')
        scope = window_scope(terminal_scope, window_context(request))
        store.put('_installation', KIND, scope, {
            'secret': store.encrypt({'request': request_id, 'owner': str(user['id'])}),
            'expires': time.time() + LIFETIME})
        page_of = getattr(app.state, 'plaza_page', None)
        path = '/account/delete?request=' + request_id
        return {'status': 'pending', 'url': page_of(path) if callable(page_of) else plaza_url + path,
                'expiresIn': LIFETIME}

    @app.post('/api/account/deletion/check')
    async def check(request: Request):
        """pending, expired, none (no deletion started in this window), or deleted: then the window is signed out
        and this Terminal has removed the account's data."""
        scope = window_scope(terminal_scope, window_context(request))
        try:
            record = store.get('_installation', KIND, scope)
            pending = store.decrypt(record['secret'])
        except HTTPException:
            return {'status': 'none'}
        try:
            response = await client.get(plaza_url + '/api/ui_auth/account/deletion/' + pending['request'])
            status = (response.json() or {}).get('status') if response.is_success else None
        except (httpx.RequestError, ValueError):
            status = None  # Plaza can't be asked now: ask again next time
        if status == 'deleted':
            # Plaza ended the account's sessions; sign this window out, then remove the account's data here.
            answer = await app.state.end_sign_in(request, deleted_owner=pending['owner'])
            forget_account(store, pending['owner'], results=results(), mcp_hub=getattr(app.state, 'mcp_hub', None))
            # This Terminal's access request names the account too: Plaza removed it, so it starts over here.
            forget_requester = getattr(getattr(app.state, 'enrollment', None), 'forget_requester', None)
            if forget_requester:
                await forget_requester(pending['owner'])
            if accounts is not None:
                await accounts.drop(pending['owner'])
            store.delete('_installation', KIND, scope)
            return answer
        if status == 'expired' or record.get('expires', 0) <= time.time():
            store.delete('_installation', KIND, scope)
            return {'status': 'expired'}
        return {'status': 'pending'}
