"""Remote use of this Terminal's MCP tools: AI apps outside this computer, through Plaza's front door.

An AI app on this computer connects to `/mcp` (mcp_access.py). One that isn't, such as a hosted assistant, connects to
the address Plaza gives an account for this Terminal (`https://<site>/mcp/t/<handle>`): Plaza is its sign-in, the person
allows it on the card in their own Terminal window, and Plaza relays each call through Pipeline
(`docs/spec/remote-mcp.md`). Nothing new listens here: this Terminal dials out.

- It is off until a person turns it on, for their own account, in Terminal settings → AI apps. Off, this Terminal keeps
  no link and has no address that answers.
- `RemoteLink` is one account's link: an agent of that account's own, registered from this installation, that takes no
  inbound connections and serves one thing through its Pipeline attachment, the MCP tools (`remote_access.remote_only`).
- `RemoteUse` holds the accounts whose remote use is on, their addresses, the apps Plaza says they allowed, and what
  Plaza asks their windows to allow. Plaza decides who may connect; this Terminal may only refuse more (the switch, a
  Revoke that Plaza hasn't heard yet), and never adds anyone.
- `CallLog` keeps each remote tool call for 30 days: when, which app, tool and window, and how it ended. Never what was
  asked or answered.
- `refused_reference` is what a remote call may run in a Phema: reads, and operations whose owner says they don't trade.
"""
from __future__ import annotations

import asyncio
import contextlib
import logging
import re
import time
from typing import Any, Callable, Dict, List, Optional

import httpx
from fastapi import HTTPException, Request

from phemacast.agents.plaza_client import PlazaClient
from prompits.core.pipeline_agent import use_pipeline
from prompits.mcp import remote_access

LOG = logging.getLogger(__name__)
KIND = 'remote-use'
RECORD = 'ai-apps'
KEEP_SECONDS = 30 * 86400  # the log of remote calls (R4)
MAX_CALLS = 100_000        # for each account; the oldest go first
SHOWN_CALLS = 200
# Plaza's waiting sign-in requests are asked for at most this often for each account, however many windows poll.
REQUESTS_SECONDS = 5
RETRY_SECONDS = (2, 4, 8, 15, 30)
# A Revoke Plaza confirmed is remembered for as long as an access token given before it could still live.
REVOKED_SECONDS = remote_access.ACCESS_SECONDS + 300
APP = re.compile(r'^rapp-[0-9a-f]{24}$')
ASK = re.compile(r'^ask-[0-9a-f]{32}$')
TRADING = 'trading'
EFFECTS = ('writesState', 'externalSend', 'paidExecution', 'startsJob', 'opensStream')

NOT_HERE = "AI apps outside this computer can't use this Terminal: it isn't connected to a Plaza that relays them."
NOT_APPROVED = 'This account has not approved this Terminal yet. Choose Request access in Plaza account first.'
NOT_SIGNED_IN = 'Sign in to Plaza in this window first.'
NOT_OFFERED = "This Plaza doesn't offer remote use of AI apps yet."
NO_TRADING = ("AI apps outside this computer can't trade, paper trading included. The person does that in the Terminal.")
NO_OPERATION = ("AI apps outside this computer can run a panel only when it reads data or its agent says it doesn't "
                "trade, and this one doesn't say. The person can run it in the Terminal.")


