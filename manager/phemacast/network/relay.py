"""Another computer's local resources, reached through Pipeline: its Manager's Plaza link relays each request.

A computer's resource manager (Retis MAS Manager) may register a link agent with a Plaza for the resources its owner
switches on there. The link's card names the computer (`meta.computer`: its name and the owner's location label) and
lists each shared resource with what a Terminal needs to use it as it uses one on its own computer
(`meta.mas_manager.components`: component, resource id, name, kind, its origin on that computer, and which operations
only read). The link takes no inbound connections: a caller reaches it through Pipeline under Plaza's connection grant.

Every request is one relay call, `POST /use_practice/local_component`, whose pulse name is the operation Plaza grants:
`<component>:read` for the resource's description, Phemas, views and the operations that only read, and
`<component>:write` for the rest (Plaza decides per account, from the roles the owner attached to the link's
`<component>: Read` and `<component>: Write` groups). Its parameters carry the request as the computer's paired-device
door takes it: `{method, path, body}` with a path such as `/components/<component>/local/v2/call`, and, for a paired
device, the device's signature of that request (`device`), which the door checks with the device's role.

`RelaySession` stands in for a paired computer's `PairedSession` (`paired.py`): its `client()` sends every request
through the relay, so `client.LocalClients` uses a relayed resource as it uses any other.
"""
from __future__ import annotations

import json
import re
from contextlib import AsyncExitStack
from typing import Callable, Optional

import httpx

from .discovery import PROTOCOL as LOCAL_PROTOCOL

RELAY_PATH = '/use_practice/local_component'
PULSE = 'local_component'
LEVELS = ('read', 'write')
# A paired device's own requests (its Manager page, what the computer shares with it): the device's role decides.
MANAGER_OPERATION = 'manager:device'
COMPONENT = re.compile(r'^[a-z0-9][a-z0-9-]{0,54}$')
RESOURCE_ID = re.compile(r'^[a-zA-Z0-9_-]{8,80}$')
ORIGIN = re.compile(r'^http://127\.0\.0\.1:\d{4,5}$')
# What a relayed resource's address looks like to the Terminal: never resolvable, only this module's transport uses it.
HOST_SUFFIX = '.relay.invalid'
MAX_RELAY_BODY = 1_000_000


def at_name(name: str, computer: str) -> str:
    """How a Terminal names another computer's component: `LLM@MacMini` for Local LLM there (Alvin, 2026-12-01: "use
    LLM@AlvinMini1 to indicate it's location"). Callers pass the location its owner set in Retis MAS Manager, else the
    computer's name. "Local" is left out: it is not local here."""
    short = re.sub(r'^local\s+', '', str(name or '').strip(), flags=re.IGNORECASE) or str(name or '')
    place = re.sub(r'\.local$', '', str(computer or '').strip(), flags=re.IGNORECASE)  # its Bonjour name, without .local
    return f'{short}@{place}'[:120] if place else str(name or '')


def operation_name(component: str, level: str) -> str:
    return f'{component}:{level}'


def parse_operation(name) -> tuple[str, str]:
    """(component, level) of a relay operation such as `local-rss:read`; ('', '') when it names none."""
    component, _, level = str(name or '').rpartition(':')
    return (component, level) if COMPONENT.match(component) and level in LEVELS else ('', '')


def operation_for(method: str, path: str, content: bytes, reads) -> str:
    """The operation Plaza must grant for one door-style request."""
    if path == '/shared' or path.startswith('/manager/'):
        return MANAGER_OPERATION
    parts = path.split('/')
    if len(parts) < 3 or parts[1] != 'components' or not COMPONENT.match(parts[2]):
        raise ValueError('Not a request to a shared component.')
    component = parts[2]
    if method == 'GET':
        return operation_name(component, 'read')
    try:
        value = json.loads(content or b'{}')
    except ValueError:
        value = {}
    operation = value.get('operation') if isinstance(value, dict) else None
    parameters = value.get('parameters') if isinstance(value, dict) else None
    parameters = parameters if isinstance(parameters, dict) else {}
    inner = parameters.get('operation')
    reads = set(reads or ())
    # As the door names the call: the pulse's action when a group names actions of that pulse, else the pulse.
    if isinstance(inner, str) and inner and any(name.startswith(f'{operation}:') for name in reads):
        read = f'{operation}:{inner}' in reads
    else:
        read = operation in reads
    return operation_name(component, 'read' if read and 'supplied_data' not in parameters else 'write')


