"""The latest price of a watched symbol its source's stream has gone quiet on.

A source's stream brings only what its vendor pushes, and an open stream that pushes nothing looks like one whose
market is still. A source with no room for another stream (429) brings nothing at all. Either way an alert would wait
for a price that doesn't come, and the level could be crossed and left again unseen. So a symbol that got no new quote
for a while is read once from the same source, by the canonical quote request any source answers (`data_fetch`), and its
alerts are checked with that price as with a streamed one.

- **When.** FIRST seconds for a symbol with no price yet, QUIET once it has one. A read that brings nothing newer (its
  market is closed, or nobody traded) doubles the wait, up to LONGEST; a new quote, streamed or read, starts it over.
  While the source's stream itself is stopped (no room for it, or it failed), reading is the only way a price comes, so
  the wait starts at DOWN instead of QUIET.
- **How.** The Data Consultant's mappings, read through this computer's Plaza link (keyed.py ManagerPlaza), say whether
  the source answers the quote model itself or the Consultant plans its calls (phemacast.core.model_plans). Nothing here
  knows a vendor, and only descriptions come from Plaza: the prices come from the source on this computer.
- **What counts.** Only a row that says when its price was (`observedAt`): an old price without its time would pass for
  a new one. A row older than the last quote seen is left out.

The keyed stream's symbols aren't read here: that source has its own way back to the keyless one (feed.py `review`).
"""
from __future__ import annotations

import logging
import time

from phemacast.core import model_plans as plans
from phemacast.core import own_key

from .conditions import quote_time
from .contracts import QUOTES

LOG = logging.getLogger('local_alerts')
FIRST = 20               # seconds a symbol with no price yet waits for the stream before its latest price is read
QUIET = 120              # seconds without a new quote before it is read again
DOWN = 30                # the same while the source's stream is stopped, not only quiet
LONGEST = 600            # the longest wait between two reads of a symbol that bring nothing new
AT_ONCE = 12             # symbols one model request takes (the Data Consultant's plans, model_plans.py)
REQUESTS = 4             # requests in one look; the symbols left over come first in the next
FIELDS = ['ticker', 'last', 'changePercent', 'currency', 'observedAt']
PREFIX = 'latest'


def newer(observed_at, than) -> bool:
    """Whether a quote's time is later than the last one's; one without a readable time never is (quote_time)."""
    try:
        at = quote_time(observed_at)
    except (ValueError, TypeError):
        return False
    try:
        return at > quote_time(than)
    except (ValueError, TypeError):
        return True


class Unreadable(Exception):
    """The latest price can't be read now, with the reason the view shows."""


