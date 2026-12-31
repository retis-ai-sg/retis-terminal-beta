"""Books for Local Virtual Venue: quotes streamed from a source on this computer, for the listings its resting orders
wait on (release 0.3, T8).

A source here that streams quotes (Local yfinance today) is found by Bonjour and read on 127.0.0.1 with phemacast's
local client, as this computer's Terminal reads it. The stream speaks the canonical models, so nothing here knows a
vendor. The source is chosen for each canonical schema (AGENTS.md, one source per schema): `market.quotes.v1` (last,
bid and ask) and `market.orderbook.v1` (depth by level), each the source chosen in the component's settings, else the
first running one whose stream answers. A choice is kept by the source's own identity, so a new name never loses it
(T1 walk, 2026-12-22); one saved by name before that still finds its source. The sources of another MAS Manager on this
computer are left out, as a Terminal leaves them out (phemacast/network/own_programs.py). Each new row gives a new book, and the resting orders on that listing are checked
against it at once (order_entry.update_book).

Any source here serves the same way, whichever vendor it reads and however (AGENTS.md, Components on one computer
share data): a data source's own stream, or a component that shares the rows it reads with the owner's key or sign-in
(Local Alerts). Each book says what its source declares, never what this module assumes of a vendor:
- live or delayed: a stream event that says `data: live` is live; anything else is delayed;
- whether what is made from it may leave this computer: the source card's `data_source.terms`
  (`derivedLeavesComputer: allowed`); a source that declares nothing keeps it here. A component that shares another
  source's rows names that source and passes its terms with each event (`source`, `terms`).
A book that must stay here fills only this computer's orders (order_entry.py).

Rows that give an opening or closing call's price (release 0.3 T14: a trial price in a call, a close) also go to the
venue's calls (order_entry.note_quote), and the listings an Order Processor's algos follow are streamed too.

A stream that ends or fails is opened again after 5 seconds, then twice as long each time up to 5 minutes. A stream
that says it won't serve (`refused`, or a refusal status) is passed over for 10 minutes.

The rows kept here are only those a source still streams. When a stream ends, fails or refuses, when another source is
chosen, or when nothing waits on a listing any more, its rows are dropped and the listing's book is made again from what
its other schema still streams, so the depth of a source that stopped never fills an order beside the quotes of one that
goes on. Depth that is still streamed but past the settings' maximum quote age gives way to a newer quote
(virtual.usable_levels). With nothing left to make a book from, the last one stays as old as it is, and fills only
within that age.
"""
from __future__ import annotations

import asyncio
import logging
import time

from phemacast.network.own_programs import own_programs

from .. import calls, virtual

LOG = logging.getLogger('local_virtual_venue')
STREAM = 'quotes'
SCHEMAS = ('market.quotes.v1', 'market.orderbook.v1')
SETTING = {'market.quotes.v1': 'quote_source', 'market.orderbook.v1': 'orderbook_source'}
MAX_SYMBOLS = 100
MOST_VALUE = 60        # the longest value a component's choice setting keeps
FIRST_RETRY, LAST_RETRY = 5, 300
REFUSED_FOR = 600
DESCRIBE_EVERY = 60
NONE_FOUND_EVERY = 5   # while none is found: a source starting beside the venue is found soon
WATCH_EVERY = 5


class Refused(Exception):
    """A stream that says it won't serve: passed over for a while, like a refusal status."""


def terms_of(row):
    """A source's vendor terms from its card as discovery describes it (data_source.terms); {} when it declares none."""
    terms = (((row.get('resource') or {}).get('meta') or {}).get('data_source') or {}).get('terms')
    return dict(terms) if isinstance(terms, dict) else {}


# Beside such a source's name in the settings, while an Order Processor elsewhere is linked.
HOLDS = {'en': ' (holds orders from outside this computer)', 'zh-Hant': '（來自其他電腦的委託會保留，不成交）'}


def keeps(row):
    """Whether what is made from this source's data stays on this computer: unless its card lets it leave."""
    return (row.get('terms') or {}).get('derivedLeavesComputer') != 'allowed'


def apart(rows):
    """The sources, any two with one name told apart by a number that stays with its source while both run."""
    names, times = {}, {}
    for row in sorted(rows, key=lambda row: row['resource']):
        at = times[row['name'].casefold()] = times.get(row['name'].casefold(), 0) + 1
        names[row['resource']] = f"{row['name']} ({at})" if at > 1 else row['name']
    return [{**row, 'name': names[row['resource']]} for row in rows]


