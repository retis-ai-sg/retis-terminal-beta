"""The watcher: every price the feed brings is checked against the active alerts on that symbol; one that fires is
recorded and shown through Retis MAS Manager. Every 30 seconds it stops alerts whose expiry passed and writes what
alerts remember between prices.

An indicator alert is checked in a task of its own, since its value comes from the Calculator (indicators.py): one
at a time for each alert, so a slow answer never holds up the prices of other alerts.

An analyst alert watches no price: every tick its analyst watcher (analyst.py) asks Local Analyst for the stock's
sentiment or newly tagged stories, in a task of its own, one check at a time."""
from __future__ import annotations

import asyncio
import itertools
import logging

from . import words
from .conditions import check, ready_again
from .contracts import INDICATOR_KINDS, NOT_PRICED
from .feed import AUTO
from .notify import NO_MANAGER
from .store import AlertError

LOG = logging.getLogger('local_alerts')
TICK = 30
FIRST = (3, 10)  # seconds before the first two looks, so a source that starts a moment later is found soon


class AlertEngine:
    def __init__(self, store, feed_factory, notifier, indicators=None, analyst_factory=None):
        self.store, self.notifier, self.indicators = store, notifier, indicators
        self.analyst = analyst_factory(self._fire) if analyst_factory else None
        self.reading = None    # the analyst check under way
        self.feed = feed_factory(self.observe)
        self.prices = {}       # symbol -> the latest quote seen: {price, changePercent, observedAt, source}
        self.seen = {}         # symbol -> (observedAt, last) of the latest quote checked, so a repeated row is skipped
        self.loop = None
        self.ticker = None
        self.pending = set()   # tasks started with later()
        self.computing = set() # indicator alerts whose value is being asked for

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
            self.seen[(resource, symbol)] = mark
            self.prices[symbol] = {'price': row.get('last'), 'changePercent': row.get('changePercent'),
                                   'observedAt': row.get('observedAt'), 'currency': row.get('currency'), 'source': resource}
            for alert in alerts:
                chosen = (alert.get('source') or {}).get('resource')
                if alert['symbol'] != symbol or (chosen or self.feed.place_of(symbol)) != resource:
                    continue
                if alert['condition']['kind'] in INDICATOR_KINDS:
                    if self.indicators is not None and alert['id'] not in self.computing:
                        self.computing.add(alert['id'])
                        self.later(self._indicator(alert['id'], dict(row)))
                    continue
                fired, watch, detail = check(alert, row, now)
                if fired and ready_again(alert, now):
                    await self._fire(alert, watch, detail)
                else:
                    self.store.remember(alert['id'], watch)

    async def _indicator(self, identity, row):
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
                await self._fire(alert, watch, detail)
            else:
                self.store.remember(identity, watch)
        except AlertError:
            pass  # removed meanwhile
        except Exception:
            LOG.exception('An indicator alert could not be checked')
        finally:
            self.computing.discard(identity)

    async def _fire(self, alert, watch, detail):
        title, body = words.fired(alert, detail)
        record = self.store.fired(alert['id'], watch, detail, title, 'pending')
        delivered = await self.notifier.notify(title, body)
        self.store.delivered(record['event'], delivered)
        if delivered == NO_MANAGER:
            LOG.warning('An alert fired but Retis MAS Manager is not running to show it; it is kept in Local Alerts.')
        if record['alert']['state'] != 'active':
            # A once-only alert stopped watching: its stream changes, after this price (the stream's own task is here).
            self.later(self.sync())

    async def tick(self):
        if self.store.expire():
            await self.sync()
        self.store.flush()
        await self.feed.sources(force=False)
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

        async def every():
            # Sources start beside Local Alerts at login: look again soon, then every TICK seconds.
            for pause in itertools.chain(FIRST, itertools.repeat(TICK)):
                await asyncio.sleep(pause)
                try:
                    await self.tick()
                    if self.feed.unplaced:
                        await self.sync()  # a source that appears picks up automatic alerts waiting for one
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
