"""Prices for the alerts: one quote stream on each source the active alerts use, for their symbols.

A source on this computer that streams quotes (Local yfinance today) is found by Bonjour and read on 127.0.0.1 with
phemacast's local client, as this computer's Terminal reads it. The stream already speaks the canonical quote model
(`market.quotes.v1` rows: ticker, last, changePercent, observedAt), so nothing here knows a vendor. An alert names its
source, or takes the first running one whose stream answers. Only sources its own MAS Manager runs, and then those no
MAS Manager started, are used or listed (phemacast/network/own_programs.py; Alvin, 2026-12-16); an alert that names
another MAS Manager's waits, and the view says why. A source that refuses the stream (one that needs a key Local Alerts
does not hold), or that answers 429 (no room for another stream) FULL_AFTER times with nothing in between, is passed over
by the automatic alerts for a while; they come back to their own MAS Manager's source once that has passed or it serves
again. Automatic alerts never take a source whose card says its prices aren't the market's (`data_mode: simulated` or
`replay`), so a full source never hands them to made-up prices. An alert that names its source waits for that one. An
alert may also name the key's source (KEYED), wherever the
key's source is now: it streams from the keyed stream, and waits while that isn't ready.

With the owner's key and the source they named for it (keyed.py), the automatic alerts' symbols that source covers
stream from it in real time instead, up to the keyed stream's capacity; the rest stay with the keyless source. A symbol
that gets no row from the keyed stream soon after it starts goes back to the keyless source for a while (review). Then it
is tried again by itself (walk finding F37, 2026-12-16), while room is left: the alert keeps the keyless source's prices
until the keyed stream brings one, and what is tried again is dropped first when the stream fails. The symbols other
components on this computer ask of the keyed stream (share.py) ride on it after the alerts' own, while room is left;
their rows go only to those components, never to the alerts. Local Alerts never reads its own shared stream.

Whatever waits out a time here (a refusal, no room, a missed symbol, a key whose source wasn't ready) is placed again by
the watcher's regular look once that time has passed (misplaced), not only when an alert changes.

A stream that ends or fails is opened again after 5 seconds, then twice as long each time up to 5 minutes. While one
brings nothing, quiet, full or stopped, the watcher reads its symbols' latest prices from the same source (latest.py).
"""
from __future__ import annotations

import asyncio
import logging
import time

from phemacast.core.model_plans import published_source
from phemacast.network.own_programs import NONE, ORDER, OTHER, OWN, own_programs, run_by

from .contracts import KEYED, MAX_SYMBOLS, QUOTE_STREAM, QUOTES
from .keyed import QUIET_FOR

LOG = logging.getLogger('local_alerts')
FIRST_RETRY, LAST_RETRY = 5, 300
REFUSED_FOR = 600       # seconds a source that refused the stream, or had no room, is passed over for automatic alerts
# What the alerts page says when a source has no place for one more stream (view/alerts.js has its Chinese).
NO_ROOM = 'This source has no room for another live price stream now. Closing a page that shows live prices makes room.'
FULL_AFTER = 3          # times a source answers 429 before automatic alerts pass it over (FIRST_RETRY steps: 15 s)
DESCRIBE_EVERY = 60     # seconds between looks at which sources stream quotes
NONE_FOUND_EVERY = 5    # the same while none is found, or one an alert names isn't: one that starts is found soon
AUTO = None             # an alert that names no source
# Beside the name of a source no MAS Manager started, when one this MAS Manager runs has the same name (view/alerts.js
# says it in the person's language).
OUTSIDE = ' · outside MAS Manager'
NAME_CHARS = 80
# What a source's card says (`data_mode`) when its prices are made up or played back: only an alert that names it uses it.
NOT_MARKET = ('simulated', 'replay')
# Why an alert waits for the source it names (`standing`).
ANOTHERS, NOT_THERE = 'another-mas-manager', 'not-available'


def apart(rows, run):
    """The same sources ({resource, name}), any two with one name told apart: one no MAS Manager started says so beside
    one this MAS Manager runs, and two alike are numbered."""
    own = {row['name'] for row in rows if run[row['resource']] == OWN}
    names, used = {}, {}
    for row in sorted(rows, key=lambda row: row['resource']):  # by id, so a number stays with its source
        mark = OUTSIDE if run[row['resource']] == NONE and row['name'] in own else ''
        times = used[row['name'], mark] = used.get((row['name'], mark), 0) + 1
        mark += f' ({times})' if times > 1 else ''
        names[row['resource']] = row['name'][:NAME_CHARS - len(mark)] + mark
    return [{**row, 'name': names[row['resource']]} for row in rows]