class RemoteLink(PlazaClient):
    """One account's link to Plaza for its remote AI apps.

    A `PlazaClient` with what `use_pipeline` asks of an agent: its card takes the link's identity key and Pipeline
    endpoint, and each heartbeat answer brings Plaza's keys, tickets and nodes. It listens nowhere: `address` is this
    Terminal's own loopback address, which answers Plaza's address check for it as for the Terminal's registrations.
    """

    def __init__(self, plaza_url, address, credential_path, *, name, card, session, app, client_factory):
        super().__init__(plaza_url, address, credential_path, client_factory=client_factory, agent_name=name,
                         card_factory=lambda url: card())
        self.session = session
        self.card_meta_hooks: List[Callable] = []
        self.heartbeat_answer_hooks: List[Callable] = []
        self._serving_loop: Optional[asyncio.AbstractEventLoop] = None
        self._busy = asyncio.Lock()  # registering, renewing and heartbeats, one at a time: each may change the token
        self._card, self._card_sent = 0, 0  # the card as it stands now, and as Plaza last took it
        self._again = None
        self._stopping = False
        self.pipeline = use_pipeline(self, app=app)

    # --- what AgentPipeline asks of its agent ---------------------------------------------------------------------
    @property
    def name(self):
        return self.agent_name

    @property
    def plaza_token(self):
        return self._token

    def _sync_connectivity_metadata(self):
        """The card is built anew for each registration, with the hooks' part in it."""

    def refresh_registration(self):
        """Register again because the card changed (the Pipeline endpoint), from the helper's own thread."""
        self._card += 1
        loop = self._serving_loop
        if not self._stopping and loop is not None and not loop.is_closed():
            self._again = asyncio.run_coroutine_threadsafe(self._register_again(), loop)

    async def _register_again(self):
        if self._client is not None and self.registered and not self._stopping:
            await self.register_once()

    # --- registration -----------------------------------------------------------------------------------------------
    @property
    def keys(self) -> Dict[str, bytes]:
        return self.pipeline.keys if self.pipeline is not None else {}

    @property
    def attached(self) -> bool:
        """Whether calls reach it: attached to a node, and Plaza's card names that node."""
        return (self.registered and self._card_sent == self._card and self.pipeline is not None
                and self.pipeline.endpoint is not None)

    def _registration_payload(self, saved):
        payload = super()._registration_payload(saved)
        payload.update(pit_type='Agent', accepts_inbound_from_plaza=False)
        payload.pop('owner_key', None)  # its owner is the account of its session, never an operator's key
        card = payload['card']
        card['accepts_inbound_from_plaza'] = False
        meta = card.setdefault('meta', {})
        for hook in self.card_meta_hooks:
            hook(meta, False)
        return payload

    async def register_once(self):
        async with self._busy:
            token = (self.session() or {}).get('access_token')
            if not token:
                self._last_result = 'sign-in-required'
                return self._last_result
            self._client.headers['Authorization'] = 'Bearer ' + token
            card = self._card
            result = await super().register_once()
            if result == 'success':
                self._card_sent = card
            return result

    async def renew_once(self):
        async with self._busy:
            return await super().renew_once()

    async def heartbeat_once(self):
        if self._card_sent != self._card:
            return await self.register_once()
        async with self._busy:
            return await super().heartbeat_once()

    async def start(self):
        self._serving_loop, self._stopping = asyncio.get_running_loop(), False
        await super().start()

    async def _detach(self):
        """Leave Pipeline: no call is relayed here after this returns."""
        self._stopping = True
        helper = self.pipeline
        if helper is None:
            return
        helper.paused = True
        attachment, running = helper.attachment, helper.running
        if attachment is not None:
            await attachment.stop()
        if running is not None:
            await asyncio.wait({asyncio.wrap_future(running)}, timeout=5)

    async def stop(self):
        await self._detach()
        await super().stop()


