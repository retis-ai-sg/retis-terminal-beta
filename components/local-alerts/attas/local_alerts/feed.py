"""Prices for the alerts: one quote stream on each source the active alerts use, for their symbols.

A source on this computer that streams quotes (Local yfinance today) is found by Bonjour and read on 127.0.0.1 with
phemacast's local client, as this computer's Terminal reads it. The stream already speaks the canonical quote model
(`market.quotes.v1` rows: ticker, last, changePercent, observedAt), so nothing here knows a vendor. An alert names its
source, or takes the first running one whose stream answers; a source that refuses the stream (one that needs a key
Local Alerts does not hold) is passed over for a while.

With the owner's Fugle key (keyed.py), the automatic alerts' symbols Fugle covers stream from Fugle in real time
instead, up to the keyed stream's capacity; the rest stay with the keyless source.

A stream that ends or fails is opened again after 5 seconds, then twice as long each time up to 5 minutes.
"""
from __future__ import annotations

import asyncio
import logging
import time

from .contracts import MAX_SYMBOLS, QUOTE_STREAM, QUOTES

LOG = logging.getLogger('local_alerts')
FIRST_RETRY, LAST_RETRY = 5, 300
REFUSED_FOR = 600       # seconds a source that refused the stream is passed over for automatic alerts
DESCRIBE_EVERY = 60     # seconds between looks at which sources stream quotes
AUTO = None             # an alert that names no source


