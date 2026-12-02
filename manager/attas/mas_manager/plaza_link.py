"""This computer on a Plaza, through its Retis MAS Manager (Alvin, 2026-12-01: "local services connected to MAS Manager
can be found and used. make it cascading and managed through mas manager", "also group by location or computers").

The owner connects the Manager to a site on its page. The Manager signs in there the way a Terminal does
(`prompits.core.installation_access`: the owner approves this computer in a browser on it, then the site trusts it) and
registers one agent for this computer: its **link**. The link takes no inbound connections; it attaches to the site's
Pipeline node, so a caller reaches it only through Pipeline with a connection grant Plaza signed.

**What it shares.** Nothing until the owner switches a component on for Plaza (decision D2). The link's card names this
computer and the owner's location label (`meta.computer`, decision D3) and lists each component switched on, with what
a Terminal needs to use it as it uses one on its own computer (`meta.mas_manager`). Each shared component declares two
permission groups on the card, `<component>: Read` and `<component>: Write`, each naming one operation
(`<component>:read`, `<component>:write`). They are role-only: the owner's own Terminals use them, and other accounts
only once the owner attaches a role to them on Plaza (decision D1).

**How a call arrives.** Every call is one relay request, `POST /use_practice/local_component`, whose pulse name is the
operation Plaza granted (`<component>:read`) and whose parameters carry the request as the Manager's door takes it
(`{method, path, body}`: `/components/<component>/local/v2/call`, say). The link checks the grant came through Pipeline
and runs that request through the door's own app (`door.py`), marked as relayed: the door applies Plaza's decision
(the component is switched on for Plaza, and the granted level covers what the call does; control and configuration
never come through Plaza) and forwards it to the component on 127.0.0.1 as it does for a paired device. A request a
paired device signed (`X-Retis-Device`, carried in the relay) gets that device's role instead, as on the LAN.

The link keeps its Plaza identity (agent id and key) and the owner's choices in `plaza-link.json` in the Manager's
state (mode 600), and the site's proof beside it, so a restarted Manager reconnects with no approval.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import platform
import re
import socket
import threading
import time
from pathlib import Path
from typing import Optional
from urllib.parse import urlsplit

from phemacast.network.relay import COMPONENT, MANAGER_OPERATION, PULSE, RELAY_PATH as RELAY, operation_name, parse_operation
from .door import RELAY_EXTENSION

LOG = logging.getLogger(__name__)
STATE_FILE = 'plaza-link.json'
ACCESS_FILE = 'plaza-access.json'
REFRESH_SECONDS = 60
MAX_RELAY = 1_100_000
INNER_PATH = re.compile(r'^(/(components/[a-z0-9][a-z0-9-]{0,62}|manager)/local/v2/[A-Za-z0-9._/-]{1,400}|/shared)$')


def groups_for(component: str) -> list[dict]:
    return [{'name': f'{component}: Read', 'description': f'Read {component}: its data, Phemas and views.',
             'operations': [operation_name(component, 'read')]},
            {'name': f'{component}: Write', 'description': f'Change what {component} keeps.',
             'operations': [operation_name(component, 'write')]}]


def computer_name() -> str:
    return (platform.node() or socket.gethostname() or 'Computer').removesuffix('.local')[:80] or 'Computer'


def site_url(value: str) -> str:
    """A site's origin: HTTPS, or HTTP only for this computer's own development sites."""
    text = str(value or '').strip().rstrip('/')
    parts = urlsplit(text)
    host = (parts.hostname or '').lower()
    local = host in ('127.0.0.1', 'localhost') or host.endswith('.localhost')
    if (parts.scheme not in ('https', 'http') or (parts.scheme == 'http' and not local) or not host
            or parts.username or parts.password or parts.query or parts.fragment or parts.path not in ('', '/')):
        raise ValueError('Give the site\'s address, such as https://<site>.')
    return f'{parts.scheme}://{parts.netloc}'


def label(value, what='location') -> str:
    text = str(value or '').strip()
    if len(text) > 40 or any(ord(c) < 32 or 0x200b <= ord(c) <= 0x206f for c in text):
        raise ValueError(f'Give a {what} of at most 40 characters.')
    return text


def _write_private(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    temporary = path.with_suffix('.tmp')
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descriptor, 'w') as stream:
        json.dump(value, stream)
    temporary.replace(path)


class LinkState:
    """The owner's choices and the link's Plaza identity, in the Manager's state folder."""

    def __init__(self, folder):
        self.path = Path(folder) / STATE_FILE
        self.lock = threading.RLock()
        try:
            value = json.loads(self.path.read_text())
        except (OSError, ValueError):
            value = {}
        self.data = value if isinstance(value, dict) else {}
        self.data.setdefault('shared', [])

    def save(self):
        with self.lock:
            _write_private(self.path, self.data)

    def get(self, key, default=None):
        with self.lock:
            return self.data.get(key, default)

    def update(self, **values):
        with self.lock:
            for key, value in values.items():
                if value is None:
                    self.data.pop(key, None)
                else:
                    self.data[key] = value
            self.save()