class BookFeed:
    def __init__(self, clients, entry, owner, policy, *, clock=time.monotonic, sleep=asyncio.sleep):
        """`policy()` gives the venue's settings in force (virtual.settings plus the chosen sources)."""
        self.clients, self.entry, self.owner, self.policy = clients, entry, owner, policy
        self.clock, self.sleep = clock, sleep
        self.known, self.described_at = [], None
        self.tasks = {}            # (schema, resource) -> (symbols, task)
        self.status = {}           # (schema, resource) -> {name, state, reason, symbols}
        self.refused = {}          # (schema, resource) -> when it last refused
        self.quotes, self.levels = {}, {}   # symbol -> (last quote row, origin); symbol -> (its last depth rows, origin)
        self.currencies = {}       # symbol -> the currency its quotes name: depth names none, and this outlives a quote
        self.booked = set()        # the listings whose book at the venue is made only from rows kept here
        self.making = asyncio.Lock()   # one book at a time: one made with rows since dropped never lands after the next
        self.loop_task = None
        self.elsewhere = False     # whether an Order Processor that isn't on this computer sends orders here

    async def sources(self, *, force=False):
        """The running sources on this computer that stream quotes: [{resource, name}]."""
        every = DESCRIBE_EVERY if self.known else NONE_FOUND_EVERY
        if not force and self.described_at is not None and self.clock() - self.described_at < every:
            return list(self.known)
        try:
            described = await self.clients.all_described()
        except Exception as error:  # noqa: BLE001 - discovery not up yet: none for now
            LOG.info('sources not described: %s', type(error).__name__)
            described = []
        streaming = [row for row in described if STREAM in (row.get('streams') or []) and not row.get('paired')
                     and not row.get('relay')]
        self.known = apart([{'resource': row['id'], 'name': row.get('name') or 'Source', 'terms': terms_of(row)}
                            for row in own_programs(streaming)])
        self.described_at = self.clock()
        return list(self.known)

    def named(self, schema):
        """The source chosen for this schema in the settings: (what is saved, its row here or None). It is saved by the
        source's identity. One saved by name finds the source of that name, else the only one whose name still begins
        with it (a component renamed since)."""
        saved = str(self.policy().get(SETTING[schema]) or '').strip()
        name = saved.casefold()
        found = next((row for row in self.known if saved and row['resource'] == saved), None) \
            or next((row for row in self.known if saved and row['name'].casefold() == name), None)
        if saved and found is None:
            renamed = [row for row in self.known if row['name'].casefold().startswith(name + ' ')]
            found = renamed[0] if len(renamed) == 1 else None
        return saved, found

    def missing(self, schema):
        """Whether a source is chosen for this schema and isn't running here."""
        saved, found = self.named(schema)
        return bool(saved) and found is None

    def choices(self):
        """Each schema's source menu for the owner's settings (its health details' `options`): the sources running here
        that stream quotes, each kept by its identity and shown by the name this computer lists it by; a source that
        refused that schema lately is left off its menu. No source is named here. While an Order Processor elsewhere is
        linked, a source that keeps what is made from its data here says that it holds that one's orders (release 0.3 T1,
        P6)."""
        now, menus = self.clock(), {}
        for schema, setting in SETTING.items():
            saved, found = self.named(schema)
            # The one chosen keeps the value it was saved with, so a menu saved by name still shows it chosen.
            menus[setting] = [{'value': saved if row is found else row['resource'] if len(row['resource']) <= MOST_VALUE
                               else row['name'], 'name': row['name'],
                               **({'names': {language: row['name'] + said for language, said in HOLDS.items()}}
                                  if self.elsewhere and keeps(row) else {})} for row in self.known
                              if (refused := self.refused.get((schema, row['resource']))) is None or now - refused >= REFUSED_FOR][:32]
        return menus

    def chosen(self, schema):
        """The source this schema's rows come from: the one chosen in the settings while it runs, else the first running
        one that has not refused this schema lately."""
        saved, found = self.named(schema)
        now = self.clock()
        for row in ([found] if found else []) if saved else self.known:
            refused = self.refused.get((schema, row['resource']))
            if refused is None or now - refused >= REFUSED_FOR:
                return row['resource']
        return None

    def keeps_here(self):
        """The name of the source quotes come from now, when what is made from its data stays on this computer; else ''."""
        resource = self.chosen('market.quotes.v1')
        return next((row['name'] for row in self.known if row['resource'] == resource and keeps(row)), '')

    async def watch(self):
        """Stream exactly the listings resting orders wait on, from each schema's source."""
        self.elsewhere = await asyncio.to_thread(self.entry.linked_elsewhere, self.owner)
        symbols = set(sorted((await asyncio.to_thread(self.entry.watched, self.owner)).get(self.owner, set()))[:MAX_SYMBOLS])
        await self.sources()
        wanted = {}
        for schema in SCHEMAS:
            resource = self.chosen(schema) if symbols else None
            if resource:
                wanted[(schema, resource)] = symbols
        dropped = set()
        for key in list(self.tasks):
            if self.tasks[key][0] != wanted.get(key):
                # A source opened again for other listings goes on streaming those both lists name: their rows stay.
                dropped |= await self._stop(key, keep=wanted.get(key, frozenset()))
        await self._rebook(dropped)
        for key, wanted_symbols in wanted.items():
            if key not in self.tasks:
                name = next((row['name'] for row in self.known if row['resource'] == key[1]), 'Source')
                self.status[key] = {'name': name, 'state': 'waiting', 'reason': '', 'symbols': sorted(wanted_symbols)}
                self.tasks[key] = (wanted_symbols, asyncio.create_task(self._run(key, wanted_symbols)))

    async def _stop(self, key, keep=frozenset()):
        """End one stream and drop its rows, but for the listings in `keep`. Returns the listings that lost rows."""
        symbols, task = self.tasks.pop(key)
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        self.status.pop(key, None)
        return self._drop(key[0], symbols - keep)

    def _drop(self, schema, symbols):
        """Forget the rows of one schema for listings no longer streamed. Returns the listings that had some."""
        rows = self.quotes if schema == 'market.quotes.v1' else self.levels
        dropped = {symbol for symbol in symbols if rows.pop(symbol, None) is not None}
        self.booked -= dropped
        return dropped

    async def _rebook(self, symbols):
        """Make the books of listings that lost rows again, now, from the rows they have left."""
        for symbol in sorted(symbols):
            if symbol in self.quotes or symbol in self.levels:
                try:
                    await self._book(symbol, self.policy())
                except Exception:  # noqa: BLE001 - its transaction rolled back; the listing's next row makes its book
                    LOG.exception('Making a book again without dropped rows failed.')

    async def _run(self, key, symbols):
        schema, resource = key
        delay = FIRST_RETRY
        while True:
            try:
                events = self.clients.stream(resource, STREAM, {'schema': schema, 'symbols': sorted(symbols)})
                async for event in events:
                    if not isinstance(event, dict):
                        continue
                    if event.get('refused') is True:
                        raise Refused(str(event.get('error') or 'The source won\'t serve this stream.'))
                    if event.get('status') == 'unavailable':
                        raise ConnectionError(str(event.get('error') or 'The source ended its stream.'))
                    rows = [row for row in event.get('rows') or [] if isinstance(row, dict)]
                    origin = self.origin(resource, event)
                    self.status[key].update(state='live' if event.get('status') == 'live' else 'waiting', reason='',
                                            data='delayed' if origin['delayed'] else 'live')
                    delay = FIRST_RETRY
                    await self.on_rows(schema, origin, rows)
                raise ConnectionError('The source ended its stream.')
            except asyncio.CancelledError:
                raise
            except Exception as error:  # noqa: BLE001 - shown in the health report; opened again later
                code = getattr(getattr(error, 'response', None), 'status_code', None) or getattr(error, 'status_code', None)
                refused = code in (401, 403, 409, 422) or isinstance(error, Refused)
                if refused:
                    self.refused[key] = self.clock()
                    self.status[key].update(state='refused', reason=str(error)[:200] if isinstance(error, Refused)
                                            else f'The source refused this stream ({code}).')
                else:
                    self.status[key].update(state='retrying', reason=(str(error) or type(error).__name__)[:200])
            await self._rebook(self._drop(schema, symbols))
            if refused:
                return
            await self.sleep(delay)
            delay = min(delay * 2, LAST_RETRY)

    def origin(self, resource, event):
        """Where an event's rows come from: the source a sharing component names with its terms, else the stream's own
        source and its card's terms. {name, delayed, local_only}."""
        known = next((row for row in self.known if row['resource'] == resource), {})
        name = event.get('source') if isinstance(event.get('source'), str) and event['source'].strip() else known.get('name', 'Source')
        terms = event['terms'] if isinstance(event.get('terms'), dict) else known.get('terms') or {}
        return {'name': name[:120], 'delayed': event.get('data') != 'live',
                'local_only': terms.get('derivedLeavesComputer') != 'allowed'}

    async def on_rows(self, schema, origin, rows):
        """Keep the newest rows of each listing and give the venue its new book. A row that names no time is as old as
        its arrival here, so it ages like any other while it is kept."""
        touched, arrived = set(), time.time()

        def dated(row):
            return row if virtual.observed(row.get('observedAt')) is not None else {**row, 'observedAt': arrived}
        if schema == 'market.quotes.v1':
            for row in rows:
                if isinstance(row.get('ticker'), str):
                    self.quotes[row['ticker']] = (dated(row), origin)
                    if row.get('currency'):
                        self.currencies[row['ticker']] = row['currency']
                    touched.add(row['ticker'])
                    if calls.auction_kinds(row) or calls.call_price(row):
                        await asyncio.to_thread(self.entry.note_quote, self.owner, row, source=origin['name'],
                                                delayed=origin['delayed'], local_only=origin['local_only'])
        else:
            fresh = {}
            for row in rows:
                if isinstance(row.get('ticker'), str):
                    fresh.setdefault(row['ticker'], []).append(dated(row))
            self.levels.update({symbol: (levels, origin) for symbol, levels in fresh.items()})
            touched.update(fresh)
        policy = self.policy()
        for symbol in touched:
            await self._book(symbol, policy)

    async def _book(self, symbol, policy):
        """Give the venue a listing's book from the rows kept here. A book made from a quote and depth of two sources is
        delayed if either is, and stays here if either keeps it here; depth too old for the quote makes nothing of it.
        The first book after a listing lost rows, or since this feed started, takes the venue's last one's place
        whatever its rows' age: that one may be made from rows no longer streamed."""
        async with self.making:
            now = time.time()
            quote, quoted = self.quotes.get(symbol) or ({}, None)
            levels, leveled = self.levels.get(symbol) or ((), None)
            levels = virtual.usable_levels(quote, levels, policy, now)
            origins = [item for item in (quoted, leveled if levels else None) if item is not None]
            names = list(dict.fromkeys(item['name'] for item in origins))
            book = virtual.book_from_rows(symbol, quote, levels, currency=self.currencies.get(symbol), source=' + '.join(names),
                                          delayed=any(item['delayed'] for item in origins), policy=policy, now=now,
                                          local_only=any(item['local_only'] for item in origins))
            if book is not None:
                replace = symbol not in self.booked
                self.booked.add(symbol)   # before it is written: rows dropped meanwhile take the listing off again
                try:
                    await asyncio.to_thread(self.entry.update_book, self.owner, book, replace=replace)
                except Exception:
                    self.booked.discard(symbol)
                    raise

    async def run(self):
        """Follow the resting orders and end the day orders whose day closed, every few seconds."""
        while True:
            try:
                await self.watch()
                await asyncio.to_thread(self.entry.sweep)
            except asyncio.CancelledError:
                raise
            except Exception:  # noqa: BLE001 - its transaction rolled back; the next round tries again
                LOG.exception('Checking the resting orders failed.')
            await self.sleep(WATCH_EVERY)

    async def start(self):
        if self.loop_task is None:
            self.loop_task = asyncio.create_task(self.run())

    async def close(self):
        if self.loop_task is not None:
            self.loop_task.cancel()
            await asyncio.gather(self.loop_task, return_exceptions=True)
            self.loop_task = None
        for key in list(self.tasks):
            await self._stop(key)

    def report(self):
        """Where its books come from, for the health check."""
        return {'sources': [row['name'] for row in self.known],
                'missing': [schema for schema in SCHEMAS if self.missing(schema)],
                'streams': [{'schema': schema, 'source': row['name'], 'state': row['state'], 'reason': row['reason'],
                             'symbols': len(row['symbols']), 'data': row.get('data', 'delayed')}
                            for (schema, _), row in self.status.items()]}