class QuoteFeed:
    def __init__(self, clients, on_rows, *, keyed=None, clock=time.monotonic, sleep=asyncio.sleep):
        self.clients, self.on_rows, self.clock, self.sleep = clients, on_rows, clock, sleep
        self.keyed = keyed if keyed is not None and keyed.on else None
        self.placement = {}      # automatic symbol -> the stream it is placed on
        self.known = []          # [{resource, name}]: running sources that stream quotes, as last described
        self.described_at = None
        self.tasks = {}          # resource -> (symbols, task)
        self.status = {}         # resource -> {name, state, reason, symbols, at}
        self.refused = {}        # resource -> when it last refused the stream
        self.wanted = {}         # what the alerts last asked for: source or AUTO -> symbols
        self.unplaced = set()    # automatic symbols no source takes now

    async def sources(self, *, force=False):
        """The running sources on this computer that stream quotes: [{resource, name}]."""
        if not force and self.described_at is not None and self.clock() - self.described_at < DESCRIBE_EVERY:
            return list(self.known)
        try:
            described = await self.clients.all_described()
        except Exception as error:  # discovery not up yet: none for now
            LOG.info('sources not described: %s', type(error).__name__)
            described = []
        self.known = [{'resource': row['id'], 'name': row.get('name') or 'Source'} for row in described
                      if QUOTE_STREAM in (row.get('streams') or []) and not row.get('paired') and not row.get('relay')]
        self.described_at = self.clock()
        return list(self.known)

    def automatic(self):
        """The source automatic alerts use: the first running one that has not refused the stream lately."""
        now = self.clock()
        for row in self.known:
            refused = self.refused.get(row['resource'])
            if refused is None or now - refused >= REFUSED_FOR:
                return row['resource']
        return None

    def keyed_stream(self):
        """The keyed stream automatic symbols may use now: ready, and not refused lately."""
        if self.keyed is None or not self.keyed.ready():
            return None
        refused = self.refused.get(self.keyed.resource)
        return self.keyed.resource if refused is None or self.clock() - refused >= REFUSED_FOR else None

    def place_of(self, symbol):
        """The stream an automatic alert on this symbol reads."""
        return self.placement.get(symbol)

    async def want(self, wanted):
        """Open, change or close streams so each source streams exactly the symbols its alerts watch.
        `wanted`: {source or AUTO: set of symbols}."""
        self.wanted = {key: set(value) for key, value in wanted.items() if value}
        await self.sources()
        if self.keyed is not None:
            await self.keyed.prepare()
        plan, placement = {}, {}
        auto, keyed = self.automatic(), self.keyed_stream()
        for symbol in sorted(self.wanted.get(AUTO, set())):
            if keyed and len(plan.get(keyed, ())) < self.keyed.capacity and self.keyed.covers(symbol):
                placement[symbol] = keyed
            elif auto is not None:
                placement[symbol] = auto
            else:
                continue
            plan.setdefault(placement[symbol], set()).add(symbol)
        self.placement = placement
        self.unplaced = set(self.wanted.get(AUTO, set())) - set(placement)
        for key, symbols in self.wanted.items():
            if key is not AUTO:
                plan.setdefault(key, set()).update(symbols)
        for resource in list(self.tasks):
            if resource not in plan:
                await self._stop(resource)
        for resource, symbols in plan.items():
            symbols = frozenset(sorted(symbols)[:MAX_SYMBOLS])
            current = self.tasks.get(resource)
            if current and current[0] == symbols and not current[1].done():
                continue
            await self._stop(resource)
            name = next((row['name'] for row in self.known if row['resource'] == resource), 'Source')
            if self.keyed is not None and resource == self.keyed.resource:
                name = self.keyed.source['name'] + ' · ' + 'your key'
            self.status[resource] = {'name': name, 'state': 'starting', 'reason': '', 'symbols': len(symbols), 'at': time.time()}
            self.tasks[resource] = (symbols, asyncio.create_task(self._run(resource, symbols)))

    async def _stop(self, resource):
        entry = self.tasks.pop(resource, None)
        self.status.pop(resource, None)
        if entry:
            entry[1].cancel()
            if entry[1] is not asyncio.current_task():  # a stream stopping itself ends when this returns to it
                await asyncio.gather(entry[1], return_exceptions=True)

    def _state(self, resource, state, reason=''):
        row = self.status.get(resource)
        if row is not None:
            row.update(state=state, reason=str(reason)[:200], at=time.time())

    async def _run(self, resource, symbols):
        delay = FIRST_RETRY
        while True:
            try:
                self._state(resource, 'waiting')
                if self.keyed is not None and resource == self.keyed.resource:
                    events = self.keyed.stream(symbols)
                else:
                    events = self.clients.stream(resource, QUOTE_STREAM, {'schema': QUOTES, 'symbols': sorted(symbols)})
                async for event in events:
                    if not isinstance(event, dict):
                        continue
                    if event.get('status') == 'unavailable':
                        raise ConnectionError(str(event.get('error') or 'The source ended its stream.'))
                    rows = event.get('rows') if isinstance(event.get('rows'), list) else []
                    self._state(resource, 'live' if event.get('status') == 'live' else 'waiting')
                    delay = FIRST_RETRY
                    await self.on_rows(resource, [row for row in rows if isinstance(row, dict)])
                raise ConnectionError('The source ended its stream.')
            except asyncio.CancelledError:
                raise
            except Exception as error:
                code = getattr(getattr(error, 'response', None), 'status_code', None) or getattr(error, 'status_code', None)
                if code in (401, 403, 409, 422):
                    self.refused[resource] = self.clock()  # it won't stream these quotes for Local Alerts
                    self._state(resource, 'refused', f'The source refused the price stream ({code}).')
                    LOG.warning('%s refused the quote stream (%s)', self.status.get(resource, {}).get('name', 'A source'), code)
                    if any(key is AUTO for key in self.wanted):
                        asyncio.get_running_loop().call_soon(lambda: asyncio.ensure_future(self.want(self.wanted)))
                    return
                self._state(resource, 'retrying', str(error) or type(error).__name__)
                LOG.info('quote stream from %s stopped (%s); again in %d s',
                         self.status.get(resource, {}).get('name', 'a source'), type(error).__name__, delay)
            await self.sleep(delay)
            delay = min(delay * 2, LAST_RETRY)

    def report(self):
        """What the view shows about where prices come from."""
        rows = [dict(row, resource=resource) for resource, row in self.status.items()]
        return {'sources': [{'resource': r['resource'], 'name': r['name']} for r in self.known], 'streams': rows,
                'unplaced': sorted(self.unplaced), **({'keyed': self.keyed.report()} if self.keyed is not None else {})}

    async def close(self):
        for resource in list(self.tasks):
            await self._stop(resource)
