"""This computer on a Plaza, through its Retis MAS Manager (Alvin, 2026-12-01: "local services connected to MAS Manager
can be found and used. make it cascading and managed through mas manager", "also group by location or computers").

The owner connects the Manager to a site on its page. The Manager signs in there the way a Terminal does
(`prompits.core.installation_access`: the owner approves this computer in a browser on it, then the site trusts it) and
registers one agent for this computer: its **link**. The link takes no inbound connections; it attaches to the site's
Pipeline node, so a caller reaches it only through Pipeline with a connection grant Plaza signed.

**What it shares.** Nothing until the owner switches a component on for Plaza (decision D2). The link's card names this
computer and the owner's location label (`meta.computer`, decision D3) and lists each component switched on, with what
a Terminal needs to use it as it uses one on its own computer (`meta.mas_manager`). Each shared component declares two
permission groups on the card, `<component>: Read` and `<component>: Write`, each naming one operation (`<component>:read`,
`<component>:write`). They are role-only: the owner's own Terminals use them, and other accounts only once the owner
lets them in with a role on Plaza (decision D1). In the open version an account let in may use all of each shared
component (Alvin, 2026-12-06, P1).

**How a call arrives.** Every call is one relay request, `POST /use_practice/local_component`, whose pulse name is the
operation Plaza granted (`<component>:read`) and whose parameters carry the request as the Manager's door takes it
(`{method, path, body}`: `/components/<component>/local/v2/call`, say). The link checks the grant came through Pipeline
and runs that request through the door's own app (`door.py`), marked as relayed: the door applies Plaza's decision
(the component is switched on for Plaza, and the granted level covers what the call does; control and configuration
never come through Plaza) and forwards it to the component on 127.0.0.1 as it does for a paired device. A request a
paired device signed (`X-Retis-Device`, carried in the relay) is that device's instead, as on the LAN.

**Several Plazas** (Alvin, 2026-12-02: "can it linked to multiple plazas? if yes, use checkboxes"). The Manager keeps
one link a site (`PlazaLinks`), each approved at its own site and registered there as its own agent. The owner's
location label and the components switched on for Plaza are one choice for every site (`plaza-links.json`). The page
lists the Plazas the viewer's Terminal is connected to and the ones this computer is linked to, each with a checkbox:
checking one links it, unchecking leaves that site and forgets its approval there.

**The owner's other computers through Pipeline** (docs/plans/agents-across-computers.md, P3; Alvin, 2026-12-13, "Build
Pipeline P3", D5 and D6). The link also finds the owner's other Retis MAS Managers the site lists (`other_managers`: one
narrowed directory search as the owner) and carries one door request to one of them (`relay_to`): this link calls, under
Plaza's connection grant for the owner's account, through that computer's link and the site's Pipeline node, with this
Manager's signature as a device paired there (`computers.py`). The owner's session the site approved for this computer
names the account; the link's own token goes only to Plaza. Nothing of a call is kept here or on the site.

**Its children** (child_agents.py; Alvin, 2026-12-16). The components switched on for Plaza, and what they run for
themselves, are this link's child agents there: the link tells its Plaza their list when it comes up and when it
changes, and a program here may call a site's agent as the child it is.

Each link keeps its Plaza identity (agent id and key) in `sites/<key>/plaza-link.json` (mode 600), and the site's proof
beside it, so a restarted Manager reconnects to every site with no approval. A Manager that kept one link in the old
layout (`plaza-link.json` beside `plaza-links.json`) moves it into `sites/` at its first start.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import os
import platform
import random
import re
import shutil
import socket
import ssl
import threading
import time
from pathlib import Path
from typing import Optional
from urllib.parse import quote, urlsplit

from phemacast.network.relay import COMPONENT, MANAGER_OPERATION, PULSE, RELAY_PATH as RELAY, operation_name
from phemacast.network.relay_operations import parse_operation
from prompits.core.tls import client_context, link_headers
from . import child_agents
from .door import RELAY_EXTENSION

LOG = logging.getLogger(__name__)
STATE_FILE = 'plaza-link.json'
ACCESS_FILE = 'plaza-access.json'
LINKS_FILE = 'plaza-links.json'
SITES = 'sites'
MAX_SITES = 10
REFRESH_SECONDS = 60
MAX_RELAY = 1_100_000
# What a program on this computer may read through the link (`mas_read_plaza`; Alvin, 2026-12-03: "Yes, add the read"):
# the Data Consultants' published vendor-to-model mappings and the model definitions they name. Free reads, nothing else.
MAPPINGS_PULSE = 'data_model_mappings'
# What each read asks for, and of which agents: those Plaza trusts for this computer that publish the pulse.
READ_PULSES = {'mappings': MAPPINGS_PULSE, 'plan': 'data_model_plan', 'calculate': 'calculate'}
# The sources a site lists for a person's own key (`sources`, `spec`; Alvin, 2026-12-14: "no hard wired Fugle, use any
# data source"): the agents Plaza trusts for this computer whose card has a data_source section, read in the meta view of
# that section alone (one narrowed search, at most 50); a source that publishes a live stream and its vendor hosts is
# listed. `spec` then asks that one source for a page of its own published API description. No vendor is named here.
SOURCE_SECTION = 'data_source'
SPEC_PULSE = 'data_spec'
MAX_SOURCES = 32
NONE_PUBLISHES = {'plan': 'No Data Consultant this computer trusts on Plaza plans data now.',
                  'calculate': 'No Calculator this computer trusts on Plaza is running now.'}
# Those reads ask Plaza (a narrowed directory search, model definitions) with the link's own agent token. Signed-in
# windows ask the same routes, so through a site the link says it calls as an agent: the gateway then checks the token as
# this link's, as it does a heartbeat's, instead of as an account's session, which Plaza refuses for an agent's token
# (attas-web/server/agent-network.mjs, plazaAgentCall). Plaza itself ignores the header.
AGENT_CALLER = {'X-Attas-Caller': 'agent'}
# Plaza's owner routes for the devices that use an agent through the relay (docs/spec/pipeline-access.md): the Sharing
# tab lists and decides this computer's link's devices there, as the owner.
DEVICES_PATH = '/api/pipeline/access/'
# Plaza's access roles (prompits/core/access_roles.py): the owner lets a Plaza agent use a component this computer
# shares (B1, Alvin, 2026-12-11) with one role of theirs per component, attached to its Read and Write groups on this
# link, that holds the agents.
ROLES_PATH = '/api/access/roles'
AGENT_ROLE = 'Agents: {component}'
# Plaza's fixed push to an account's own phone (prompits/core/device_push.py).
DEVICE_PUSH_PATH = '/api/device-push/send'
# A read's pulse calls on a site go through its gateway, as a Terminal's do: an agent there registers an address on the
# site's own host (127.0.0.1 on tw-001), which this computer can't reach and must never be sent the link's token. The site
# publishes the agents a computer outside it may call (its network document), each at `<site>/_network/agents/<id>`;
# the link asks Plaza for a one-call grant bound to the exact request, for the owner's account and this link, and sends
# only that grant (prompits/core/call_grants.py, attas-web/server/agent-network.mjs).
NETWORK_DOCUMENT = '/.well-known/attas-network.json'
NETWORK_SCHEMA = 'attas.public-network/1'
# The site's delivery agent (release 0.3 #2, docs/plans/release-0.3-2-delivery.md): the agent the site's network
# document publishes under this name, which only the site's operator gives (its gateway's aliases). The link sends the
# owner's notices off the computer only to it, never to an agent another account registered.
DELIVERY_ID = 'notify'
DELIVERY_NAME = 'Retis Notify'
# What the delivery agent may answer for one destination; anything else reads as 'failed'.
DELIVERY_STATES = frozenset({'sent', 'not-linked', 'limit', 'no-points', 'stopped', 'failed'})
NETWORK_REFRESH = 600  # seconds a site's network document is used
# Seconds before a site this computer was linked to is tried again when it didn't answer, the last one from then on. After
# a restart of the computer the Manager can start before its network, or before a site that runs on the same computer.
CONNECT_AGAIN = (5, 10, 20, 30, 60)
NETWORK_RETRY = 30  # an agent the document doesn't list: read it again at most this often
MAX_NETWORK_DOCUMENT = 512_000
PUBLIC_ID = re.compile(r'^[A-Za-z0-9][A-Za-z0-9_-]{0,95}$')
PULSE_PATH = '/use_practice/get_pulse_data'
CALL_GRANTS_PATH = '/api/call-grants'
# Keys that mark an answer as the pulse's own, not an envelope around it.
ANSWER_KEYS = ('sources', 'calls', 'result_type', 'error', 'schema', 'endpoints')
MAPPINGS_SCHEMA = 'phemacast:model-mappings/1'
READ_TIMEOUT = 30
# A Plaza agent that calls a shared component as itself is named to the component by the name Plaza lists it under
# (door.py, B1): looked up by its exact id, kept this long.
AGENT_NAME_SECONDS = 600
MAX_CONSULTANTS = 4
MAX_READ = 4_000_000
# The owner's other Managers a site lists are looked for again after this long, and one link's Pipeline route after this.
OTHER_MANAGERS_SECONDS = 30
ROUTE_SECONDS = 60
# The largest answer one call to another computer brings back (computers.MAX_ANSWER is what a program here takes).
MAX_RELAY_ANSWER = 16_000_000
INNER_PATH = re.compile(r'^(/(components/[a-z0-9][a-z0-9-]{0,62}|manager)/local/v2/[A-Za-z0-9._/-]{1,400}|/shared'
                        r'|/pair(?:/hello|/reveal|/status)?)$')
# Pairing through Pipeline (docs/plans/agents-across-computers.md, P3, D6): the owner's other computer asks this door's
# id and pin (`/pair/hello`, a read), then pairs signed, as on the network. The door takes them only for the computer
# owner's own account; a device key (`/pair/key`) is never relayed.
HELLO_PATH = '/pair/hello'


def groups_for(component: str) -> list[dict]:
    return [{'name': f'{component}: Read', 'description': f'Read {component}: its data, Phemas and views.',
             'operations': [operation_name(component, 'read')]},
            {'name': f'{component}: Write', 'description': f'Change what {component} keeps.',
             'operations': [operation_name(component, 'write')]}]


def computer_name() -> str:
    """The computer's own host name, used until its owner names it."""
    return (platform.node() or socket.gethostname() or 'Computer').removesuffix('.local')[:80] or 'Computer'