class LatestPrices:
    """Which watched symbols are due a read, and the read itself. Times are the clock's, never the quotes'."""

    def __init__(self, clients, plaza, *, clock=time.monotonic):
        self.clients, self.plaza, self.clock = clients, plaza, clock
        self.waits = {}      # (resource, symbol) -> {since, idle}: since its last new quote or read, and how many reads
        #                      in a row brought nothing new (None: no price yet, and none read)
        self.reasons = {}    # (resource, symbol) -> why its last read failed
        self.down = frozenset()  # the resources whose stream is stopped now (due)

    def heard(self, resource, symbol):
        """A new quote came: the wait starts over."""
        self.waits[resource, symbol] = {'since': self.clock(), 'idle': 0}
        self.reasons.pop((resource, symbol), None)

    def reason(self, resource, symbol):
        return self.reasons.get((resource, symbol), '')

    def watch(self, watching):
        """These symbols are watched now ({resource: symbols}): a new one's wait starts, a dropped one is forgotten."""
        pairs = {(resource, symbol) for resource, symbols in watching.items() for symbol in symbols}
        for kept in (self.waits, self.reasons):
            for pair in set(kept) - pairs:
                del kept[pair]
        for pair in pairs:
            self.waits.setdefault(pair, {'since': self.clock(), 'idle': None})
        return pairs

    def _wait(self, pair):
        """How long this symbol waits now, from its last new quote or read."""
        idle = self.waits[pair]['idle']
        return FIRST if idle is None else min(LONGEST, (DOWN if pair[0] in self.down else QUIET) * 2 ** min(idle, 8))

    def due(self, watching, down=()):
        """{resource: symbols} to read now, of those watched, the longest waiting first. `down`: the resources whose
        stream is stopped now."""
        self.down = frozenset(down)
        pairs, now = self.watch(watching), self.clock()
        ready = sorted((pair for pair in pairs if now - self.waits[pair]['since'] >= self._wait(pair)),
                       key=lambda pair: (self.waits[pair]['since'], pair))
        found, requests = {}, 0
        for resource, symbol in ready:
            symbols = found.setdefault(resource, [])
            if len(symbols) % AT_ONCE == 0:
                if requests == REQUESTS:
                    if not symbols:
                        del found[resource]
                    continue
                requests += 1
            symbols.append(symbol)
        return found

    def waited(self, resource, symbols, reason=''):
        """A read brought nothing new for these: wait twice as long before the next."""
        for symbol in symbols:
            entry = self.waits.get((resource, symbol))
            if entry is not None:
                entry.update(since=self.clock(), idle=0 if entry['idle'] is None else entry['idle'] + 1)
            if reason:
                self.reasons[resource, symbol] = reason
            else:
                self.reasons.pop((resource, symbol), None)

    async def read(self, source, symbols):
        """The latest quotes of these symbols from one source here ({resource, name, sourceId, specHash}); Unreadable
        with the reason when it gives none."""
        if not source.get('sourceId'):
            raise Unreadable(f'{source["name"]} publishes no latest quotes.')
        rows, failed = [], None
        for at in range(0, len(symbols), AT_ONCE):
            try:
                rows.extend(await self._read(source, symbols[at:at + AT_ONCE]))
            except Unreadable as error:
                failed = error
        if failed is not None and not rows:
            raise failed
        return rows

    async def _read(self, source, symbols):
        request = {'instruments': list(symbols), 'fields': list(FIELDS)}
        model = await self._model(source)
        if model.get('execution') != 'source':
            return await self._planned(source, request)
        answer = await self._call(source, {'target_model': model['modelRef'], 'model_request': request})
        error = answer.get('error') if isinstance(answer, dict) else None
        rows = next((part['items'] for part in (answer.get('canonical_data'), answer.get('data'))
                     if isinstance(part, dict) and isinstance(part.get('items'), list)), []) if isinstance(answer, dict) else []
        if not rows:
            raise Unreadable(f'{source["name"]} gave no latest price' + (f': {str(error)[:160]}' if error else '.'))
        return [row for row in rows if isinstance(row, dict)]

    async def _model(self, source):
        """The quote model as the Data Consultant maps this source's: {modelRef, execution, …}."""
        try:
            mappings = await own_key.model_mappings(self.plaza, '')
        except Exception as error:
            raise Unreadable(str(getattr(error, 'detail', '') or '')[:200] or 'The Data Consultant could not be asked.')
        entry = next((s for s in mappings['sources'] if s.get('sourceId') == source['sourceId']), {})
        model = next((m for m in entry.get('models') or [] if m.get('schema') == QUOTES
                      and 'snapshot' in (m.get('delivery') or []) and isinstance(m.get('modelRef'), dict)), None)
        if model is None:
            raise Unreadable(f'The Data Consultant publishes no latest quotes for {source["name"]}.')
        return model

    async def _planned(self, source, request):
        """The same through the Data Consultant's plan: its vendor calls run on the source here, mapped with its mappings."""
        try:
            answer = await self.plaza.read('plan', request={
                'agentId': source['resource'], 'sourceId': source['sourceId'],
                **({'specHash': source['specHash']} if source.get('specHash') else {}), 'model': QUOTES, 'model_request': request})
            plan = plans.plan_of({'status': 'completed', 'payload': (answer or {}).get('plan')})
        except Exception as error:
            raise Unreadable(str(getattr(error, 'detail', '') or error)[:200] or 'The Data Consultant could not be asked.')
        answers = {item['id']: {'status': 'completed', 'payload': await self._call(source, item['parameters'])}
                   for item in plans.fetch_items(PREFIX, {**plan, 'agentId': source['resource']})}
        try:
            return plans.rows(plan, answers, prefix=PREFIX, fields=list(FIELDS))['rows']
        except (ValueError, KeyError, TypeError) as error:
            raise Unreadable(f'{source["name"]} gave no latest price: {str(error)[:160]}')

    async def _call(self, source, parameters):
        try:
            return await self.clients.call(source['resource'], plans.FETCH_PULSE, parameters)
        except Exception as error:
            raise Unreadable(f'{source["name"]} did not answer: {str(getattr(error, "detail", "") or type(error).__name__)[:160]}')