def make_link_agent(link, access, *, port: int, card_meta):
    """The link: a StandbyAgent that registers this computer with the site and serves only the relay through Pipeline."""
    from prompits.agents.standby import StandbyAgent
    from prompits.core.pipeline_agent import use_pipeline

    class ManagerLink(StandbyAgent):
        def _plaza_post(self, path, **kwargs):
            # A site's gateway registers an outside agent for the signed-in installation that asks.
            token = access.token()
            if path == '/register' and token:
                kwargs['headers'] = {**(kwargs.get('headers') or {}), 'Authorization': 'Bearer ' + token}
            return super()._plaza_post(path, **kwargs)

        def compose_permission_groups(self):
            return [*super().compose_permission_groups(), *link.permission_groups()]

    computer = link.computer()
    # Named for where it runs, as its components are in a Terminal (MAS Manager@AlvinMini1, LLM@AlvinMini1).
    name = f'MAS Manager@{computer}'
    card = {'name': name, 'role': 'manager', 'address': f'http://127.0.0.1:{port}', 'accepts_inbound_from_plaza': False,
            'description': f'Retis MAS Manager on {computer}: the local services its owner shares from this computer.',
            'meta': {}}
    owner_key = getattr(access, 'owner_key', '')
    if owner_key:
        card['plaza_owner_key'] = owner_key
    else:
        # The site trusts this installation (its approved agent-trust request); its gateway checks it at registration.
        card['meta']['agent_identity'] = access.identity
    agent = ManagerLink(name, host='127.0.0.1', port=port, plaza_url=access.plaza, agent_card=card)
    agent.card_meta_hooks = [*(getattr(agent, 'card_meta_hooks', None) or ()), lambda meta, inbound: meta.update(card_meta())]
    kept = link.state.get('identity') or {}
    if kept.get('plaza') == access.plaza and kept.get('agent_id') and kept.get('api_key'):
        # The same agent as before, so the roles the owner attached on Plaza still apply.
        agent.agent_id, agent.api_key = kept['agent_id'], kept['api_key']
        agent.agent_card['agent_id'] = kept['agent_id']
    from starlette.routing import Route
    agent.app.router.routes.insert(0, Route(RELAY, endpoint=Relay(link), methods=['POST']))
    use_pipeline(agent)
    return agent


class Relay:
    """The relay route as a plain ASGI app, so the door's answer (a stream, too) goes back through Pipeline as it comes."""

    def __init__(self, link):
        self.link = link

    async def __call__(self, scope, receive, send):
        from prompits.core.connection_grants import EXTENSION as GRANT
        from prompits.core.pipeline_client import EXTENSION as PIPELINE
        extensions = scope.get('extensions') or {}
        claims = extensions.get(GRANT)
        if scope.get('type') != 'http' or not isinstance(claims, dict) or PIPELINE not in extensions:
            return await _deny(send, 403, 'Only calls through Pipeline with Plaza\'s grant reach this computer\'s services.')
        body = bytearray()
        while True:
            event = await receive()
            if event['type'] == 'http.disconnect':
                return
            body.extend(event.get('body') or b'')
            if len(body) > MAX_RELAY:
                return await _deny(send, 413, 'The request is too large.')
            if not event.get('more_body'):
                break
        try:
            inner = self.link.inner_request(claims, bytes(body))
        except PermissionError as error:
            return await _deny(send, 403, str(error))
        except ValueError as error:
            return await _deny(send, 422, str(error))
        door = self.link.door
        payload = inner['body'].encode('utf-8')
        headers = [(b'host', b'relay'), (b'content-length', str(len(payload)).encode())]
        if inner['method'] == 'POST':
            headers.append((b'content-type', b'application/json'))
        if inner.get('device'):
            headers.append((b'x-retis-device', inner['device'].encode('latin-1')))
        sent = False

        async def inner_receive():
            nonlocal sent
            if not sent:
                sent = True
                return {'type': 'http.request', 'body': payload, 'more_body': False}
            return await receive()

        inner_scope = {'type': 'http', 'asgi': scope.get('asgi', {'version': '3.0'}), 'http_version': '1.1',
                       'method': inner['method'], 'scheme': 'https', 'path': inner['path'],
                       'raw_path': inner['path'].encode(), 'query_string': b'', 'root_path': '', 'headers': headers,
                       'client': ('pipeline', 0), 'server': ('relay', 0),
                       'extensions': {RELAY_EXTENSION: {'claims': claims, 'operation': claims.get('operation'),
                                                        'link': self.link}}}
        await door.app(inner_scope, inner_receive, send)