class CallLog:
    """The remote calls of each account, in the Terminal's own store: when, app, tool, window, outcome. No content."""

    def __init__(self, store, *, clock=time.time):
        self.store, self.clock, self.pruned = store, clock, 0.0
        with store.connect() as db:
            db.execute('CREATE TABLE IF NOT EXISTS remote_calls(id INTEGER PRIMARY KEY AUTOINCREMENT,owner TEXT,at REAL,'
                       'app TEXT,app_name TEXT,tool TEXT,window TEXT,outcome TEXT,seconds REAL)')
            db.execute('CREATE INDEX IF NOT EXISTS remote_calls_owner ON remote_calls(owner,at)')
            # A call that was running when the Terminal stopped never ended.
            db.execute("UPDATE remote_calls SET outcome='stopped' WHERE outcome='running'")

    def begin(self, owner, app, name, tool) -> int:
        """Written before the tool runs, so a call is on record even if the Terminal stops during it; a call that
        can't be written down doesn't run."""
        self.prune(owner)
        with self.store.connect() as db:
            return db.execute('INSERT INTO remote_calls(owner,at,app,app_name,tool,window,outcome,seconds) '
                              "VALUES(?,?,?,?,?,'','running',0)",
                              (owner, self.clock(), app, str(name)[:80], str(tool)[:64])).lastrowid

    def finish(self, entry, outcome, window=''):
        with self.store.connect() as db:
            db.execute('UPDATE remote_calls SET outcome=?,window=?,seconds=MAX(0,?-at) WHERE id=?',
                       (outcome, str(window or '')[:120], self.clock(), entry))

    def prune(self, owner):
        now = self.clock()
        if now - self.pruned < 600:
            return
        with self.store.connect() as db:
            db.execute('DELETE FROM remote_calls WHERE at<?', (now - KEEP_SECONDS,))
            db.execute('DELETE FROM remote_calls WHERE owner=? AND id NOT IN '
                       '(SELECT id FROM remote_calls WHERE owner=? ORDER BY id DESC LIMIT ?)', (owner, owner, MAX_CALLS))
        self.pruned = now

    def any(self, owner) -> bool:
        with self.store.connect() as db:
            return db.execute('SELECT 1 FROM remote_calls WHERE owner=? AND at>=? LIMIT 1',
                              (owner, self.clock() - KEEP_SECONDS)).fetchone() is not None

    def listed(self, owner, limit=SHOWN_CALLS):
        with self.store.connect() as db:
            since = self.clock() - KEEP_SECONDS
            total = db.execute('SELECT COUNT(*) FROM remote_calls WHERE owner=? AND at>=?', (owner, since)).fetchone()[0]
            rows = db.execute('SELECT at,app_name,tool,window,outcome FROM remote_calls WHERE owner=? AND at>=? '
                              'ORDER BY id DESC LIMIT ?', (owner, since, limit)).fetchall()
        return {'calls': [{'at': r['at'], 'app': r['app_name'], 'tool': r['tool'], 'window': r['window'],
                           'outcome': r['outcome']} for r in rows], 'total': total}


