"""Data Terminal container: workspace, session and protected agent transport."""

# OBSOLETE BUSINESS BRANCHES — remove after their owning-agent cutovers.
# Keep only generic container/transport primitives; do not extend domain branches.
# See BUSINESS_LOGIC_OBSOLETE.json. This marker does not retire live routes.
from __future__ import annotations

import asyncio
import json
import os
import secrets
import time
import math
import re
import hashlib
from datetime import datetime, timezone
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import urlsplit

import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, Response, StreamingResponse
from prompits.core.open_file_limit import open_file_use

from .host_descriptor import feature, plaza_card, portable_host_content, attas_host_content
from .contracts import WEB, identifier, layout_operation, public_descriptor
from .launch_settings import terminal_channel, terminal_docs, terminal_product, terminal_version
from .network import Network
from .store import Store

COOKIE = os.environ.get('ATTAS_SESSION_COOKIE', 'attas_b028_session')
# The Terminal's own release; a host that runs it from an archive without its tag names it.
VERSION = os.environ.get('ATTAS_RELEASE_VERSION') or terminal_version()
# Which line of builds it belongs to (public for the desktop app, dev for a checkout), and the package's product name.
CHANNEL = os.environ.get('ATTAS_RELEASE_CHANNEL') or terminal_channel()
PRODUCT = terminal_product()
DOCS = terminal_docs()  # the public guide's root, for the Help button; None hides it
UI_LANGUAGES = ('en', 'zh-Hant', 'zh-Hans', 'ja', 'es', 'fr')
# A window login is renewed this many seconds before its Plaza access token lapses: longer than a view's longest call
# (the composition channel waits up to 615 s), so no call carries a token that lapses midway.
WINDOW_RENEW_BEFORE = 660


def expired_session(response):
    if response.status_code==401:return True
    if response.status_code!=403:return False
    try:detail=response.json().get('detail','')
    except ValueError:return False
    return isinstance(detail,str) and 'token is expired' in detail.lower()


