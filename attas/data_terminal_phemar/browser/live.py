"""Live requests (phemacast:live/1): canonical rows this Terminal keeps current for an open view.

A processor's answer may name streams for the view that asked (phemacast.core.data_requests.checked_live). The
Terminal opens each one itself, as that view's user: a source run with the user's own key through the own-key
executor, or a program on this computer through its `quotes` stream. Rows reach the view through
`/api/instances/<id>/live`; the processor is never called for a change. Nothing here knows a vendor, a model's fields
or the view, and the rows are kept in memory only, for as long as the view's Browser is open (Alvin, 2026-12-03:
"Approve Terminal change").
"""
from __future__ import annotations

import asyncio
import json
import time

import httpx
from fastapi import HTTPException
from phemacast.network.client import Unreachable

MAX_EVENT = 280_000          # one event's JSON, under the view channel's 300 000-character limit
HEARTBEAT = 15               # seconds between keep-alive lines while nothing changes
MODEL_REQUEST_TICKERS = 12   # the own-key executor's model request takes this many tickers per connection
MAX_DATA = 40                # characters of a source's own word for what its rows are (live, delayed, …)


class SourceStopped(Exception):
    """The program on this computer that sends a stream's rows isn't answering: it isn't listening, or it went away
    mid-stream. The line says so with its own reason."""


def chunks(values, size):
    size = max(1, int(size or len(values) or 1))
    return [values[i:i + size] for i in range(0, len(values), size)] or [[]]


class LiveHub:
    """The latest rows of each live stream, per open Browser (child) and view reference path."""

    def __init__(self):
        self.entries = {}   # (id(child), path) -> {'sequence', 'status', 'streams': {id: {...}}, 'at'}
        self.signals = {}   # id(child) -> asyncio.Event, replaced at each change

    def _signal(self, child):
        key = id(child)
        event = self.signals.get(key)
        if event is None:
            event = self.signals[key] = asyncio.Event()
        return event

    def _changed(self, child):
        old = self._signal(child)
        self.signals[id(child)] = asyncio.Event()
        old.set()

    def start(self, child, path, streams):
        """A new set of streams for one reference: rows from an earlier set go."""
        self.entries[(id(child), path)] = {'sequence': self.entries.get((id(child), path), {}).get('sequence', 0) + 1,
                                           'streams': {s['id']: {'source': s['agentId'], 'model': s['model'], 'status': 'waiting',
                                                                 'parts': {}, 'data': {}, 'error': None} for s in streams},
                                           'at': time.time()}
        self._changed(child)

    def publish(self, child, path, stream_id, part, status, rows=None, error=None, data=None, reason=None):
        entry = self.entries.get((id(child), path))
        stream = (entry or {}).get('streams', {}).get(stream_id)
        if stream is None:
            return
        if rows is not None:
            stream['parts'][part] = [row for row in rows if isinstance(row, dict)]
            stream['data'][part] = data
        stream['status'], stream['error'], stream['reason'] = status, error, reason
        entry['sequence'] += 1
        entry['at'] = time.time()
        self._changed(child)

    def drop(self, child, path=None):
        for key in [k for k in self.entries if k[0] == id(child) and (path is None or k[1] == path)]:
            self.entries.pop(key, None)
        self._changed(child)
        if path is None:
            self.signals.pop(id(child), None)

    def event(self, path, entry):
        streams = {}
        for stream_id, stream in entry['streams'].items():
            rows = [row for part in sorted(stream['parts']) for row in stream['parts'][part]]
            streams[stream_id] = {'source': stream['source'], 'model': stream['model'], 'status': stream['status'],
                                  'rows': rows, **({'data': data} if (data := declared(stream)) else {}),
                                  **({'error': stream['error']} if stream['error'] else {}),
                                  # Why it stopped, as a code a view can word itself (source-stopped, stream-ended, …).
                                  **({'reason': stream['reason']} if stream.get('reason') else {})}
        statuses = {s['status'] for s in streams.values()}
        status = 'live' if 'live' in statuses else 'waiting' if 'waiting' in statuses else next(iter(statuses), 'unavailable')
        value = {'reference': path, 'sequence': entry['sequence'], 'status': status, 'at': entry['at'], 'streams': streams}
        if len(json.dumps(value, separators=(',', ':'), default=str)) > MAX_EVENT:
            value = {'reference': path, 'sequence': entry['sequence'], 'status': 'unavailable', 'at': entry['at'],
                     'streams': {k: {'source': s['source'], 'model': s['model'], 'status': 'unavailable', 'rows': [],
                                     'error': 'The live rows exceed what a view can take at once.'} for k, s in streams.items()}}
        return value

    async def follow(self, child, is_open):
        """Every reference's latest state at once, then each change; a heartbeat (None) while nothing changes."""
        seen = {}
        while is_open():
            waiting = self._signal(child)
            for (owner, path), entry in list(self.entries.items()):
                if owner == id(child) and seen.get(path) != entry['sequence']:
                    seen[path] = entry['sequence']
                    yield self.event(path, entry)
            try:
                await asyncio.wait_for(waiting.wait(), HEARTBEAT)
            except asyncio.TimeoutError:
                yield None