class RemoteUse:
    """Remote use of one Plaza connection of this Terminal: each account's switch, link, address, apps and log.

    `make_link(account, app)` builds an account's link; `session(account)` is the account's own session on this
    installation and `proof()` the installation's proof, both as `terminal_connection.py` keeps them; `approved(account)`
    whether the account may use this Terminal. A person's own acts (Allow, Revoke, Replace) go to Plaza with the session
    of the window they were made in.
    """

    def __init__(self, *, store, client, plaza_url, installation, approved, session, proof, make_link, label,
                 clock=time.time):
        self.store, self.client, self.plaza_url = store, client, str(plaza_url).rstrip('/')
        self.installation, self.approved, self.session, self.proof = installation, approved, session, proof
        self.make_link, self.label, self.clock = make_link, label, clock
        self.links: Dict[str, RemoteLink] = {}
        self.tasks: Dict[str, asyncio.Task] = {}
        self.problems: Dict[str, str] = {}
        self.asked: Dict[str, tuple] = {}
        self.asking: Dict[str, asyncio.Task] = {}
        self.locks: Dict[str, asyncio.Lock] = {}
        self.log = CallLog(store, clock=clock)
        self.app = None      # the MCP app remote calls reach (mcp_access.install sets it)
        self.running = False

    # --- the account's record --------------------------------------------------------------------------------------
    def record(self, account) -> Dict[str, Any]:
        try:
            value = self.store.get(str(account), KIND, RECORD)
        except HTTPException as exc:
            if exc.status_code != 404:
                raise
            return {}
        return {k: v for k, v in value.items() if k not in ('id', 'revision', 'updatedAt', 'updated')}

    def save(self, account, **changes):
        record = {**self.record(account), **changes}
        self.store.put(str(account), KIND, RECORD, record)
        return record

    def on(self, account) -> bool:
        return self.record(account).get('on') is True

    def unavailable(self, account) -> Optional[str]:
        """Why this account can't turn remote use on here, or None."""
        if self.proof() is None:
            return NOT_APPROVED
        return None if self.approved(account) else NOT_APPROVED

    # --- what a relayed call must pass here, besides Plaza's token -------------------------------------------------
    def handles(self, account):
        record = self.record(account)
        return {record['handle']} if record.get('on') is True and record.get('handle') else set()

    def check(self, account, claims) -> Optional[str]:
        """Why a call with Plaza's verified token is refused here, or None. Every call, so the switch and a Revoke
        take effect at once, whatever Plaza has heard."""
        if claims.get('account') != account or claims.get('installation') != self.installation:
            return "This address isn't this account's."
        record = self.record(account)
        if record.get('on') is not True:
            return 'Remote use of this Terminal is off.'
        if claims.get('app') in (record.get('revoked') or {}):
            return 'The person no longer allows this app.'
        return None if self.approved(account) else NOT_APPROVED

    def served(self, account):
        """The app this account's link attaches: the MCP tools, behind `remote_only`."""
        async def tools(scope, receive, send):
            await self.app(self, scope, receive, send)
        return remote_access.remote_only(tools, keys=lambda: (self.links[account].keys if account in self.links else {}),
                                         handles=lambda: self.handles(account), check=lambda claims: self.check(account, claims))

    # --- the links' life ---------------------------------------------------------------------------------------------
    async def start(self, accounts):
        self.running = True
        for account in dict.fromkeys(str(a) for a in accounts if a):
            if self.on(account):
                await self.connect(account)

    async def stop(self):
        self.running = False
        for account in list(self.links):
            await self.disconnect(account, forget=False)

    def registrations(self):
        """The links Plaza's address check asks about (prompits.core.address_proof)."""
        return list(self.links.values())

    async def connect(self, account):
        if account in self.links or not self.running:
            return
        link = self.make_link(account, self.served(account))
        if link.pipeline is None:  # PROMPITS_PIPELINE=off
            self.problems[account] = NOT_HERE
            return
        self.links[account] = link
        await link.start()
        self.tasks[account] = asyncio.create_task(self.keep_address(account, link))

    async def disconnect(self, account, *, forget):
        link, task = self.links.pop(account, None), self.tasks.pop(account, None)
        self.problems.pop(account, None)
        self.asked.pop(account, None)
        if task is not None:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
        if link is None:
            return
        if forget:  # switched off: Plaza no longer lists it, and the next one registers anew
            await link.forget()
            with contextlib.suppress(OSError):
                link.credentials.path.unlink()
        else:
            await link.stop()

    async def keep_address(self, account, link):
        """Ask Plaza for the account's address once its link is registered, and again when the link has a new id. The
        same address is answered for as long as the person doesn't replace it."""
        failures, told = 0, None
        while True:
            if not link.registered:
                if self.session(account):
                    self.problems.pop(account, None)
                else:  # its sign-in on this Terminal ended: the link waits for the next one
                    self.problems[account] = NOT_SIGNED_IN
                await asyncio.sleep(0.5)
                continue
            if told == link.agent_id:
                await asyncio.sleep(5)
                continue
            try:
                await self.ask_address(account, link, (self.session(account) or {}).get('access_token') or '')
                told, failures = link.agent_id, 0
                self.problems.pop(account, None)
            except (HTTPException, httpx.HTTPError, ValueError) as exc:
                self.problems[account] = str(getattr(exc, 'detail', '') or 'Plaza is not answering. Trying again.')[:300]
                await asyncio.sleep(RETRY_SECONDS[min(failures, len(RETRY_SECONDS) - 1)])
                failures += 1

    async def ask_address(self, account, link, token, *, replace=False):
        body = await self.plaza('handle', token, {'label': self.label(account), 'replace': replace},
                                {'X-Agent-Token': link.plaza_token or ''})
        handle, address = body.get('handle'), body.get('address')
        if not isinstance(handle, str) or not remote_access.HANDLE.fullmatch(handle) or not isinstance(address, str) \
                or not address.endswith('/mcp/t/' + handle):
            raise ValueError('Plaza gave no address.')
        self.save(account, handle=handle, address=address, agent=link.agent_id, **({'apps': {}, 'revoked': {}} if replace else {}))

    async def plaza(self, path, token, body=None, headers=None):
        """One call to Plaza's front door for `token`'s account, with this installation's proof."""
        proof = self.proof()
        if proof is None:
            raise HTTPException(409, NOT_APPROVED)
        if not token:
            raise HTTPException(401, NOT_SIGNED_IN)
        response = await self.client.post(self.plaza_url + '/api/remote-mcp/' + path, json={**(body or {}), 'terminalProof': proof},
                                          headers={'Authorization': 'Bearer ' + token, **(headers or {})}, timeout=15)
        try:
            value = response.json()
        except ValueError:
            value = {}
        value = value if isinstance(value, dict) else {}
        if not response.is_success:
            detail = value.get('detail')
            if response.status_code in (404, 405) and path in ('handle', 'apps', 'requests'):
                detail = NOT_OFFERED  # a Plaza from before the front door
            raise HTTPException(response.status_code, detail if isinstance(detail, str) and detail else
                                'Plaza could not do that now. Try again in a moment.')
        return value

    # --- what the person does in Settings → AI apps --------------------------------------------------------------------
    def lock(self, account):
        return self.locks.setdefault(account, asyncio.Lock())

    async def switch(self, account, on: bool):
        async with self.lock(account):
            if not on:
                # Saved first: from here every relayed call is refused, even while the link is still closing.
                self.save(account, on=False)
                await self.disconnect(account, forget=True)
                return
            reason = self.unavailable(account)
            if reason:
                raise HTTPException(409, reason)
            self.save(account, on=True)
            await self.connect(account)

    async def replace(self, account, token):
        """A new address; the old one stops and every app allowed on it must be allowed again."""
        async with self.lock(account):
            link = self.links.get(account)
            if link is None or not link.registered:
                raise HTTPException(409, 'The address can be replaced once this Terminal is connected.')
            await self.ask_address(account, link, token, replace=True)
            self.asked.pop(account, None)

    def state(self, account):
        """What the panel shows: the switch, the address, and whether calls reach this Terminal now."""
        record, link = self.record(account), self.links.get(account)
        on = record.get('on') is True
        reason = None if on else self.unavailable(account)
        # Plaza relays to the agent it gave the address for: a link registered anew is told to it first.
        connected = bool(on and link is not None and link.attached and record.get('handle')
                         and record.get('agent') == link.agent_id)
        return {'available': reason is None, 'on': on, 'connected': connected,
                **({'used': True} if self.log.any(account) else {}),
                **({'reason': reason} if reason else {}),
                **({'address': record['address']} if on and record.get('address') else {}),
                **({'problem': self.problems[account]} if on and not connected and self.problems.get(account) else {})}

    # --- apps -------------------------------------------------------------------------------------------------------------
    def keep_names(self, account, rows):
        names = {row['id']: str(row.get('client_name') or '')[:80] for row in rows
                 if isinstance(row, dict) and APP.fullmatch(str(row.get('id') or ''))}
        record = self.record(account)
        if names and {**(record.get('apps') or {}), **names} != (record.get('apps') or {}):
            self.save(account, apps={**(record.get('apps') or {}), **names})

    def app_name(self, account, app) -> str:
        return (self.record(account).get('apps') or {}).get(app) or 'An AI app'

    async def named(self, account, app) -> str:
        """The app's name as it signed in, asked from Plaza once when this Terminal doesn't have it yet."""
        if app not in (self.record(account).get('apps') or {}):
            with contextlib.suppress(HTTPException, httpx.HTTPError):
                await self.apps(account, (self.session(account) or {}).get('access_token') or '')
        return self.app_name(account, app)

    async def apps(self, account, token):
        """The apps this account allowed from outside, as Plaza keeps them, without those revoked here."""
        for app, told in list((self.record(account).get('revoked') or {}).items()):
            if not told:  # a Revoke Plaza couldn't be told: tell it now
                with contextlib.suppress(HTTPException, httpx.HTTPError):
                    await self.tell_revoked(account, token, app)
        value = await self.plaza('apps', token)
        rows = [row for row in value.get('apps') or [] if isinstance(row, dict) and APP.fullmatch(str(row.get('id') or ''))]
        self.keep_names(account, rows)
        revoked = self.record(account).get('revoked') or {}
        return [{'id': row['id'], 'clientName': str(row.get('client_name') or 'An AI app')[:80],
                 'redirect': str(row.get('redirect') or '')[:200], 'created': row.get('created'), 'lastUsed': row.get('last_used')}
                for row in rows if row['id'] not in revoked]

    async def tell_revoked(self, account, token, app):
        try:
            await self.plaza('apps/' + app + '/revoke', token)
        except HTTPException as exc:
            if exc.status_code != 404:  # 404: Plaza has no such app any more
                raise
        now = self.clock()
        revoked = {k: v for k, v in (self.record(account).get('revoked') or {}).items() if not v or now - v < REVOKED_SECONDS}
        self.save(account, revoked={**revoked, app: now})

    async def revoke(self, account, token, app) -> bool:
        """Refuse the app here at once, then tell Plaza; False when Plaza will be told later."""
        if not APP.fullmatch(app):
            raise HTTPException(404, 'No such AI app for this account.')
        self.save(account, revoked={**(self.record(account).get('revoked') or {}), app: 0})
        try:
            await self.tell_revoked(account, token, app)
        except (HTTPException, httpx.HTTPError):
            return False
        return True

    # --- sign-in requests waiting for an Allow ------------------------------------------------------------------------------
    async def requests(self, account, token) -> List[dict]:
        """Plaza's sign-in requests for this account's address: nothing is asked while remote use is off."""
        link = self.links.get(account)
        if link is None or not self.handles(account):
            return []
        kept = self.asked.get(account)
        if kept and time.monotonic() - kept[0] < REQUESTS_SECONDS:
            return kept[1]
        task = self.asking.get(account)
        if task is None or task.done():  # one question for all of the account's windows
            task = self.asking[account] = asyncio.create_task(self._ask_requests(account, token))
        return await asyncio.shield(task)

    async def _ask_requests(self, account, token):
        try:
            value = await self.plaza('requests', token)
            rows = [{'id': row['id'], 'clientName': str(row.get('client_name') or 'An AI app')[:80],
                     'redirect': str(row.get('redirect') or '')[:200], 'created': row.get('created'), 'remote': True}
                    for row in value.get('requests') or [] if isinstance(row, dict) and ASK.fullmatch(str(row.get('id') or ''))]
        except (HTTPException, httpx.HTTPError):
            rows = []  # asked again in a few seconds; the app's own page keeps waiting meanwhile
        self.asked[account] = (time.monotonic(), rows)
        return rows

    async def answer(self, account, token, ask, allow: bool):
        value = await self.plaza('requests/' + ask + '/answer', token, {'allow': allow})
        self.asked.pop(account, None)
        if isinstance(value.get('app'), dict):
            self.keep_names(account, [value['app']])
        return value

    # --- a deleted account -------------------------------------------------------------------------------------------------------
    async def drop(self, account):
        """The account was deleted (account_deletion.py): end its link; its record and log go with its data."""
        await self.disconnect(str(account), forget=True)
        self.locks.pop(str(account), None)


