"""This computer's local resources as a Terminal uses them: found by Bonjour, used at once, no pairing or tokens.

Every resource listens on 127.0.0.1 (`service.py`). The client keeps no records: what Bonjour lists now is what
exists, and each resource's description (operations, streams, agent views, Phemas) is read again at most once a
minute, so an updated resource shows its changes without anything else to do.

A row may also be a resource a paired computer shares with this device (`paired.py`): it carries a `session` (HTTPS
pinned to that computer's Retis MAS Manager, every request signed by this device's key), its `url` through the
Manager's door, and its `origin` on that computer, which stays its identity (what its view manifests name).

One resource may be reachable more than one way (`discovery.routes`): on a paired computer on this network, and the
same program through Plaza (`relay.py`). A request goes the first way; when that does not answer, the next (Alvin,
2026-12-02: "make it retry through Plaza when the LAN call fails"). A route that did not answer is tried after the
others for RETRY_LATER seconds. A call moves on only when it never reached the program (no connection), so a call is
never run twice; a read also moves on when its answer was lost on the way.

A call or stream may name the Plaza account signed in to the window that asked (`caller`): the program on this
computer then gets it in a signed note when it shows a key this Terminal has (`terminal_key.py`, Office LLM phase 5).
Only a route to the program on this computer carries the note; a paired computer's or one through Plaza never does.
"""
import asyncio
import json
import time
from contextlib import asynccontextmanager
from urllib.parse import urlsplit

import httpx
from fastapi import HTTPException
from .discovery import Discovery, PROTOCOL
from .service import CALLER_SECONDS, LOCAL_CALLER_HEADER, UNCHECKED
from .binding import BoundDiscovery
from .terminal_key import TerminalKeys, own

UNREACHABLE = 'Local resource is not responding. Check that it is running, then try again.'
# The request never left: no connection was made, so another route cannot run it twice.
NOT_SENT = (httpx.ConnectError, httpx.ConnectTimeout, httpx.PoolTimeout)
# A route that did not answer is tried after the others for this long.
RETRY_LATER = 30
# A resource's description is read again at most this often.
DESCRIBE_EVERY = 60
VIEW_PREFIX = '/local/v2/views/'
# How long a call waits for a word of its answer, and the most a program on this computer may ask for one of its
# operations (`operation_seconds` in its description), such as a model there that takes minutes to answer.
CALL_SECONDS, LONGEST_CALL_SECONDS = 120, 240


def call_seconds(described, operation) -> float:
    """How long to wait for this operation: what the program says it may take, within LONGEST_CALL_SECONDS and a little
    more, so the program's own refusal arrives first; CALL_SECONDS when it says nothing."""
    meta = (described.get('resource') or {}).get('meta')
    declared = meta.get('operation_seconds') if isinstance(meta, dict) else None
    asked = declared.get(operation) if isinstance(declared, dict) else None
    if type(asked) not in (int, float) or not asked > CALL_SECONDS:
        return CALL_SECONDS
    return min(asked, LONGEST_CALL_SECONDS) + 5


class Unreachable(HTTPException):
    """One route to a local resource did not answer; `sent` says whether the request may have reached it."""

    def __init__(self, sent: bool):
        super().__init__(503, UNREACHABLE)
        self.sent = sent


class ReadTooLate(HTTPException):
    """The program's 403 for a note it read more than CALLER_SECONDS after it was signed, as on a busy computer. It says
    nothing about who asked, and the program did nothing with the call, so it can be sent again with a new note."""

    def __init__(self):
        super().__init__(403, UNCHECKED)


