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

When Plaza can't open the page for this window (a site's gateway refused the request), the answer
also names Plaza's own deletion page, where the person types the account and password; the panel links to it.

An account can be deleted where this Terminal didn't start it: on Plaza's own page, or from another device. So the
Terminal also asks Plaza which of the accounts it keeps data for were deleted (Alvin, 2026-12-16, "Build the check"; App
Review 5.1.1(v)), as the agents that keep data for accounts do (prompits deleted_accounts.py): POST /api/accounts/deleted
with this Terminal's own agent token, naming only those accounts. It asks when it starts, when an account signs a
window in, and every hour after Plaza answers. Each account Plaza names goes as a deletion started here goes: its
windows close and sign out, saying why, and its data here is removed. When Plaza can't be asked (no answer, or no
registration of this Terminal is live to ask with), nothing is removed, and it asks again a minute later.
"""
import asyncio
import json
import logging
import re
import time

import httpx
from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse
from prompits.core.deleted_accounts import MAX_ASKED, MAX_ID, PATH as DELETED_PATH, deleted_in

from .window_sessions import remember_refusal, window_scope

KIND = 'account-deletion'
LIFETIME = 15 * 60
REQUEST = re.compile(r'[A-Za-z0-9_-]{20,128}')
LINKS_KEPT = 600
LINK = re.compile(r'(?:https://[^\s"<>]+|http://(?:127\.0\.0\.1|localhost)(?::\d+)?(?:/[^\s"<>]*)?)')
CHECK_EVERY = 3600   # seconds between two checks Plaza answered
RETRY_AFTER = 60     # Plaza didn't answer, or no registration of this Terminal was live to ask with
LOOK_EVERY = 20      # seconds between two looks for a window that signed in
# What a window signed in to an account Plaza deleted says once this Terminal signed it out (terminal-connection.js).
DELETED_REASON = 'This account was deleted on Plaza, so this Terminal removed its data here.'
LOG = logging.getLogger(__name__)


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
        if 'remote_calls' in tables:  # the log of AI apps outside this computer (remote_link.py)
            removed['remote_calls'] = db.execute('DELETE FROM remote_calls WHERE owner=?', (owner,)).rowcount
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


def is_account(owner):
    """A Plaza account id, not this Terminal's own records ('_installation') or a local device's owner."""
    return (isinstance(owner, str) and 0 < len(owner.strip()) <= MAX_ID and not owner.startswith('_')
            and not owner.startswith('local-installation:'))


def held_accounts(store, also=()):
    """The Plaza accounts this Terminal keeps data for: owners of its documents, budgets, sign-ins and remembered logins,
    the accounts its signed-out windows remember, and `also` (the accounts that asked to use it)."""
    found = set(also)
    with store.connect() as db:
        tables = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        for table in ('documents', 'budgets', 'terminal_logins', 'remembered_logins', 'browser_handoffs'):
            if table in tables:
                found |= {row[0] for row in db.execute(f'SELECT DISTINCT owner FROM {table}')}
        for row in db.execute("SELECT payload FROM documents WHERE owner='_installation' AND kind='window-last-account'").fetchall():
            try:
                found.add(str((json.loads(row['payload']) or {}).get('account') or ''))
            except ValueError:
                pass
    return sorted({owner.strip() for owner in found if is_account(owner)})


def signed_in(store):
    """The accounts a window of this Terminal is signed in to now."""
    with store.connect() as db:
        return {row[0] for row in db.execute('SELECT DISTINCT owner FROM terminal_logins WHERE expires>?', (time.time(),))}


class DeletedAccountsCheck:
    """Asks Plaza which of the accounts this Terminal keeps data for were deleted, and removes each one's data here.

    `ask(batch)` sends one question with this Terminal's own agent token and returns Plaza's response, or None when it
    can't be asked. `remove(account)` removes one deleted account's data here. A check is due when the Terminal starts,
    when an account signs a window in, and an hour after Plaza last answered; when Plaza didn't answer, a minute later.
    """

    def __init__(self, store, ask, remove, *, also=lambda: (), clock=time.monotonic):
        self.store, self.ask, self.remove, self.also, self.clock = store, ask, remove, also, clock
        self.seen = set()  # the accounts signed in at the last look
        self.due_at = 0.0  # when the next check is due: now, at start
        self.lock = asyncio.Lock()

    async def check(self):
        """Ask now and remove each deleted account; the accounts removed, or None when Plaza didn't answer every
        question (an account removed before that stays removed)."""
        async with self.lock:
            accounts = held_accounts(self.store, self.also())
            removed = []
            for start in range(0, len(accounts), MAX_ASKED):
                batch = accounts[start:start + MAX_ASKED]
                try:
                    response = await self.ask(batch)
                except Exception:  # noqa: BLE001 - asked again later
                    response = None
                found = deleted_in(response, batch)
                if found is None:
                    return None
                for account in found:
                    try:
                        await self.remove(account)
                        removed.append(account)
                    except Exception:  # noqa: BLE001 - the others still go; this one is asked about again
                        LOG.exception('A deleted Plaza account\'s data could not be removed here; the next check tries again')
            if removed:
                LOG.info('Removed the data of %d Plaza account(s) deleted on Plaza', len(removed))
            return removed

    async def look(self):
        """One look: check when a window signed in since the last look or a check is due. Never fails."""
        try:
            now, accounts = self.clock(), signed_in(self.store)
            if accounts - self.seen:
                self.due_at = 0.0  # an account signed a window in: ask now
            self.seen = accounts
            if now < self.due_at:
                return None
            found = await self.check()
            self.due_at = now + (CHECK_EVERY if found is not None else RETRY_AFTER)
            return found
        except Exception:  # noqa: BLE001 - housekeeping never stops the Terminal
            LOG.exception('Checking for deleted Plaza accounts failed')
            self.due_at = self.clock() + RETRY_AFTER
            return None

    async def run(self):
        """Look every LOOK_EVERY seconds until the Terminal stops."""
        while True:
            await self.look()
            await asyncio.sleep(LOOK_EVERY)


def legal_links(config):
    """Plaza's privacy policy, terms and support addresses from its /api/ui_auth/config answer: only https (or
    loopback, for a local site) addresses."""
    links = (config or {}).get('legal_links') if isinstance(config, dict) else None
    links = links if isinstance(links, dict) else {}
    return {name: links[name] for name in ('privacy', 'terms', 'support')
            if isinstance(links.get(name), str) and LINK.fullmatch(links[name])}


def install_account_deletion(app, *, principal, store, client, plaza_url, terminal_scope, window_context, accounts=None,
                             remote=None, tokens=lambda: ()):
    """The routes, and the check for accounts deleted elsewhere (`app.state.deleted_accounts`; the Terminal's lifespan
    runs it). `tokens()` names the agent tokens of this Terminal's registrations that are live now, its own first."""
    plaza_url = plaza_url.rstrip('/')
    links = {'until': 0.0, 'value': {}}

    def results():
        """The kept results store (workspace_previews.py), only when this Terminal has one."""
        path = store.path.parent / 'composition-results.sqlite'
        if not path.exists():
            return None
        from phemacast.core.composition_resolution import ResolutionStore
        return ResolutionStore(path)

    async def forget_here(owner):
        """Remove what this Terminal keeps for a deleted account, and its own request for this Terminal."""
        if remote is not None:  # its link for AI apps outside this computer ends before its record goes
            await remote.drop(owner)
        forget_account(store, owner, results=results(), mcp_hub=getattr(app.state, 'mcp_hub', None))
        # This Terminal's access request names the account too: Plaza removed it, so it starts over here.
        forget_requester = getattr(getattr(app.state, 'enrollment', None), 'forget_requester', None)
        if forget_requester:
            await forget_requester(owner)
        if accounts is not None:
            await accounts.drop(owner)

    async def deleted_elsewhere(owner):
        """An account Plaza says was deleted, not from a window here: its windows close and, signed out, say why."""
        with store.connect() as db:
            windows = [row[0] for row in db.execute('SELECT terminal FROM terminal_logins WHERE owner=?', (owner,))]
        engine = getattr(app.state, 'engine', None)
        if engine is not None:
            await engine.close_owner(owner)
        await forget_here(owner)
        for scope in windows:
            remember_refusal(store, scope, DELETED_REASON)

    async def ask(batch):
        """One question to Plaza with this Terminal's own agent token; None when no registration is live to ask with."""
        token = next((value for value in tokens() if isinstance(value, str) and value), None)
        if token is None:
            return None
        try:
            return await client.post(plaza_url + DELETED_PATH, json={'accounts': batch},
                                     headers={'Authorization': 'Bearer ' + token}, timeout=10)
        except httpx.HTTPError:
            return None

    def also():
        """The accounts that asked to use this Terminal: its first approver and each other account's own request."""
        return [*(accounts.accounts() if accounts is not None else ()), store.installation_owner(terminal_scope) or '']

    app.state.deleted_accounts = DeletedAccountsCheck(store, ask, deleted_elsewhere, also=also)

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

    def plaza_page(path):
        page_of = getattr(app.state, 'plaza_page', None)
        return page_of(path) if callable(page_of) else plaza_url + path

    def unavailable(detail):
        """Plaza didn't open the page for this window: say why, and name Plaza's own deletion page (#790)."""
        page = plaza_page('/account/delete')
        return JSONResponse({'detail': detail, **({'page': page} if LINK.fullmatch(page) else {})}, status_code=502)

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
            return unavailable('Plaza is not answering. Try again in a moment.')
        if response.status_code in (404, 405):
            raise HTTPException(409, 'This Plaza does not offer account deletion yet.')
        if response.status_code == 401:
            raise HTTPException(401, 'Plaza session expired. Sign in again.')
        if not response.is_success:
            return unavailable('Plaza could not open the account deletion page.')
        try:
            body = response.json() or {}
        except ValueError:
            body = {}
        request_id = body.get('request')
        if not isinstance(request_id, str) or not REQUEST.fullmatch(request_id):
            return unavailable('Plaza could not open the account deletion page.')
        scope = window_scope(terminal_scope, window_context(request))
        store.put('_installation', KIND, scope, {
            'secret': store.encrypt({'request': request_id, 'owner': str(user['id'])}),
            'expires': time.time() + LIFETIME})
        return {'status': 'pending', 'url': plaza_page('/account/delete?request=' + request_id), 'expiresIn': LIFETIME}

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
            await forget_here(pending['owner'])
            store.delete('_installation', KIND, scope)
            return answer
        if status == 'expired' or record.get('expires', 0) <= time.time():
            store.delete('_installation', KIND, scope)
            return {'status': 'expired'}
        return {'status': 'pending'}