def relay_body(operation: str, method: str, path: str, content: bytes, device: str = '') -> dict:
    return {'msg_type': 'get_pulse_data',
            'content': {'pulse_name': operation, 'params': {'request': {
                'method': method, 'path': path, 'body': (content or b'').decode('utf-8'),
                **({'device': device} if device else {})}}}}


class _Answer(httpx.AsyncByteStream):
    def __init__(self, response: httpx.Response, stack: AsyncExitStack):
        self.response, self.stack = response, stack

    async def __aiter__(self):
        if hasattr(self.response, '_content'):  # an answer already read (nothing left to stream)
            yield self.response.content
            return
        async for chunk in self.response.aiter_raw():
            yield chunk

    async def aclose(self):
        await self.stack.aclose()


class RelayTransport(httpx.AsyncBaseTransport):
    """httpx transport sending each door-style request as one relay call.

    `open_stream(operation, body, timeout)` is an async context manager that yields the link's streaming answer to the
    relay call (the Terminal's: Plaza's grant for `operation`, then Pipeline). A request a paired device signed keeps
    its signature (`X-Retis-Device`), which the relay carries for the door to check."""

    def __init__(self, open_stream: Callable, reads=(), *, timeout: float = 120.0):
        self.open_stream, self.reads, self.timeout = open_stream, tuple(reads or ()), timeout

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        content = await request.aread()
        if len(content) > MAX_RELAY_BODY:
            raise httpx.RequestError('The request is too large to relay.', request=request)
        method, path = request.method, request.url.path
        if method not in ('GET', 'POST') or request.url.query:
            raise httpx.RequestError('Only plain reads and calls are relayed.', request=request)
        operation = operation_for(method, path, content, self.reads)
        body = relay_body(operation, method, path, content, request.headers.get('x-retis-device', ''))
        stack = AsyncExitStack()
        try:
            answer = await stack.enter_async_context(self.open_stream(operation, body, self.timeout))
        except BaseException:
            await stack.aclose()
            raise
        return httpx.Response(answer.status_code, headers=[(k, v) for k, v in answer.headers.items()
                                                            if k.lower() not in ('content-length', 'transfer-encoding')],
                              stream=_Answer(answer, stack), request=request)


class RelaySession:
    """A computer's link as a Terminal reaches it through Pipeline; `sign` adds a paired device's signature when the
    device has one for that computer (`signer`), else nothing (the account's grant alone decides)."""

    def __init__(self, open_stream: Callable, reads=(), *, signer=None, base: str = ''):
        self.open_stream, self.reads, self.signer = open_stream, tuple(reads or ()), signer
        self.base = base

    async def client(self, timeout=120):
        return httpx.AsyncClient(transport=RelayTransport(self.open_stream, self.reads, timeout=timeout),
                                 trust_env=False, follow_redirects=False, timeout=timeout)

    def sign(self, method: str, path: str, body: bytes = b'', query: str = '') -> dict:
        return self.signer.sign(method, path, body, query) if self.signer is not None else {}

    async def send(self, method: str, path: str, body=None, *, timeout=10) -> dict:
        """As `PairedSession.send`: one request, its JSON answer, or an error naming why it was refused."""
        content = json.dumps(body, separators=(',', ':')).encode() if body is not None else b''
        headers = self.sign(method, path, content)
        if body is not None:
            headers['content-type'] = 'application/json'
        async with await self.client(timeout) as client:
            answer = await client.request(method, self.base + path, content=content or None, headers=headers)
        try:
            value = answer.json()
        except ValueError:
            value = {}
        if answer.status_code >= 400:
            raise RelayError(str((value or {}).get('detail') or 'The computer refused this request.'), answer.status_code)
        return value


