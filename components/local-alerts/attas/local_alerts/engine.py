"""The watcher: every price the feed brings is checked against the active alerts on that symbol; one that fires is
recorded and shown through Retis MAS Manager. Every 30 seconds it stops alerts whose expiry passed and writes what
alerts remember between prices.

An indicator alert is checked in a task of its own, since its value comes from the Calculator (indicators.py): one
at a time for each alert, so a slow answer never holds up the prices of other alerts.

An analyst alert watches no price: every tick its analyst watcher (analyst.py) asks Local Analyst for the stock's
sentiment or newly tagged stories, in a task of its own, one check at a time.

A symbol whose stream has brought nothing new for a while has its latest price read from the same source (latest.py), so
an alert isn't missed because a stream is quiet, full or down."""
from __future__ import annotations

import asyncio
import itertools
import logging
import time

from phemacast.core import notices

from . import words
from .conditions import check, ready_again, stamp
from .contracts import DEFAULT_DELIVER, INDICATOR_KINDS, NOT_PRICED
from .feed import AUTO
from .latest import Unreadable, newer
from .notify import NO_MANAGER
from .store import AlertError

LOG = logging.getLogger('local_alerts')
TICK = 30
FIRST = (3, 10)  # seconds before the first two looks, so a source that starts a moment later is found soon
CHOICES_EVERY = 60  # seconds between looks at the sources the key's menu lists (keyed.key_choices)


