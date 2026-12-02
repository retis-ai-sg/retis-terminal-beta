"""This computer's local resources as a Terminal uses them: found by Bonjour, used at once, no pairing or tokens.

Every resource listens on 127.0.0.1 (`service.py`). The client keeps no records: what Bonjour lists now is what
exists, and each resource's description (operations, streams, agent views, Phemas) is read again at most once a
minute, so an updated resource shows its changes without anything else to do.

A row may also be a resource a paired computer shares with this device (`paired.py`): it carries a `session` (HTTPS
pinned to that computer's Retis MAS Manager, every request signed by this device's key), its `url` through the
Manager's door, and its `origin` on that computer, which stays its identity (what its view manifests name).
"""
import asyncio
import json
import time
from contextlib import asynccontextmanager
from urllib.parse import urlsplit

import httpx
from fastapi import HTTPException
from .discovery import Discovery, PROTOCOL

UNREACHABLE = 'Local resource is not responding. Check that it is running, then try again.'
# A resource's description is read again at most this often.
DESCRIBE_EVERY = 60
VIEW_PREFIX = '/local/v2/views/'


class LocalClients:
    def __init__(self, discovery=None):
        self.discovery = discovery or Discovery()
        self.described = {}

    async def start(self):
        await self.discovery.start()

    async def close(self):
        await self.discovery.close()

    def _row(self, id):
        row = next((r for r in self.discovery.resources() if r['id'] == id), None)
        if row is None:raise HTTPException(404, 'This local resource is not running on this computer.')
        return row

    @staticmethod
    @asynccontextmanager
    async def _client(row, timeout=120):
        """An independent client: never inherits Plaza sessions, vendor credentials, ambient proxies or redirects. For a
        paired computer's resource, pinned to that computer's certificate."""
        session = (row or {}).get('session')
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

    async def request(self, url, path, *, body=None, method='POST', limit=16_000_000, raw=False, row=None):
        content = json.dumps(body, separators=(',', ':')).encode() if body is not None else None
        try:
            async with self._client(row) as client:
                async with client.stream(method, url + path, content=content,
                                         headers=self._headers(row, method, url + path, content)) as response:
                    content = bytearray()
                    async for chunk in response.aiter_bytes():
                        content.extend(chunk)
                        if len(content) > limit:raise HTTPException(502, 'Local resource response exceeds limit.')
                    if not response.is_success:
                        detail = 'Local resource refused this request.'
                        try:detail = json.loads(content).get('detail') or detail
                        except (ValueError, AttributeError):pass
                        raise HTTPException(response.status_code, detail)
                    return bytes(content) if raw else json.loads(content)
        except httpx.TransportError as exc:
            raise HTTPException(503, UNREACHABLE) from exc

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
        row = self._row(id)
        cached = self.described.get(id)
        if cached and not force and time.monotonic() - cached[0] < DESCRIBE_EVERY and cached[1]['url'] == row['url']:
            return cached[1]
        value = await self.request(row['url'], '/local/v2/resource', method='GET', row=row)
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
                     # A paired computer's resource: which computer shares it (`paired`, its Manager's id) and its name.
                     **({'paired': row['paired'], 'computer': row.get('computer', '')} if row.get('paired') else {}),
                     # Another computer's resource reached through Plaza (relay.py): its Manager's link agent and place.
                     **({'relay': row['relay'], 'computer': row.get('computer', ''), 'location': row.get('location', '')}
                        if row.get('relay') else {})}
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
        row = self._row(id)
        try:
            return await self.request(row['url'], path, method='GET', limit=limit, raw=True, row=row)
        except HTTPException as exc:
            if exc.status_code == 503:raise
            if exc.status_code == 502 and 'limit' in str(exc.detail):
                raise HTTPException(502, 'Local view file exceeds its declared size.') from exc
            raise HTTPException(502, 'Local resource did not serve this view file.') from exc

    async def phema(self, id, phema_id):
        """One Phema the resource ships: {id, name, revision, digest, phema}."""
        row = self._row(id)
        value = await self.request(row['url'], '/local/v2/phemas/' + phema_id, method='GET', row=row)
        if not isinstance(value, dict) or value.get('id') != phema_id or not isinstance(value.get('phema'), dict):
            raise HTTPException(502, 'Local resource did not return that Phema.')
        return value

    async def stream(self, id, operation, parameters):
        described = await self.describe(id)
        if operation not in described['streams']:raise HTTPException(403, 'This resource has no such stream.')
        row = self._row(id)
        content = json.dumps({'operation': operation, 'parameters': parameters}, separators=(',', ':')).encode()
        url = described['url'] + '/local/v2/stream'
        async with self._client(row, 30) as client:
            async with client.stream('POST', url, content=content, headers=self._headers(row, 'POST', url, content)) as response:
                response.raise_for_status()
                async for line in response.aiter_lines():
                    if len(line) > 500_000:raise ValueError('Stream event exceeds limit.')
                    if line.startswith('data:'):
                        yield json.loads(line[5:])

    async def call(self, id, operation, parameters):
        described = await self.describe(id)
        if operation not in described['operations']:raise HTTPException(403, 'This resource has no such operation.')
        return await self.request(described['url'], '/local/v2/call', body={'operation': operation, 'parameters': parameters},
                                  row=self._row(id))