class RelayError(RuntimeError):
    def __init__(self, message, status=None):
        super().__init__(message)
        self.status = status


def link_card(entry: dict) -> Optional[dict]:
    """A Plaza directory entry's link description: {agent, computer, location, manager, components}, or None."""
    card = entry.get('card') if isinstance(entry.get('card'), dict) else {}
    meta = entry.get('meta') if isinstance(entry.get('meta'), dict) else card.get('meta') if isinstance(card.get('meta'), dict) else {}
    manager = meta.get('mas_manager') if isinstance(meta.get('mas_manager'), dict) else None
    if manager is None or manager.get('relay') != PULSE:
        return None
    computer = meta.get('computer') if isinstance(meta.get('computer'), dict) else {}
    return {'agent': str(entry.get('id') or entry.get('agent_id') or ''),
            'computer': _text(computer.get('name'), 80) or _text(entry.get('name'), 80),
            'location': _text(computer.get('location'), 40), 'manager': _text(manager.get('id'), 80),
            'components': [item for item in manager.get('components') or [] if isinstance(item, dict)][:64]}


def _text(value, limit: int) -> str:
    text = str(value or '').strip()
    return '' if any(ord(c) < 32 for c in text) else text[:limit]


def base_url(agent_id: str) -> str:
    safe = re.sub(r'[^a-z0-9-]', '-', str(agent_id).lower())[:60].strip('-') or 'link'
    return f'https://{safe}{HOST_SUFFIX}'


def component_rows(link: dict, open_stream: Callable) -> list[dict]:
    """The rows a Terminal lists for one link's shared components, each used through the relay, its identity still its
    origin on that computer (what its view manifests name)."""
    rows = []
    base = base_url(link['agent'])
    for item in link['components']:
        component, identity, origin = str(item.get('component') or ''), str(item.get('resourceId') or ''), str(item.get('origin') or '')
        if not COMPONENT.match(component) or not RESOURCE_ID.match(identity) or not ORIGIN.match(origin):
            continue
        reads = [str(name)[:200] for name in item.get('reads') or [] if isinstance(name, str)][:200]
        rows.append({'id': identity, 'name': at_name(_text(item.get('name'), 80) or identity, link['location'] or link['computer']),
                     'kind': _text(item.get('kind'), 48),
                     'protocol': LOCAL_PROTOCOL, 'url': f'{base}/components/{component}', 'origin': origin,
                     'session': RelaySession(open_stream, reads, base=base), 'computer': link['computer'],
                     'location': link['location'], 'relay': link['agent'],
                     # Its computer's Retis MAS Manager: which computer it is, also when this device paired with it.
                     **({'manager': link['manager']} if link.get('manager') else {})})
    return rows


class RelayDiscovery:
    """Local discovery (this computer's own resources, then paired computers') with the relayed rows of the account the
    current request acts for added last: an own or paired row wins an id clash, so a program this Terminal reaches
    directly is never replaced by a relay."""

    def __init__(self, inner, rows_for_current: Callable[[], list]):
        self.inner, self.rows_for_current = inner, rows_for_current

    @property
    def status(self):
        return getattr(self.inner, 'status', 'stopped')

    async def start(self):
        await self.inner.start()

    async def close(self):
        await self.inner.close()

    def resources(self):
        own = list(self.inner.resources())
        ids = {row['id'] for row in own}
        extra = []
        for row in self.rows_for_current() or ():
            if row['id'] not in ids:
                ids.add(row['id'])
                extra.append(row)
        return [*own, *extra]

    def routes(self, id):
        """Every way to reach one resource, in the order to try them: on this computer or a paired computer on this
        network (`inner`), then through Plaza, including the relay rows `resources` hides behind those."""
        inner = getattr(self.inner, 'routes', None)
        near = list(inner(id)) if inner else [row for row in self.inner.resources() if row['id'] == id]
        return [*near, *(row for row in self.rows_for_current() or () if row['id'] == id)]

    async def rescan(self):
        rescan = getattr(self.inner, 'rescan', None)
        if rescan is not None:
            await rescan()
        return self.resources()

    def __getattr__(self, name):
        return getattr(self.inner, name)