def link_card_names(computer: str) -> tuple[str, str]:
    """The link agent's name and description on a site, for this computer's name."""
    return (f'MAS Manager@{computer}',
            f'Retis MAS Manager on {computer}: the local services its owner shares from this computer.')


class RelayUnavailable(RuntimeError):
    """The owner's other computer can't be reached through this site now: the link isn't connected, the site doesn't list
    that computer or its Pipeline route, or Plaza, the node or that computer didn't answer. Another site may."""


class RelayRefused(RuntimeError):
    """Plaza or that computer's link refused the call: Plaza's grant (its words), or the relay itself. `status` as given."""

    def __init__(self, message, status=None):
        super().__init__(message)
        self.status = status


class ReadRefused(ValueError):
    """A read's pulse call that could not be made, with the reason the program on this computer is told."""


def loopback(url: str) -> bool:
    """Whether `url` names its own host's loopback: an address only programs on that same computer reach."""
    host = (urlsplit(str(url or '')).hostname or '').lower()
    return host in ('localhost', '::1') or host.endswith('.localhost') or host.startswith('127.')


def refusal(response, what: str) -> str:
    """`what`, with the reason a refusing site or Plaza gave, if it gave one."""
    try:
        detail = response.json().get('detail')
    except (ValueError, AttributeError):
        detail = None
    return (f'{what}: {detail}' if isinstance(detail, str) and detail else f'{what} (status {response.status_code}).')[:300]


def site_url(value: str) -> str:
    """A site's origin: HTTPS, or HTTP only for this computer's own development sites. A name typed without its
    scheme (tw-001-example.retis.ai) is taken as HTTPS."""
    text = str(value or '').strip().rstrip('/')
    if text and '://' not in text:
        text = 'https://' + text
    parts = urlsplit(text)
    host = (parts.hostname or '').lower()
    local = host in ('127.0.0.1', 'localhost') or host.endswith('.localhost')
    if (parts.scheme not in ('https', 'http') or (parts.scheme == 'http' and not local) or not host
            or parts.username or parts.password or parts.query or parts.fragment or parts.path not in ('', '/')):
        raise ValueError('Give the site\'s address, such as https://<site>.')
    return f'{parts.scheme}://{parts.netloc.lower()}'


def site_key(site: str) -> str:
    return hashlib.sha256(site.encode()).hexdigest()[:16]


def _causes(error: BaseException):
    """`error` and each exception it came from, once each."""
    seen = set()
    while error is not None and id(error) not in seen:
        seen.add(id(error))
        yield error
        error = error.__cause__ or error.__context__


def plain_error(error: BaseException, site: str) -> str:
    """Why connecting to `site` failed, in words the owner can act on (the page translates these)."""
    host = urlsplit(site).hostname or site
    chain = list(_causes(error))
    # A certificate that fails its check comes wrapped in a connect error (httpx.ConnectError from
    # ssl.SSLCertVerificationError): the site answered, so it is the certificate, not a site that didn't answer.
    if any(isinstance(seen, ssl.SSLError) for seen in chain):
        return f"{host}'s certificate couldn't be checked."
    if any(isinstance(seen, socket.gaierror) for seen in chain):
        return f"Can't find {host}. Check the site's address."
    if any(isinstance(seen, (ConnectionRefusedError, TimeoutError)) or type(seen).__name__ in ('ConnectError', 'ConnectTimeout')
           for seen in chain):
        return f"{host} didn't answer. Check the address, or try again later."
    text = str(error)
    if 'CERTIFICATE_VERIFY_FAILED' in text or 'certificate verify failed' in text:
        return f"{host}'s certificate couldn't be checked."
    if 'nodename nor servname' in text or 'Name or service not known' in text or 'getaddrinfo failed' in text:
        return f"Can't find {host}. Check the site's address."
    return text[:300]


def no_answer(error: BaseException) -> bool:
    """Whether connecting failed because the site couldn't be reached or wasn't ready (no answer, no network, a gateway
    whose Plaza is still starting), which passes by itself; not a site that answered and refused this computer."""
    import httpx
    if any(isinstance(seen, (OSError, httpx.TransportError)) for seen in _causes(error)):
        return True
    return re.search(r' failed: (429|5\d\d)\b', str(error)) is not None  # installation_access.py `post`


def call_failure(error: BaseException, site: str) -> str:
    """Why one of the link's calls to `site` failed: plain_error's words, or the status the site answered with."""
    status = getattr(getattr(error, 'response', None), 'status_code', None)
    if isinstance(status, int) and not isinstance(error, ReadRefused):
        return f'the site answered with status {status}.'
    return plain_error(error, site)


def label(value, what='location') -> str:
    text = str(value or '').strip()
    if len(text) > 40 or any(ord(c) < 32 or 0x200b <= ord(c) <= 0x206f for c in text):
        raise ValueError(f'Give a {what} of at most 40 characters.')
    return text


def _write_private(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    temporary = path.with_suffix('.tmp')
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descriptor, 'w', encoding='utf-8', newline='\n') as stream:
        json.dump(value, stream)
    temporary.replace(path)