def create_app(kind='data-terminal', agent_id='data-terminal', port=28400, *, state_dir=None, plaza_url=None, http_client=None, plaza_context=None, allow_plaza_selection=True, web_dir=None, mcp_hub=None):
    web = Path(web_dir or WEB).resolve()
    # The kit and the desktop app always name the folder (ATTAS_TERMINAL_STATE); the older setting name still counts.
    state_dir = Path(state_dir or os.environ.get('ATTAS_TERMINAL_STATE') or os.environ.get('ATTAS_B028_STATE') or str(Path.home() / '.local/state/finmas/terminal/state'))
    plaza_url = plaza_url or os.environ.get('ATTAS_PLAZA_URL') or os.environ.get('ATTAS_B028_PLAZA', 'http://127.0.0.1:28011')
    origin = f'http://127.0.0.1:{port}'
    if kind != 'data-terminal':
        raise ValueError('Data Terminal is a container. Start App Consultant through its independent agent service.')
    cookie = COOKIE+'_'+identifier(agent_id) if kind=='data-terminal' else COOKIE
    terminal_scope = plaza_url+'|'+agent_id
    from .window_sessions import window_context, window_scope, window_cookie, state_key, preferences as window_preferences, browser_digest, browser_proof
    from .window_sessions import plaza_refusal, remember_refusal, recalled_refusal
    def session_id(request):
        if hasattr(request.state,'selected_session_id'):return request.state.selected_session_id
        window=window_context(request)
        sid=request.cookies.get(window_cookie(cookie,window),'') if window else request.cookies.get(cookie) or request.cookies.get(COOKIE, '')
        # A cookie is a login only while the selected window (or this Terminal) still holds it,
        # presented by the browser it was issued to (#7): a signed-out window, or a cookie that reached another
        # loopback service, is no login.
        return sid if store.browser_login(window_scope(terminal_scope,window),sid,browser_digest(request)) else ''
    # The Terminal's own name, as Plaza lists it and its sign-in requests name it (Alvin, 2026-12-02: "1 Name"; it was
    # "Data Terminal"). Plaza keys a registration by its agent id, so a Terminal registered under the old name keeps
    # its identity and grants when it registers again under this one.
    name = 'Retis Terminal'
    if kind=='data-terminal' and agent_id!='data-terminal':
        # The id as is, so Plaza's request label matches the Agent identity it shows beside it.
        name='Retis Terminal '+agent_id
    definition = public_descriptor(kind, name, origin, agent_id)
    store = Store(state_dir)
    from .remembered_login import RememberedLogin, LIFETIME as LOGIN_LIFETIME
    remembered_login = RememberedLogin(store, terminal_scope, cookie)
    from .local_access import LocalAccess, launcher_app, message as local_access_message
    LOCAL_ACCESS_MESSAGE, LAUNCHER_APP = local_access_message(), launcher_app()
    local_access = LocalAccess(store, terminal_scope, cookie, COOKIE, port)
    # A Terminal served at a site's own address (the hosted Terminal, behind its gateway) is everyone's: no visitor
    # chooses its installation's language, though the gateway reaches it on 127.0.0.1 (A2).
    hosted = urlsplit(os.environ.get('ATTAS_PUBLIC_ORIGIN', '')).hostname not in (None, '', '127.0.0.1', 'localhost', '::1')
    extra_pulses = [{'name':'pulse_catalog','pulse_name':'pulse_catalog','description':'Authorized Plaza publication metadata.','cost':0,'input_schema':{'type':'object'}}]

    for pulse in extra_pulses:
        pulse['pulse_address'] = 'plaza://pulse/' + pulse['pulse_name']
        pulse['output_schema'] = {'type': 'object'}

    def descriptor_value():
        value = feature(definition)
        value['supported_pulses'].extend(extra_pulses)
        # The gateway authenticates these surfaces using its HttpOnly Plaza
        # session. No browser token delegation to the provider is needed.
        value['permissions']['authentication'] = {
            'scheme': 'plaza-session',
            'required_surfaces': [surface['id'] for surface in value['ui']['surfaces']],
            'raw_credentials': False,
        }
        return value

    def card(url, scope=None, identity=None):
        # An account's own registration (account_access.py) names its own scope and agent identity.
        value = plaza_card(definition, url)
        from .ownership import registration_owner
        owner = registration_owner(kind, store, scope or terminal_scope, state_dir)
        value.update(owner)
        value.setdefault('meta', {}).update(owner)
        value['version'] = VERSION
        value.setdefault('meta', {}).setdefault('supported_pulses', []).extend(extra_pulses)
        value['meta']['phemar_capabilities'] = [{**value['meta']['phemar_capabilities'][0], **descriptor_value()}]
        value['meta']['phemar_feature_descriptor'] = descriptor_value()
        value.setdefault('practices', []).extend([{'id':p,'name':p,'cost':0,'path':'/use_practice/'+p} for p in ('get_pulse_data','quote_pulse_data')])
        from phemacast.core.data_requests import KINDS
        value.setdefault('meta', {})['data_terminal'] = {'version': VERSION, 'channel': CHANNEL, 'kind': kind, 'id': identity or agent_id, 'ui': '/',
                                                         'dataRequests': list(KINDS)}  # what this Terminal answers in a processor's data request
        if identity:
            value['meta']['agent_identity'] = identity
        # Which computer this Terminal runs on, so lists can group a person's agents by computer (its name only).
        import platform
        value['meta']['computer'] = {'name': (platform.node() or 'Computer').removesuffix('.local')[:80]}
        return value

    from .ownership import OwnerAwarePlazaClient
    registration = OwnerAwarePlazaClient(plaza_url, origin, state_dir / 'agents' / agent_id / 'identity.json', agent_name=name, card_factory=card)
    from .local_transport import create_http_client
    client = http_client or create_http_client(plaza_url=plaza_url)
    registration.telemetry.observe_client(client)
    # Plaza shows this Terminal by its session name; its registered name and identity do not change.
    from .display_name import DisplayName, label as display_label
    from .ownership import registration_owner
    registration.display_name = DisplayName(
        lambda: display_label(store, registration_owner(kind, store, terminal_scope, state_dir).get('owner_user_id')))
    from .public_transport import load_connection
    public_connection = plaza_context.get('connection') if plaza_context is not None else load_connection()
    if public_connection and kind == 'data-terminal':
        registration._client_factory = lambda: create_http_client(plaza_url=plaza_url,base_url=plaza_url)
        def active_session():
            binding = store.terminal_login(terminal_scope)
            return store.read_session(binding['session_id']) if binding else None
        registration.user_session = active_session
        registration.session_owner = lambda: (store.terminal_login(terminal_scope) or {}).get('owner','')
    network = Network(plaza_url, registration, client)
    if plaza_context is not None:
        registration._client_factory = plaza_context['registration_client']
        network.consultant_archive_origin = None
        if public_connection:
            network.local_source_origins = ()
    accounts = None
    if public_connection and kind == 'data-terminal':
        # Each account that signs a window in approves this Terminal for itself and calls through its own registration.
        from .account_access import AccountAccess, account_suffix
        from .terminal_connection import TerminalEnrollment, installation_proof
        def account_registration(account, scope):
            identity = scope.rsplit('|', 1)[-1]
            value = OwnerAwarePlazaClient(plaza_url, origin, state_dir / 'agents' / agent_id / 'accounts' / account_suffix(account) / 'identity.json',
                                          agent_name=name, card_factory=lambda url: card(url, scope, identity))
            value._client_factory = registration._client_factory
            value.display_name = DisplayName(lambda: display_label(store, account))
            def account_session():
                binding = store.terminal_login(scope)
                return store.read_session(binding['session_id']) if binding else None
            value.user_session = account_session
            value.session_owner = lambda: (store.terminal_login(scope) or {}).get('owner', '')
            return value
        accounts = AccountAccess(store, terminal_scope,
            lambda scope, value, account: TerminalEnrollment(store, client, value, scope, public_connection, expected_owner=account, terminal=agent_id,
                                                             terminal_proof=lambda: installation_proof(store, terminal_scope)),
            account_registration)
        network.accounts = accounts
    plaza_selection = None
    remote_use = None
    if accounts is not None:
        # AI apps outside this computer, for each account that turns it on (remote_link.py); off until then.
        from .remote_link import accounts_of_installation, make_remote_use
        remote_use = make_remote_use(store=store, client=client, plaza_url=plaza_url, address=origin,
                                     folder=state_dir / 'agents' / agent_id / 'remote', installation=agent_id, name=name,
                                     terminal_scope=terminal_scope, accounts=accounts,
                                     client_factory=registration._client_factory)
    local_only = plaza_context is None and os.environ.get('ATTAS_LOCAL_ONLY') == '1' and kind == 'data-terminal'
    discover_local = os.environ.get('PHEMACAST_LOCAL_DISCOVERY') == '1' and kind == 'data-terminal'
    local_token = secrets.token_urlsafe(32)
    local_owner = 'local-installation:' + agent_id
    local_service = manager_link = None
    network.local_only = local_only
    network.pairings = None
    if discover_local or local_only:
        from phemacast.network.client import LocalClients
        discovery = None
        if os.environ.get('PHEMACAST_LAN_MANAGERS') == '1':
            # Other computers' Retis MAS Manager on this network: this device pairs with them and uses what each owner
            # shares with it (paired_computers.py). The iPhone app finds them itself and names the file it writes.
            # The person names this device when it pairs (paired.device_name); the system's name is never used.
            from phemacast.network.discovery import Discovery
            from phemacast.network.paired import PairedDiscovery, Pairings
            from .paired_computers import device_details, pairing_records
            listed = os.environ.get('PHEMACAST_LAN_MANAGERS_FILE') or None
            # It tells the computer its model, system and this Terminal's version as it asks (device_details).
            # The phone app's push token (PHEMACAST_PUSH_TOKEN_FILE): a grant for it from this Terminal's Plaza, asked
            # with a signed-in window's session, goes with it to each paired computer (paired.py, Pushes).
            async def push_grant(token, environment, access_token):
                response = await client.post(plaza_url + '/api/device-push/grant', json={'token': token, 'environment': environment},
                                             headers={'Authorization': 'Bearer ' + access_token})
                return response.json() if response.is_success else None
            # The same sign-in also hands the token and that grant to the site's Retis Notify, as the signed-in person,
            # when the person turned on "Also from Retis's servers" (release 0.3.5, the second Terminal change; Alvin,
            # 2026-12-26: "Approve the change"); Notify's refusal is told once in this Terminal's notices.
            from .browser.notify_wait import hand_phone, phone_refused
            async def notify_phone(parameters, access_token):
                return await hand_phone(network, parameters, access_token)
            network.pairings = Pairings(*pairing_records(store), details=lambda: device_details(VERSION), managers_file=listed,
                                        browse=not listed, push_file=os.environ.get('PHEMACAST_PUSH_TOKEN_FILE') or None,
                                        grant=push_grant, notify=notify_phone,
                                        refused=lambda account, said: phone_refused(store, account, said))
            # A computer that approves this device, is forgotten, comes back or goes away changes the agents this
            # window can use: the next directory read lists them as they are now, not 15 seconds late (Alvin,
            # 2026-12-03: "it should refresh once the device paired local computer").
            network.pairings.on_change = lambda: setattr(network, 'expiry', 0)
            discovery = PairedDiscovery(Discovery(), network.pairings)
        # Then what other computers' Managers share through Plaza with the account a request acts for (relay.py).
        from phemacast.network.discovery import Discovery
        from phemacast.network.relay import RelayDiscovery
        # This Terminal's own Retis MAS Manager (binding.py, Alvin, 2026-12-13: "it should be bound to the terminal"):
        # the folder its launcher names (RETIS_MAS_MANAGER_STATE), else `mas-manager` in this Terminal's own folder. It
        # sees only that MAS Manager on this computer and the programs it runs, and signs its notes with its key.
        from phemacast.network.binding import ManagerBinding
        binding = ManagerBinding.from_env(state_dir / 'mas-manager')
        network.local_clients = LocalClients(RelayDiscovery(discovery or Discovery(), network.relay_rows_now), binding)
        if public_connection and accounts:
            # Its owner's sign-in links that MAS Manager to the same Plaza (Alvin, 2026-12-23: "Link at sign-in").
            from .manager_link import ManagerLink
            manager_link = ManagerLink(binding.folder, public_connection['publicOrigin'])
    catalog_snapshots = {}
    from attas.data_terminal_phemar.browser.engine import BrowserEngine
    execution_engine = BrowserEngine(store, network)
    from .browser.processes import BrowserProcesses
    engine = BrowserProcesses(store, network) if kind=='data-terminal' else execution_engine
    if kind=='data-terminal':
        # Plaza's current trust decision approves a Phema whose links all reach agents it trusts
        # for the viewer, in every Terminal; other links still use the stored Phema approval.
        from .native_trust import NativeTrust
        engine.native_trust = engine.broker.native_trust = NativeTrust(network, store)
        # A Phema call reads its window login's current token at each use (browser/broker.py).
        engine.broker.terminal_scope = terminal_scope
    scheduled_runs = None  # set once principal exists; Data Terminal only

    @asynccontextmanager
    async def lifespan(app):
        if not local_only:await registration.start()
        if accounts:await accounts.start()
        if network.local_clients:await network.local_clients.start()
        if local_service:await local_service.start()
        reaper = asyncio.create_task(engine.reap())
        runner = asyncio.create_task(scheduled_runs.loop()) if scheduled_runs else None
        enrollment = getattr(app.state, 'enrollment', None)
        enrollment_task = asyncio.create_task(enrollment.watch()) if enrollment else None
        # Windows that never save again still shed history their rules no longer keep.
        from .workspace_history import prune_all
        from .recently_closed import prune_all as prune_closed
        history_trim = asyncio.create_task(asyncio.to_thread(prune_all, store))
        # So do the Phemas closed there more than 7 days ago (Recently closed).
        closed_trim = asyncio.create_task(asyncio.to_thread(prune_closed, store))
        # Accounts deleted on Plaza's own page or another device: asked at start, at each sign-in and hourly.
        deleted = getattr(app.state, 'deleted_accounts', None)
        deleted_check = asyncio.create_task(deleted.run()) if deleted else None
        yield
        if deleted_check:
            deleted_check.cancel()
            await asyncio.gather(deleted_check, return_exceptions=True)
        for task in (history_trim, closed_trim):
            if not task.done():task.cancel()
        await asyncio.gather(history_trim, closed_trim, return_exceptions=True)
        if plaza_selection:await plaza_selection.close()
        if enrollment_task:
            enrollment_task.cancel()
            await asyncio.gather(enrollment_task, return_exceptions=True)
        reaper.cancel()
        await asyncio.gather(reaper, return_exceptions=True)
        if runner:
            runner.cancel()
            await asyncio.gather(runner, return_exceptions=True)
        await engine.close_all()
        await execution_engine.close_all()
        if accounts:await accounts.stop()
        await registration.stop()
        if local_service:await local_service.close()
        if network.local_clients:await network.local_clients.close()
        await client.aclose()

    app = FastAPI(title=name, version=VERSION, lifespan=lifespan)
    from prompits.core.call_grants import refuse_malformed_hosts
    refuse_malformed_hosts(app)  # the checks below read the host and path from the Host header
    registration.telemetry.install(app)
    # Plaza's check that each registration this Terminal hosts answers at its address: its own and each signed-in
    # account's. Without it Plaza kept them unverified and asked again every minute (local-plaza-slowness notes).
    from prompits.core.address_proof import mount as answer_address_checks
    answer_address_checks(app, lambda: [r.address_holder() for r in (registration, *(accounts.registrations.values() if accounts else ()),
                                                                 *(remote_use.registrations() if remote_use else ()))])
    app.state.store, app.state.network, app.state.engine = store, network, engine
    app.state.registration = registration
    app.state.http_client = client
    app.state.plaza_agent_id = agent_id
    from types import SimpleNamespace
    from prompits.core.call_grants import install_agent_call_grants
    async def grant_request(method,path,**kwargs):
        kwargs.pop('retries',None)
        return await client.request(method,plaza_url+path,**kwargs)


    session_checks = {}  # access-token digest -> (expiry, successful Plaza session check, when Plaza answered it)
    session_asking = {}  # (access-token digest, event loop) -> the Plaza session check in flight, shared by its requests
    session_refused = {}  # access-token digest -> (until, limit): the site gateway refused its check; ask again after
    signed_out_at = {}  # window scope -> when someone last signed it out here (Sign out, or the window deleted)
    async def sign_out_refused(request, window, reason):
        """Plaza refused this window's session: close what the window runs, end its sign-in here, and keep the
        reason, so the signed-out window says why."""
        scope, sid = window_scope(terminal_scope, window), session_id(request)
        binding = store.terminal_login(scope)
        if binding and binding['session_id'] == sid:
            await engine.close_window(binding['owner'], window)
            store.release_terminal(scope, binding['owner'])
        with store.connect() as db:
            shared = bool(db.execute('SELECT 1 FROM terminal_logins WHERE session_id=? AND expires>?', (sid, time.time())).fetchone())
        if sid and not shared:
            store.end_session(sid)
        remember_refusal(store, scope, reason)

    async def principal(request, required=True):
        window=window_context(request)
        scoped=getattr(request.state,'scoped_call',None)
        if scoped:
            profile=scoped.get('user') or {}
            if not profile.get('id'):raise HTTPException(403,'This operation requires a scoped user grant.')
            authenticated={'id':profile['id'],'name':profile.get('display_name') or profile['id'],
                'token':request.headers.get('authorization','').removeprefix('Bearer '),'authentication':'scoped-call'}
            return authenticated

        if local_only:
            # Without Plaza, being this computer's Terminal user is the only identity there is.
            if not local_access.allowed(request):
                if required:raise HTTPException(403, LOCAL_ACCESS_MESSAGE)
                return None
            if not store.list(local_owner, 'workspace-state'):
                from .workspace_state import save
                try:await save(store, local_owner, {'revision':0,'document':{'version':2,'activeWorkspaceId':'local','settings':{},'workspaces':[{'id':'local','name':'Local desk','browsers':[],'activeIndex':0,'focus':False}]}})
                except HTTPException as exc:
                    if exc.status_code != 409:raise
            network.remember_account(local_token, local_owner)
            return {"id": local_owner, "name": "Local device", "token": local_token, "authentication": "local-device", **({'terminalWindow':window} if window else {})}
        terminal_hint=request.headers.get('x-terminal-origin')
        # Native images, media and EventSource cannot attach fetch headers.
        # These query selectors contain no credentials and still require the
        # selected Terminal's valid HttpOnly cookie (or explicit host delegation).
        event_hint=request.query_params.get('terminalOrigin')
        if terminal_hint and event_hint and terminal_hint!=event_hint:
            raise HTTPException(403,'Conflicting Terminal session context.')
        terminal_hint=terminal_hint or event_hint
        # One login for the whole request: the session this browser's live binding holds now,
        # checked again once Plaza has answered.
        sid, began = session_id(request), time.monotonic()
        probe = getattr(request.state,'remembered_login_probe',False)
        session = store.read_session(sid)
        token = (session or {}).get('access_token') or (request.headers.get('authorization', '').removeprefix('Bearer ') if not window else None) or (request.cookies.get('attas_plaza_access_token') if not window and request.cookies.get(cookie)!='signed-out' else None)
        if not token:
            if required:
                # A window Plaza signed out says why.
                raise HTTPException(401, (window and recalled_refusal(store, window_scope(terminal_scope, window)))
                                    or 'Sign in to Plaza to execute data requests or save agent layouts.')
            return None
        try:
            # A successful Plaza session check is reused for 30 seconds per access token;
            # a Plaza sign-out or revocation reaches this Terminal within that time.
            digest = hashlib.sha256(token.encode()).hexdigest()
            checked = session_checks.get(digest)
            # A window login's access token lasts at most an hour. Renew it shortly before it lapses, as the
            # installation login does (terminal_connection.RENEW_BEFORE), so a call that starts now never carries
            # a token that lapses midway; a view's call may take up to WINDOW_RENEW_BEFORE (walk of 2026-11-18:
            # the Strategy Monitor showed "Source authentication expired" after about 40 minutes).
            ends = (session or {}).get('expires_at')
            lapsing = bool(session and session.get('refresh_token')) and isinstance(ends, (int, float)) and ends - time.time() < WINDOW_RENEW_BEFORE
            # A token never outlasts its sign-in. One that already lasts to the sign-in's own end can't be made longer, so
            # renewing it early would only be done again on every request until then (2026-12-29: 527 renewals in 11
            # minutes, once a day, which filled the account's limit at the site). Both ends are whole seconds.
            sign_in_ends = (session or {}).get('plaza_expires_at')
            if lapsing and isinstance(sign_in_ends, (int, float)) and ends >= sign_in_ends - 2:
                lapsing = False
            reused = bool(checked and checked[0] > time.monotonic()) and not lapsing
            if reused:
                response, reported_at = checked[1], checked[2]
            else:
                refused_until = session_refused.get(digest)
                if refused_until and refused_until[0] > time.monotonic():
                    # The site gateway refused this session's check moments ago and said when to ask again. Until then
                    # each request is answered here: asking again would be refused too, and would count against the
                    # account's limit and cost Plaza a check (walk of 2026-12-10: 623 refusals in 5 minutes).
                    from .public_transport import busy_detail
                    wait = max(1, math.ceil(refused_until[0] - time.monotonic()))
                    raise HTTPException(503, busy_detail(refused_until[1], wait), headers={'Retry-After': str(wait)})
                reported_at = time.time()
                # Requests that arrive together (a page opening its windows) share one Plaza answer for this token.
                key = (digest, asyncio.get_running_loop())
                asking = session_asking.get(key)
                if asking is None:
                    asking = session_asking[key] = asyncio.ensure_future(
                        client.get(plaza_url + '/api/ui_auth/me', headers={'Authorization': f'Bearer {token}'}))
                    def settled(done, key=key):
                        if session_asking.get(key) is done:
                            session_asking.pop(key, None)
                        if not done.cancelled():
                            done.exception()  # read here too, so a check every waiter left is not reported as unread
                    asking.add_done_callback(settled)
                response = await asyncio.shield(asking)
            if (expired_session(response) or lapsing and response.is_success) and session and session.get('refresh_token'):
                holder = secrets.token_hex(16)
                for attempt in range(30):
                    latest = store.read_session(sid)
                    if not latest:
                        break
                    if latest.get('access_token') != token:
                        token = latest['access_token']
                        response = await client.get(plaza_url+'/api/ui_auth/me',headers={'Authorization':'Bearer '+token})
                        break
                    if store.claim_refresh(sid,holder):
                        try:
                            refreshed = await client.post(plaza_url+'/api/ui_auth/refresh',json={'refresh_token':latest['refresh_token']})
                            if refreshed.is_success:
                                updated=refreshed.json().get('session') or refreshed.json()
                                token=updated.get('access_token') or token
                                latest.update(updated)
                                with store.connect() as db:
                                    db.execute('UPDATE sessions SET payload=? WHERE id=?',(store.encrypt(latest),sid))
                                response=await client.get(plaza_url+'/api/ui_auth/me',headers={'Authorization':'Bearer '+token})
                        finally:
                            store.release_refresh(sid,holder)
                        break
                    await asyncio.sleep(.25)
            enrollment = getattr(app.state, 'enrollment', None)
            if (response.status_code == 401 and sid and enrollment
                    and (store.terminal_login(terminal_scope) or {}).get('session_id') == sid):
                # This request uses this Terminal's saved login (Sign in shares it with windows). Plaza ends its session
                # a day after it was last claimed, so after a long sleep, or once windows renewed it for a day, its
                # refresh token is refused: claim it again with the saved proof, as the enrollment watcher would,
                # instead of signing the window out. A revoked or blocked approval still ends it.
                try:
                    await enrollment.status(connect=True)
                except (HTTPException, httpx.HTTPError):
                    pass
                latest = store.read_session(sid)
                if latest and latest.get('access_token') and latest['access_token'] != token:
                    token = latest['access_token']
                    response = await client.get(plaza_url+'/api/ui_auth/me',headers={'Authorization':'Bearer '+token})
            if response.status_code >= 500:
                raise HTTPException(502, 'Plaza authentication is temporarily unavailable.')
            from .public_transport import site_refusal
            busy = site_refusal(response)
            if busy:
                # The site gateway refused the check at one of its limits: the session is not expired, the site is busy.
                if len(session_refused) >= 1024:
                    session_refused.clear()
                session_refused[digest] = (time.monotonic() + busy['retryAfter'], busy['limit'])
                raise HTTPException(503, busy['detail'], headers={'Retry-After': str(busy['retryAfter'])})
            if not response.is_success:
                # Plaza refused a session it knows, with its own reason (the Plaza owner blocked the account or this
                # Terminal, or ended its approval): the window signs out and keeps that reason.
                refused = plaza_refusal(response)
                if refused and window and session:
                    await sign_out_refused(request, window, refused)
                if required:
                    raise HTTPException(401, refused or 'Plaza session expired. Sign in again.')
                return None
            body = response.json()
            user = body.get('user') or body.get('profile') or body.get('session', {}).get('user') or {}
            id = user.get('id') or user.get('user_id')
            if not id:
                raise HTTPException(401, 'Plaza did not return an authenticated identity.')
            if not reused:
                if len(session_checks) >= 1024:
                    session_checks.clear()
                session_checks[hashlib.sha256(token.encode()).hexdigest()] = (time.monotonic() + 30, response, reported_at)
                session_refused.pop(digest, None)
            if getattr(request.state,'expected_session_owner',str(id)) != str(id):
                if required:raise HTTPException(401,'Cached Plaza identity changed. Sign in again.')
                return None
            if sid and not probe:
                # The window may have signed out (or signed in again) while Plaza was asked. Its login is still this
                # browser's binding to this session, for this account, or the request is signed out; nothing is bound
                # again here.
                scope = window_scope(terminal_scope,window)
                login = store.browser_login(scope,sid,browser_digest(request))
                if not login or login['owner'] != str(id):
                    # The page says "It was signed out in another tab." for the first reason only (window-signed-out.js):
                    # a sign-in can also end by itself, such as at its last day.
                    if required:raise HTTPException(401,'This window signed out. Sign in again.' if signed_out_at.get(scope,-1)>=began
                                                    else 'Plaza session expired. Sign in again.')
                    return None
            if kind=='data-terminal':
                try:
                    if public_connection and window and required and not store.installation_owner(terminal_scope):
                        raise HTTPException(403, 'Request Plaza trust for this Terminal installation before retrieving data.')
                    if public_connection and not window and store.installation_owner(terminal_scope) != str(id):
                        raise HTTPException(403, 'Connect using the approved owner of this Terminal copy.')
                    if accounts and window:
                        # Another account calls agents through its own approved registration. Until it has approved this
                        # Terminal itself, its own settings and workspaces still load (its window offers Request access),
                        # and every agent or data call is refused with the reason (account_access.NotApproved).
                        accounts.bind(str(id))
                        # A Terminal or account the Plaza owner blocked gets no further access.
                        blocked = accounts.blocked(str(id)) if required else None
                        if blocked:raise HTTPException(403, blocked)
                        # An account without approval (a session from before, a restart) asks for it now, as itself.
                        if not accounts.approved(str(id)):
                            from .local_access import own_origin
                            accounts.ensure_soon(str(id), token, own_origin(request))
                    if window and getattr(network, 'pairings', None) is not None:
                        network.pairings.signed_in(str(id), token)  # the phone's push grant, when it needs one
                    scope=window_scope(terminal_scope,window)
                    # A read creates or extends no window login (#9): sign-in routes bind them. Only a hosted gateway's
                    # delegated token, which has no Terminal session, is kept as this Terminal's login.
                    if not probe and not sid and (request.headers.get('authorization') or request.cookies.get('attas_plaza_access_token')):
                        store.bind_hosted_terminal(scope,str(id),token)
                except HTTPException:
                    if not required:return None
                    raise
                if public_connection:
                    try:preference=store.get(str(id),'network','preferences')
                    except HTTPException:preference={}
                    if getattr(client,'public_network',None):client.public_network.prefer_local=preference.get('preferLocal',True)
            # What a program on this computer is told of the window that asks it: this account, by the name the
            # Terminal shows, and whether it owns this Terminal (Office LLM phase 5; phemacast/network/terminal_key.py).
            known = network.local_caller(token)
            if known and known['id'] == str(id):owner = known['owner']  # this token's answer: no second decrypt
            else:
                try:owner = kind=='data-terminal' and store.installation_owner(terminal_scope) == str(id)
                except HTTPException:owner = False
            network.remember_account(token, str(id), name=user.get('display_name') or user.get('email') or str(id), owner=owner)
            # The account's available points as Plaza reported them in this session check; the answer carries them to
            # the window's top bar (X-Plaza-Points in boundary below). The Terminal keeps and prices nothing.
            if type(user.get('credit_points')) is int:
                request.state.plaza_points = (user['credit_points'], reported_at, not reused)
            # How many requests to use this account's agents wait (Plaza's agent_access.py), for the Settings notice.
            if type(body.get('access_requests_waiting')) is int:
                request.state.access_requests_waiting = body['access_requests_waiting']
            # How many devices wait for this account to allow them on its agents through Plaza's relay (Devices on
            # Plaza). A Plaza without the relay sends no count, and Settings then shows no Devices on Plaza.
            if type(body.get('pipeline_devices_waiting')) is int:
                request.state.pipeline_devices_waiting = body['pipeline_devices_waiting']
            # The account's Plaza username beside its name: Plaza fills the display name with the
            # username until the account's own name arrives, so a window showed one and then the other.
            authenticated = {'id': str(id), 'name': user.get('display_name') or user.get('email') or str(id), 'token': token, **({'email': str(user['email'])} if user.get('email') else {}), **({'username': str(user['username'])} if isinstance(user.get('username'), str) and user.get('username') else {}), **({'terminalWindow':window} if window else {})}
            return authenticated
        except httpx.RequestError:
            raise HTTPException(502, 'Plaza authentication is temporarily unavailable.')

    app.state.principal = principal
    app.state.local_access = local_access
    local_access.install(app)
    if kind=='data-terminal':
        # Views may ask this Terminal to repeat one declared reference on a timer, as their user.
        from .scheduled_runs import ScheduledRuns
        scheduled_runs = app.state.scheduled_runs = ScheduledRuns(store, engine, principal, terminal_scope)
        # AI apps on this computer that control a window, approved there with one click (mcp_access.py).
        from . import mcp_access
        # The main app serves /mcp (an AI app sends no window header, so its calls never reach a Plaza connection's
        # sub-app). Each Plaza connection's sub-app adds its part: its windows allow AI apps and run their tools there.
        if allow_plaza_selection and mcp_access.enabled(kind=kind, public_connection=public_connection,
                                                        discover_local=discover_local, local_only=local_only):
            app.state.mcp_access = mcp_access.install(app, port=port, state_dir=state_dir, store=store, engine=engine,
                                                      network=network, scheduled_runs=scheduled_runs,
                                                      principal=principal, terminal_scope=terminal_scope,
                                                      remote=remote_use,
                                                      remote_accounts=lambda: accounts_of_installation(accounts))
        elif mcp_hub is not None:
            mcp_access.install(app, port=port, state_dir=state_dir, store=store, engine=engine, network=network,
                               scheduled_runs=scheduled_runs, principal=principal, terminal_scope=terminal_scope,
                               hub=mcp_hub, plaza=plaza_url or '', remote=remote_use,
                               remote_accounts=lambda: accounts_of_installation(accounts))
    if kind=='data-terminal' and os.environ.get('ATTAS_AGENT_VIEW_CONFIGURATION'):
        from phemacast.agent_view.container import mount_container
        from .local_resources import not_answering, unlisted
        mount_container(app,principal=principal,network=network,config_path=os.environ['ATTAS_AGENT_VIEW_CONFIGURATION'],
            state_dir=state_dir,window_context=window_context,missing_local=lambda publisher:not_answering(network,publisher),
            unlisted=unlisted)
    if kind == "data-terminal" and os.environ.get("ATTAS_NATIVE_OPERATION_FORMS") == "1":
        # Native operation forms resolve owner contracts through Plaza: a Terminal without Plaza has none to open.
        if not local_only:
            from .native_forms import mount_native_forms
            app.state.native_forms = mount_native_forms(principal, engine, network, store)
        from .native_workspaces import mount_native_workspaces
        mount_native_workspaces(app,principal,network)
    if not local_only:
        from .session_handoff import install_session_handoff
        if kind == 'data-terminal': install_session_handoff(app, principal, store, terminal_scope, cookie, COOKIE)
        from .window_auth import install_window_auth
        install_window_auth(app, principal, store, terminal_scope, cookie, client, plaza_url, public_connection, auth_origin=(plaza_context or {}).get('origin'), remembered_login=remembered_login, account_access=accounts)
        # Settings → Plaza account → Delete account…, and the Plaza's privacy policy, terms and support links.
        from .account_deletion import install_account_deletion
        install_account_deletion(app, principal=principal, store=store, client=client, plaza_url=plaza_url,
                                 terminal_scope=terminal_scope, window_context=window_context, accounts=accounts, remote=remote_use,
                                 # This Terminal's registrations live now, its own first: any one asks Plaza.
                                 tokens=lambda: [r._token for r in (registration, *(accounts.registrations.values() if accounts else ()))
                                                 if getattr(r, 'registered', False)])
    if kind == 'data-terminal':
        # The notification centre's inbox (notices.py) and the first-open intros an account has seen (view_intros.py).
        from .notices import install_notice_routes
        from .view_intros import install_view_intro_routes
        install_notice_routes(app, principal, store, network)
        install_view_intro_routes(app, principal, store)
    if network.local_clients:
        from .local_resources import install_local_routes
        install_local_routes(app, network, principal, name, store)
        if network.pairings is not None:
            from .paired_computers import install_paired_routes
            install_paired_routes(app, network, principal)
    if public_connection and kind == 'data-terminal':
        from .terminal_connection import install_connection_routes
        install_connection_routes(app,store,client,registration,terminal_scope,cookie,public_connection,principal, accounts=accounts, registry_path=(plaza_context.get('registry') or str(state_dir.parent/'trusted-plazas.json')) if plaza_context is not None else None)

    @app.post('/api/plaza-registration/forget')
    async def forget_registration(request: Request):
        """This Terminal is being removed: stop heartbeating and leave its Plaza's directory. Local only."""
        from .plaza_selection import require_local
        require_local(request, port, 'Remove this Terminal from the local Terminal.')
        # Only the launcher that started it (`terminal.py down --forget`), holding this launch's secret, may end
        # its registration; reaching the loopback port is not enough, and neither is the access cookie a signed-in
        # browser is given again after a restart.
        if not local_access.launcher(request):
            raise HTTPException(403, 'Only this Terminal\'s launcher can remove it from Plaza.')
        forgotten = await registration.forget()
        if accounts:await accounts.forget()
        return {'forgotten': forgotten}


    def access_for(user):
        if local_only:return {'canConfigure': True, 'ownerId': local_owner, 'isOwner': True}
        if kind=='data-terminal' and user and user.get('terminalWindow'):
            return {'canConfigure':True,'ownerConfigured':True}
        from .ownership import configuration_access
        return {**configuration_access(kind, store, terminal_scope, state_dir, user),
}

    async def configuration_owner(request):
        user = await principal(request)
        if not access_for(user)['canConfigure']:
            raise HTTPException(403, 'Only this agent’s owner can change its configuration or layouts.')
        return user
    if kind == 'data-terminal':
        engine.refresh_user = principal
        from .source_keys import mount_source_keys
        mount_source_keys(app, principal, configuration_owner, store, network)

    @app.middleware('http')
    async def boundary(request, call_next):
        if (public_connection or discover_local or local_only) and (request.url.hostname not in ('127.0.0.1','localhost','::1') or request.url.port != port):
            return JSONResponse({'detail':'Invalid local Terminal host.'},status_code=403)
        # Browsers keep cookies per host name, so a page opened at localhost goes to the printed 127.0.0.1 address,
        # where this browser's window logins and local access live. API calls are never redirected.
        printed = urlsplit(os.environ.get('ATTAS_PUBLIC_ORIGIN', ''))
        if (request.method in ('GET', 'HEAD') and (request.url.path == '/' or request.url.path.endswith('.html'))
                and printed.hostname in ('127.0.0.1','localhost','::1') and printed.port == port
                and request.url.hostname in ('127.0.0.1','localhost','::1') and request.url.hostname != printed.hostname):
            return RedirectResponse(printed.scheme+'://'+printed.netloc+request.url.path+('?'+request.url.query if request.url.query else ''), status_code=307)
        if request.method not in ('GET', 'HEAD', 'OPTIONS'):
            request_origin = request.headers.get('origin')
            allowed_origins = {str(request.base_url).rstrip('/')}
            public_origin = os.environ.get('ATTAS_PUBLIC_ORIGIN', '').rstrip('/')
            if public_origin:
                allowed_origins.add(public_origin)
            if request_origin and request_origin not in allowed_origins:
                return JSONResponse({'detail': 'Cross-origin mutation rejected.'}, status_code=403)
            raw_body = await request.body()
            if len(raw_body) > (5_000_000 if request.url.path.startswith('/api/workspace-state') else 1_000_000):
                return JSONResponse({'detail': 'Request too large.'}, status_code=413)
            if raw_body and 'application/json' in request.headers.get('content-type', ''):
                try:
                    if not isinstance(json.loads(raw_body), dict):
                        raise ValueError('Expected an object')
                except (ValueError, TypeError):
                    return JSONResponse({'detail': 'Request body must be a JSON object.'}, status_code=422)
        if local_access.enabled and local_access.gated(request.url.path) and not local_access.allowed(request):
            return JSONResponse({'detail': LOCAL_ACCESS_MESSAGE, 'localAccess': 'required'}, status_code=403)
        try:
            response = await call_next(request)
        except httpx.HTTPStatusError as exc:
            # The site gateway refusing at one of its limits is not an agent being down: the window says the site is busy.
            from .public_transport import site_refusal
            busy = site_refusal(exc.response)
            if busy:
                return JSONResponse({'detail': busy['detail']}, status_code=503, headers={'Retry-After': str(busy['retryAfter'])})
            return JSONResponse({'detail': 'Registered upstream is unavailable.'}, status_code=502)
        except httpx.HTTPError:
            return JSONResponse({'detail': 'Registered upstream is unavailable.'}, status_code=502)
        except (ValueError, TypeError):
            return JSONResponse({'detail': 'Invalid request value.'}, status_code=422)
        response.headers['Cache-Control'] = 'no-store' if request.url.path.startswith('/api') else 'no-cache'
        # The signed-in account's available Plaza points, as Plaza reported them for this request's session check
        # (principal), and when: the window's top bar shows them without asking Plaza again.
        reported = getattr(request.state, 'plaza_points', None)
        if reported:
            response.headers['X-Plaza-Points'] = str(reported[0])
            response.headers['X-Plaza-Points-At'] = f'{reported[1]:.3f}'
        waiting = getattr(request.state, 'access_requests_waiting', None)
        if waiting is not None:
            response.headers['X-Plaza-Requests'] = str(waiting)
        devices_waiting = getattr(request.state, 'pipeline_devices_waiting', None)
        if devices_waiting is not None:
            response.headers['X-Plaza-Devices'] = str(devices_waiting)
        response.headers['X-Content-Type-Options'] = 'nosniff'
        response.headers['Referrer-Policy'] = 'same-origin'
        # Delegated sign-in frames are restricted to the configured Plaza.
        auth_origin=urlsplit(os.environ.get('ATTAS_PLAZA_AUTH_ORIGIN') or plaza_url)
        auth_origin=auth_origin.scheme+'://'+auth_origin.netloc
        # 'wasm-unsafe-eval': a call's background and noise effects run WebAssembly from the host release's own files
        # (phemacast/agent_view/candidate/call-effects.mjs); the page loads no script from anywhere else.
        response.headers.setdefault('Content-Security-Policy',"default-src 'self'; script-src 'self' 'wasm-unsafe-eval'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob: https:; media-src 'self' blob: https:; connect-src 'self' https: http: wss: ws://127.0.0.1:*; frame-src 'self' https: "+auth_origin+"; font-src 'self' data:; worker-src 'self' blob:; object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'self'")
        response.headers['X-Frame-Options']='SAMEORIGIN'
        # Calls (phemacast/agent_view/candidate/call.mjs): the Terminal's own page may ask for the microphone, camera and
        # screen, after its own consent card; an agent view's confined frame, which has no allow= attribute, never may.
        # connect-src above lets that page reach a view's declared media server (wss://, or ws:// on 127.0.0.1).
        response.headers['Permissions-Policy']='camera=(self), microphone=(self), display-capture=(self), geolocation=(), payment=(), usb=()'
        # Public static JS is code, never account data; opaque extension frames
        # can import installed modules but cannot fetch authenticated APIs.
        if request.url.path.endswith('.js') and not request.url.path.startswith('/api/'):
            response.headers['Access-Control-Allow-Origin']='*'
        if request.url.path.startswith('/api/'):local_access.refresh(request, response)
        return response

    # A new value at each start, so an open tab can tell this process from the one it was opened with (a restart).
    process = secrets.token_hex(8)

    @app.get('/health')
    async def health():
        return {'status': 'ok', 'kind': kind, 'agentId': agent_id, 'version': VERSION, 'channel': CHANNEL, 'plazaRegistered': registration.registered, 'plazaState': registration.state, 'instances': len(engine.instances), 'process': process,
                # `terminal.py doctor` reads the limit here: macOS tells no other program.
                'openFiles': open_file_use()}

    @app.get('/api/phemar/feature')
    async def descriptor():
        return {'status': 'success', 'feature': descriptor_value()}

    @app.get('/api/phemar/phemacast-host-content')
    async def host_content():
        return portable_host_content(definition)

    @app.get('/api/phemar/attas-host-content')
    async def attas_content():
        return attas_host_content(definition)

    @app.get('/api/sub-phemars')
    async def attachments():
        return {'status':'success','contract':'phemacast.sub-phemar-host/v1','sub_phemars':[], 'browserRuntime':'terminal-child-process', 'browserAgents':0}

    @app.post('/api/sub-phemars/validate')
    async def validate_child(request: Request):
        from phemacast.agents.sub_phemar import validate_sub_phemar_descriptor
        await principal(request)
        body = await request.json()
        return validate_sub_phemar_descriptor(body.get('candidate'))

    @app.get('/api/sub-phemars/spec')
    async def host_spec():
        from phemacast.agents.sub_phemar import build_sub_phemar_spec
        return build_sub_phemar_spec()

    async def dispatch_pulse(pulse_name, parameters, request):
        if pulse_name == definition.descriptor_pulse:
            return descriptor_value()
        if pulse_name == definition.portable_content_pulse:
            return portable_host_content(definition)
        if pulse_name == definition.attas_content_pulse:
            return attas_host_content(definition)
        if pulse_name == 'pulse_catalog':
            return await catalog(request)
        if pulse_name == 'accept_sub_phemar':
            from phemacast.agents.sub_phemar import validate_sub_phemar_descriptor
            return {**validate_sub_phemar_descriptor(parameters.get('candidate')), 'attached':False, 'attachmentPolicy':'Deployment manifest'}
        raise HTTPException(404, 'Unsupported agent pulse.')

    @app.post('/api/phemar/pulses/{pulse_name}')
    async def local_pulse(pulse_name: str, request: Request):
        parameters = await request.json()
        if not isinstance(parameters, dict):
            raise HTTPException(422, 'Pulse input must be an object.')
        return await dispatch_pulse(pulse_name,parameters,request)

    @app.post('/use_practice/{practice}')
    async def remote_pulse(practice: str, request: Request):
        if practice not in ('get_pulse_data','quote_pulse_data'):
            raise HTTPException(404)
        message = await request.json()
        content = message.get('content') or {}
        if not isinstance(content, dict):
            raise HTTPException(422, 'Pulse content must be an object.')
        pulse_name, parameters = content.get('pulse_name'), content.get('params', {})
        supported = {p.get('pulse_name') or p.get('id') for p in descriptor_value()['supported_pulses']}
        if pulse_name not in supported or not isinstance(parameters,dict):
            raise HTTPException(422, 'Unsupported pulse or invalid parameters.')
        if practice == 'quote_pulse_data':
            return {'status':'success','result':{'status':'quoted','quote_id':secrets.token_hex(16),'points':0,'cost_points':0,'currency':'plaza_point','agent_id':registration.agent_id,'pulse_name':pulse_name,'valid_until':datetime.fromtimestamp(time.time()+300,timezone.utc).isoformat(),'input_fingerprint':hashlib.sha256(json.dumps(parameters,sort_keys=True).encode()).hexdigest()}}
        scope = dict(request.scope)
        if message.get('caller_user_token'):
            scope['headers'] = [(k,v) for k,v in scope['headers'] if k.lower()!=b'authorization'] + [(b'authorization',('Bearer '+str(message['caller_user_token'])).encode())]
        forwarded = Request(scope)
        forwarded._body = json.dumps(parameters).encode()
        return {'status':'success','result':await dispatch_pulse(pulse_name,parameters,forwarded)}

    async def discover(user):
        try:
            # The App Consultants and Terminals this account trusts: one trusted search of each agent's
            # `data_terminal` section, then those agents by id (Network.data_terminal_agents).
            entries = await network.data_terminal_agents((user or {}).get('token', ''), 'app-consultant', 'data-terminal')
        except httpx.HTTPError:
            entries = []
        consultants = [a for a in entries if a['meta'].get('data_terminal', {}).get('kind') == 'app-consultant']
        terminal_origins = [a['address'] for a in entries if a['meta'].get('data_terminal', {}).get('kind') == 'data-terminal']
        # Every trusted App Consultant at once, each by its Plaza agent id: the id a consultant reports for itself
        # (research-studio by default) is the same for every copy, so it only labels.
        cards = [{'id': a['id'], 'logicalId': a['meta']['data_terminal'].get('id'), 'name': a['meta'].get('phemar_feature_descriptor', {}).get('name') or a['name'],
                  'owner': a.get('_plazaOwnerName'), 'url': a['address'] + '/app-consultant.html', 'plazaId': a['id']} for a in consultants]
        if public_connection:
            from urllib.parse import quote
            for card, agent in zip(cards, consultants):
                card['url'] = public_connection['publicOrigin']+'/phemar-proxy/'+quote(agent['address'],safe='')+'/app-consultant.html'
        return {'consultants':cards, 'terminalOrigins':terminal_origins}

    @app.get('/api/discovery')
    async def discovery(request: Request):
        user = await principal(request, False)
        # An account that has not approved this Terminal calls no agent, discovery included.
        if accounts and user and accounts.other(user['id']) and not accounts.approved(user['id']):
            from .account_access import NOT_APPROVED
            raise HTTPException(403, NOT_APPROVED)
        return await discover(user)

    def installation_language():
        """The language chosen for this installation before anyone signed in, or None."""
        try:return store.get('_installation', 'ui-language', 'terminal').get('uiLanguage')
        except HTTPException:return None

    def remember_language(value):
        """Tell the desktop app the Terminal's language: its tray and update windows speak it too (A3, Alvin's D17
        "Follow Terminal"). The app names the file (ATTAS_UI_LANGUAGE_FILE, in its Terminal folder) and reads it; a
        Terminal the app didn't start, the hosted one included, has no such file and writes nothing."""
        target = os.environ.get('ATTAS_UI_LANGUAGE_FILE')
        if not target or value not in UI_LANGUAGES:
            return
        path = Path(target)
        content = json.dumps({'uiLanguage': value}) + '\n'
        try:
            if path.exists() and path.read_text(encoding='utf-8') == content:
                return
            temporary = path.with_name(path.name + '.tmp')
            temporary.write_text(content, encoding='utf-8', newline='\n')
            temporary.replace(path)
        except OSError:
            pass

    @app.put('/api/installation-language')
    async def set_installation_language(request: Request):
        # Asked once on a new installation, before anyone signs in, so only the Terminal's own page may set it.
        from .plaza_selection import require_local
        require_local(request, port, 'Choose the language from the local Terminal.')
        if 'application/json' not in request.headers.get('content-type', ''):
            raise HTTPException(415, 'Use a JSON request.')
        body = await request.json()
        if not isinstance(body, dict) or set(body) != {'uiLanguage'} or body['uiLanguage'] not in UI_LANGUAGES:
            raise HTTPException(422, 'Unsupported UI language.')
        store.put('_installation', 'ui-language', 'terminal', {'uiLanguage': body['uiLanguage']})
        remember_language(body['uiLanguage'])
        return {'uiLanguage': body['uiLanguage']}

    def unreachable_window(request):
        """While Plaza can't be reached: whether this browser holds this window's sign-in, and that account's language.

        Only the window's own HttpOnly session cookie proves it, and Plaza is not asked. The sign-in itself
        is untouched, so the window continues signed in once Plaza answers."""
        window = window_context(request)
        binding = store.terminal_login(window_scope(terminal_scope, window)) if kind == 'data-terminal' else None
        sid = session_id(request)
        if not binding or not sid or not secrets.compare_digest(binding['session_id'], sid) or not store.read_session(sid):
            return {'windowSignedIn': False, 'uiLanguage': None}
        language = None
        # The window's own settings, else the account's older shared ones, as window_preferences reads them.
        for key in dict.fromkeys(('window.' + window if window else 'preferences', 'preferences')):
            try:
                language = store.get(binding['owner'], 'settings', key).get('uiLanguage')
                break
            except HTTPException as exc:
                if exc.status_code != 404:raise
        return {'windowSignedIn': True, 'uiLanguage': language if language in UI_LANGUAGES else None}

    @app.get('/api/bootstrap')
    async def bootstrap(request: Request):
        try:
            user, unreachable = await principal(request, False), None
        except HTTPException as exc:
            # Plaza can't be reached: the page starts without an account and says so,
            # instead of failing, so a signed-in window can wait for Plaza in its own language.
            if exc.status_code != 502:raise
            user, unreachable = None, unreachable_window(request)
        # An account that has not approved this Terminal yet calls no agent, discovery included (account_access).
        other = bool(accounts and user and accounts.other(user['id']))
        ready = not other or accounts.approved(user['id'])
        if manager_link and user and str(user['id']) == accounts.owner():
            manager_link.soon(store.read_session(session_id(request)))
        directory = {'consultants':[], 'terminalOrigins':[]} if request.query_params.get('discovery') == 'background' or unreachable or not ready else await discover(user)
        consultant_cards, terminal_origins = directory['consultants'], directory['terminalOrigins']
        # A window signed in to another account reports that account's own approval and registration (account_access.py).
        own = (accounts.current(user['id']) if other else None) or registration
        if not user:
            remember_language(installation_language())  # nobody signed in: the installation's language (A2/A3)
        return {'kind': kind, 'agentId': agent_id, 'name': name, 'version': VERSION, 'channel': CHANNEL, 'product': PRODUCT, 'docs': DOCS, 'terminalOrigin': origin if kind=='data-terminal' else os.environ.get('ATTAS_B028_TERMINAL', 'http://127.0.0.1:28400'), 'terminalOrigins':terminal_origins, 'terminalSession':{'singleLogin':kind=='data-terminal','windowScoped':bool(window_context(request)), 'windowId':window_context(request), 'inUse':bool(store.terminal_login(window_scope(terminal_scope,window_context(request)))) if kind=='data-terminal' else False}, 'plaza': {'url': public_connection['publicOrigin'] if public_connection else plaza_url, 'canChangeAddress':kind=='data-terminal' and request.url.hostname in ('127.0.0.1','localhost','::1') and request.url.port==port, 'registered': own.registered, 'state': own.state, 'connectionMode':'local-only' if local_only else 'direct-https' if public_connection else 'configured', 'trusted':not public_connection or (accounts.approved(user['id']) if other else bool(store.installation_owner(terminal_scope))), 'delegatedLogin':bool(public_connection), 'localOnly':local_only, 'localDiscovery':bool(network.local_clients), 'pairedComputers':network.pairings is not None}, 'user': {k: v for k, v in user.items() if k != 'token'} if user else None, 'permissions': access_for(user), 'consultants': consultant_cards, 'installationLanguage': {'value': installation_language(), 'canChoose': kind=='data-terminal' and not hosted and request.url.hostname in ('127.0.0.1','localhost','::1') and request.url.port==port}, 'localAccess': local_access.status(request), 'launcherApp': LAUNCHER_APP, 'plazaUnreachable': unreachable}

    @app.post('/api/auth/signin')
    async def signin(request: Request):
        if local_only:raise HTTPException(405, 'This Terminal works without Plaza; start a Plaza-connected Terminal to sign in.')
        if public_connection:
            raise HTTPException(405, 'Use browser-based Plaza sign-in for this connection.')
        browser = browser_proof(request)
        body = await request.json()
        if set(body) - {'identifier', 'password'} or not all(isinstance(body.get(k), str) and 0 < len(body[k]) <= 500 for k in ('identifier', 'password')):
            raise HTTPException(422, 'Identifier and password are required.')
        remote = await client.post(plaza_url + '/api/ui_auth/signin', json=body)
        result = remote.json()
        if not remote.is_success:
            return JSONResponse({'detail': result.get('detail', 'Plaza sign-in failed.')}, remote.status_code)
        session = result.get('session') or result
        if not session.get('access_token'):
            raise HTTPException(502, 'Plaza did not return a usable session.')
        sid = store.session(session,lifetime=LOGIN_LIFETIME)
        if kind=='data-terminal':
            me=await client.get(plaza_url+'/api/ui_auth/me',headers={'Authorization':'Bearer '+session['access_token']})
            me.raise_for_status()
            owner=(me.json().get('user') or {}).get('id')
            if not owner:
                store.end_session(sid)
                raise HTTPException(401,'Plaza identity unavailable.')
            try:store.bind_terminal(window_scope(terminal_scope,window_context(request)),str(owner),sid)
            except HTTPException:
                store.end_session(sid)
                raise
        response = JSONResponse({'status': 'signed-in'})
        window=window_context(request)
        store.bind_browser(window_scope(terminal_scope,window),sid,browser)
        age=max(1,int((store.terminal_login(window_scope(terminal_scope,window)) or {})['expires']-time.time()))
        response.set_cookie(window_cookie(cookie,window), sid, httponly=True, samesite='strict', max_age=age, secure=request.url.scheme=='https')
        if not window and cookie!=COOKIE:response.set_cookie(COOKIE,sid,httponly=True,samesite='strict',max_age=age,secure=request.url.scheme=='https')
        remembered_login.issue(request,response,str(owner),sid)
        return response

    async def end_sign_in(request, *, deleted_owner=None):
        """Sign this window (or this Terminal) out. After its Plaza account was deleted (`deleted_owner`, from
        account_deletion.py), Plaza has already ended the session: nothing is revoked there, and the window does not
        keep the account's name for its next sign-in."""
        enrollment = getattr(app.state, 'enrollment', None)
        window=window_context(request)
        if enrollment and not window:
            await enrollment.suspend()
        user = None if deleted_owner else await principal(request, False)
        sid=session_id(request)
        session=store.read_session(sid)
        scope=window_scope(terminal_scope,window)
        with store.connect() as db:
            shared=bool(db.execute('SELECT 1 FROM terminal_logins WHERE session_id=? AND terminal!=? AND expires>?',(sid,scope,time.time())).fetchone())
        pairings = getattr(network, 'pairings', None) if window and user else None
        if pairings is not None:
            # A phone that changes hands (release 0.3.5, the third Terminal change; Alvin, 2026-12-26: "Approve the
            # change"): first tell the site's Notify, as the person still signed in, to forget this phone. At most 5 s;
            # a failure doesn't stop the sign-out.
            try:await pairings.push_off(str(user['id']), user['token'])
            except Exception:pass
        if not shared and session and session.get('client_session_id') and user:
            revoked = await client.post(plaza_url+'/api/client-auth/revoke',json={'id':session['client_session_id']},headers={'Authorization':'Bearer '+user['token']})
            revoked.raise_for_status()
        binding=store.terminal_login(scope)
        owner=str(deleted_owner) if deleted_owner else user['id'] if user else binding['owner'] if binding and binding['session_id']==sid else None
        if owner:
            # A deleted account's other windows on this Terminal close too: nothing of it stays open.
            if window and kind=='data-terminal' and not deleted_owner:await engine.close_window(owner,window)
            else:await engine.close_owner(owner)
            signed_out_at[scope]=time.monotonic()
            store.release_terminal(scope,owner)
        if window and user:
            # The signed-out window names this account when it asks to sign in again.
            store.put('_installation','window-last-account',scope,{'account':str(user['id']),'email':user.get('email') or user.get('name') or ''})
        if not shared:store.end_session(sid)
        if public_connection and not window:
            await registration.stop()
            registration._token = None
        response = JSONResponse({'status': 'deleted' if deleted_owner else 'signed-out'})
        remembered_login.forget(request,response,signed_out=True)
        if window:
            store.delete('_installation','window-signin',scope)
            response.delete_cookie(window_cookie(cookie+'_signin',window))
        if kind=='data-terminal':response.set_cookie(window_cookie(cookie,window),'signed-out',httponly=True,samesite='strict',max_age=LOGIN_LIFETIME,secure=request.url.scheme=='https')
        else:response.delete_cookie(window_cookie(cookie,window))
        if not window and cookie!=COOKIE and request.cookies.get(COOKIE)==sid:response.delete_cookie(COOKIE)
        return response
    app.state.end_sign_in = end_sign_in

    @app.post('/api/auth/signout')
    async def signout(request: Request):
        return await end_sign_in(request)

    @app.get('/api/catalog')
    async def catalog(request: Request):
        """Pulses a window asks for: a picker's search (`q`, answered as summaries) or whole records by catalog id
        (`pulse`, comma-separated, at most 50). Never every agent's pulses (AGENTS.md, Plaza directory search): with
        neither, the catalog is empty."""
        user = await principal(request, False)
        scope=hashlib.sha256((user or {}).get('token','').encode()).hexdigest()
        snapshot_id=request.query_params.get('snapshot')
        query=request.query_params.get('q','').strip()
        ids=[item.strip() for item in request.query_params.get('pulse','').split(',') if item.strip()]
        if len(query)>200:raise HTTPException(422,'Keep a pulse search to 200 characters.')
        if len(ids)>50:raise HTTPException(422,'Read at most 50 pulses by id at once.')
        if snapshot_id:
            snapshot=catalog_snapshots.get(snapshot_id)
            if not snapshot or snapshot['scope']!=scope or snapshot['expires']<time.monotonic():
                raise HTTPException(409,'Catalog snapshot expired or belongs to another session. Refresh the catalog.')
            result={**snapshot['result']}
        else:
            asked={**({'query':query} if query else {}),**({'ids':ids} if ids else {})}
            try:result = await network.catalog((user or {}).get('token', ''),**asked)
            except HTTPException as exc:
                # Plaza turns away a window that has not signed in; say so instead of a gateway error.
                if not user and exc.status_code>=500:raise HTTPException(401,'Sign in to load layouts.') from exc
                raise
            except httpx.HTTPError as exc:
                if not user:raise HTTPException(401,'Sign in to load layouts.') from exc
                raise HTTPException(502,'Plaza did not answer the pulse search. Try again.') from exc
            snapshot_id=secrets.token_hex(16)
            for key in list(catalog_snapshots):
                if catalog_snapshots[key]['expires']<time.monotonic():catalog_snapshots.pop(key)
            while len(catalog_snapshots)>=8:catalog_snapshots.pop(next(iter(catalog_snapshots)))
            catalog_snapshots[snapshot_id]={'scope':scope,'expires':time.monotonic()+120,'result':result}
        result['snapshot']=snapshot_id
        offset = max(0, int(request.query_params.get('offset', 0)))
        limit = max(1, min(500, int(request.query_params.get('limit', 500))))
        result['total'] = len(result['pulses'])
        result['pulses'] = result['pulses'][offset:offset + limit]
        return result


    @app.post('/api/layout-updates')
    async def layout_updates(request: Request):
        from .layout_updates import check_layout_updates
        user=await principal(request)
        body=await request.json()
        return await check_layout_updates(network,client,user,body.get('layouts'))





    @app.get('/api/capabilities')
    async def browser_capabilities():
        from .phema_transfer import advertisement
        return advertisement()

    @app.post('/api/phema/validate')
    async def validate_phema(request: Request):
        user=await principal(request)
        from .phema_transfer import accept, advertisement, compatible, negotiation_phema
        from phemacast.core.composition import composition, walk_compositions
        body = await request.json()
        phema, _ = await accept(body, check_capabilities=False)
        advertised=body.get('capabilities') or advertisement()
        checked=compatible(phema,advertised)
        try:
            requirements=[c for _,current in walk_compositions(negotiation_phema(phema)) for c in composition(current).get('capabilities',[])]
            response=await client.post(plaza_url+'/api/capabilities/negotiate',headers={'Authorization':'Bearer '+user['token']},json={'requirements':requirements,'advertisement':advertised},timeout=5)
            if response.is_success:
                registry=response.json()
                evidence={(m['id'],m['version']):m for m in registry.get('matched',[])}
                checked['matched']=[{**m,**evidence.get((m['id'],m['version']),{})} for m in checked.get('matched',[])]
                checked['registry']='available'
            else:checked['registry']='unavailable'
        except httpx.HTTPError:checked['registry']='unavailable'
        return {'valid': True, 'compatibility': checked}

    @app.get('/api/reference-sources')
    async def reference_sources(request: Request):
        user = await principal(request)
        return {'sources': [{'id': a['id'], 'name': a['name'], 'availability': a.get('availability', 'unknown'), 'pulses':[{'name':p.get('name') or p.get('pulse_name'),'description':p.get('description',''),'inputSchema':p.get('input_schema',{})} for p in a.get('meta',{}).get('supported_pulses',[]) if isinstance(p,dict)]} for a in await network.trusted_agents(user['token'],view='pulses')]}

    @app.get('/api/reference-sources/{source}/snapshots')
    async def reference_snapshots(source: str, request: Request):
        user=await principal(request);agent=await network.agent(identifier(source),user['token']);await network.require_trusted(agent, user['token'])
        from .content_references import require_owner
        await require_owner(network,user,agent['id'])
        response=await network.agent_request(agent,user['token'],'GET','/api/phema-snapshots',timeout=20)
        response.raise_for_status()
        return {'snapshots':response.json().get('snapshots',[])}

    @app.get('/api/reference-sources/{source}/snapshots/{snapshot}')
    async def reference_snapshot(source: str, snapshot: str, request: Request):
        user=await principal(request)
        return await network.resolve_reference({'id':'preview','kind':'phemar-snapshot','target':{'agentId':identifier(source),'snapshotId':identifier(snapshot)}},{},user,store)

    @app.get('/api/composition-assets')
    async def composition_assets(request: Request):
        user=await principal(request)
        return {'assets':store.list(user['id'],'composition-asset')}

    from .workspace_previews import install_preview_routes
    install_preview_routes(app, store, principal)
    # Phemas kept in this Terminal (saved from the catalog, or bundled starters), opened without the App Consultant.
    from .phema_library import install_phema_library_routes
    install_phema_library_routes(app, store, principal, network=network)
    # The latest value each group of linked panels holds (link groups, phemacast/core/ports.py).
    from .link_groups import install_link_group_routes
    install_link_group_routes(app, store, principal)
    # Saved page groups and the side rail's Favourites, Recent and My Files (my_files.py).
    from .my_files import install_my_files_routes
    install_my_files_routes(app, store, principal)
    # The agents a viewer may choose for a pulse ($agents in a Phema's controls).
    from .agent_choices import install_agent_choice_routes
    install_agent_choice_routes(app, principal, network)
    # Where else an open view's page is offered: this computer, paired computers, through Plaza (view_places.py).
    from .view_places import install_view_places_routes
    install_view_places_routes(app, principal, network)
    # Universal search: the agents that offer it asked, Plaza's directory narrowed, recent items kept here.
    from .universal_search import install_universal_search_routes
    install_universal_search_routes(app, store, principal, network)
    # Recently closed: the Phemas closed in this window, newest 10 for 7 days, kept here (recently_closed.py).
    from .recently_closed import install_recently_closed_routes
    install_recently_closed_routes(app, store, principal)

    @app.get('/api/workspace-state')
    async def workspace_state(request: Request):
        user = await principal(request)
        from .workspace_state import read, initialize_window
        initialize_window(store, user['id'], state_key(user))
        return read(store, user['id'], state_key(user))

    @app.get('/api/workspace-library')
    async def workspace_library(request: Request):
        user=await principal(request)
        from .workspace_state import project
        key=request.query_params.get('key')
        if key:
            if key!='default' and not re.fullmatch(r'window\.[a-f0-9]{32}',key):raise HTTPException(422,'Invalid saved Terminal identifier.')
            record=store.get(user['id'],'workspace-state',key)
            return {'document':project(record['document'])}
        return {'records':[{'key':r['id'],'updatedAt':r['updatedAt'],
                            'workspaces':[{'id':w['id'],'name':w['name'],'browsers':len(w['browsers'])} for w in r['document']['workspaces']]}
                           for r in store.list(user['id'],'workspace-state')]}

    @app.get('/api/terminal-tabs')
    async def terminal_tabs(request: Request):
        user = await principal(request)
        from .window_sessions import saved_tabs
        return {'tabs':saved_tabs(store, user)}

    @app.post('/api/terminal-tabs/delete')
    async def delete_terminal_tabs(request: Request):
        user = await principal(request)
        from .window_sessions import WINDOW, forget_tabs
        body = await request.json()
        windows = body.get('windows') if isinstance(body, dict) else None
        if not isinstance(windows, list) or not 0 < len(windows) <= 500 or not all(isinstance(w, str) and WINDOW.fullmatch(w) for w in windows):
            raise HTTPException(422, 'Choose saved windows to delete.')
        windows = sorted(set(windows))
        if user.get('terminalWindow') in windows:
            raise HTTPException(409, 'This window cannot delete itself.')
        for window in windows:
            # Sign the window out here first, so nothing it started keeps running or stays signed in.
            if kind == 'data-terminal':
                await engine.close_window(user['id'], window)
            scope = window_scope(terminal_scope, window)
            binding = store.terminal_login(scope)
            if binding and binding['owner'] == user['id']:
                signed_out_at[scope] = time.monotonic()
                store.release_terminal(scope, user['id'])
                with store.connect() as db:
                    shared = db.execute('SELECT 1 FROM terminal_logins WHERE session_id=? AND expires>?', (binding['session_id'], time.time())).fetchone()
                if binding['session_id'] and not shared:
                    store.end_session(binding['session_id'])
            store.delete('_installation', 'window-signin', scope)
        forget_tabs(store, user['id'], windows)
        return {'deleted': windows}

    @app.get('/api/workspace-state/revisions')
    async def workspace_revisions(request: Request):
        user = await principal(request); key = state_key(user)
        from .workspace_history import REVISION, SHOT, summaries
        # Names, page counts and times only: a window's history can hold many large versions.
        pictures = {revision for _, revision, _ in store.revision_times(user['id'], SHOT, key)}
        named = summaries(store, user['id'], key)
        try:current = store.get(user['id'], 'workspace-state', key)
        except HTTPException:current = None
        return {'records':[{'id':record_id,'revision':revision,'updatedAt':stamp,'picture':revision in pictures,**named.get(revision,{})}
                           for record_id, revision, stamp in store.revision_times(user['id'], REVISION, key)],
                'current':{'revision':current['revision'],'updatedAt':current['updatedAt'],'picture':current['revision'] in pictures,
                           **named.get(current['revision'],{})} if current else None}

    def window_browsers(user):
        """The Browser windows open in this user's Terminal window, as the Terminal holds them (mcp_access browsers_of)."""
        belongs = getattr(engine, 'belongs', None)
        return [child for child in list(getattr(engine, 'instances', {}).values()) if belongs(child, user)] if belongs else []

    from .workspace_history import Shown
    history_shown = Shown()  # what each window showed at its last save, for the picture taken just after it

    @app.put('/api/workspace-state/pictures/{revision}')
    async def save_workspace_picture(revision: int, request: Request):
        # A picture of what the window showed at this saved version, taken by the page just after it saved. It records
        # which sources it shows, from the Terminal's own record of the window, so an AI app gets it only when their
        # terms allow (mcp_access.py workspace_history).
        user = await principal(request); key = state_key(user); body = await request.json()
        from .workspace_history import SHOT, picture, shown
        try:current = store.get(user['id'], 'workspace-state', key)['revision']
        except HTTPException:current = None
        if revision != current:
            raise HTTPException(409, 'The workspace has been saved again; take a new picture.')
        image = picture(body.get('image') if isinstance(body, dict) else None)
        sources = history_shown.for_picture(user['id'], key, revision, shown(window_browsers(user)))
        store.put(user['id'], SHOT, f'{key}:{revision}', {'secret': store.encrypt({**image, 'capturedAt': time.time(), 'sources': sources})})
        return {'revision': revision, 'width': image['width'], 'height': image['height']}

    @app.get('/api/workspace-state/pictures/{revision}')
    async def workspace_picture(revision: int, request: Request):
        user = await principal(request)
        from .workspace_history import SHOT
        record = store.get(user['id'], SHOT, f'{state_key(user)}:{revision}')
        value = store.decrypt(record['secret'])
        return JSONResponse({k: value[k] for k in ('image', 'width', 'height', 'capturedAt')}, headers={'Cache-Control': 'private, no-store'})

    @app.post('/api/workspace-state/rollback')
    async def workspace_rollback(request: Request):
        user = await principal(request); body = await request.json()
        if type(body.get('previousRevision')) is not int or type(body.get('revision')) is not int:
            raise HTTPException(422, 'Choose a saved revision and provide the current revision.')
        from .workspace_state import rollback_workspace
        from .workspace_state import project
        result = rollback_workspace(store,user['id'],body['previousRevision'],body['revision'],key=state_key(user))
        return {**result,'document':project(result['document'])}

    @app.put('/api/workspace-state')
    async def save_workspace_state(request: Request):
        user=await principal(request)
        from .workspace_state import save, read
        if request.headers.get('X-Phemacast-Model-Contract') != 'model-requirement/1':
            from phemacast.browser.requirement_documents import map_requirements
            found=[]
            current=read(store,user['id'],state_key(user)).get('document') or {}
            for workspace in current.get('workspaces',[]):
                for browser in workspace.get('browsers',[]):
                    if browser.get('customLayout'):
                        def inspect(req):
                            if req.get('modelRef'):found.append(True)
                            return req
                        map_requirements(browser['customLayout'],inspect)
            if found:raise HTTPException(409,'Refresh this older client before saving model-based workspaces. Your current workspace is preserved.')
        saved=await save(store,user['id'],await request.json(),key=state_key(user))
        # What the window shows now counts for the picture of this version, taken just after (save_workspace_picture).
        from .workspace_history import shown
        history_shown.note(user['id'],state_key(user),saved.get('revision') if isinstance(saved,dict) else None,shown(window_browsers(user)))
        return saved

    @app.post('/api/workspace-state/import')
    async def import_workspace_state(request: Request):
        user=await principal(request)
        from .workspace_state import migrate
        return await migrate(store,user['id'],await request.json(),state_key=state_key(user))

    @app.get('/api/workspace-state/conflicts')
    async def workspace_conflicts(request: Request):
        user=await principal(request)
        from .workspace_state import project
        return {'records':[{**r,'document':project(r['document'])} for r in store.list(user['id'],'workspace-conflict') if r.get('windowKey','default')==state_key(user)]}

    @app.put('/api/composition-assets/{asset}/{version}')
    async def save_composition_asset(asset: str, version: str, request: Request):
        user=await principal(request);body=await request.json()
        from phemacast.core.composition_media import validate_media
        try: value=validate_media(body.get('value'),body.get('kind'))
        except ValueError as exc:raise HTTPException(422,str(exc)) from exc
        return store.put(user['id'],'composition-asset',identifier(asset)+':'+identifier(version),{'kind':body['kind'],'value':value},0)


    local_config_path = os.environ.get('PHEMACAST_LOCAL_RESOURCE_CONFIG')
    @app.get('/api/report-media/{publisher}/{report}/{media}')
    async def report_media(publisher:str,report:str,media:str,request:Request):
        from .report_media import read_media
        from fastapi.responses import Response
        user=await principal(request)
        content,mime=await read_media(network,user,publisher,report,media)
        return Response(content,media_type=mime,headers={'Cache-Control':'private, no-store','X-Content-Type-Options':'nosniff','Content-Security-Policy':"sandbox; default-src 'none'; style-src 'unsafe-inline'; img-src data:; font-src data:; base-uri 'none'"})


    @app.get('/api/settings')
    async def settings(request: Request):
        user = await principal(request)
        shown = {'uiLanguage','displayTimezone','specifiedTimezone','marketAppearance','theme','customTheme','sessionName','displayFormat','phemaChooser','phemaWindows','phemaSources','aiPointsPerDay','workspaceHistory','layoutMode'}
        preferences = {k:v for k,v in window_preferences(store,user).items() if k in shown}
        # An install from before gets the file at its next page load, also one whose language was chosen only for the
        # installation, while signed out, and never saved to the account (A2/A3's install language, Alvin, 2026-12-27).
        remember_language(preferences.get('uiLanguage') or installation_language())
        from .billing import history
        billing = history(store, user['id'])
        # Settings shows the latest few; the whole history opens on request.
        answer = {'preferences': preferences, 'connections': [], 'usage': store.usage(user['id']), 'billing': billing[:10],
                  'billingTotal': len(billing), 'billingToReconcile': sum(1 for row in billing if row['canReconcile'])}
        return answer

    # Who may see, open and change this account's Phemas: Plaza's lists, read and set through the window's session.
    @app.get('/api/phema-permissions')
    async def phema_permissions(request: Request):
        from .phema_permissions import lists
        user = await principal(request)
        return JSONResponse(await lists(network, user), headers={'Cache-Control': 'private, no-store'})

    @app.put('/api/phema-permissions')
    async def save_phema_permissions(request: Request):
        from .phema_permissions import save
        user = await principal(request)
        try:
            value = await request.json()
        except ValueError:
            raise HTTPException(422, 'Send a JSON object.') from None
        return JSONResponse(await save(network, user, value), headers={'Cache-Control': 'private, no-store'})

    # Agents this account may see and use, its agents' See and Use lists and the requests to use an agent (Settings,
    # Connections): Plaza's answers, passed through with the window's session (agent_access_view.py).
    @app.get('/api/agent-access/agents')
    async def agent_access_agents(request: Request):
        from .agent_access_view import agents
        user = await principal(request)
        return JSONResponse(await agents(network, user, show=request.query_params.get('show', 'all'), query=request.query_params.get('q', '')),
                            headers={'Cache-Control': 'private, no-store'})

    @app.get('/api/agent-access/requests')
    async def agent_access_requests(request: Request):
        from .agent_access_view import requests
        user = await principal(request)
        return JSONResponse(await requests(network, user), headers={'Cache-Control': 'private, no-store'})

    @app.get('/api/agent-access/lists')
    async def agent_access_lists(request: Request):
        from .agent_access_view import lists
        user = await principal(request)
        return JSONResponse(await lists(network, user), headers={'Cache-Control': 'private, no-store'})

    async def _agent_access_body(request: Request):
        try:
            value = await request.json()
        except ValueError:
            raise HTTPException(422, 'Send a JSON object.') from None
        if not isinstance(value, dict):
            raise HTTPException(422, 'Send a JSON object.')
        return value

    @app.put('/api/agent-access/agents/{agent_id}/lists')
    async def agent_access_set_lists(agent_id: str, request: Request):
        from .agent_access_view import set_lists
        user = await principal(request)
        return JSONResponse(await set_lists(network, user, agent_id, await _agent_access_body(request)),
                            headers={'Cache-Control': 'private, no-store'})

    @app.post('/api/agent-access/agents/{agent_id}/requests')
    async def agent_access_ask(agent_id: str, request: Request):
        from .agent_access_view import ask
        user = await principal(request)
        return JSONResponse(await ask(network, user, agent_id, await _agent_access_body(request)), headers={'Cache-Control': 'private, no-store'})

    @app.post('/api/agent-access/requests/{request_id}/decide')
    async def agent_access_decide(request_id: str, request: Request):
        from .agent_access_view import decide
        user = await principal(request)
        return JSONResponse(await decide(network, user, request_id, await _agent_access_body(request)),
                            headers={'Cache-Control': 'private, no-store'})

    @app.post('/api/agent-access/requests/{request_id}/withdraw')
    async def agent_access_withdraw(request_id: str, request: Request):
        from .agent_access_view import withdraw
        user = await principal(request)
        return JSONResponse(await withdraw(network, user, request_id), headers={'Cache-Control': 'private, no-store'})

    # Devices on Plaza (Settings, Connections): the devices that use this account's agents through Plaza's relay, as
    # Plaza decides them, passed through with the window's session (relay_devices_view.py). No AI action reaches them.
    @app.get('/api/relay-devices')
    async def relay_devices_agents(request: Request):
        from .relay_devices_view import agents
        user = await principal(request)
        return JSONResponse(await agents(network, user), headers={'Cache-Control': 'private, no-store'})

    @app.get('/api/relay-devices/{agent_id}')
    async def relay_devices_agent(agent_id: str, request: Request):
        from .relay_devices_view import agent
        user = await principal(request)
        return JSONResponse(await agent(network, user, agent_id), headers={'Cache-Control': 'private, no-store'})

    @app.put('/api/relay-devices/{agent_id}')
    async def relay_devices_limit(agent_id: str, request: Request):
        from .relay_devices_view import set_limit
        user = await principal(request)
        return JSONResponse(await set_limit(network, user, agent_id, await _agent_access_body(request)),
                            headers={'Cache-Control': 'private, no-store'})

    @app.put('/api/relay-devices/{agent_id}/devices/{handle}')
    async def relay_devices_decide(agent_id: str, handle: str, request: Request):
        from .relay_devices_view import set_device
        user = await principal(request)
        return JSONResponse(await set_device(network, user, agent_id, handle, await _agent_access_body(request)),
                            headers={'Cache-Control': 'private, no-store'})

    @app.delete('/api/relay-devices/{agent_id}/devices/{handle}')
    async def relay_devices_remove(agent_id: str, handle: str, request: Request):
        from .relay_devices_view import remove
        user = await principal(request)
        return JSONResponse(await remove(network, user, agent_id, handle), headers={'Cache-Control': 'private, no-store'})

    @app.get('/api/agent-trust/overview')
    async def agent_trust_overview(request: Request):
        from .agent_trust_view import trusted
        user = await principal(request)
        return JSONResponse(await trusted(network, user), headers={'Cache-Control': 'private, no-store'})

    @app.get('/api/agent-trust/history')
    async def agent_trust_history(request: Request):
        from .agent_trust_view import history
        user = await principal(request)
        try:
            limit = int(request.query_params.get('limit', '10'))
            before = request.query_params.get('before')
            before = float(before) if before else None
        except ValueError:
            raise HTTPException(422, 'Use a number for limit and before.') from None
        if not 1 <= limit <= 200:
            raise HTTPException(422, 'Use a limit of 1–200.')
        return JSONResponse(await history(network, user, limit=limit, before=before), headers={'Cache-Control': 'private, no-store'})

    @app.get('/api/billing/history')
    async def billing_history(request: Request):
        user = await principal(request)
        from .billing import history
        return {'rows': history(store, user['id'])}

    @app.get('/api/account/transactions')
    async def transactions(request: Request):
        from .transactions import account_transactions
        user = await principal(request)
        result = await account_transactions(network, user)
        return JSONResponse(result, headers={'Cache-Control': 'private, no-store'})

    @app.get('/api/account/balance')
    async def account_balance(request: Request):
        """The window's account's available Plaza points, for the top bar. Plaza keeps the points; this passes on the
        number Plaza reports for the window's own session and prices nothing. It reads Plaza's account profile, the
        same read as a session check, and keeps the answer as the session check: a check Plaza answered for this very
        request is used as it is (a kept one may be from before a charge), and a fresh one saves the next request's check."""
        user = await principal(request)
        if user.get('authentication'):
            raise HTTPException(409, 'This window has no Plaza account.')
        digest = hashlib.sha256(user['token'].encode()).hexdigest()
        checked, reported = session_checks.get(digest), getattr(request.state, 'plaza_points', None)
        if checked and reported and reported[2] and reported[1] == checked[2]:
            response, reported_at = checked[1], checked[2]
        else:
            try:
                response = await client.get(plaza_url + '/api/ui_auth/me', headers={'Authorization': 'Bearer ' + user['token']})
            except httpx.RequestError:
                raise HTTPException(502, 'Plaza is not answering. Try again in a moment.') from None
            if response.status_code in (401, 403):
                raise HTTPException(401, 'Plaza session expired. Sign in again.')
            if not response.is_success:
                raise HTTPException(502, 'Plaza is not answering. Try again in a moment.')
            reported_at = time.time()
        try:
            body = response.json() or {}
        except ValueError:
            body = {}
        profile = body.get('user') or body.get('profile') or body.get('session', {}).get('user') or {}
        if str(profile.get('id') or profile.get('user_id') or '') != user['id']:
            raise HTTPException(502, 'Plaza returned a different account. Its points were not shown.')
        points = profile.get('credit_points')
        if type(points) is not int:
            # A Plaza that keeps no points for the account: the top bar shows none and does not ask again.
            raise HTTPException(409, 'This Plaza does not report the account balance.')
        if checked is None or checked[1] is not response:
            if len(session_checks) >= 1024:
                session_checks.clear()
            session_checks[digest] = (time.monotonic() + 30, response, reported_at)
        request.state.plaza_points = (points, reported_at, True)
        return JSONResponse({'balance': points, 'at': reported_at}, headers={'Cache-Control': 'private, no-store'})

    async def plaza_newsletter(request, method, body=None):
        """This window's Plaza account's newsletter choice: whether it receives the newsletter and in which language.
        Plaza keeps both with the account (2026-11-18); the Terminal asks it with the window's own session and keeps
        nothing. A change goes to /api/ui_auth/newsletter, the one account route Plaza lets a window's session use.
        Each value is None when this Plaza does not keep it."""
        user = await principal(request)
        if user.get('authentication'):raise HTTPException(409, 'Sign in to a Plaza account to change newsletter emails.')
        try:
            response = await client.request(method, plaza_url + ('/api/ui_auth/newsletter' if body else '/api/ui_auth/me'),
                                            headers={'Authorization': 'Bearer ' + user['token']}, json=body)
        except httpx.RequestError:
            raise HTTPException(502, 'Plaza is not answering. Try again in a moment.') from None
        if response.status_code in (401, 403):raise HTTPException(401, 'Plaza session expired. Sign in again.')
        # A Plaza from before newsletter choices has no route to change them.
        if body and response.status_code in (404, 405):raise HTTPException(409, 'This Plaza does not keep newsletter choices yet.')
        if not response.is_success:raise HTTPException(502, 'Plaza could not save the newsletter choice.' if body else 'Plaza could not read the newsletter choice.')
        try:account = (response.json() or {}).get('user') or {}
        except ValueError:account = {}
        value, language = account.get('newsletter'), account.get('newsletter_language')
        return {'newsletter': value if isinstance(value, bool) else None,
                'language': language if isinstance(language, str) and language in ('', *UI_LANGUAGES) else None}

    @app.get('/api/account/newsletter')
    async def newsletter(request: Request):
        return JSONResponse(await plaza_newsletter(request, 'GET'), headers={'Cache-Control': 'private, no-store'})

    @app.put('/api/account/newsletter')
    async def change_newsletter(request: Request):
        """Change the box, the language ('' for no single language), or both."""
        body = await request.json()
        if (not isinstance(body, dict) or not body or not set(body) <= {'newsletter', 'language'}
                or ('newsletter' in body and not isinstance(body['newsletter'], bool))
                or ('language' in body and body['language'] not in ('', *UI_LANGUAGES))):
            raise HTTPException(422, 'Choose whether to receive the newsletter.')
        choice = await plaza_newsletter(request, 'PATCH', body)
        # A Plaza from before newsletter choices may accept the request but keep nothing.
        if choice['newsletter'] is None or ('language' in body and choice['language'] is None):
            raise HTTPException(409, 'This Plaza does not keep newsletter choices yet.')
        return JSONResponse(choice, headers={'Cache-Control': 'private, no-store'})

    @app.post('/api/feedback')
    async def send_feedback(request: Request):
        """Send feedback: the window's Plaza account sends one message to its site's `support` receiver, which that
        Plaza delivers (feedback.py). The Terminal keeps nothing and names no route, provider or mailbox."""
        from .feedback import answer, checked, notification
        if local_only:raise HTTPException(409, 'Connect this Terminal to a Plaza to send feedback.')
        user = await principal(request)
        if user.get('authentication'):raise HTTPException(409, 'Sign in to a Plaza account to send feedback.')
        try:value = checked(await request.json())
        except ValueError as exc:raise HTTPException(422, str(exc)) from None
        try:
            response = await client.post(plaza_url + '/notifications', headers={'Authorization': 'Bearer ' + user['token']},
                                         json=notification(value), timeout=30)
        except httpx.RequestError:
            raise HTTPException(502, 'Plaza is not answering. Try again in a moment.') from None
        try:payload = response.json()
        except ValueError:payload = None
        status, body = answer(response.status_code, payload, reply_to=value['reply_to'] or user.get('email') or '')
        if status != 200:raise HTTPException(status, body['detail'])
        return JSONResponse(body, headers={'Cache-Control': 'private, no-store'})

    @app.post('/api/billing/{id}/reconcile')
    async def reconcile_billing(id: str, request: Request):
        from .billing import reconcile
        user = await principal(request)
        return await reconcile(network,store,user,identifier(id))





    @app.put('/api/settings')
    async def update_settings(request: Request):
        user = await configuration_owner(request)
        body = await request.json()
        allowed = {'uiLanguage','displayTimezone','specifiedTimezone','marketAppearance','theme','customTheme','sessionName','displayFormat','phemaChooser','phemaWindows','phemaSources','aiPointsPerDay','workspaceHistory','layoutMode'}
        if not isinstance(body, dict) or set(body) - allowed:
            raise HTTPException(422, 'Application settings belong to the owning agent workspace.')
        from .market_appearance import validate_market_appearance, validate_display_timezone
        if 'marketAppearance' in body: validate_market_appearance(body['marketAppearance'])
        if 'displayTimezone' in body: validate_display_timezone(body['displayTimezone'])
        if 'specifiedTimezone' in body: validate_display_timezone(body['specifiedTimezone'], allow_modes=False)
        if 'displayFormat' in body:
            from phemacast.core.display_format import validate_display_format
            try:validate_display_format(body['displayFormat'])
            except ValueError as exc:raise HTTPException(422, str(exc)) from None
        if 'uiLanguage' in body and body['uiLanguage'] not in UI_LANGUAGES:
            raise HTTPException(422, 'Unsupported UI language.')
        if body.get('theme','dark') not in ('dark','light','system','attas','fugle','custom'):
            raise HTTPException(422, 'Unsupported theme.')
        from .window_appearance import validate_custom_theme, session_name
        if 'customTheme' in body: validate_custom_theme(body['customTheme'])
        if 'sessionName' in body: body['sessionName'] = session_name(body['sessionName'])
        if 'phemaChooser' in body:
            from .phema_library import chooser_preference
            body['phemaChooser'] = chooser_preference(body['phemaChooser'])
        if 'phemaWindows' in body:
            from .window_appearance import phema_windows
            body['phemaWindows'] = phema_windows(body['phemaWindows'])
        if 'phemaSources' in body:
            # The sources chosen for each Phema, so they come back when it opens again in this window (D8).
            from .window_appearance import phema_sources
            body['phemaSources'] = phema_sources(body['phemaSources'])
        if 'layoutMode' in body:
            # One window, or a Retis Terminal toolbar with each Phema in a window of its own (window-bus.js).
            from .window_appearance import layout_mode
            body['layoutMode'] = layout_mode(body['layoutMode'])
        if 'workspaceHistory' in body:
            # How many ten-minute, daily, weekly and monthly versions this window's workspace history keeps.
            from .workspace_history import validate
            body['workspaceHistory'] = validate(body['workspaceHistory'])
        if 'aiPointsPerDay' in body:
            # The points AI apps that control this window may spend per day (mcp_access.py); 0 means free actions only.
            value = body['aiPointsPerDay']
            if type(value) is not int or not 0 <= value <= 1_000_000:
                raise HTTPException(422, 'Points AI apps may spend per day must be a whole number from 0 to 1,000,000.')
        old = window_preferences(store, user)
        # Retain legacy application settings byte-for-byte until their additive
        # migration; the container cannot interpret or update those fields.
        saved = store.put(user['id'], 'settings', state_key(user) if user.get('terminalWindow') else 'preferences',
            {k:v for k,v in {**old,**body}.items() if k not in ('id','revision','updatedAt')})
        if 'uiLanguage' in body:
            remember_language(body['uiLanguage'])
        if 'layoutMode' in body and user.get('terminalWindow'):
            # A new Terminal window starts in the layout chosen last (Alvin, 2026-12-01: "I open a new window it still
            # single window"): new windows copy the account's defaults once; windows already open keep their own.
            try:
                defaults = store.get(user['id'], 'settings', 'preferences')
            except HTTPException as exc:
                if exc.status_code != 404:
                    raise
                defaults = {'theme': 'dark'}
            store.put(user['id'], 'settings', 'preferences',
                      {**{k: v for k, v in defaults.items() if k not in ('id', 'revision', 'updatedAt')}, 'layoutMode': body['layoutMode']})
        if 'workspaceHistory' in body:
            # New counts apply at once, not only at the next save.
            from .workspace_state import trim_history
            trim_history(store, user['id'], state_key(user))
        return saved





    # OBSOLETE: App Consultant private application-library implementation in Terminal.
    # Owning-agent replacement is required; see BUSINESS_LOGIC_OBSOLETE.md.

    if kind == 'data-terminal':
        # One WebSocket per page carries what the page held open over HTTP, its AI commands and its live rows, so a
        # browser's six connections stay free for reads however many tabs are open (page_socket.py).
        from . import page_socket

        def live_admitted(user):
            """What /api/instances checks before a Phema window's live rows, for the socket's too."""
            if accounts and user.get('terminalWindow') and accounts.other(user['id']) and not accounts.approved(user['id']):
                from .account_access import NOT_APPROVED
                raise HTTPException(403, NOT_APPROVED)
        page_socket.install(app, principal=principal, engine=engine, port=port,
                            loopback=bool(public_connection or discover_local or local_only), admitted=live_admitted)

    @app.api_route('/api/instances{rest:path}', methods=['GET', 'POST', 'PUT', 'DELETE'])
    async def instances(rest: str, request: Request):
        user = await principal(request)
        if kind!='data-terminal':
            raise HTTPException(404,'Browser processes belong to Data Terminal. Open its Browser surface.')
        if accounts and user.get('terminalWindow') and accounts.other(user['id']) and not accounts.approved(user['id']):
            # No Phema opens for an account until it has approved this Terminal; a blocked one never gets here.
            from .account_access import NOT_APPROVED
            raise HTTPException(403, NOT_APPROVED)
        parts = rest.strip('/').split('/')
        if len(parts) >= 2 and parts[1] == 'runs':
            return await scheduled_runs.instance_route(identifier(parts[0]), parts[2:], request, user)
        if len(parts) == 2 and parts[1] == 'kept':
            from .view_kept import instance_route as kept_route
            return await kept_route(engine, store, identifier(parts[0]), request, user)
        if len(parts) == 2 and parts[1] == 'live' and request.method == 'GET':
            from .browser.live import instance_route as live_route
            return await live_route(engine, identifier(parts[0]), request, user)
        return await engine.route(rest, request, user)

    @app.api_route('/api/scheduled-runs{rest:path}', methods=['GET', 'POST'])
    async def scheduled(rest: str, request: Request):
        """This Terminal window's scheduled runs, for its runs list."""
        user = await principal(request)
        if not scheduled_runs:
            raise HTTPException(404, 'Scheduled runs belong to Data Terminal.')
        return await scheduled_runs.account_route([p for p in rest.strip('/').split('/') if p], request, user)

    APP_FILES = {'manifest.json': 'application/manifest+json', 'app-icon-192.png': 'image/png', 'app-icon-512.png': 'image/png'}

    @app.get('/')
    async def root():
        return FileResponse(web / 'index.html')


    @app.get('/renderer-frame')
    async def renderer_frame(request: Request):
        from fastapi.responses import HTMLResponse
        module=request.query_params.get('module','')
        if not re.fullmatch(r'/composition-renderers/[A-Za-z0-9_-]+/[a-f0-9]{64}\.js',module):raise HTTPException(403,'Select an installed renderer.')
        return HTMLResponse('<!doctype html><html><head><meta charset="utf-8"></head><body><main></main><script type="module" src="/renderer-frame.js"></script></body></html>',headers={
            'Content-Security-Policy':"sandbox allow-scripts; default-src 'none'; script-src 'self'; style-src 'unsafe-inline'; img-src data:; connect-src 'none'; frame-src 'none'; object-src 'none'; base-uri 'none'; form-action 'none'; frame-ancestors 'self'",'Referrer-Policy':'no-referrer'})

    @app.get('/api/renderers')
    async def renderer_catalog():
        from phemacast.core.renderer_plugins import public_renderers
        return {'renderers':public_renderers()}

    from .ui_revision import UIRevision
    ui_revision = UIRevision(web)
    manual_refresh_only = os.environ.get('ATTAS_TERMINAL_MANUAL_REFRESH_ONLY') == '1'
    migration_window = os.environ.get('ATTAS_TERMINAL_RELOAD_WINDOW', '')

    @app.get('/api/ui-version')
    async def ui_version(request: Request):
        # Older clients auto-reload when the revision changes. During an
        # explicitly approved installation only the selected window may carry
        # its temporary draft across that one migration. Other views stay live.
        if manual_refresh_only and request.headers.get('x-terminal-manual-refresh') != '1':
            if not migration_window or request.headers.get('x-terminal-window') != migration_window:
                raise HTTPException(409, 'Use manual Phema refresh in this Terminal window.')
        from starlette.concurrency import run_in_threadpool
        return await run_in_threadpool(ui_revision.read)

    @app.get('/composition-renderers/{key}/{filename}')
    async def renderer_module(key: str, filename: str):
        from phemacast.core.renderer_plugins import installed_renderers
        selected=next((r for r in installed_renderers() if r['key']==key and filename==r['sha256']+'.js'),None)
        if not selected:raise HTTPException(404)
        return FileResponse(selected['path'],media_type='text/javascript',headers={'Cache-Control':'public, max-age=31536000, immutable'})

    @app.get('/composition-vendor/{filename:path}')
    async def composition_vendor(filename: str):
        directory=Path(__file__).resolve().parents[2]/'phemacast/web/vendor'
        path=(directory/filename).resolve()
        if not path.is_relative_to(directory.resolve()) or path.suffix not in ('.js', '.wasm') or not path.is_file():raise HTTPException(404)
        return FileResponse(path)

    # phemacast's list-detail kit, for the Terminal's own lists that draw with it (Devices on Plaza): exactly its two
    # files, which ship beside phemacast/agent_view/list_detail.py.
    @app.get('/kit/{filename}')
    async def list_detail_kit(filename: str):
        from phemacast.agent_view import list_detail
        kit = {'list-detail.mjs': (list_detail.SCRIPT, 'text/javascript'), 'list-detail.css': (list_detail.STYLE, 'text/css')}
        if filename not in kit:
            raise HTTPException(404)
        path, media = kit[filename]
        return FileResponse(path, media_type=media, headers={'Cache-Control': 'no-cache'})

    # The Terminal's own fonts, which styles.css reads (web/fonts): the same words look the same on every computer.
    @app.get('/fonts/{filename}')
    async def terminal_font(filename: str):
        path = web / 'fonts' / filename
        if not re.fullmatch(r'[A-Za-z0-9-]+\.woff2', filename) or not path.is_file():
            raise HTTPException(404)
        return FileResponse(path, media_type='font/woff2', headers={'Cache-Control': 'no-cache'})

    @app.get('/{filename}')
    async def asset(filename: str):
        if '/' in filename or '\\' in filename or filename.startswith('.') or filename.endswith('.mjs') or filename.endswith('.test.js'):
            raise HTTPException(404)
        path = web / filename
        # The Terminal as an installable app (manifest.json, its icons): its windows then open without an address bar.
        if filename in APP_FILES and path.is_file():
            return FileResponse(path, media_type=APP_FILES[filename])
        if path.suffix not in ('.html', '.js', '.css') or not path.is_file():
            raise HTTPException(404)
        return FileResponse(path)

    # Verify a scoped call before the Consultant's owner/trusted-account guard;
    # Plaza selection stays outermost so it selects the destination first.
    install_agent_call_grants(SimpleNamespace(app=app,agent_id=lambda:registration.agent_id,plaza_url=plaza_url,
        _plaza_request_async=grant_request,_ensure_token_valid=lambda:{'Authorization':'Bearer '+(registration._token or '')}))
    if kind == 'data-terminal' and allow_plaza_selection:
        from .plaza_selection import PlazaSelection, PlazaSelectionMiddleware
        from functools import partial
        from .trusted_plazas import TrustedPlazas
        trusted = TrustedPlazas(os.environ['ATTAS_TRUSTED_PLAZAS_FILE']) if os.environ.get('ATTAS_TRUSTED_PLAZAS_FILE') else None
        plaza_selection = PlazaSelection(app, store, state_dir, agent_id, port, public_connection['publicOrigin'] if public_connection else plaza_url, principal, partial(create_app, web_dir=web, mcp_hub=getattr(app.state, 'mcp_hub', None)), trusted)
        app.state.plaza_selection = plaza_selection
        plaza_selection.install()
        app.add_middleware(PlazaSelectionMiddleware, manager=plaza_selection)
    return app