class LocalClients:
    def __init__(self, discovery=None, binding=None):
        """`binding` (a Terminal's `binding.ManagerBinding`): the Terminal sees only its own MAS Manager and that
        MAS Manager's programs, and signs notes with its key. Programs that use other programs pass none."""
        discovery = discovery or Discovery()
        self.discovery = BoundDiscovery(discovery, binding) if binding is not None else discovery
        self.described = {}
        self.missed = {}  # {(resource id, route url): when that route last did not answer}
        self.terminal_keys = TerminalKeys(self, binding)

    async def start(self):
        await self.discovery.start()

    async def close(self):
        await self.discovery.close()

    def _row(self, id):
        row = next((r for r in self.discovery.resources() if r['id'] == id), None)
        if row is None:raise HTTPException(404, 'This local resource is not running on this computer.')
        return row

    def _routes(self, id):
        """Each way to reach this resource, in the order to try them; one that did not answer a moment ago goes last."""
        routes = getattr(self.discovery, 'routes', None)
        rows = list(routes(id)) if routes else [row for row in self.discovery.resources() if row['id'] == id][:1]
        if not rows:raise HTTPException(404, 'This local resource is not running on this computer.')
        now = time.monotonic()
        return sorted(rows, key=lambda row: now - self.missed.get((id, row['url']), now - RETRY_LATER) < RETRY_LATER)

    async def _each(self, id, attempt, *, repeatable):
        """`attempt(row)` on each route in turn until one answers. It moves on when the request never left, and for a
        read (`repeatable`) also when its answer was lost; the last route's failure is raised."""
        routes = self._routes(id)
        for index, row in enumerate(routes):
            try:
                value = await attempt(row)
            except Unreachable as error:
                self._missed(id, row)
                if index == len(routes) - 1 or (error.sent and not repeatable):raise
                continue
            self.missed.pop((id, row['url']), None)
            return value

    def _missed(self, id, row):
        self.missed[(id, row['url'])] = time.monotonic()
        while len(self.missed) > 256:self.missed.pop(next(iter(self.missed)))

    @staticmethod
    @asynccontextmanager
    async def _client(row, timeout=CALL_SECONDS):
        """An independent client: never inherits Plaza sessions, vendor credentials, ambient proxies or redirects. For a
        paired computer's resource, pinned to that computer's certificate."""
        session = (row or {}).get('session')
        # tls: loopback (a resource on this computer: plain HTTP to 127.0.0.1)
        client = await session.client(timeout) if session else httpx.AsyncClient(trust_env=False, follow_redirects=False, timeout=timeout)
        async with client:
            yield client

    @staticmethod
    def _headers(row, method, url, content):
        headers = {'content-type': 'application/json'} if content is not None else {}
        session = (row or {}).get('session')
        if session:
            parts = urlsplit(url)
            headers.update(session.sign(method, parts.path, content or b'', parts.query))
        return headers

    async def request(self, url, path, *, body=None, method='POST', limit=16_000_000, raw=False, row=None, note=None, seconds=CALL_SECONDS):
        """`note` signs the exact body for the account that asked (TerminalKeys.signer); only a route to the program
        on this computer carries it."""
        content = json.dumps(body, separators=(',', ':')).encode() if body is not None else None
        headers = self._headers(row, method, url + path, content)
        signed = None
        if note and own(row):
            signed = int(time.time())  # the note's own time is in whole seconds
            headers[LOCAL_CALLER_HEADER] = note(content or b'')
        try:
            async with self._client(row, seconds) as client:
                async with client.stream(method, url + path, content=content, headers=headers) as response:
                    content = bytearray()
                    async for chunk in response.aiter_bytes():
                        content.extend(chunk)
                        if len(content) > limit:raise HTTPException(502, 'Local resource response exceeds limit.')
                    if not response.is_success:
                        detail = 'Local resource refused this request.'
                        try:detail = json.loads(content).get('detail') or detail
                        except (ValueError, AttributeError):pass
                        if (signed is not None and response.status_code == 403 and detail == UNCHECKED
                                and time.time() - signed > CALLER_SECONDS):raise ReadTooLate()
                        raise HTTPException(response.status_code, detail)
                    return bytes(content) if raw else json.loads(content)
        except httpx.TransportError as exc:
            raise Unreachable(not isinstance(exc, NOT_SENT)) from exc

    def resources(self):
        """What discovery lists now: {status, resources: [{id, name, kind, url, online}]}."""
        return {'status': self.discovery.status,
                'resources': [{**{k: v for k, v in row.items() if k != 'session'}, 'online': True} for row in self.discovery.resources()]}

    def running(self, id):
        return any(row['id'] == id for row in self.discovery.resources())

    def last_known(self, id):
        """The name and kind a resource last described itself with while this Terminal ran, or None. Kept in memory only,
        so a message can name a program after it stops answering."""
        cached = self.described.get(id)
        return {'name': cached[1]['name'], 'kind': cached[1]['kind'], 'computer': cached[1].get('computer', '')} if cached else None

    async def describe(self, id, *, force=False):
        """The resource's own description, read again when it is a minute old (or `force`)."""
        cached = self.described.get(id)
        if (cached and not force and time.monotonic() - cached[0] < DESCRIBE_EVERY
                and cached[1]['url'] in {row['url'] for row in self._routes(id)}):
            return cached[1]

        async def read(row):
            return row, await self.request(row['url'], '/local/v2/resource', method='GET', row=row)
        row, value = await self._each(id, read, repeatable=True)
        if not isinstance(value, dict) or value.get('id') != id or value.get('protocol') != PROTOCOL:
            raise HTTPException(409, 'A different program answers at this local resource\'s address.')
        name = value.get('name') or row['name']
        if (row.get('relay') or row.get('paired')) and row.get('computer'):
            from .relay import at_name
            # Another computer's component, named for where it runs: its owner's location label, else the computer.
            name = at_name(name, row.get('location') or row['computer'])
        described = {'id': id, 'name': name, 'kind': value.get('kind') or row['kind'],
                     'url': row['url'], 'operations': list(value.get('operations') or []),
                     'streams': list(value.get('streams') or []), 'resource': value.get('resource') or {},
                     'phemas': [p for p in value.get('phemas') or [] if isinstance(p, dict)],
                     # The key this program on this computer checks the Terminal's notes with (terminal_key.py).
                     **({'caller': value['caller']} if own(row) and isinstance(value.get('caller'), dict) else {}),
                     # On this computer: a MAS Manager's own name, and the MAS Manager that runs this program
                     # (discovery.mas_manager_fields), from its advert.
                     **({key: row[key] for key in ('label', 'runBy') if row.get(key)} if own(row) else {}),
                     # A paired computer's resource: which computer shares it (`paired`, its Manager's id) and its name.
                     **({'paired': row['paired'], 'computer': row.get('computer', '')} if row.get('paired') else {}),
                     # Another computer's resource reached through Plaza (relay.py): its Manager's link agent and place.
                     **({'relay': row['relay'], 'computer': row.get('computer', ''), 'location': row.get('location', ''),
                         **({'manager': row['manager']} if row.get('manager') else {})} if row.get('relay') else {})}
        self.described[id] = (time.monotonic(), described)
        while len(self.described) > 256:self.described.pop(next(iter(self.described)))
        return described

    async def all_described(self):
        """Every running resource's description; one that does not answer now is left out."""
        rows = self.discovery.resources()
        results = await asyncio.gather(*(self.describe(row['id']) for row in rows), return_exceptions=True)
        return [value for value in results if isinstance(value, dict)]

    async def view_origin(self, id):
        """The resource's origin: what a local publisher's view manifest must name as its origin (for a paired computer's
        resource, its address on that computer, not the door it is reached through)."""
        row = self._row(id)
        return row.get('origin') or row['url']

    async def view_file(self, id, path, limit):
        """One immutable agent-view file the resource serves at `path` (under /local/v2/views/), as bytes."""
        if (not isinstance(path, str) or not path.startswith(VIEW_PREFIX)
                or any(mark in path for mark in ('..', '\\', '%', '#', '?', '//'))):
            raise HTTPException(422, 'Invalid local view file path.')
        try:
            return await self._each(id, lambda row: self.request(row['url'], path, method='GET', limit=limit, raw=True, row=row),
                                    repeatable=True)
        except HTTPException as exc:
            if exc.status_code == 503:raise
            if exc.status_code == 502 and 'limit' in str(exc.detail):
                raise HTTPException(502, 'Local view file exceeds its declared size.') from exc
            raise HTTPException(502, 'Local resource did not serve this view file.') from exc

    async def phema(self, id, phema_id):
        """One Phema the resource ships: {id, name, revision, digest, phema}."""
        value = await self._each(id, lambda row: self.request(row['url'], '/local/v2/phemas/' + phema_id, method='GET', row=row),
                                 repeatable=True)
        if not isinstance(value, dict) or value.get('id') != phema_id or not isinstance(value.get('phema'), dict):
            raise HTTPException(502, 'Local resource did not return that Phema.')
        return value

    async def stream(self, id, operation, parameters, caller=None):
        """`caller`, the account signed in to the window that asked ({id, name, owner}), goes to the program on this
        computer in a signed note when it has the key (as `call`)."""
        described = await self.describe(id)
        if operation not in described['streams']:raise HTTPException(403, 'This resource has no such stream.')
        content = json.dumps({'operation': operation, 'parameters': parameters}, separators=(',', ':')).encode()
        note = await self.terminal_keys.signer(described, caller)
        routes = self._routes(id)
        for index, row in enumerate(routes):
            url = row['url'] + '/local/v2/stream'
            headers = self._headers(row, 'POST', url, content)
            if note and own(row):
                headers[LOCAL_CALLER_HEADER] = note(content)
            try:
                async with self._client(row, 30) as client:
                    async with client.stream('POST', url, content=content, headers=headers) as response:
                        response.raise_for_status()
                        async for line in response.aiter_lines():
                            if len(line) > 500_000:raise ValueError('Stream event exceeds limit.')
                            if line.startswith('data:'):
                                yield json.loads(line[5:])
                self.missed.pop((id, row['url']), None)
                return
            except NOT_SENT:  # no connection, so nothing was delivered yet: the next route
                self._missed(id, row)
                if index == len(routes) - 1:raise

    async def call(self, id, operation, parameters, caller=None):
        """`caller`, the account signed in to the window that asked ({id, name, owner}), goes to the program on this
        computer in a signed note when it shows a key this Terminal has; otherwise the call is this computer's."""
        described = await self.describe(id)
        if operation not in described['operations']:raise HTTPException(403, 'This resource has no such operation.')
        body = {'operation': operation, 'parameters': parameters}
        note = await self.terminal_keys.signer(described, caller)
        longer = call_seconds(described, operation)
        return await self._each(id, lambda row: self.request(row['url'], '/local/v2/call', body=body, row=row, note=note,
                                                             seconds=longer if own(row) else CALL_SECONDS),
                                repeatable=False)