class LinkState:
    """A link's site and Plaza identity (`plaza-link.json` in its site folder), or the owner's choices for every site
    (`plaza-links.json`)."""

    def __init__(self, folder, name=STATE_FILE):
        self.path = Path(folder) / name
        self.lock = threading.RLock()
        try:
            value = json.loads(self.path.read_text(encoding='utf-8'))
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

    # Named for where it runs, as its components are in a Terminal (MAS Manager@MacMini, LLM@MacMini): the name its
    # owner gave this computer, else its host name.
    name, description = link_card_names(link.computer())
    card = {'name': name, 'role': 'manager', 'address': f'http://127.0.0.1:{port}', 'accepts_inbound_from_plaza': False,
            'description': description, 'meta': {}}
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
    """This computer on one site. `common` (the PlazaLinks it belongs to) holds the location and the components
    switched on for Plaza; a link on its own keeps them itself."""

    def __init__(self, agent, door, folder, *, common=None, heartbeat: Optional[float] = None, clock=time.time):
        self.agent, self.door = agent, door
        self.common = common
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
        # What the link's calls to its site that keep failing say, by call (`_failed`); shown as its error while it is
        # connected, so the page doesn't call a link whose calls fail simply connected.
        self.failures: dict[str, str] = {}
        self.resting = False  # between two tries to reach a site that didn't answer (`_keep_trying`)
        # Whether stopping the link leaves the site's directory: only when the owner leaves the site (`disconnect`).
        self.leaving = False
        self.loop: Optional[asyncio.AbstractEventLoop] = None
        self.published = ''
        self.components_cache: list[dict] = []
        self.network: dict = {}  # the site's network document's endpoints, by Plaza agent id (`_published_endpoint`)
        self.agent_names: dict[str, tuple[float, str]] = {}  # `agent_name`: (when, name) by agent id
        self.managers_kept: Optional[tuple[float, list]] = None  # `other_managers`: (when, rows)
        self.routes: dict[str, tuple[float, dict]] = {}  # `_route`: (when, entry) by link id
        # The children its Plaza last took from this link, and a list it didn't take (child_agents.py `declare`).
        self.children_lock = asyncio.Lock()
        self.children_taken: Optional[tuple] = None
        self.children_refused: Optional[tuple] = None

    # ----- what the owner's page shows
    def computer(self) -> str:
        """This computer's name: the one its owner gave it (one for every site), else its host name."""
        if self.common is not None:
            return self.common.computer()
        return self.state.get('location') or computer_name()

    def shared(self) -> list[str]:
        if self.common is not None:
            return self.common.shared()
        return [component for component in self.state.get('shared') or [] if COMPONENT.match(str(component))]

    def location(self) -> str:
        return self.common.location() if self.common is not None else self.state.get('location') or ''

    def status(self) -> dict:
        waiting = dict(getattr(self.access, 'waiting', None) or {}) if self.access is not None else {}
        agent = self.link_agent
        identity = self.state.get('identity') or {}
        return {'state': 'waiting' if waiting and self.phase == 'connecting' else self.phase,
                'site': self.state.get('site') or '', 'location': self.location(),
                'computer': self.computer(), 'waiting': waiting, 'error': self.error or self.failure(),
                'registered': bool(agent and agent.plaza_token), 'agent': identity.get('agent_id', '') if agent else '',
                'pipeline': bool(agent and getattr(getattr(agent, '_pipeline_helper', None), 'endpoint', None)),
                'shared': self.shared()}

    def failure(self) -> str:
        """What the link's failing calls to its site say ('' when they work)."""
        return '; '.join(self.failures.values())[:300]

    def _failed(self, call: str, what: str, error: BaseException):
        """One of the link's calls to its site failed. Logged at WARNING when it starts failing or fails another way (not
        every round), and kept as the link's error until the call works again."""
        message = f'{what} failed: {call_failure(error, self.state.get("site") or "")}'[:300]
        if self.failures.get(call) != message:
            LOG.warning('%s (%s)', message, self.state.get('site') or '')
        self.failures[call] = message

    def _worked(self, call: str):
        message = self.failures.pop(call, None)
        if message is not None:  # it says what the call does before " failed: "
            LOG.warning('%s works again (%s)', message.partition(' failed: ')[0], self.state.get('site') or '')

    # ----- the card
    # ----- reads for programs on this computer
    def _owner_session(self) -> bool:
        """Whether the site approved an owner's session for this computer, which owner_request sends."""
        access = getattr(self, 'access', None)
        return callable(getattr(access, 'token', None)) and bool(access.token())

    def reading(self) -> bool:
        agent = self.link_agent
        return self.phase == 'connected' and agent is not None and bool(agent.plaza_token)

    async def read(self, kind: str, refs=(), request=None) -> dict:
        """One read on this site as this computer's link, for a program on this computer:

        - `mappings`: each trusted Data Consultant's published mappings (at most MAX_CONSULTANTS, in a stable order);
        - `models`: the definitions of `refs`;
        - `plan`: a trusted Data Consultant's plan (`data_model_plan`) for `request`, the vendor calls and mappings that
          answer one canonical request from a source on this computer;
        - `calculate`: a trusted Calculator's `calculate` over the rows `request` carries (the rows come with the call;
          the Calculator fetches nothing).
        - `sources`: the sources this site lists that publish a live stream for a person's own key, by their published
          id and name (`_sources`);
        - `spec`: one of them (`request`: its site and id), its published card section, and with `page` one page of its
          own API description (`data_spec`). The key never comes here; only descriptions go back.

        Plaza decides which agents this computer may trust, as it does for every agent; each costs no points, and the
        answer is passed on, never kept here."""
        import httpx
        agent = self.link_agent
        plaza, headers = agent.plaza_url.rstrip('/'), {'Authorization': 'Bearer ' + agent.plaza_token, **AGENT_CALLER}
        async with httpx.AsyncClient(timeout=httpx.Timeout(READ_TIMEOUT, connect=5), follow_redirects=False,
                                     trust_env=False, verify=client_context(), headers=link_headers()) as client:
            if kind in ('sources', 'spec'):
                listed = await self._sources(client, plaza, headers)
                if kind == 'sources':
                    return {'sources': [{key: row[key] for key in ('source_id', 'name')} for row in listed]}
                wanted = str((request or {}).get('source') or '')
                found = next((row for row in listed if row['source_id'] == wanted), None)
                if found is None:  # not listed for this computer now: said as none, not as a failure
                    return {'source': None}
                if 'page' not in (request or {}):
                    return {'source': {key: found[key] for key in ('source_id', 'name', 'card')}}
                rows = [row for row in await self._trusted(client, plaza, headers, SPEC_PULSE) if row.get('id') == found['agent']]
                if not rows:
                    raise ValueError(f'{found["name"]} does not publish its API description to this computer.')
            elif kind == 'models' and self._owner_session():
                # Plaza answers model definitions only to a signed-in account (prompits/core/pulse_models.py), so the
                # link reads them as a Terminal of its owner does: with the owner's session the site approved for this
                # computer. Its own token is refused there (401), and Local Alerts' stream with the owner's key never
                # started (T1 walk, 2026-12-16).
                answer = await self.owner_request('POST', '/api/schema-query', {'refs': list(refs)})
                records = answer.get('records') if isinstance(answer, dict) else None
                if not isinstance(records, list) or len(json.dumps(records)) > MAX_READ:
                    raise ValueError('The model definitions cannot be passed on.')
                return {'records': records}
            elif kind == 'models':
                response = await client.post(plaza + '/api/schema-query', headers=headers, json={'refs': list(refs)})
                response.raise_for_status()
                if len(response.content) > MAX_READ:
                    raise ValueError('The model definitions are too large to pass on.')
                records = response.json().get('records') if isinstance(response.json(), dict) else None
                return {'records': records if isinstance(records, list) else []}
            else:
                rows = await self._trusted(client, plaza, headers, READ_PULSES[kind])
        if kind == 'spec':
            answer = await self._ask(rows[0], SPEC_PULSE, dict(request['page']))
            if not isinstance(answer, dict) or len(json.dumps(answer)) > MAX_READ:
                raise ValueError(f'{found["name"]} gave an API description that cannot be passed on.')
            return {'source': {key: found[key] for key in ('source_id', 'name', 'card')}, 'spec': answer}
        if kind in ('plan', 'calculate'):
            return await self._first_answer(rows, READ_PULSES[kind], dict(request or {}), kind)
        consultants, reason = [], ''
        for row in rows[:MAX_CONSULTANTS]:
            try:
                answer = await self._ask(row, MAPPINGS_PULSE, {})
            except Exception as error:  # one consultant that cannot answer leaves the others
                LOG.warning('A Data Consultant did not answer its mappings: %s', call_failure(error, getattr(self.link_agent, 'plaza_url', '') or ''))
                reason = str(error) if isinstance(error, ReadRefused) else f'{row.get("name") or "The Data Consultant"} did not answer.'
                continue
            if isinstance(answer, dict) and answer.get('schema') == MAPPINGS_SCHEMA and isinstance(answer.get('sources'), list):
                consultants.append({'id': row['id'], 'name': str(row.get('name') or '')[:80], 'mappings': answer})
            else:
                reason = 'The mappings could not be read.'
        if rows and not consultants:
            # Trusted consultants exist but none answered: an error, never an empty list a program would keep as the
            # answer (Local Alerts keeps the consultants it was told of), and the next connected site is asked instead.
            raise ValueError(reason or 'No Data Consultant answered.')
        if len(json.dumps(consultants)) > MAX_READ:
            raise ValueError('The mappings are too large to pass on.')
        return {'consultants': consultants}

    async def agent_name(self, agent_id: str) -> str:
        """The name Plaza lists one agent under, for the door's note when that agent calls a shared component as
        itself: one narrowed search by its exact id (the default view: id, name and type), as this link, kept
        AGENT_NAME_SECONDS. '' when Plaza doesn't name it (this link can't see it); an unanswered lookup is not kept."""
        import httpx
        from prompits.core import directory_search
        kept = self.agent_names.get(agent_id)
        if kept and time.monotonic() - kept[0] < AGENT_NAME_SECONDS:
            return kept[1]
        agent = self.link_agent
        if not self.reading():
            return ''
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(5, connect=3), follow_redirects=False, trust_env=False,
                                         verify=client_context(), headers=link_headers()) as client:
                response = await client.get(agent.plaza_url.rstrip('/') + directory_search.PATH,
                                            params=directory_search.params(ids=[agent_id]),
                                            headers={'Authorization': 'Bearer ' + agent.plaza_token, **AGENT_CALLER})
            response.raise_for_status()
            rows = response.json().get('agents') or []
        except (httpx.HTTPError, ValueError, AttributeError) as error:
            LOG.warning('Plaza did not name an agent calling a shared component: %s', error)
            return ''
        row = next((row for row in rows if isinstance(row, dict) and row.get('agent_id') == agent_id), None) or {}
        name = ' '.join(str(row.get('name') or '').split())[:80]
        if len(self.agent_names) >= 256:
            self.agent_names.clear()
        self.agent_names[agent_id] = (time.monotonic(), name)
        return name

    async def push(self, token: str, grant: str) -> str:
        """Plaza's fixed push to one paired device, as this computer's link (its own agent token): 'sent', 'gone' or
        'failed'. Plaza sends it only when the grant names this token and this link's account; it carries nothing of ours.

        Only Plaza's answer `{"status": "gone"}` (Apple no longer knows the token) makes the Manager forget the token.
        A refusal never does: it may be the site's gateway's, not Plaza's, and the device hands a token to a computer
        only once for each grant, so a token forgotten here stays forgotten until its grant is renewed."""
        import httpx
        agent = self.link_agent
        async with httpx.AsyncClient(timeout=httpx.Timeout(READ_TIMEOUT, connect=5), follow_redirects=False,
                                     trust_env=False, verify=client_context(), headers=link_headers()) as client:
            response = await client.post(agent.plaza_url.rstrip('/') + DEVICE_PUSH_PATH, json={'token': token, 'grant': grant},
                                         headers={'Authorization': 'Bearer ' + agent.plaza_token})
        if response.status_code != 200:
            LOG.warning('A device push was refused: %s', response.status_code)
            return 'failed'
        try:
            status = response.json().get('status')
        except (ValueError, AttributeError):
            status = None
        return status if status in ('sent', 'gone') else 'failed'

    async def relay_devices(self, method: str = 'GET', handle: str = '', body: Optional[dict] = None) -> dict:
        """The devices that use this computer's link through the relay on this site, or the owner's decision about one
        of them or about the link's limit. Plaza decides and keeps them; nothing is kept here."""
        return await self.owner_request(method, DEVICES_PATH + self.link_agent.agent_id + (f'/devices/{handle}' if handle else ''),
                                        body)

    async def owner_request(self, method: str, path: str, body: Optional[dict] = None, params=None) -> dict:
        """One of Plaza's owner routes, with the owner's session the site approved for this computer: its JSON answer."""
        import httpx
        token = self.access.token() if self.access is not None else ''
        if not self.reading() or not token:
            raise ValueError('This computer is not connected to that site.')
        async with httpx.AsyncClient(timeout=httpx.Timeout(READ_TIMEOUT, connect=5), follow_redirects=False,
                                     trust_env=False, verify=client_context(), headers=link_headers()) as client:
            response = await client.request(method, self.access.plaza.rstrip('/') + path, json=body, params=params,
                                            headers={'Authorization': 'Bearer ' + token})
        if response.status_code >= 400:
            try:
                detail = response.json().get('detail')
            except (ValueError, AttributeError):
                detail = ''
            raise ValueError(str(detail if isinstance(detail, str) and detail else
                                 f'The site answered with status {response.status_code}.')[:300])
        return response.json()

    # ----- the owner's other computers through Pipeline (P3)
    async def other_managers(self) -> list[dict]:
        """The owner's other Retis MAS Managers this site lists: one narrowed directory search as the owner (their links:
        the owner's account, role `manager`, the `mas_manager` section; at most 50), this computer's own left out, kept
        OTHER_MANAGERS_SECONDS. Each row: the Manager's id, the computer's name, its link's agent id, this site, and the
        reads each component it shares on Plaza lists (which pick a relayed call's level). [] while this link isn't
        connected or holds no owner's session."""
        from phemacast.network import paired
        from prompits.core import directory_search
        if not self.reading() or self.access is None or not self.access.token():
            return []
        kept = self.managers_kept
        if kept is not None and time.monotonic() - kept[0] < OTHER_MANAGERS_SECONDS:
            return kept[1]
        owner = self.account_id()
        found = await self.owner_request('GET', directory_search.PATH, params=directory_search.params(
            view='meta', key='mas_manager', role='manager', **({'owner': owner} if owner else {'trusted': True})))
        me, mine = self.link_agent.agent_id, str(getattr(self.door.devices, 'manager_id', '') or '')
        rows = []
        for row in found.get('agents') or []:
            if not isinstance(row, dict) or not row.get('agent_id') or row['agent_id'] == me:
                continue
            manager = (row.get('meta') or {}).get('mas_manager') if isinstance(row.get('meta'), dict) else None
            if not isinstance(manager, dict) or manager.get('relay') != PULSE:
                continue
            manager_id = str(manager.get('id') or '')
            if not paired.MANAGER_ID.match(manager_id) or manager_id == mine:
                continue
            name = ' '.join(str(row.get('name') or '').split())
            reads = {str(item['component']): [str(name)[:200] for name in item.get('reads') or [] if isinstance(name, str)][:200]
                     for item in manager.get('components') or [] if isinstance(item, dict) and COMPONENT.match(str(item.get('component') or ''))}
            rows.append({'manager': manager_id, 'computer': (name.removeprefix('MAS Manager@') or 'Another computer')[:80],
                         'link': str(row['agent_id'])[:120], 'site': self.state.get('site') or '', 'reads': reads})
        self.managers_kept = (time.monotonic(), rows[:50])
        return rows[:50]

    async def _route(self, link_id: str) -> dict:
        """The other link as a Pipeline call needs it (that it takes no connections in, and its Pipeline endpoint): one
        narrowed search by its exact id, as the owner, kept ROUTE_SECONDS."""
        from prompits.core import directory_search
        from prompits.core.peer_transport import pipeline_route
        kept = self.routes.get(link_id)
        if kept is not None and time.monotonic() - kept[0] < ROUTE_SECONDS:
            return kept[1]
        try:
            found = await self.owner_request('GET', directory_search.PATH,
                                             params=directory_search.params(ids=[link_id], view='endpoints'))
        except ValueError as error:
            raise RelayUnavailable(str(error)) from error
        row = next((row for row in found.get('agents') or [] if isinstance(row, dict) and row.get('agent_id') == link_id), None)
        if row is None or row.get('availability') in ('offline', 'unavailable'):
            raise RelayUnavailable('That computer is not on this site now.')
        entry = {'id': link_id, 'name': str(row.get('name') or 'That computer')[:120],
                 'card': {'accepts_inbound_from_plaza': row.get('accepts_inbound_from_plaza'),
                          'meta': {'endpoints': row.get('endpoints') or []}}}
        if not pipeline_route(entry):
            raise RelayUnavailable('That computer is not reachable through Pipeline on this site now.')
        if len(self.routes) >= 64:
            self.routes.clear()
        self.routes[link_id] = (time.monotonic(), entry)
        return entry

    async def relay_to(self, link_id: str, operation: str, method: str, path: str, content: bytes = b'',
                       device: str = '', *, timeout: float = 45.0, limit: int = MAX_RELAY_ANSWER,
                       **device_key) -> tuple[int, bytes]:
        """One door request to the owner's other computer whose link is `link_id`, through this site's Pipeline: this
        link calls, under Plaza's connection grant for `operation` and the owner's account, carrying `device`, this
        Manager's signature as a device paired there (none for `/pair/hello`). (status, answer) as that door answered,
        read as it comes up to `limit` bytes; RelayUnavailable when it can't be reached this way, RelayRefused when Plaza
        refused the grant (or the answer was larger)."""
        import httpx
        from types import SimpleNamespace
        from fastapi import HTTPException
        from phemacast.network import relay
        from prompits.core.agent_calls import as_self
        from prompits.core.peer_transport import ScopedPeerTransport
        token = self.access.token() if self.access is not None else ''
        agent = self.link_agent
        if not self.reading() or not token:
            raise RelayUnavailable('This computer is not connected to that site.')
        entry = await self._route(link_id)
        body = relay.relay_body(operation, method, path, content, device)
        registration = SimpleNamespace(agent_id=agent.agent_id, agent_name=agent.name, public_url='', _token=agent.plaza_token)
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(READ_TIMEOUT, connect=5), follow_redirects=False,
                                         trust_env=False, verify=client_context(), headers=link_headers()) as client:
                network = ScopedPeerTransport(agent.plaza_url, registration, client)
                with as_self():  # this Manager's own call, for the owner: never under a caller's delegation
                    async with network.pipeline_stream(entry, [operation], 'POST', relay.RELAY_PATH, json_body=body,
                                                       token=token, timeout=timeout, **device_key) as response:
                        answer = bytearray()
                        async for chunk in response.aiter_bytes():
                            answer.extend(chunk)
                            if len(answer) > min(int(limit), MAX_RELAY_ANSWER):
                                raise RelayRefused('That computer answered more than this call takes.', 502)
                        return response.status_code, bytes(answer)
        except HTTPException as error:
            self.routes.pop(link_id, None)
            if error.status_code in (409, 502, 503):  # no Pipeline route or node now, or this link isn't on Plaza
                raise RelayUnavailable(str(error.detail or 'That computer is not reachable through Pipeline now.')) from error
            raise RelayRefused(str(error.detail or 'Plaza refused this call.'), error.status_code) from error
        except (httpx.HTTPError, OSError, asyncio.TimeoutError) as error:
            self.routes.pop(link_id, None)
            raise RelayUnavailable(f'That computer could not be reached through Pipeline: {error}') from error

    # ----- Plaza agents the owner lets use a shared component (B1)
    async def find_agents(self, text: str) -> dict:
        """Agents on Plaza whose name or id holds `text`, for the owner to choose one to let in: one narrowed search in
        the default view (id, name, type), as the owner, at most 20. This computer's own link is left out."""
        from prompits.core import directory_search
        found = await self.owner_request('GET', directory_search.PATH, params=directory_search.params(q=text, limit=20))
        me = self.link_agent.agent_id
        rows = [row for row in found.get('agents') or [] if isinstance(row, dict) and row.get('agent_id')
                and row['agent_id'] != me]
        return {'agents': [{'agent': str(row['agent_id']), 'name': ' '.join(str(row.get('name') or '').split())[:80],
                            'type': str(row.get('pit_type') or '')[:40]} for row in rows],
                'more': bool(found.get('truncated'))}

    async def agents_let_in(self) -> dict:
        """The Plaza agents the owner lets use each component this computer shares: the agents in the owner's roles
        attached to a component's groups on this link, with the levels those groups give."""
        me = self.link_agent.agent_id
        found: dict = {}
        for role in (await self.owner_request('GET', ROLES_PATH)).get('roles') or []:
            for item in role.get('attachments') or []:
                component, _, level = str(item.get('group') or '').partition(': ')
                if item.get('agent') != me or level not in ('Read', 'Write'):
                    continue
                for member in role.get('members') or []:
                    if isinstance(member, dict) and member.get('kind') == 'agent' and member.get('id'):
                        row = found.setdefault((component, member['id']), {
                            'component': component, 'agent': str(member['id']), 'levels': [],
                            'name': ' '.join(str(member.get('name') or '').split())[:80], 'role': str(role.get('name') or '')})
                        if level.lower() not in row['levels']:
                            row['levels'].append(level.lower())
        return {'agents': sorted(found.values(), key=lambda row: (row['component'], row['name'].casefold(), row['agent']))}

    async def let_agent_use(self, component: str, agent: str, on: bool) -> dict:
        """Let one Plaza agent use one component this computer shares on Plaza, or stop letting it: the owner's role for
        that component (made, and attached to the component's Read and Write groups on this link, the first time), with
        the agent added or taken out. The agent still asks under Devices on Plaza at its first call."""
        me = self.link_agent.agent_id
        name = AGENT_ROLE.format(component=component)[:64]
        roles = (await self.owner_request('GET', ROLES_PATH)).get('roles') or []
        role = next((row for row in roles if row.get('name') == name), None)
        members = {member.get('id') for member in (role or {}).get('members') or [] if isinstance(member, dict)}
        if on:
            if component not in {item.get('component') for item in self.components_cache}:
                raise ValueError(f'{component} is not on Plaza now. Turn Share on Plaza on for it first.')
            if role is None:
                role = await self.owner_request('POST', ROLES_PATH, {'name': name, 'description': (
                    f'Plaza agents its owner lets use {component} on {self.computer()}.')[:300]})
            attached = {item.get('group') for item in role.get('attachments') or [] if item.get('agent') == me}
            for group in groups_for(component):
                if group['name'] not in attached:
                    await self.owner_request('POST', f"/api/access/agents/{quote(me, safe='')}/groups/"
                                                     f"{quote(group['name'], safe='')}/roles", {'role_id': role['id']})
            if agent not in members:
                await self.owner_request('POST', f"{ROLES_PATH}/{role['id']}/members", {'agent': agent})
        elif role is not None and agent in members:
            await self.owner_request('DELETE', f"{ROLES_PATH}/{role['id']}/members/{quote(agent, safe='')}")
        return await self.agents_let_in()


    async def trusted_agent(self, pulse: str) -> str:
        """The id of the agent this link's Plaza trusts for this computer that offers `pulse`, the first by name ('' when
        none does): one narrowed search (`_trusted`), kept for NETWORK_REFRESH seconds. For a program here that calls a
        site's agent by what it offers, such as the coding consultant's apps calling the site's Forum."""
        import httpx
        site = getattr(getattr(self, 'access', None), 'site', '') or ''
        kept = getattr(self, 'pulse_agents', None) or {}
        now = time.monotonic()
        found = kept.get((site, pulse))
        if found and now - found[0] < NETWORK_REFRESH:
            return found[1]
        agent = self.link_agent
        plaza, headers = agent.plaza_url.rstrip('/'), {'Authorization': 'Bearer ' + agent.plaza_token, **AGENT_CALLER}
        async with httpx.AsyncClient(timeout=httpx.Timeout(READ_TIMEOUT, connect=5), follow_redirects=False,
                                     trust_env=False, verify=client_context(), headers=link_headers()) as client:
            rows = await self._trusted(client, plaza, headers, pulse)
        chosen = next((str(row['id']) for row in rows if isinstance(row.get('id'), str) and row['id']), '')
        self.pulse_agents = {**{k: v for k, v in kept.items() if now - v[0] < NETWORK_REFRESH}, (site, pulse): (now, chosen)}
        return chosen

    @staticmethod
    async def _trusted(client, plaza, headers, pulse) -> list[dict]:
        """The agents Plaza trusts for this computer that publish `pulse`, in a stable order: one narrowed directory
        search (the trusted agents offering `pulse`, at most 50, in the trust view), never the whole directory."""
        from prompits.core import directory_search
        from prompits.core.plaza_directory_trust import directory_entries
        response = await client.get(plaza + directory_search.PATH, headers=headers,
                                    params=directory_search.params(trusted=True, pulse=pulse, view='trust'))
        response.raise_for_status()
        rows = [row for row in directory_entries(response.json()) if row.get('_plazaTrusted') is True]
        rows.sort(key=lambda row: (str(row.get('name') or '').casefold(), str(row.get('id') or '')))
        return rows

    @staticmethod
    async def _sources(client, plaza, headers) -> list[dict]:
        """The sources Plaza trusts for this computer that publish a live stream and the vendor hosts a person's own key
        goes to: one narrowed directory search (trusted agents whose card has a data_source section, at most 50, in the
        meta view of that one section), in a stable order. Each: its agent, published id, name and card section."""
        from prompits.core import directory_search
        response = await client.get(plaza + directory_search.PATH, headers=headers,
                                    params=directory_search.params(trusted=True, has=SOURCE_SECTION, view='meta',
                                                                   key=SOURCE_SECTION))
        response.raise_for_status()
        payload = response.json()
        found = {}
        for row in (payload.get('agents') if isinstance(payload, dict) else None) or []:
            card = ((row.get('meta') if isinstance(row, dict) else None) or {}).get(SOURCE_SECTION)
            if not isinstance(card, dict) or not isinstance(row.get('agent_id'), str):
                continue
            access = card.get('directAccess') if isinstance(card.get('directAccess'), dict) else {}
            source_id, hosts = card.get('source_id'), [h for h in access.get('hosts') or [] if isinstance(h, str)][:8]
            if not isinstance(source_id, str) or not source_id or access.get('streams') is not True or not hosts:
                continue
            name = ' '.join(str(row.get('display_name') or row.get('name') or source_id).split())[:80]
            section = {'source_id': source_id, 'directAccess': {'streams': True, 'hosts': hosts}}
            if isinstance(card.get('terms'), dict):
                section['terms'] = {k: v for k, v in card['terms'].items() if isinstance(k, str) and isinstance(v, str)}
            # One source a published id: the first by name (a site runs one copy of each).
            found.setdefault(source_id, {'agent': row['agent_id'], 'source_id': source_id, 'name': name, 'card': section})
        return sorted(found.values(), key=lambda row: (row['name'].casefold(), row['source_id']))[:MAX_SOURCES]

    async def _ask(self, row, pulse, params, child=None):
        """One pulse of a trusted agent, as this computer's link; its answer out of the envelope it comes in. On a site,
        through the site's gateway with a grant for this one call (`_ask_through_site`); only a Plaza reached directly (a
        development stand-in) is called at the address the agent registered. With `child` (child_agents.py), as that
        child of this link, only ever with its grant."""
        if child or getattr(getattr(self, 'access', None), 'site', ''):
            answer = await self._ask_through_site(row, pulse, params, child)
        else:
            if loopback(str(row.get('address') or '')) and not loopback(self.link_agent.plaza_url):
                # A Plaza on another host: an agent's loopback address there is that host's own, never this computer's.
                raise ReadRefused(f'{row.get("name") or "The agent"} is not reachable from this computer.')
            answer = await self.link_agent.UsePracticeAsync('get_pulse_data', {'pulse_name': pulse, 'params': params},
                                                            pit_address={'agent_id': row['id'], 'address': row['address']},
                                                            timeout=READ_TIMEOUT)
        for _ in range(5):
            if not isinstance(answer, dict) or any(k in answer for k in ANSWER_KEYS):
                break
            key = next((k for k in ('result', 'payload', 'output', 'content') if isinstance(answer.get(k), dict)), None)
            if key is None:
                break
            answer = answer[key]
        return answer

    async def _ask_through_site(self, row, pulse, params, child=None):
        """A pulse call to an agent on this link's site, as a Terminal of the owner's makes one: at the endpoint the site
        publishes for that agent, with a Plaza grant for this one call (bound to its exact body, for the owner's account
        and this link). The agent's registered address is never called, and the link's own token goes only to Plaza.

        With `child` ({key, name}), the call is that child's own: its grant names it and no person, asked with the link's
        own token alone, and the agent sees the child's id."""
        import httpx
        from prompits.core.call_grants import PREFIX, binding
        agent, access = self.link_agent, self.access
        name = str(row.get('name') or 'The agent')[:80]
        if child:
            session = agent.plaza_token  # no person: never the owner's session
        else:
            session = access.token() if callable(getattr(access, 'token', None)) else ''
        if not session or not agent.plaza_token:
            raise ReadRefused('This computer is not connected to that site.')
        caller = f'{agent.agent_id}/{child["key"]}' if child else agent.agent_id
        endpoint = await self._published_endpoint(row['id'])
        if not endpoint:
            raise ReadRefused(f'{name} is not published on this site for computers outside it.')
        payload = {'sender': caller, 'receiver': row['id'],
                   'content': {'pulse_name': pulse, 'params': params}, 'msg_type': 'get_pulse_data',
                   'caller_agent_name': str((child['name'] if child else getattr(agent, 'name', '')) or '')[:120],
                   'caller_agent_address': {'pit_id': caller, 'plazas': []},
                   'caller_protocol_version': '1.0', 'billing': None}
        async with httpx.AsyncClient(timeout=httpx.Timeout(READ_TIMEOUT, connect=5), follow_redirects=False,
                                     trust_env=False, verify=client_context(), headers=link_headers()) as client:
            response = await client.post(agent.plaza_url.rstrip('/') + CALL_GRANTS_PATH,
                                         headers={'Authorization': 'Bearer ' + session, 'X-Agent-Token': agent.plaza_token,
                                                  **(AGENT_CALLER if child else {})},
                                         json={'audience': row['id'], 'binding': binding('POST', PULSE_PATH, payload),
                                               'operation': pulse, 'delegates': [], **({'child': child['key']} if child else {})})
            if response.status_code != 200:
                raise ReadRefused(refusal(response, f'Plaza did not let {child["name"] if child else "this computer"} call {name}'))
            try:
                grant = response.json().get('token')
            except (ValueError, AttributeError):
                grant = None
            if not isinstance(grant, str) or not grant.startswith(PREFIX):
                raise ReadRefused(f'Plaza did not let this computer call {name}.')
            payload.update(caller_plaza_token=grant, **({} if child else {'caller_user_token': grant}))
            response = await client.post(endpoint + PULSE_PATH, json=payload,
                                         headers={'Authorization': 'Bearer ' + grant, 'Cache-Control': 'no-store'})
        if response.status_code != 200:
            raise ReadRefused(refusal(response, f'{name} did not answer'))
        if len(response.content) > MAX_READ:
            raise ValueError('The answer is too large to pass on.')
        return response.json()

    async def _published_endpoint(self, agent_id: str) -> str:
        """The endpoint this link's site publishes for `agent_id` in its network document (read again after
        NETWORK_REFRESH seconds, and at most every NETWORK_RETRY seconds for an agent it doesn't list); '' when it
        publishes none. Only an endpoint on the site itself is taken."""
        site = self.access.site.rstrip('/')
        kept = getattr(self, 'network', None) or {}
        now = time.monotonic()
        fresh = kept.get('site') == site and now - kept.get('at', -1e9) < NETWORK_REFRESH
        if fresh and (agent_id in kept['endpoints'] or now - kept.get('at', -1e9) < NETWORK_RETRY):
            return kept['endpoints'].get(agent_id, '')
        import httpx
        endpoints: dict[str, str] = {}
        names: dict[str, str] = {}  # public name: Plaza agent id
        async with httpx.AsyncClient(timeout=httpx.Timeout(READ_TIMEOUT, connect=5), follow_redirects=False,
                                     trust_env=False, verify=client_context(), headers=link_headers()) as client:
            async with client.stream('GET', site + NETWORK_DOCUMENT, headers={'Accept': 'application/json'}) as response:
                if response.status_code != 200:
                    raise ReadRefused(f'The site did not say which agents it publishes (status {response.status_code}).')
                body = b''
                async for part in response.aiter_bytes():
                    body += part
                    if len(body) > MAX_NETWORK_DOCUMENT:
                        raise ReadRefused('The site\'s list of published agents is too large.')
        try:
            document = json.loads(body)
        except ValueError:
            document = None
        if not isinstance(document, dict) or document.get('schema') != NETWORK_SCHEMA or not isinstance(document.get('agents'), list):
            raise ReadRefused('The site\'s list of published agents could not be read.')
        for item in document['agents']:
            if not isinstance(item, dict):
                continue
            public, published = str(item.get('id') or ''), item.get('agentId')
            if (PUBLIC_ID.match(public) and isinstance(published, str) and published
                    and item.get('endpoint') == f'{site}/_network/agents/{public}' and published not in endpoints):
                endpoints[published] = item['endpoint']
                names.setdefault(public, published)
        self.network = {'site': site, 'at': now, 'endpoints': endpoints, 'names': names}
        return endpoints.get(agent_id, '')

    async def _delivery_agent(self) -> str:
        """The Plaza id of the site's own delivery agent: the one its network document publishes as DELIVERY_ID, a
        name only the operator gives (an alias, so never the agent's own id); '' when the site publishes none."""
        if not getattr(getattr(self, 'access', None), 'site', ''):
            return ''  # a Plaza reached directly (a development stand-in) publishes no network document
        await self._published_endpoint('')
        published = ((getattr(self, 'network', None) or {}).get('names') or {}).get(DELIVERY_ID, '')
        return published if published and published != DELIVERY_ID else ''

    def account_id(self) -> str:
        """The account this link acts for, as the site named it ('' before it is connected)."""
        account = self.access.account() if callable(getattr(self.access, 'account', None)) else {}
        return str((account or {}).get('id') or '')

    async def deliver(self, message: dict) -> dict:
        """Hand one notice to the site's delivery agent as this link (its `notify_send`), for the owner's account as
        Plaza verified it. `message` names destination kinds or the agent's ids, never an address, and carries only
        what may leave the computer. Its answer: each destination's state."""
        agent_id = await self._delivery_agent()
        if not agent_id:
            raise ReadRefused('This site does not deliver messages off the computer.')
        answer = await self._ask({'id': agent_id, 'name': DELIVERY_NAME}, 'notify_send', message)
        if not isinstance(answer, dict) or answer.get('error'):
            raise ReadRefused(str((answer or {}).get('error') or f'{DELIVERY_NAME} did not answer.')[:300]
                              if isinstance(answer, dict) else f'{DELIVERY_NAME} did not answer.')
        states = answer.get('destinations') if isinstance(answer.get('destinations'), dict) else {}
        return {str(key): (state if state in DELIVERY_STATES else 'failed')
                for key, state in states.items() if key in message['destinations']}

    async def linked_destinations(self) -> list[dict]:
        """The destinations the owner linked at the site's delivery agent: id, kind, masked label and state."""
        from phemacast.core.notices import DESTINATION_ID, OFF_COMPUTER
        agent_id = await self._delivery_agent()
        if not agent_id:
            raise ReadRefused('This site does not deliver messages off the computer.')
        answer = await self._ask({'id': agent_id, 'name': DELIVERY_NAME}, 'notify_destinations', {})
        rows = answer.get('destinations') if isinstance(answer, dict) else None
        if not isinstance(rows, list):
            raise ReadRefused(f'{DELIVERY_NAME} did not answer.')
        kept = []
        for row in rows[:30]:
            if (isinstance(row, dict) and DESTINATION_ID.fullmatch(str(row.get('id') or ''))
                    and row.get('kind') in OFF_COMPUTER + ('phone',)):
                kept.append({'id': row['id'], 'kind': row['kind'], 'label': str(row.get('label') or '')[:60],
                             'state': str(row.get('state') or '')[:20]})
        return kept

    async def _first_answer(self, rows, pulse, params, kind) -> dict:
        """The first trusted agent's answer that is not a failure; ValueError with the last reason when none is."""
        reason = NONE_PUBLISHES[kind]
        for row in rows[:MAX_CONSULTANTS]:
            try:
                answer = await self._ask(row, pulse, params)
            except Exception as error:
                LOG.warning('An agent did not answer %s: %s', pulse, call_failure(error, getattr(self.link_agent, 'plaza_url', '') or ''))
                reason = str(error) if isinstance(error, ReadRefused) else f'{row.get("name") or "The agent"} did not answer.'
                continue
            if not isinstance(answer, dict):
                reason = 'The answer could not be read.'
                continue
            if answer.get('error'):
                reason = str(answer['error'])[:300]
                continue
            if len(json.dumps(answer)) > MAX_READ:
                raise ValueError('The answer is too large to pass on.')
            return {'agent': {'id': row['id'], 'name': str(row.get('name') or '')[:80]}, kind: answer}
        raise ValueError(reason)

    def permission_groups(self) -> list[dict]:
        groups = []
        for item in self.components_cache:
            groups.extend(groups_for(item['component']))
        return groups

    def card_meta(self) -> dict:
        return {'computer': {'name': self.computer(), 'location': self.location()},
                'children': True,  # it declares child agents (child_agents.py)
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
            child_agents.heard(child_agents.choices(self), component, descriptor)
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
        agent = self.link_agent
        name, description = link_card_names(self.computer())
        if agent is not None and agent.agent_card.get('name') != name:
            # The owner renamed this computer: the same agent registers again under its new name.
            agent.name, agent.agent_card['name'], agent.agent_card['description'] = name, name, description
            force = True
        mark = json.dumps([self.card_meta(), self.permission_groups()], sort_keys=True)
        if mark == self.published and not force:
            return False
        if agent is None:
            self.published = mark  # the link's first registration takes this card
            return True
        if not agent.plaza_token:
            return False  # its first registration is under way; the next round compares again
        await asyncio.to_thread(agent.refresh_registration)
        self.published = mark
        return True

    async def declare_children(self):
        """Tell Plaza this link's child agents, when they changed (child_agents.py)."""
        try:
            await child_agents.declare(self)
        except Exception as error:  # tried again at the next round
            self._failed('children', "Telling Plaza this computer's agents", error)
        else:
            self._worked('children')

    async def _refresh(self):
        await self.refresh_card()
        await self.declare_children()

    # ----- connecting
    async def start(self):
        """At the Manager's start: reconnect to the site it was connected to (its proof is kept, so no approval)."""
        self.loop = asyncio.get_running_loop()
        if self.state.get('site') or self.state.get('plaza'):
            self._begin()

    def _begin(self, access=None):
        if self.task is not None and not self.task.done():
            if not self.resting:
                return
            self.task.cancel()  # it only waits to try again: the owner's Try again, or another address, goes now
        self.resting = False
        self.phase, self.error = 'connecting', ''
        self.failures = {}
        self.children_taken = self.children_refused = None  # told again each time the link comes up
        self.task = asyncio.ensure_future(self._keep_trying(access))

    async def _keep_trying(self, access=None):
        """Connect, and while a site this computer was linked to doesn't answer, try again by itself. One that refuses
        this computer, or that it never reached (a mistyped address), waits for the owner's Try again."""
        tries = 0
        while await self._run(access) and self.state.get('identity'):
            self.resting = True
            await asyncio.sleep(CONNECT_AGAIN[min(tries, len(CONNECT_AGAIN) - 1)] * random.uniform(0.8, 1.2))
            self.resting = False
            tries += 1
            self.phase = 'connecting'  # the reason stays shown until it is linked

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
        """From the owner's page (a worker thread): connect to `site`, asking for approval there if needed. A link that
        failed or was left may connect to another address: it holds nothing at the old one (its proof is forgotten)."""
        site = site_url(site)
        if self.state.get('site') and self.state.get('site') != site:
            if self.phase not in ('off', 'error'):
                raise ValueError('Disconnect from the current site first.')
            self.state.update(identity=None, installation=None)
            for kept in (self.folder / ACCESS_FILE, *self.folder.glob('*-signin.json')):
                kept.unlink(missing_ok=True)
            self.access = None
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

    async def _run(self, access=None) -> bool:
        """One connection to the site, until it ends. True when the site could not be reached or wasn't ready."""
        import httpx
        import uvicorn
        from contextlib import nullcontext
        try:
            access = access or self._site_access(self.state.get('site'))
            self.access = access
            async with httpx.AsyncClient(timeout=30, verify=client_context(), headers=link_headers()) as client:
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
                    self._worked('connect')
                    while not serving.done():
                        try:
                            await self.refresh_card()
                        except Exception as error:  # tried again at the next round
                            self._failed('card', 'Refreshing the Plaza card', error)
                        else:
                            self._worked('card')
                        await self.declare_children()
                        await asyncio.wait({serving}, timeout=REFRESH_SECONDS)
                finally:
                    fresh.cancel()
                    await asyncio.gather(fresh, return_exceptions=True)
        except asyncio.CancelledError:
            raise
        except Exception as error:
            # Said once, not at every try.
            self._failed('connect', 'Connecting this computer to Plaza', error)
            self.error = plain_error(error, self.state.get('site') or '')
            self.phase = 'error'
            return no_answer(error)
        finally:
            await self._stop_agent()
            if self.phase != 'error':
                self.phase = 'off'
        return False

    def _renew_failed(self, error):
        self.error = f'Renewing the site session failed: {error}'[:300]

    async def _stop_agent(self):
        agent, server, serving = self.link_agent, self.server, self.serving
        self.link_agent = self.server = self.serving = None
        if agent is not None:
            helper = getattr(agent, '_pipeline_helper', None)
            if helper is not None:
                helper.stop()
            if self.leaving:
                await asyncio.to_thread(agent.leave_plaza, timeout=5)
            else:
                # The Manager stops, or the link failed: the site keeps this computer's agent (stopped once its
                # heartbeats end), so the next start registers the same agent. Leaving here deleted it there, and the
                # site then refused the kept identity with 403 (tw-001, 2026-12-03 and 12-04).
                agent.stop_plaza()
        if server is not None:
            server.should_exit = True
        if serving is not None and serving is not asyncio.current_task():
            await asyncio.wait({serving}, timeout=5)
        returns = getattr(self.access, 'returns', None)
        if returns is not None:
            await returns.close()

    async def _disconnect(self, forget: bool):
        self.leaving = forget
        task, self.task = self.task, None
        if task is not None and not task.done():
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
        await self._stop_agent()
        if forget and self.access is not None and hasattr(self.access, 'forget'):
            import httpx
            try:
                async with httpx.AsyncClient(timeout=15, verify=client_context(), headers=link_headers()) as client:
                    await self.access.forget(client)
            except Exception as error:  # an unreachable site: this computer forgets it anyway; the owner can revoke it there
                LOG.warning('Leaving the site failed: %s', error)
        self.access = None
        self.phase, self.error, self.published = 'off', '', ''
        self.failures = {}
        self.leaving = False
        if forget:
            self.state.update(site=None, identity=None, children_declared=None)

    def disconnect(self) -> dict:
        """From the owner's page: leave the site and forget its approval; connecting again asks for it again."""
        loop = self.loop
        if loop is None or not loop.is_running():
            raise RuntimeError('The Manager is starting; try again in a moment.')
        asyncio.run_coroutine_threadsafe(self._disconnect(True), loop).result(30)
        return self.status()

    async def close(self):
        """The Manager stops: stop talking to the site, which keeps this computer's agent; the approval and the agent's
        identity stay for the next start, which registers the same agent again."""
        await self._disconnect(False)

    # ----- the owner's choices (PlazaLinks keeps them for every site; it asks each link to refresh)
    def _refresh_soon(self):
        loop = self.loop
        if loop is not None and loop.is_running() and self.link_agent is not None:
            asyncio.run_coroutine_threadsafe(self._refresh(), loop)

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
        if path.startswith('/pair'):
            if operation != MANAGER_OPERATION or (method == 'GET') != (path == HELLO_PATH):
                raise PermissionError('Pairing through Plaza goes under the Manager\'s own operation.')
            if path != HELLO_PATH and not device:
                raise PermissionError('Only a signed request pairs through Plaza.')
        elif path.startswith('/manager/') or path == '/shared':
            if operation != MANAGER_OPERATION or not device:
                raise PermissionError('Only a paired device opens the Manager page through Plaza.')
        else:
            component = path.split('/')[2]
            granted, _level = parse_operation(operation)
            if granted != component:
                raise PermissionError('The grant is for another component.')
        return {'method': method, 'path': path, 'body': text, 'device': device}


class PlazaLinks:
    """Every site this computer is linked to (one PlazaLink a site), with the owner's choices for them all: the location
    label and the components switched on for Plaza (`plaza-links.json`). The door and the Manager's page use this."""

    def __init__(self, agent, door, folder, *, heartbeat: Optional[float] = None, clock=time.time):
        self.agent, self.door = agent, door
        self.folder = Path(folder)
        self.heartbeat, self.clock = heartbeat, clock
        self.loop: Optional[asyncio.AbstractEventLoop] = None
        self.lock = threading.RLock()
        self._move_single_link()
        self.state = LinkState(self.folder, LINKS_FILE)
        self.links: dict[str, PlazaLink] = {}
        for site in self.state.get('sites') or []:
            try:
                site = site_url(site)
            except ValueError:
                continue
            if (self.folder / SITES / site_key(site) / STATE_FILE).exists() and site not in self.links:
                self.links[site] = self._link(site)

    def _move_single_link(self):
        """The layout before several sites: one link's files right in the folder. They move into `sites/<key>/`."""
        single = self.folder / STATE_FILE
        if (self.folder / LINKS_FILE).exists() or not single.exists():
            return
        try:
            old = json.loads(single.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            old = {}
        old = old if isinstance(old, dict) else {}
        common = {key: old[key] for key in ('location', 'shared') if key in old}
        try:
            site = site_url(old.get('site')) if old.get('site') else ''
        except ValueError:
            site = ''
        if site:
            target = self.folder / SITES / site_key(site)
            target.mkdir(parents=True, exist_ok=True, mode=0o700)
            for item in list(self.folder.iterdir()):
                if item.is_file() and item.name not in (LINKS_FILE, STATE_FILE):
                    item.replace(target / item.name)
            _write_private(target / STATE_FILE, {key: old[key] for key in ('site', 'identity', 'installation', 'plaza') if key in old})
            common['sites'] = [site]
        _write_private(self.folder / LINKS_FILE, {'shared': [], **common})
        single.unlink(missing_ok=True)

    def read(self, kind: str, refs=(), request=None) -> dict:
        """For a program on this computer (`mas_read_plaza`, from a worker thread): the read on the first connected site
        that answers, in the order the sites are listed. `sources` asks every connected site and names each source's
        site; `spec` asks only the site its request names."""
        loop = self.loop
        if loop is None or not loop.is_running():
            raise RuntimeError('The Manager is starting; try again in a moment.')
        try:
            running = asyncio.get_running_loop()
        except RuntimeError:
            running = None
        if running is loop:  # never wait on the loop the read itself runs on
            raise RuntimeError('A Plaza read cannot be waited for here.')
        with self.lock:
            links = [self.links[site] for site in self.state.get('sites') or [] if site in self.links and self.links[site].reading()]
        if not links:
            raise ValueError('This computer is not connected to a Plaza. Connect it in Retis MAS Manager first.')
        wait = lambda link: asyncio.run_coroutine_threadsafe(link.read(kind, refs, request=request), loop).result(READ_TIMEOUT * (MAX_CONSULTANTS + 1))
        if kind == 'sources':
            sites, failed = [], ''
            for link in links:
                site = str(link.state.get('site') or '')
                try:
                    listed = wait(link).get('sources') or []
                except Exception as error:  # a site that can't answer now leaves the others
                    failed = plain_error(error, site)
                    continue
                sites.append({'site': site, 'sources': listed})
            if not sites:
                raise ValueError(failed or 'No Plaza answered.')
            return {'sites': sites}
        if kind == 'spec':
            wanted = str((request or {}).get('site') or '').rstrip('/')
            links = [link for link in links if str(link.state.get('site') or '').rstrip('/') == wanted]
            if not links:
                raise ValueError('This computer is not connected to that Plaza now. Connect it in Retis MAS Manager first.')
        failed = ''
        for link in links:
            try:
                return asyncio.run_coroutine_threadsafe(link.read(kind, refs, request=request), loop).result(READ_TIMEOUT * (MAX_CONSULTANTS + 1))
            except Exception as error:
                failed = plain_error(error, link.state.get('site') or '')
        raise ValueError(failed or 'No Plaza answered.')

    # ----- the owner's other computers through Pipeline (P3), on the Manager's loop
    def _connected(self) -> list[PlazaLink]:
        with self.lock:
            return [self.links[site] for site in self.state.get('sites') or [] if site in self.links and self.links[site].reading()]

    async def other_managers(self) -> list[dict]:
        """The owner's other Managers every connected site lists, each once (the first site that lists it, in the order
        the sites are listed). A site whose search fails is left out, and shows it as its error until it works again."""
        rows, seen = [], set()
        for link in self._connected():
            try:
                found = await link.other_managers()
            except Exception as error:
                link._failed('managers', 'Finding your other computers', error)
                continue
            link._worked('managers')
            for row in found:
                if row['manager'] not in seen:
                    seen.add(row['manager'])
                    rows.append(row)
        return rows

    async def relay_to(self, manager_id: str, request, *, timeout: float = 45.0, limit: int = MAX_RELAY_ANSWER,
                       **device_key) -> tuple[int, bytes]:
        """One door request to the owner's other computer whose Manager is `manager_id`, through the first connected
        site that lists it and reaches it. `request(row)` gives (operation, method, path, content, device) for a site's
        row (its reads pick the level); its answer is read up to `limit` bytes. RelayUnavailable when no site does,
        RelayRefused as Plaza refused it."""
        last = None
        for link in self._connected():
            try:
                row = next((row for row in await link.other_managers() if row['manager'] == manager_id), None)
            except Exception:
                continue
            if row is None:
                continue
            operation, method, path, content, device = request(row)
            try:
                return await link.relay_to(row['link'], operation, method, path, content, device, timeout=timeout,
                                           limit=limit, **device_key)
            except RelayUnavailable as error:
                last = error
        raise last or RelayUnavailable('No site this computer is connected to lists that computer now.')

    def push(self, token: str, grant: str, done=None) -> bool:
        """Start Plaza's fixed device push through the first connected site (Plaza's device push); never waits.
        `done(status)` hears 'sent', 'gone' (forget this token) or 'failed'. False when no site is connected."""
        loop = self.loop
        if loop is None or not loop.is_running():
            return False
        with self.lock:
            links = [self.links[site] for site in self.state.get('sites') or [] if site in self.links and self.links[site].reading()]
        if not links:
            return False
        future = asyncio.run_coroutine_threadsafe(links[0].push(token, grant), loop)

        def finished(result):
            try:
                status = result.result()
            except Exception as error:
                LOG.warning('A device push did not go: %s', type(error).__name__)
                status = 'failed'
            if done:
                done(status)
        future.add_done_callback(finished)
        return True

    def _delivering(self, site: str = '') -> Optional[PlazaLink]:
        """The connected link that delivers off the computer: the one on `site` when a window names it, else the first
        connected site in the order they are listed."""
        with self.lock:
            links = [self.links[item] for item in self.state.get('sites') or [] if item in self.links and self.links[item].reading()]
        if site:
            try:
                site = site_url(site)
            except ValueError:
                return None
            return next((link for link in links if link.state.get('site') == site), None)
        return links[0] if links else None

    def deliver(self, message: dict, *, account: str = '', site: str = '') -> dict:
        """For `mas_notify` (a worker thread): the notice to the site's delivery agent through the link; each
        destination's state. 'offline' when no link is connected, 'other-account' when the window that made the
        notice is signed in to another account or another Plaza than the link's."""
        every = lambda state: {key: state for key in message['destinations']}
        loop = self.loop
        if loop is None or not loop.is_running():
            return every('offline')
        link = self._delivering(site)
        if link is None:
            return every('other-account' if site and self._delivering() is not None else 'offline')
        if account and account != link.account_id():
            return every('other-account')
        try:
            return {**every('failed'), **asyncio.run_coroutine_threadsafe(link.deliver(message), loop).result(READ_TIMEOUT * 2 + 5)}
        except Exception as error:
            LOG.warning('A notice did not reach %s: %s', DELIVERY_NAME, plain_error(error, link.state.get('site') or ''))
            return every('failed')

    def linked_destinations(self) -> list[dict]:
        """For `mas_notify_destinations` (a worker thread): the owner's linked destinations, read through the link."""
        loop = self.loop
        link = self._delivering()
        if loop is None or not loop.is_running() or link is None:
            raise ValueError('This computer is not connected to a Plaza. Connect it in Retis MAS Manager first.')
        try:
            return asyncio.run_coroutine_threadsafe(link.linked_destinations(), loop).result(READ_TIMEOUT * 2 + 5)
        except Exception as error:
            raise ValueError(plain_error(error, link.state.get('site') or '')) from error

    def relay_devices(self, site: str, method: str = 'GET', handle: str = '', body: Optional[dict] = None) -> dict:
        """From the owner's page (a worker thread): Plaza's devices for this computer's link on `site`, or one decision."""
        return self.owner_step(site, lambda link: link.relay_devices(method, handle, body))

    def owner_step(self, site: str, step) -> dict:
        """From the owner's page (a worker thread): `step(link)`, a coroutine of the link on `site`, on the link's loop."""
        loop = self.loop
        if loop is None or not loop.is_running():
            raise RuntimeError('The Manager is starting; try again in a moment.')
        with self.lock:
            link = self.links.get(site_url(site))
        if link is None:
            raise ValueError('This computer is not linked to that Plaza.')
        try:
            return asyncio.run_coroutine_threadsafe(step(link), loop).result(READ_TIMEOUT * 4 + 5)
        except ValueError:
            raise
        except Exception as error:
            raise ValueError(plain_error(error, site)) from error

    def _link(self, site: str) -> PlazaLink:
        link = PlazaLink(self.agent, self.door, self.folder / SITES / site_key(site), common=self,
                         heartbeat=self.heartbeat, clock=self.clock)
        link.loop = self.loop
        return link

    # ----- the owner's choices, for every site
    def computer(self) -> str:
        """This computer's name on every site, to paired devices and in Bonjour: the owner's, else its host name."""
        return self.location() or computer_name()

    def location(self) -> str:
        return self.state.get('location') or ''

    def shared(self) -> list[str]:
        return [component for component in self.state.get('shared') or [] if COMPONENT.match(str(component))]

    def is_shared(self, component: str) -> bool:
        return component in self.shared()

    def status(self) -> dict:
        with self.lock:
            links = list(self.links.values())
        return {'location': self.location(), 'computer': self.computer(), 'shared': self.shared(),
                'links': [{key: value for key, value in link.status().items() if key not in ('location', 'computer', 'shared')}
                          for link in links]}

    def set_location(self, value) -> dict:
        """Name this computer (empty: its host name again). Each site, the page and Bonjour take the new name."""
        self.state.update(location=label(value, 'name'))
        self._refresh_all()
        announce = getattr(self.door, 'announce_again', None)
        loop = getattr(self, 'loop', None)
        if announce is not None and loop is not None and loop.is_running():
            asyncio.run_coroutine_threadsafe(announce(), loop)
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
        self._refresh_all()
        return self.status()

    def _refresh_all(self):
        with self.lock:
            links = list(self.links.values())
        for link in links:
            link._refresh_soon()

    # ----- linking and leaving, a site at a time
    def connect(self, site: str, *, access=None) -> dict:
        """Link this computer to `site` too (the owner approves it there), or try again where a link failed."""
        site = site_url(site)
        with self.lock:
            link = self.links.get(site)
            if link is None:
                if len(self.links) >= MAX_SITES:
                    raise ValueError(f'This computer links to at most {MAX_SITES} Plazas.')
                link = self.links[site] = self._link(site)
                self.state.update(sites=list(self.links), left=[item for item in self.state.get('left') or [] if item != site])
        if link.phase in ('off', 'error'):
            link.connect(site, access=access)
        return self.status()

    def left(self, site: str) -> bool:
        """Whether the owner left `site` on the Manager's page: a sign-in in the Terminal doesn't link it again."""
        return site_url(site) in (self.state.get('left') or [])

    def disconnect(self, site: Optional[str] = None, *, by_owner: bool = False) -> dict:
        """Leave `site` and forget its approval there (with one site linked, that one). `by_owner`: on the Manager's page."""
        with self.lock:
            if site is None:
                if len(self.links) != 1:
                    raise ValueError('Choose the Plaza to leave.')
                site = next(iter(self.links))
            site = site_url(site)
            link = self.links.get(site)
            if link is None:
                raise ValueError('This computer is not linked to that Plaza.')
        if link.loop is not None and link.loop.is_running():
            link.disconnect()
        with self.lock:
            self.links.pop(site, None)
            left = [item for item in self.state.get('left') or [] if item != site]
            self.state.update(sites=list(self.links), left=[*left, site] if by_owner else left)
        shutil.rmtree(link.folder, ignore_errors=True)
        return self.status()

    async def start(self):
        self.loop = asyncio.get_running_loop()
        with self.lock:
            links = list(self.links.values())
        for link in links:
            await link.start()

    async def close(self):
        with self.lock:
            links = list(self.links.values())
        for link in links:
            await link.close()