async def own_key_ref(network, user, source_id, schema):
    """The model reference the Data Consultant streams this source's model under, or None."""
    from phemacast.core.own_key import model_mappings
    mappings = await model_mappings(network, user['token'])
    source = next((s for s in mappings.get('sources') or [] if isinstance(s, dict) and s.get('sourceId') == source_id), {})
    model = next((m for m in source.get('models') or [] if isinstance(m, dict) and m.get('schema') == schema
                  and m.get('execution') == 'terminal' and 'stream' in (m.get('delivery') or [])), None)
    return (model or {}).get('modelRef')


def declared(stream):
    """What the stream's rows are, in its source's own word (an event's `data`: live, delayed, simulated, …), or None. A
    stream over several connections has one word only when each one that brought rows says the same; a view takes a
    stream that says nothing as it did before."""
    said = {stream['data'].get(part) for part, rows in stream['parts'].items() if rows} or set(stream['data'].values())
    return said.pop() if len(said) == 1 else None


def stream_rows(value):
    """(status, rows, data) from one delivery: the own-key executor's, or a program's on this computer. `data` is what
    the source says its rows are, passed on as it came; the executor's `data` holds its rows, and says nothing of it."""
    if not isinstance(value, dict):
        return None, None, None
    said = value.get('data') if isinstance(value.get('data'), str) and 0 < len(value['data']) <= MAX_DATA else None
    data = value.get('data') if isinstance(value.get('data'), dict) else {}
    rows = data.get('items') if isinstance(data.get('items'), list) else value.get('rows') if isinstance(value.get('rows'), list) \
        else value.get('payload') if isinstance(value.get('payload'), list) else None
    status = value.get('status') if value.get('status') in ('waiting', 'live', 'unavailable') else 'live' if rows else 'waiting'
    return status, rows, said


async def run_stream(network, store, user, stream, publish):
    """Keep one stream's rows current until it ends or is cancelled; `publish(part, status, rows, error, data)`."""
    from ..source_keys import route as own_key_route, source_of
    agent = await network.agent(stream['agentId'], user['token'])
    await network.require_trusted(agent, user['token'])
    instruments = stream['instruments']
    if agent.get('localId'):
        clients = getattr(network, 'local_clients', None)
        streaming = source_of(agent).get('streaming') or {}
        if clients is None or stream['model'] not in (streaming.get('schemas') or []):
            raise HTTPException(409, 'This program does not stream that model.')
        parts = chunks(instruments, streaming.get('maxSymbols'))

        async def local(index, symbols):
            try:
                async for value in clients.stream(agent['localId'], 'quotes', {'schema': stream['model'], 'symbols': symbols}):
                    status, rows, data = stream_rows(value)
                    if status == 'unavailable':
                        raise ConnectionError(str(value.get('error') or 'The program ended its stream.'))
                    publish(index, status, rows, None, data)
            except (httpx.TransportError, Unreachable) as exc:
                raise SourceStopped() from exc
        await asyncio.gather(*(local(i, part) for i, part in enumerate(parts)))
        return
    from phemacast.core.own_key import live_values
    own = own_key_route(store, user, agent)
    if not own or not own.get('key'):
        raise HTTPException(409, 'Add your key for this source in Terminal settings → Data sources.')
    version = (own.get('record') or {}).get('credentialVersion')
    model_ref = await own_key_ref(network, user, own['source'], stream['model'])
    if not model_ref:
        raise HTTPException(409, 'The Data Consultant publishes no live mapping for this source and model.')
    parts = chunks(instruments, MODEL_REQUEST_TICKERS)

    async def keyed(index, tickers):
        inputs = {'target_model': model_ref, 'model_request': {'instruments': tickers}}
        async for value in live_values(network, agent, user, inputs, own):
            try:
                current = own_key_route(store, user, agent)
            except HTTPException:
                current = None
            if not current or (current.get('record') or {}).get('credentialVersion') != version:
                raise PermissionError('Your key for this source changed or was removed.')
            status, rows, data = stream_rows(value)
            publish(index, status, rows, None, data)
    await asyncio.gather(*(keyed(i, part) for i, part in enumerate(parts)))


async def instance_route(engine, instance_id, request, user):
    """GET /api/instances/{id}/live: this Browser's live rows as JSON lines, the current ones first, then each change."""
    from fastapi.responses import StreamingResponse
    child = engine.instances.get(instance_id)
    if not child or not engine.belongs(child, user):
        raise HTTPException(404, 'Browser unavailable in this Terminal window.')
    hub = getattr(getattr(child, 'broker', None), 'live_hub', None)
    if hub is None:
        raise HTTPException(409, 'This Terminal keeps no live rows.')

    def is_open():
        return not child.closed and engine.instances.get(instance_id) is child

    async def lines():
        async for event in hub.follow(child, is_open):
            if await request.is_disconnected():
                break
            child.lease_until = time.time() + 90
            yield json.dumps(event if event is not None else {'heartbeat': True}, separators=(',', ':'), default=str) + '\n'
    return StreamingResponse(lines(), media_type='application/x-ndjson', headers={'Cache-Control': 'no-store'})