class AlertEngine:
    def __init__(self, store, feed_factory, notifier, indicators=None, analyst_factory=None, latest=None):
        self.store, self.notifier, self.indicators = store, notifier, indicators
        self.latest = latest   # reads the latest price of symbols whose stream is quiet (latest.py)
        self.rereading = None  # that read under way
        self.analyst = analyst_factory(self._fire) if analyst_factory else None
        self.reading = None    # the analyst check under way
        self.feed = feed_factory(self.observe)
        self.prices = {}       # symbol -> the latest quote seen: {price, changePercent, observedAt, source}, and when it
        #                        was last known to be the latest (`checkedAt`), streamed or read
        self.seen = {}         # symbol -> (observedAt, last) of the latest quote checked, so a repeated row is skipped
        self.read_at = {}      # (resource, symbol) -> the time of the latest quote read: a stream's older row isn't news
        self.loop = None
        self.ticker = None
        self.pending = set()   # tasks started with later()
        self.computing = set() # indicator alerts whose value is being asked for
        self.list_choices = None  # what lists the key's source menu now (keyed.key_choices), set by build
        self.key_choices = []     # that menu as last listed: [{value, name}], offered in the health details
        self.choices_at = None

    def wanted(self):
        """{source or AUTO: symbols} the active alerts watch."""
        found = {}
        for alert in self.store.list():
            if alert['state'] == 'active' and alert['condition']['kind'] not in NOT_PRICED:
                source = (alert.get('source') or {}).get('resource') or AUTO
                found.setdefault(source, set()).add(alert['symbol'])
        return found

    async def sync(self):
        await self.feed.want(self.wanted())
        if self.latest is not None:
            self.latest.watch(self.feed.watching())

    def quiet_reason(self, alert):
        """Why the latest price of this alert's symbol could not be read while its stream brings none; '' when it could."""
        if self.latest is None or alert['state'] != 'active' or alert['condition']['kind'] in NOT_PRICED:
            return ''
        chosen = self.feed.resolve((alert.get('source') or {}).get('resource'))
        return self.latest.reason(chosen or self.feed.place_of(alert['symbol']), alert['symbol'])

    async def observe(self, resource, rows):
        now = self.store.now()
        alerts = [a for a in self.store.list() if a['state'] == 'active' and a['condition']['kind'] not in NOT_PRICED]
        for row in rows:
            symbol = str(row.get('ticker') or '').upper()
            if not symbol or row.get('last') is None:
                continue
            mark = (row.get('observedAt'), row.get('last'))
            if self.seen.get((resource, symbol)) == mark:
                continue  # a stream repeats every symbol's latest row with each event
            if row.get('observedAt') and newer(self.read_at.get((resource, symbol)), row['observedAt']):
                continue  # the stream is behind the price that was read: it would look like a move back
            self.seen[(resource, symbol)] = mark
            if self.latest is not None:
                self.latest.heard(resource, symbol)
            self.prices[symbol] = {'price': row.get('last'), 'changePercent': row.get('changePercent'),
                                   'observedAt': row.get('observedAt'), 'currency': row.get('currency'), 'source': resource,
                                   'checkedAt': stamp(now)}
            for alert in alerts:
                chosen = self.feed.resolve((alert.get('source') or {}).get('resource'))
                if alert['symbol'] != symbol or (chosen or self.feed.place_of(symbol)) != resource:
                    continue
                if alert['condition']['kind'] in INDICATOR_KINDS:
                    if self.indicators is not None and alert['id'] not in self.computing:
                        self.computing.add(alert['id'])
                        self.later(self._indicator(alert['id'], dict(row), resource))
                    continue
                fired, watch, detail = check(alert, row, now)
                if fired and ready_again(alert, now):
                    await self._fire(alert, watch, detail, resource)
                else:
                    self.store.remember(alert['id'], watch)

    async def _indicator(self, identity, row, resource=None):
        """Check one indicator alert with the value the Calculator gives for this price."""
        try:
            alert = self.store.get(identity)
            if alert['state'] != 'active':
                return
            indicator = alert['condition']['indicator']
            value = await self.indicators.value(alert['symbol'], indicator, float(row['last']), row.get('observedAt'))
            alert = self.store.get(identity)  # it may have changed while the value was asked for
            if alert['state'] != 'active' or alert['condition'].get('indicator') != indicator:
                return
            now = self.store.now()
            fired, watch, detail = check(alert, row, now, value)
            if fired and ready_again(alert, now):
                await self._fire(alert, watch, detail, resource)
            else:
                self.store.remember(identity, watch)
        except AlertError:
            pass  # removed meanwhile
        except Exception:
            LOG.exception('An indicator alert could not be checked')
        finally:
            self.computing.discard(identity)

    async def _fire(self, alert, watch, detail, resource=None):
        """Record a firing and have the Manager deliver it where the alert says. Off the computer it carries no more
        than the source of its price allows (`notices.cap` of the source's terms); an alert whose source can't be told
        (an analyst's, or a source whose card isn't known) sends nothing of it."""
        title, body = words.fired(alert, detail)
        record = self.store.fired(alert['id'], watch, detail, title, 'pending')
        deliver = list(alert.get('deliver') or DEFAULT_DELIVER)
        if set(deliver) == set(DEFAULT_DELIVER):
            deliver = None  # the desktop and the phones: the call every Manager takes, as before release 0.3
        terms = self.feed.terms_of(resource) if deliver and resource and hasattr(self.feed, 'terms_of') else None
        delivered, sent = await self.notifier.deliver(
            title, body, destinations=deliver, style=alert.get('style') or notices.DEFAULT_STYLE,
            brief=words.brief(alert), cap=notices.cap([terms]) if resource else 'none')
        self.store.delivered(record['event'], delivered, sent)
        if delivered == NO_MANAGER:
            LOG.warning('An alert fired but Retis MAS Manager is not running to show it; it is kept in Local Alerts.')
        if record['alert']['state'] != 'active':
            # A once-only alert stopped watching: its stream changes, after this price (the stream's own task is here).
            self.later(self.sync())

    async def refresh_choices(self, force=False):
        """List the key's source menu again: once a minute, or now (`force`). One that fails keeps the last list."""
        if self.list_choices is None:
            return
        now = time.monotonic()
        if not force and self.choices_at is not None and now - self.choices_at < CHOICES_EVERY:
            return
        self.choices_at = now
        try:
            self.key_choices = await self.list_choices()
        except Exception as error:
            LOG.info('The sources for the key could not be listed now: %s', type(error).__name__)

    def read_quiet(self):
        """Start reading the latest prices of the watched symbols whose stream has brought nothing new for a while, unless
        a read is under way: it waits for the source, so it is a task of its own and holds up no other look."""
        if self.latest is not None and (self.rereading is None or self.rereading.done()):
            due = self.latest.due(self.feed.watching())
            if due:
                self.rereading = self.later(self._quiet(due))
        return self.rereading

    async def _quiet(self, due):
        for resource, symbols in due.items():
            source = self.feed.source_of(resource)
            try:
                rows = await self.latest.read(source, symbols)
            except Unreadable as error:
                if not self.latest.reason(resource, symbols[0]):
                    LOG.warning('%d watched symbols have no new price: %s', len(symbols), error)
                self.latest.waited(resource, symbols, str(error))
                continue
            except Exception as error:
                LOG.exception('The latest prices could not be read')
                self.latest.waited(resource, symbols, type(error).__name__)
                continue
            found = {str(row.get('ticker') or '').upper(): row for row in rows if row.get('last') is not None}
            fresh = [row for symbol, row in found.items() if symbol in symbols
                     and newer(row.get('observedAt'), (self.seen.get((resource, symbol)) or (None,))[0])]
            got = {str(row['ticker']).upper() for row in fresh}
            # Nothing newer: the price shown is still the latest, as of now.
            for symbol in set(symbols) & set(found) - got:
                kept = self.prices.get(symbol)
                if kept is not None and kept.get('source') == resource:
                    kept['checkedAt'] = stamp(self.store.now())
            self.latest.waited(resource, [symbol for symbol in symbols if symbol not in got and symbol in found])
            self.latest.waited(resource, [symbol for symbol in symbols if symbol not in found],
                               f'{source["name"]} gave no latest price.')
            self.read_at.update({(resource, str(row['ticker']).upper()): row['observedAt'] for row in fresh})
            await self.observe(resource, fresh)

    async def look(self):
        """One regular look: the tick, then the streams again when a source appeared that alerts wait for, or where they
        belong changed (feed.misplaced), the key's source being ready at last included."""
        await self.tick()
        await self.feed.ready_key()
        if self.feed.unplaced or self.feed.misplaced():
            await self.sync()
        self.read_quiet()

    async def tick(self):
        if self.store.expire():
            await self.sync()
        self.store.flush()
        await self.feed.sources(force=False)
        await self.refresh_choices()
        await self.feed.review()
        self.read_analysts()

    def read_analysts(self, force=False):
        """Start the analyst check unless one is under way."""
        if self.analyst is not None and (self.reading is None or self.reading.done()):
            self.reading = self.later(self._analysts(force))
        return self.reading

    async def _analysts(self, force):
        try:
            await self.analyst.check(force=force)
        except Exception:
            LOG.exception('The analyst alerts could not be checked')

    async def start(self):
        self.loop = asyncio.get_running_loop()
        await self.feed.sources(force=True)
        await self.sync()
        self.later(self.refresh_choices(force=True))

        async def every():
            # Sources start beside Local Alerts at login: look again soon, then every TICK seconds.
            for pause in itertools.chain(FIRST, itertools.repeat(TICK)):
                await asyncio.sleep(pause)
                try:
                    await self.look()
                except Exception:
                    LOG.exception('Local Alerts tick failed')
        self.ticker = asyncio.create_task(every())

    def later(self, coroutine):
        """Run a coroutine on the watcher's loop as its own task, kept until it ends."""
        task = asyncio.get_running_loop().create_task(coroutine)
        self.pending.add(task)
        task.add_done_callback(self.pending.discard)
        return task

    def soon(self, coroutine, timeout=None):
        """Run a coroutine on the watcher's loop from the pulse's worker thread; wait for it when `timeout` is given.
        Before the watcher starts (a check that only builds it), it is closed unrun."""
        if self.loop is None or self.loop.is_closed():
            coroutine.close()
            return None
        future = asyncio.run_coroutine_threadsafe(coroutine, self.loop)
        return future.result(timeout) if timeout else future

    async def close(self):
        for task in [self.ticker, *self.pending]:
            if task:
                task.cancel()
        await asyncio.gather(*(task for task in [self.ticker, *self.pending] if task), return_exceptions=True)
        await self.feed.close()
        self.store.flush()