# --- what a remote call may run in a Phema ------------------------------------------------------------------------------

def declared_read(reference) -> bool:
    """Whether a Phema's reference is a read by its own contract: kept content, a canonical data read, or an operation
    that declares none of an action's effects."""
    from .source_choice import choosable
    if reference.get('kind') in ('asset', 'phemar-snapshot') or choosable(reference):
        return True
    effects = (reference.get('extensions') or {}).get('phemacast:operation-effects')
    return isinstance(effects, dict) and set(effects) == set(EFFECTS) and all(value is False for value in effects.values())


async def refused_reference(network, user, reference) -> Optional[str]:
    """Why a remote AI app may not run this reference, or None (R2: no trading from outside, paper included).

    The Terminal knows no agent's operations, so their owners say which trade: a published pulse's `effects` lists
    `trading`. One that says nothing isn't run from outside."""
    if declared_read(reference):
        return None
    target = reference.get('target') if isinstance(reference.get('target'), dict) else {}
    record = None
    if reference.get('kind') == 'pulse' and target.get('agentId') and target.get('pulse'):
        token = user.get('token', '')
        with contextlib.suppress(Exception):  # an owner that can't be asked hasn't said
            rows = await network.directory(token, id=[target['agentId']], view='pulse', pulse=target['pulse'])
            row = next((r for r in rows if isinstance(r, dict) and r.get('id') == target['agentId']), None)
            record = await network.published_pulse(row, target['pulse'], token) if row else None
    effects = record.get('effects') if isinstance(record, dict) else None
    if not isinstance(effects, list):
        return NO_OPERATION
    return NO_TRADING if TRADING in effects else None