class QuoteFeed:
    def __init__(self, clients, on_rows, *, keyed=None, shared=None, own=None, clock=time.monotonic, sleep=asyncio.sleep):
        self.clients, self.on_rows, self.clock, self.sleep = clients, on_rows, clock, sleep
        self.keyed = keyed if keyed is not None and keyed.on else None
        self.own = own           # Local Alerts' own resource, which offers the shared stream: never one of its sources
        self.shared = shared if self.keyed is not None else None
        if self.shared is not None:
            self.shared.keyed = self.keyed
            self.shared.replan = self.replan
        self.alerting = {}       # resource -> the symbols the alerts read from it (the rest of a keyed stream is shared)
        self.trial = None        # the keyed stream's symbols under watch: {symbols, since}, until reviewed
        self.on_key = set()      # the symbols last placed on the keyed stream, whoever asked for them
        self.trying = set()      # those of them it went without rows for last time, on it only to be tried again
        self.placement = {}      # automatic symbol -> the stream it is placed on
        self.keyless = None      # the source without a key automatic alerts were last placed on
        self.known = []          # [{resource, name}]: running sources that stream quotes, as last described, in the order
        #                          automatic alerts take them (own_programs), no two with one name
        self.run = {}            # resource -> who runs it, for those (own_programs.run_by)
        self.not_market = set()  # those whose card says their prices are made up or played back
        self.anothers = set()    # sources seen here that another MAS Manager runs: never used
        self.described_at = None
        self.tasks = {}          # resource -> (symbols, task)
        self.status = {}         # resource -> {name, state, reason, symbols, at}
        self.refused = {}        # resource -> when it last refused the stream
        self.full = {}           # resource -> (how often it answered 429 since it last served, when last; FULL_AFTER on)
        self.placing = asyncio.Lock()  # one placement at a time: two at once would leave a stream nothing follows
        self.replanning = set()  # placements a stream asked for, until done
        self.wanted = {}         # what the alerts last asked for: source or AUTO -> symbols
        self.unplaced = set()    # automatic symbols no source takes now
        self.terms = {}          # resource -> its vendor's terms from its card (data_source.terms), or a stream's
        self.published = {}      # resource -> the source it publishes: {sourceId, specHash} (model_plans.published_source)
        self.down = set()        # resources whose stream stopped and hasn't answered since, while it is tried again
        self.warned = {}         # resource -> when its stopped stream was last written to the log as a warning

    async def sources(self, *, force=False):
        """The running sources on this computer that stream quotes and Local Alerts may use: [{resource, name}]."""
        waiting = any(self.standing(source) == NOT_THERE for source in self.wanted)
        every = DESCRIBE_EVERY if self.known and not waiting else NONE_FOUND_EVERY
        if not force and self.described_at is not None and self.clock() - self.described_at < every:
            return list(self.known)
        try:
            described = await self.clients.all_described()
        except Exception as error:  # discovery not up yet: none for now
            LOG.info('sources not described: %s', type(error).__name__)
            described = []
        streaming = [row for row in described if QUOTE_STREAM in (row.get('streams') or []) and row['id'] != self.own
                     and not row.get('paired') and not row.get('relay')]
        usable = own_programs(streaming)
        self.run = {row['id']: run_by(row) for row in usable}
        self.known = apart([{'resource': row['id'], 'name': row.get('name') or 'Source'} for row in usable], self.run)
        self.anothers.difference_update(self.run)
        self.anothers.update(row['id'] for row in streaming if run_by(row) == OTHER)
        cards = {row['id']: ((row.get('resource') or {}).get('meta') or {}).get('data_source') or {} for row in described}
        self.not_market = {resource for resource in self.run if cards[resource].get('data_mode') in NOT_MARKET}
        self.terms.update({resource: dict(card['terms']) for resource, card in cards.items() if isinstance(card.get('terms'), dict)})
        self.published = {row['id']: published_source(row.get('resource') or {}) for row in usable}
        self.described_at = self.clock()
        return list(self.known)

    def _lately(self, at):
        return at is not None and self.clock() - at < REFUSED_FOR

    def standing(self, source):
        """Why an alert that names this source waits for it: another MAS Manager runs it (ANOTHERS), or no such source
        streams quotes here now (NOT_THERE); '' for one Local Alerts may use, an automatic alert and the key's source."""
        if source in (AUTO, KEYED) or source in self.run:
            return ''
        return ANOTHERS if source in self.anothers else NOT_THERE

    def had_no_room(self, resource):
        """Whether this source kept answering 429 and is passed over for now."""
        return self._lately(self.full.get(resource, (0, None))[1])

    def automatic(self):
        """The source automatic alerts use: the first running one with market prices that has neither refused the stream
        lately nor had no room. When only ones with no room are left, the first of those: it may have room again at any moment."""
        open_to = [row['resource'] for row in self.known if row['resource'] not in self.not_market
                   and not self._lately(self.refused.get(row['resource']))]
        return next((resource for resource in open_to if not self.had_no_room(resource)), open_to[0] if open_to else None)

    def misplaced(self):
        """Whether symbols belong on another stream now. An automatic alert's: its source stopped, or is passed over while
        another isn't, or one of its own MAS Manager's is there instead of one that isn't, or the keyed stream takes it
        (it is ready, has room again, or is due to try it again). A reader's the keyed stream takes. Two sources alike are
        never swapped: the stream stays where it is. Also when a stream is open on a source that turned out to be another
        MAS Manager's, and when a source that refused may be asked again."""
        if self.anothers.intersection(self.tasks):
            return True
        if any(task.done() and not self._lately(self.refused.get(resource)) for resource, (_, task) in self.tasks.items()):
            return True
        best, keyed = self.automatic(), self.keyed_stream()
        if keyed:
            mine, readers = self._for_key(self._key_first(keyed, best))
            if (mine | readers) - self.on_key or any(self.placement.get(symbol) != keyed and not self.keyed.doubted(symbol)
                                                     for symbol in mine):
                return True
        if not self.wanted.get(AUTO) or self.keyless is None or best is None or best == self.keyless:
            return False
        return (self.keyless not in self.run or ORDER.index(self.run[best]) < ORDER.index(self.run[self.keyless])
                or self.had_no_room(self.keyless) and not self.had_no_room(best))

    def keyed_stream(self):
        """The keyed stream, when it is ready and has not refused lately."""
        if self.keyed is None or not self.keyed.ready():
            return None
        return None if self._lately(self.refused.get(self.keyed.resource)) else self.keyed.resource

    def _key_first(self, keyed, auto):
        """Whether automatic alerts use the keyed stream before the source without a key: not while its vendor has no room
        and the other has."""
        return not (auto is not None and self.had_no_room(keyed) and not self.had_no_room(auto))

    def _for_key(self, first):
        """The symbols the keyed stream takes now: (the automatic alerts', when they use it `first`; then those only a
        reader here asked for, while room is left). In each the ones to be tried again come last, and of the alerts' they
        leave the room the alerts that name the key's source need: trying one never costs another alert its place."""
        def ordered(symbols):
            return sorted((symbol for symbol in symbols if self.keyed.covers(symbol)),
                          key=lambda symbol: (self.keyed.doubted(symbol), symbol))
        named, mine, readers = self.wanted.get(KEYED, set()), set(), set()
        for symbol in ordered(self.wanted.get(AUTO, ())) if first else ():
            taken = mine | named if self.keyed.doubted(symbol) else mine
            if symbol in taken or len(taken) < self.keyed.capacity:
                mine.add(symbol)
        for symbol in ordered(self.shared.symbols() - mine - named) if self.shared is not None else ():
            if len(mine | named | readers) < self.keyed.capacity:
                readers.add(symbol)
        return mine, readers

    async def ready_key(self):
        """Look again at a key whose source wasn't ready (at login its Plaza may not be linked yet), so what it covers
        goes to it once it is (misplaced); keyed.prepare asks at most once a minute."""
        if self.keyed is not None and not self.keyed.ready() and any(self.wanted.values()):
            await self.keyed.prepare()

    def terms_of(self, resource):
        """The terms of the source `resource` (its card's, or those its stream passed on, D22); None when unknown."""
        if self.keyed is not None and resource == self.keyed.resource:
            return dict(self.keyed.terms)
        return self.terms.get(resource)

    def resolve(self, source):
        """The stream an alert naming `source` reads: the keyed stream for KEYED (None while it isn't ready), else the
        source itself (None for an automatic alert)."""
        if source == KEYED:
            return self.keyed.resource if self.keyed is not None and self.keyed.ready() else None
        return source

    def place_of(self, symbol):
        """The stream an automatic alert on this symbol reads."""
        return self.placement.get(symbol)

    def watching(self):
        """{source: symbols} the alerts read from each source without a key, its stream open or not: what may be read
        from it when the stream is quiet (latest.py). Not one that refused the stream lately."""
        keyed = self.keyed.resource if self.keyed is not None else None
        return {resource: set(symbols) for resource, symbols in self.alerting.items()
                if resource != keyed and symbols and not self._lately(self.refused.get(resource))}

    def source_of(self, resource):
        """A source here as a read of its latest prices needs it: {resource, name, sourceId, specHash}."""
        name = next((row['name'] for row in self.known if row['resource'] == resource), '') or \
            self.status.get(resource, {}).get('name') or 'Source'
        return {'resource': resource, 'name': name, **self.published.get(resource, {})}

    async def want(self, wanted):
        """Open, change or close streams so each source streams exactly the symbols its alerts watch.
        `wanted`: {source or AUTO: set of symbols}."""
        self.wanted = {key: set(value) for key, value in wanted.items() if value}
        await self.replan()

    async def replan(self):
        """Place what the alerts last asked for again, on the sources as they are now."""
        async with self.placing:
            await self._place()

    def _replan_soon(self):
        """Place them again once the stream that asks has gone on: placing may end it."""
        task = asyncio.ensure_future(self.replan())
        self.replanning.add(task)
        task.add_done_callback(self.replanning.discard)

    async def _place(self):
        await self.sources()
        if self.keyed is not None:
            await self.keyed.prepare()
        plan, placement = {}, {}
        auto, keyed = self.automatic(), self.keyed_stream()
        mine, readers = self._for_key(self._key_first(keyed, auto)) if keyed else (set(), set())
        for symbol in sorted(self.wanted.get(AUTO, set())):
            if symbol in mine:
                plan.setdefault(keyed, set()).add(symbol)
                # One tried again keeps the keyless source's prices until the keyed stream brings one (_run).
                placement[symbol] = auto if auto is not None and self.keyed.doubted(symbol) else keyed
            elif auto is not None:
                placement[symbol] = auto
            else:
                continue
            plan.setdefault(placement[symbol], set()).add(symbol)
        self.placement = placement
        self.keyless = auto if auto in placement.values() else None
        self.unplaced = set(self.wanted.get(AUTO, set())) - set(placement)
        for key, symbols in self.wanted.items():
            if key is AUTO:
                continue
            target = self.resolve(key)
            # The key's source isn't ready, another MAS Manager runs the source, or it isn't running: these wait, and say
            # so. A stream already open on one that missed a look stays, and opens itself again.
            waits = self.standing(key)
            if target is None or waits == ANOTHERS or waits and target not in self.tasks:
                self.unplaced.update(symbols)
                continue
            plan.setdefault(target, set()).update(symbols)
        self.alerting = {key: set(symbols) for key, symbols in plan.items()}
        if readers:
            plan.setdefault(keyed, set()).update(readers)
        self.on_key = set(plan.get(keyed, ())) if keyed else set()
        self.trying = {symbol for symbol in mine | readers if self.keyed.doubted(symbol)} - self.wanted.get(KEYED, set())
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
            if self.keyed is not None and resource == self.keyed.resource:
                self.trial = {'symbols': symbols, 'since': None}
            self.tasks[resource] = (symbols, asyncio.create_task(self._run(resource, symbols)))

    async def _stop(self, resource):
        entry = self.tasks.pop(resource, None)
        self.status.pop(resource, None)
        self.down.discard(resource)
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
                    if isinstance(event.get('terms'), dict):  # a stream that passes on its source's terms (D22)
                        self.terms[resource] = dict(event['terms'])
                    self._state(resource, 'live' if event.get('status') == 'live' else 'waiting')
                    self.full.pop(resource, None)
                    self.down.discard(resource)
                    delay = FIRST_RETRY
                    rows = [row for row in rows if isinstance(row, dict)]
                    if self.keyed is not None and resource == self.keyed.resource:
                        if self.trial is not None and self.trial['since'] is None:
                            self.trial['since'] = self.clock()  # connected and subscribed: the vendor may price them now
                        proven = self.keyed.served({str(row.get('ticker') or '').upper() for row in rows})
                        if proven:  # it prices one it had missed: that alert reads it from this row on
                            self.trying -= proven
                            self.placement.update({symbol: resource for symbol in proven if symbol in self.placement})
                            self._replan_soon()
                    if self.shared is not None and self.keyed is not None and resource == self.keyed.resource:
                        self.shared.publish(rows)
                        mine = self.alerting.get(resource, set())
                        rows = [row for row in rows if str(row.get('ticker') or '').upper() in mine]
                    await self.on_rows(resource, rows)
                raise ConnectionError('The source ended its stream.')
            except asyncio.CancelledError:
                raise
            except Exception as error:
                code = getattr(getattr(error, 'response', None), 'status_code', None) or getattr(error, 'status_code', None)
                if self.keyed is not None and resource == self.keyed.resource and self.trying and set(symbols) - self.trying:
                    # What it was asked to try again may be why: those go first, so the ones it prices stay on it.
                    self.keyed.missed(sorted(self.trying))
                    self.trying, code = set(), None
                    self._replan_soon()
                if code in (401, 403, 409, 422):
                    self.refused[resource] = self.clock()  # it won't stream these quotes for Local Alerts
                    self._state(resource, 'refused', f'The source refused the price stream ({code}).')
                    LOG.warning('%s refused the quote stream (%s)', self.status.get(resource, {}).get('name', 'A source'), code)
                    if resource in self.placement.values():  # the automatic alerts go elsewhere; one that names it stays
                        self._replan_soon()
                    return
                if code == 429:
                    times = self.full.get(resource, (0, None))[0] + 1
                    self.full[resource] = (times, self.clock() if times >= FULL_AFTER else None)
                    if times == FULL_AFTER:
                        LOG.warning('%s has had no room for the quote stream %d times (429); automatic alerts use another source '
                                    'while one is there', self.status.get(resource, {}).get('name', 'A source'), times)
                    if times >= FULL_AFTER and resource in self.placement.values():
                        self._replan_soon()  # with nowhere else to go they stay, and this stream goes on waiting
                self.down.add(resource)
                self._state(resource, 'retrying', NO_ROOM if code == 429 else str(error) or type(error).__name__)
                # A stop is a warning, so the log a person sends with a problem report has it (the
                # component's log keeps warnings only); one that goes on stopping is written once every REFUSED_FOR.
                level = logging.INFO if self._lately(self.warned.get(resource)) else logging.WARNING
                if level == logging.WARNING:
                    self.warned[resource] = self.clock()
                LOG.log(level, 'quote stream from %s stopped (%s%s); again in %d s', self.status.get(resource, {}).get('name', 'a source'),
                        type(error).__name__, f' {code}' if code else '', delay)
            await self.sleep(delay)
            delay = min(delay * 2, LAST_RETRY)

    async def review(self):
        """QUIET_FOR seconds after the keyed stream connected and subscribed, the symbols it has never priced go back to
        the keyless source for a while (keyed.missed), and are tried again after it: what a source covers is learned from
        what it serves, not assumed of a vendor, and a quiet stream may only mean its market is closed. A symbol it priced
        once stays proven (keyed.priced); a stream that never connected judges nothing."""
        trial, keyed = self.trial, self.keyed
        if trial is None or keyed is None:
            return
        current = self.tasks.get(keyed.resource)
        if current is None or current[0] != trial['symbols']:
            self.trial = None
            return
        if trial['since'] is None or self.clock() - trial['since'] < QUIET_FOR:
            return
        self.trial = None
        missing = sorted(symbol for symbol in trial['symbols'] if symbol.upper() not in keyed.priced)
        if missing:
            keyed.missed(missing)
            await self.replan()

    def report(self):
        """What the view shows about where prices come from."""
        rows = [dict(row, resource=resource) for resource, row in self.status.items()]
        return {'sources': [{'resource': r['resource'], 'name': r['name']} for r in self.known], 'streams': rows,
                'unplaced': sorted(self.unplaced), **({'keyed': self.keyed.report()} if self.keyed is not None else {})}

    async def close(self):
        for task in list(self.replanning):
            task.cancel()
        await asyncio.gather(*self.replanning, return_exceptions=True)
        for resource in list(self.tasks):
            await self._stop(resource)