async def _deny(send, status: int, detail: str):
    body = json.dumps({'detail': detail}).encode()
    await send({'type': 'http.response.start', 'status': status,
                'headers': [(b'content-type', b'application/json'), (b'content-length', str(len(body)).encode()),
                            (b'cache-control', b'no-store')]})
    await send({'type': 'http.response.body', 'body': body})


class PlazaLink:
    def __init__(self, agent, door, folder, *, heartbeat: Optional[float] = None, clock=time.time):
        self.agent, self.door = agent, door
        self.heartbeat = heartbeat  # tests: a faster heartbeat, so Plaza's Pipeline offer comes at once
        self.folder = Path(folder)
        self.state = LinkState(self.folder)
        self.clock = clock
        self.access = None
        self.link_agent = None
        self.server = None
        self.serving: Optional[asyncio.Future] = None
        self.task: Optional[asyncio.Future] = None
        self.phase = 'off'
        self.error = ''
        self.loop: Optional[asyncio.AbstractEventLoop] = None
        self.published = ''
        self.components_cache: list[dict] = []

    # ----- what the owner's page shows
    def computer(self) -> str:
        return computer_name()

    def shared(self) -> list[str]:
        return [component for component in self.state.get('shared') or [] if COMPONENT.match(str(component))]

    def is_shared(self, component: str) -> bool:
        return component in self.shared()

    def status(self) -> dict:
        waiting = dict(getattr(self.access, 'waiting', None) or {}) if self.access is not None else {}
        agent = self.link_agent
        identity = self.state.get('identity') or {}
        return {'state': 'waiting' if waiting and self.phase == 'connecting' else self.phase,
                'site': self.state.get('site') or '', 'location': self.state.get('location') or '',
                'computer': self.computer(), 'waiting': waiting, 'error': self.error,
                'registered': bool(agent and agent.plaza_token), 'agent': identity.get('agent_id', '') if agent else '',
                'pipeline': bool(agent and getattr(getattr(agent, '_pipeline_helper', None), 'endpoint', None)),
                'shared': self.shared()}

    # ----- the card
    def permission_groups(self) -> list[dict]:
        groups = []
        for item in self.components_cache:
            groups.extend(groups_for(item['component']))
        return groups

    def card_meta(self) -> dict:
        return {'computer': {'name': self.computer(), 'location': self.state.get('location') or ''},
                'mas_manager': {'id': getattr(self.door.devices, 'manager_id', ''), 'relay': PULSE,
                                'components': [dict(item) for item in self.components_cache]}}

    async def describe_shared(self) -> list[dict]:
        """What the card lists: each component switched on for Plaza that runs now, as a Terminal uses it."""
        from . import devices as D
        rows = []
        installed = set(self.door._installed())
        for component in self.shared():
            if component not in installed:
                continue
            try:
                port, descriptor = await self.door.describe(component)
            except Exception:  # not running now: listed again once it answers
                continue
            card, levels = D.component_card(descriptor)
            reads = sorted({name for group in card['meta'].get('permission_groups') or [] if levels.get(group['name']) == 'read'
                            for name in group['operations'] if not name.startswith('local/v2/')})
            rows.append({'component': component, 'resourceId': str(descriptor.get('id') or ''),
                         'name': str(descriptor.get('name') or component)[:80], 'kind': str(descriptor.get('kind') or '')[:48],
                         'origin': f'http://127.0.0.1:{port}', 'reads': reads[:200]})
        return rows

    async def refresh_card(self, *, force=False) -> bool:
        """Describe the shared components again; register again when the card changed. True when it did."""
        self.components_cache = await self.describe_shared()
        mark = json.dumps([self.card_meta(), self.permission_groups()], sort_keys=True)
        if mark == self.published and not force:
            return False
        agent = self.link_agent
        if agent is None:
            self.published = mark  # the link's first registration takes this card
            return True
        if not agent.plaza_token:
            return False  # its first registration is under way; the next round compares again
        await asyncio.to_thread(agent.refresh_registration)
        self.published = mark
        return True

    # ----- connecting
    async def start(self):
        """At the Manager's start: reconnect to the site it was connected to (its proof is kept, so no approval)."""
        self.loop = asyncio.get_running_loop()
        if self.state.get('site') or self.state.get('plaza'):
            self._begin()

    def _begin(self, access=None):
        if self.task is not None and not self.task.done():
            return
        self.phase, self.error = 'connecting', ''
        self.task = asyncio.ensure_future(self._run(access))

    def _site_access(self, site: str):
        from prompits.core.installation_access import SiteAccess
        identity = self.state.get('installation') or ''
        if not identity or not (self.folder / ACCESS_FILE).exists():
            # No saved proof (a first connect, or one after Disconnect or Cancel): a new identity, so a request the site
            # still holds for an earlier one (a cancelled connect leaves its draft there) never refuses this one.
            identity = 'mas-manager-' + os.urandom(10).hex()
            self.state.update(installation=identity)
        return SiteAccess(site, identity, f'Retis MAS Manager ({self.computer()})'[:80], state_dir=self.folder,
                          state_file=self.folder / ACCESS_FILE, title='Retis MAS Manager')

    def connect(self, site: str, *, access=None) -> dict:
        """From the owner's page (a worker thread): connect to `site`, asking for approval there if needed."""
        site = site_url(site)
        if self.state.get('site') and self.state.get('site') != site and self.phase != 'off':
            raise ValueError('Disconnect from the current site first.')
        self.state.update(site=site)
        self._call(lambda: self._begin(access))
        return self.status()

    def _call(self, function):
        loop = self.loop
        if loop is None or not loop.is_running():
            raise RuntimeError('The Manager is starting; try again in a moment.')
        done = threading.Event()

        def run():
            try:
                function()
            finally:
                done.set()
        loop.call_soon_threadsafe(run)
        done.wait(10)

    async def _run(self, access=None):
        import httpx
        import uvicorn
        from contextlib import nullcontext
        try:
            access = access or self._site_access(self.state.get('site'))
            self.access = access
            async with httpx.AsyncClient(timeout=30) as client:
                await access.ensure(client)
                await self.refresh_card()
                with socket.socket() as probe:
                    probe.bind(('127.0.0.1', 0))
                    port = probe.getsockname()[1]
                agent = make_link_agent(self, access, port=port, card_meta=self.card_meta)
                if self.heartbeat:
                    agent.PLAZA_HEARTBEAT_INTERVAL = self.heartbeat
                self.link_agent = agent
                server = uvicorn.Server(uvicorn.Config(agent.app, host='127.0.0.1', port=port, log_level='warning',
                                                       access_log=False, ws_per_message_deflate=False,
                                                       timeout_graceful_shutdown=2))
                server.install_signal_handlers = lambda: None
                server.capture_signals = nullcontext
                self.server = server
                serving = self.serving = asyncio.ensure_future(server.serve())
                fresh = asyncio.ensure_future(access.keep_fresh(client, on_error=self._renew_failed))
                try:
                    began = time.monotonic()
                    while not (agent.agent_id and agent.plaza_token):
                        if serving.done():
                            raise RuntimeError('The link could not start on this computer.')
                        # Registration retries on its own; the page says why it hasn't worked yet.
                        reason = getattr(agent, '_plaza_connection_error', None)
                        if reason and time.monotonic() - began > 15:
                            self.error = f'Registering with the site has not worked yet: {reason}'[:300]
                        await asyncio.sleep(0.2)
                    self.state.update(identity={'plaza': access.plaza, 'agent_id': agent.agent_id, 'api_key': agent.api_key})
                    self.phase, self.error = 'connected', ''
                    while not serving.done():
                        try:
                            await self.refresh_card()
                        except Exception as error:  # tried again at the next round
                            LOG.warning('Refreshing the Plaza card failed: %s', error)
                        await asyncio.wait({serving}, timeout=REFRESH_SECONDS)
                finally:
                    fresh.cancel()
                    await asyncio.gather(fresh, return_exceptions=True)
        except asyncio.CancelledError:
            raise
        except Exception as error:
            LOG.warning('Connecting this computer to Plaza failed: %s', error)
            self.error = str(error)[:300]
            self.phase = 'error'
        finally:
            await self._stop_agent()
            if self.phase != 'error':
                self.phase = 'off'

    def _renew_failed(self, error):
        self.error = f'Renewing the site session failed: {error}'[:300]

    async def _stop_agent(self):
        agent, server, serving = self.link_agent, self.server, self.serving
        self.link_agent = self.server = self.serving = None
        if agent is not None:
            helper = getattr(agent, '_pipeline_helper', None)
            if helper is not None:
                helper.stop()
            await asyncio.to_thread(agent.leave_plaza, timeout=5)
        if server is not None:
            server.should_exit = True
        if serving is not None and serving is not asyncio.current_task():
            await asyncio.wait({serving}, timeout=5)
        returns = getattr(self.access, 'returns', None)
        if returns is not None:
            await returns.close()

    async def _disconnect(self, forget: bool):
        task, self.task = self.task, None
        if task is not None and not task.done():
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
        await self._stop_agent()
        if forget and self.access is not None and hasattr(self.access, 'forget'):
            import httpx
            async with httpx.AsyncClient(timeout=15) as client:
                await self.access.forget(client)
        self.access = None
        self.phase, self.error, self.published = 'off', '', ''
        if forget:
            self.state.update(site=None, identity=None)

    def disconnect(self) -> dict:
        """From the owner's page: leave the site and forget its approval; connecting again asks for it again."""
        loop = self.loop
        if loop is None or not loop.is_running():
            raise RuntimeError('The Manager is starting; try again in a moment.')
        asyncio.run_coroutine_threadsafe(self._disconnect(True), loop).result(30)
        return self.status()

    async def close(self):
        """The Manager stops: leave Plaza's directory now; the approval stays for the next start."""
        await self._disconnect(False)

    # ----- the owner's choices
    def set_location(self, value) -> dict:
        self.state.update(location=label(value))
        self._refresh_soon()
        return self.status()

    def share(self, component: str, on: bool) -> dict:
        if not COMPONENT.match(str(component or '')):
            raise ValueError('That component can\'t be shared on Plaza.')
        if component in self.door.never_shared() or component not in self.door._installed():
            raise ValueError('That program is not shared on Plaza.')
        shared = [item for item in self.shared() if item != component] + ([component] if on else [])
        self.state.update(shared=sorted(shared))
        if not on:
            self.door.close_plaza_streams()
        self._refresh_soon()
        return self.status()

    def _refresh_soon(self):
        loop = self.loop
        if loop is not None and loop.is_running() and self.link_agent is not None:
            asyncio.run_coroutine_threadsafe(self.refresh_card(), loop)

    # ----- a relayed call
    def inner_request(self, claims: dict, body: bytes) -> dict:
        """The door request a relay carries, checked against the grant Plaza signed for it."""
        try:
            value = json.loads(body or b'{}')
        except ValueError:
            raise ValueError('Expected a JSON object.') from None
        content = value.get('content') if isinstance(value, dict) else None
        params = content.get('params') if isinstance(content, dict) else None
        request = params.get('request') if isinstance(params, dict) else None
        if not isinstance(request, dict):
            raise ValueError('Send the request to relay.')
        operation = str(claims.get('operation') or '')
        if not isinstance(content, dict) or content.get('pulse_name') != operation:
            raise PermissionError('The relay names another operation than its grant.')
        method, path, text = request.get('method'), request.get('path'), request.get('body') or ''
        device = request.get('device') or ''
        if method not in ('GET', 'POST') or not isinstance(path, str) or not INNER_PATH.match(path) or '..' in path:
            raise ValueError('Relay a request to a component or the Manager page.')
        if not isinstance(text, str) or len(text) > 1_000_000 or (method == 'GET' and text):
            raise ValueError('The relayed body must be text, empty for a read.')
        if not isinstance(device, str) or len(device) > 4096:
            raise ValueError('Invalid device signature.')
        if path.startswith('/manager/') or path == '/shared':
            if operation != MANAGER_OPERATION or not device:
                raise PermissionError('Only a paired device opens the Manager page through Plaza.')
        else:
            component = path.split('/')[2]
            granted, _level = parse_operation(operation)
            if granted != component:
                raise PermissionError('The grant is for another component.')
        return {'method': method, 'path': path, 'body': text, 'device': device}