# --- this Terminal's own ---------------------------------------------------------------------------------------------------

def link_card(name, installation, identity, computer):
    """What Plaza lists for an account's link: whose computer it is on, and that it offers no operation of its own."""
    return {'name': name, 'role': 'terminal-link', 'description':
            'Lets the AI apps its owner allowed reach this Retis Terminal from outside the computer. It offers nothing else.',
            'meta': {'agent_identity': identity, 'terminal_link': installation, 'computer': {'name': computer}}}


def make_remote_use(*, store, client, plaza_url, address, folder, installation, name, terminal_scope, accounts,
                    client_factory, computer=None) -> RemoteUse:
    """Remote use of this Terminal on one Plaza, with each account's own approval and session on this installation
    (account_access.py). The account that first approved it uses the installation's own."""
    from .account_access import account_scope, account_suffix
    from .terminal_connection import installation_proof
    if computer is None:
        import platform
        computer = (platform.node() or 'Computer').removesuffix('.local')[:80]

    def scope_of(account):
        return account_scope(terminal_scope, account) if accounts.other(account) else terminal_scope

    def session(account):
        binding = store.terminal_login(scope_of(account))
        return store.read_session(binding['session_id']) if binding and binding['owner'] == account else None

    def make_link(account, app):
        suffix, title = account_suffix(account), f'{name} AI apps'
        return RemoteLink(plaza_url, address, folder / suffix / 'identity.json', name=f'{title} {suffix[:8]}',
                          card=lambda: link_card(title, installation, scope_of(account).rsplit('|', 1)[-1], computer),
                          session=lambda: session(account), app=app, client_factory=client_factory)

    def label(account):  # what Plaza's sign-in page calls this Terminal
        return re.sub(r'[\x00-\x1f<>]', '', f'Retis Terminal on {computer}')[:40].strip()

    return RemoteUse(store=store, client=client, plaza_url=plaza_url, installation=installation, approved=accounts.approved,
                     session=session, proof=lambda: installation_proof(store, terminal_scope), make_link=make_link,
                     label=label)


def accounts_of_installation(accounts):
    """Every account that uses this installation: the one that first approved it, then the others."""
    return [a for a in dict.fromkeys([accounts.owner(), *accounts.accounts()]) if a]


def install_remote_routes(app, remote, principal, window_user):
    """The switch, the address, the remote apps and their log, for the window's own account (Settings → AI apps)."""
    async def signed_in(request, act=True):
        user = await principal(request)
        if not window_user(user):
            raise HTTPException(403, 'Open this from a signed-in Terminal window.')
        if act and remote is None:
            raise HTTPException(409, NOT_HERE)
        return user

    @app.get('/api/mcp/remote')
    async def remote_state(request: Request):
        user = await signed_in(request, act=False)
        if remote is None:
            return {'available': False, 'on': False, 'connected': False, 'reason': NOT_HERE}
        return remote.state(user['id'])

    @app.put('/api/mcp/remote')
    async def remote_switch(request: Request):
        user = await signed_in(request)
        body = await request.json()
        if not isinstance(body, dict) or set(body) != {'on'} or type(body['on']) is not bool:
            raise HTTPException(422, 'Choose on or off.')
        await remote.switch(user['id'], body['on'])
        return remote.state(user['id'])

    @app.post('/api/mcp/remote/replace')
    async def remote_replace(request: Request):
        user = await signed_in(request)
        await remote.replace(user['id'], user['token'])
        return remote.state(user['id'])

    @app.get('/api/mcp/remote/apps')
    async def remote_apps(request: Request):
        user = await signed_in(request)
        return {'apps': await remote.apps(user['id'], user['token']) if remote.record(user['id']).get('handle') else []}

    @app.post('/api/mcp/remote/apps/{app_id}/revoke')
    async def remote_revoke(app_id: str, request: Request):
        user = await signed_in(request)
        return {'status': 'revoked', 'plazaTold': await remote.revoke(user['id'], user['token'], app_id)}

    @app.get('/api/mcp/remote/log')
    async def remote_log(request: Request):
        user = await signed_in(request)
        return remote.log.listed(user['id'])
