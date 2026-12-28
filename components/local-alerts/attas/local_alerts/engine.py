"""The watcher: every price the feed brings is checked against the active alerts on that symbol; one that fires is
recorded and shown through Retis MAS Manager. Every 30 seconds it stops alerts whose expiry passed and writes what
alerts remember between prices.

An indicator alert is checked in a task of its own, since its value comes from the Calculator (indicators.py): one
at a time for each alert, so a slow answer never holds up the prices of other alerts.

An analyst alert watches no price: every tick its analyst watcher (analyst.py) asks Local Analyst for the stock's
sentiment or newly tagged stories, in a task of its own, one check at a time.

A symbol whose stream has brought nothing new for a while has its latest price read from the same source (latest.py), so
an alert isn't missed because a stream is quiet, full or down.

A crossing alert that has seen no price since it was made, resumed or changed starts from the latest price its own
source gave for the symbol before (`_held`): the next price on
the other side of its level or line fires it. A price is held only while an alert reads it (`forget`): one nothing
watched for a while starts afresh, and its first price only says where it is, as with none held. An alert made on the
alerts page also carries the price the page showed for its symbol then (`shown_quote`; Alvin 2026-12-21: "Page sends
shown price"): with no price held, or an older one, it starts from that one when it came from the source it reads, so
a source that doesn't send its last price again still fires on the first crossing. An AI app's alert carries none.
An indicator's or a calculation's crossing needs the Calculator's value, so it starts from its first value.

A crossing fires only on a price newer, in its source's own time, than the one it started from (Alvin 2026-12-21:
"Source's own clock (Recommended)"), and its watch keeps the newest price it has seen (`watch['newest']`: its
observedAt and price): an older one is passed over, and the same one again is a repeat. A late source still fires;
when the shown price was already stale, a move since then fires at once. A price whose time can't be read is checked
as before. This computer's clock never decides which price is news (from_start).

A price alert that isn't a crossing (at or above, at or below, a move) counts only prices newer than itself (Alvin,
2026-12-25, D11: "Wait for new price"): a price its source observed before the alert was made,
resumed or changed (`watching_since`, else `created_at`) never fires it, so one set before the open waits for the day's
first trade rather than firing on the last close, and a stream that replays its last row after a restart fires nothing.
A crossing already waits for a price newer than the one it started from (from_start), on its source's own clock. While
the newest price is older than such an alert, the page says it waits for one (`waits_newer`, #1177)."""
from __future__ import annotations

import asyncio
import itertools
import logging
import time

from phemacast.core import notices

from . import words
from .conditions import calculations, check, computed, instant, number, quote_time, ready_again, stamp, value_key
from .contracts import COMPARE, DEFAULT_DELIVER, EDGE_KINDS, INDICATOR_KINDS, NOT_PRICED
from .feed import AUTO
from .latest import Unreadable, newer
from .notify import NO_MANAGER
from .operands import CROSSING, FIELDS as QUOTE_FIELDS
from .store import AlertError, shown_price

LOG = logging.getLogger('local_alerts')
TICK = 30
UNREAD_KEPT = 86400  # seconds a read's time is kept after no active alert reads its symbol (read_at)
FIRST = (3, 10)  # seconds before the first two looks, so a source that starts a moment later is found soon
CHOICES_EVERY = 60  # seconds between looks at the sources the key's menu lists (keyed.key_choices)
# What is held of the latest quote from each source: its time and the fields a condition's rows read (operands.py).
HELD = ('observedAt', *(spec[2] for spec in QUOTE_FIELDS.values()))


def shown_start(alert, resource):
    """The quote the alerts page showed for the alert's symbol when it was made (`shown_quote`), as HELD fields, or None:
    none was sent (an AI app's alert, a chart's), it doesn't fit (store.py shown_price: another symbol's, its time more
    than SKEW later than when the alert was made, or no time, or no price above zero), or it came from another source
    than the one the alert reads (`resource`). A new condition, a resume or a later expiry drops it (store.py _afresh);
    a new name, note, Send to or cooldown keeps it. Nothing kept wrong in it stops the other alerts on the same price
    being checked."""
    stored = alert.get('shown_quote')
    if isinstance(stored, dict) and 'symbol' not in stored:
        stored = {**stored, 'symbol': alert.get('symbol')}  # an earlier build of the page sent none: it was the alert's
    try:
        shown = shown_price(stored, instant(alert['created_at']), alert.get('symbol'))
        if shown is None or not resource or shown['source'] != resource:
            return None
    except (KeyError, TypeError, ValueError):
        return None
    return {'observedAt': shown['observed_at'], 'last': shown['price'], 'changePercent': shown.get('change_percent')}


def crossing(condition):
    """Whether the condition fires on a move through something: a level's, a line's, an indicator's or a rule's."""
    return condition['kind'] in EDGE_KINDS or (condition['kind'] == COMPARE and any(
        rule.get('op') in CROSSING for rule in condition.get('rules') or ()))


def moves_held(held, row):
    """Whether `row` replaces `held`, the quote its source gave before for the symbol: held quotes only move forward in
    the source's own time. An older one replayed never replaces a newer one, nor one whose time can't be read a quote
    whose time can; with none held, or one whose time can't be read, any does (the fifth review of #835)."""
    try:
        then = quote_time((held or {}).get('observedAt'))
    except ValueError:
        return True
    try:
        return quote_time(row.get('observedAt')) >= then
    except ValueError:
        return False


def moved_off(alert, resource):
    """The alert started afresh when its newest price came from another source than `resource`, the one whose price is
    checked now: its source was changed, or its symbol's place moved (feed.misplaced). It starts as a new alert on that
    source does: from the price it holds (_held), else this price only says where the price is (the fifth and sixth
    reviews of #835). An indicator's starts from its first value, as a new one does. None for any other."""
    newest = (alert.get('watch') or {}).get('newest')
    if isinstance(newest, dict) and newest.get('source') and newest['source'] != resource:
        return {**alert, 'watch': {}}
    return None


def from_start(started, fired, watch, row, resource):
    """(fired, watch) for a crossing alert after `check`, by its source's own clock (Alvin, 2026-12-21: "Source's own
    clock (Recommended)"). `started` is the alert as it was checked: its `watch['newest']` is the time (observedAt),
    price and source of the newest price it has seen, from the one it started from on (the shown price, or the latest
    its source gave before: _held). A price older than that one is passed over: it neither says a side nor fires (the
    fifth review of #835). The same price at the same time is a repeat; a different one at that time, or any newer one,
    may fire it and becomes the newest. With nothing to start from, its first price says where it is and becomes the
    newest. A price whose time can't be read (quote_time) is checked as before, and may fire; it is never the newest."""
    if not crossing(started['condition']):
        return fired, watch
    try:
        when = quote_time(row.get('observedAt'))
    except ValueError:
        return fired, watch
    before = started.get('watch') or {}
    newest = before.get('newest')
    if not isinstance(newest, dict):  # an earlier build kept only the start's time (`start`)
        newest = {'at': before['start']} if isinstance(before.get('start'), str) else {}
    try:
        then = quote_time(newest.get('at'))
    except ValueError:
        then = None
    if then is not None and (when < then or (when == then and number(row.get('last')) == number(newest.get('price')))):
        return False, before
    watch = {key: value for key, value in watch.items() if key != 'start'}
    newest = {'at': row['observedAt'].strip(), 'price': number(row.get('last')), 'source': resource}
    return fired, {**watch, 'newest': newest}


def made_at(alert):
    """When the alert began to watch: resumed or changed (`watching_since`), else made; None when it can't be read."""
    try:
        return instant(alert.get('watching_since') or alert.get('created_at'))
    except ValueError:
        return None


def before_alert(alert, row) -> bool:
    """Whether this price was observed, in its source's own time, before an alert that isn't a crossing began to watch
    (D11): it never fires it. A crossing has its own start (from_start); a price whose time can't be read is checked."""
    began = made_at(alert)
    if began is None or crossing(alert['condition']):
        return False
    try:
        return quote_time(row.get('observedAt')) < began
    except ValueError:
        return False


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
        self.seen = {}         # (resource, symbol) -> (observedAt, last) of the latest quote checked, so a repeated row
        #                        is skipped
        self.held = {}         # (resource, symbol) -> the newest such quote's HELD fields in its source's own time
        #                        (moves_held), where a new crossing alert starts
        #                        These two keep only what an active alert reads (forget).
        self.read_at = {}      # (resource, symbol) -> the time of the latest quote read: a stream's older row isn't news,
        #                        even after nothing read the symbol for a while (a read's time stays a floor), up to a day
        self.unread_since = {} # (resource, symbol) in read_at -> when forget() first found no active alert reading it
        self.loop = None
        self.ticker = None
        self.pending = set()   # tasks started with later()
        self.computing = set() # indicator alerts whose value is being asked for
        self.list_choices = None  # what lists the key's source menu now (keyed.key_choices), set by build
        self.key_choices = []     # that menu as last listed: [{value, name}], offered in the health details
        self.choices_at = None
        self.briefings = None     # the briefings' runner (briefings.py), set by build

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
        self.forget()
        if self.latest is not None:
            self.latest.watch(self.feed.watching())
        self.recheck()

    def recheck(self):
        """Indicator alerts with no value yet, checked now with the latest price seen of their symbol. A stream repeats
        a price that stands still (a weekend, a holiday, before the open) and a repeat is not checked again, so an alert
        added then, or one whose value failed, would wait for a new price, days away. With the price it has, it shows the last trading day's value."""
        if self.indicators is None:
            return
        for alert in self.store.list():
            condition = alert['condition']
            if alert['state'] != 'active' or not computed(condition) or alert['id'] in self.computing:
                continue
            symbol, kept = alert['symbol'], self.prices.get(alert['symbol'])
            if not kept or kept.get('price') is None:
                continue  # no price yet: the first one checks it
            chosen = self.feed.resolve((alert.get('source') or {}).get('resource'))
            if (chosen or self.feed.place_of(symbol)) != kept.get('source'):
                continue  # the price seen is another source's, not the one this alert watches
            wanted = [condition['indicator']] if condition['kind'] in INDICATOR_KINDS else calculations(condition)
            if not any(self.indicators.unknown(symbol, indicator) for indicator in wanted):
                continue
            self.computing.add(alert['id'])
            row = {'ticker': symbol, 'last': kept['price'], 'changePercent': kept.get('changePercent'),
                   'observedAt': kept.get('observedAt'), 'currency': kept.get('currency')}
            self.later(self._indicator(alert['id'], row, kept.get('source')))

    def forget(self):
        """Forget the quotes of each (source, symbol) no active alert reads now, as latest.py forgets its waits: when
        one reads it again, its stream's first row is news, and a new crossing alert never starts from a price held
        from before nothing watched it. The time of the latest quote read is kept: a
        restarted stream that replays an older row is still behind it (the second review), until no alert has read the
        symbol for UNREAD_KEPT seconds (the third review)."""
        reading, now = self.read_now(), self.store.now()
        for kept in (self.seen, self.held):
            for pair in set(kept) - reading:
                del kept[pair]
        unread = set(self.read_at) - reading
        for pair in set(self.unread_since) - unread:
            del self.unread_since[pair]
        for pair in unread:
            if (now - self.unread_since.setdefault(pair, now)).total_seconds() >= UNREAD_KEPT:
                del self.read_at[pair], self.unread_since[pair]

    def read_now(self, alerts=None):
        """Each (source, symbol) an active alert on a price reads now: the source it names, or its symbol's place
        (of `alerts` when given, as the store keeps them now)."""
        reading = set()
        for alert in self.store.list() if alerts is None else alerts:
            if alert['state'] == 'active' and alert['condition']['kind'] not in NOT_PRICED:
                chosen = self.feed.resolve((alert.get('source') or {}).get('resource'))
                reading.add((chosen or self.feed.place_of(alert['symbol']), alert['symbol']))
        return reading

    def quiet_reason(self, alert):
        """Why the latest price of this alert's symbol could not be read while its stream brings none; '' when it could."""
        if self.latest is None or alert['state'] != 'active' or alert['condition']['kind'] in NOT_PRICED:
            return ''
        chosen = self.feed.resolve((alert.get('source') or {}).get('resource'))
        return self.latest.reason(chosen or self.feed.place_of(alert['symbol']), alert['symbol'])

    def prices_stopped(self, alert):
        """Whether no price reaches this alert now: its source's stream is stopped and its latest price can't be read
        either. An alert that only waits on a quiet stream isn't."""
        chosen = self.feed.resolve((alert.get('source') or {}).get('resource'))
        return bool(self.quiet_reason(alert)) and (chosen or self.feed.place_of(alert['symbol'])) in self.feed.down

    async def observe(self, resource, rows):
        now = self.store.now()
        alerts = [a for a in self.store.list() if a['state'] == 'active' and a['condition']['kind'] not in NOT_PRICED]
        reading = self.read_now(alerts)
        for row in rows:
            symbol = str(row.get('ticker') or '').upper()
            if not symbol or row.get('last') is None:
                continue
            if (resource, symbol) not in reading:
                # No active alert reads it from this source now, or none still does after an alert on an earlier row of
                # these fired (paused, changed or removed meanwhile): its quote isn't held, or a resumed alert would
                # start from it days later (forget; the third review of #835).
                continue
            mark, held = (row.get('observedAt'), row.get('last')), self.held.get((resource, symbol))
            if self.seen.get((resource, symbol)) == mark:
                continue  # a stream repeats every symbol's latest row with each event
            if row.get('observedAt') and newer(self.read_at.get((resource, symbol)), row['observedAt']):
                continue  # the stream is behind the price that was read: it would look like a move back
            self.seen[(resource, symbol)] = mark
            if moves_held(held, row):
                self.held[(resource, symbol)] = {key: row.get(key) for key in HELD}
            if self.latest is not None:
                self.latest.heard(resource, symbol)
            self.prices[symbol] = {'price': row.get('last'), 'changePercent': row.get('changePercent'),
                                   'observedAt': row.get('observedAt'), 'currency': row.get('currency'), 'source': resource,
                                   'checkedAt': stamp(now)}
            for index, alert in enumerate(alerts):
                if alert['state'] != 'active' or alert['condition']['kind'] in NOT_PRICED:
                    continue  # it fired on an earlier row of these and stopped, or was paused, changed or removed meanwhile
                chosen = self.feed.resolve((alert.get('source') or {}).get('resource'))
                if alert['symbol'] != symbol or (chosen or self.feed.place_of(symbol)) != resource:
                    continue
                if computed(alert['condition']):
                    if self.indicators is not None and alert['id'] not in self.computing:
                        self.computing.add(alert['id'])
                        self.later(self._indicator(alert['id'], dict(row), resource))
                    continue
                started = self._held(moved_off(alert, resource) or alert, held, now, resource)
                fired, watch, detail = check(started, row, now)
                fired, watch = from_start(started, fired, watch, row, resource)
                fired = fired and not before_alert(alert, row)
                if fired and ready_again(alert, now):
                    await self._fire(alert, watch, detail, resource, was=alert)
                    # The person may have paused, changed or removed an alert while the notice was out: every alert is
                    # read again before the next price is checked against it, and what they read too.
                    current = {a['id']: a for a in self.store.list()}
                    alerts[:] = [current.get(a['id'], {**a, 'state': 'removed'}) for a in alerts]
                    reading = self.read_now(list(current.values()))
                else:
                    self.store.remember(alert['id'], watch, was=alert)
                    alerts[index] = {**alert, 'watch': watch}  # the next row of these goes on from here

    @staticmethod
    def _held(alert, held, now, resource=None):
        """The alert as it starts from `held`, the quote its source (`resource`) gave before this price (HELD): a
        crossing alert that has seen no price since it was made, resumed or changed (no side of its level, line or rules
        yet) takes the side that quote was on, so a move through the level from there fires. The
        price the alerts page showed when the alert was made (shown_start) is taken instead when none is held or it is
        the later one. A line is taken where it was at that quote's own time, in its source's clock, as each later price
        is checked at its own (the fifth review); when that time can't be read, where it was when the alert started
        afresh (`watching_since`). Only the side is taken, with that quote as the newest price seen when its time can be
        read (from_start): that quote never fires it itself. Any other alert, or none held or shown, is as it was."""
        watch, kind = alert.get('watch') or {}, alert['condition']['kind']
        if (kind not in EDGE_KINDS and kind != COMPARE) or 'side' in watch or 'sides' in watch:
            return alert
        shown = shown_start(alert, resource)
        if not held or held.get('last') is None or (shown and newer(shown['observedAt'], held.get('observedAt'))):
            held = shown
        if not held:
            return alert
        try:
            quote_time(held.get('observedAt'))
            at = held['observedAt']
        except ValueError:
            at = None  # a time that can't be read starts nothing: the next price is checked as before
        since = alert.get('watching_since') or alert.get('created_at')
        _, start, _ = check(alert, {**held, 'ticker': alert['symbol'], 'observedAt': at or since}, now)
        if at:
            start['newest'] = {'at': at.strip(), 'price': number(held.get('last')), 'source': resource}
        return {**alert, 'watch': start}

    async def _indicator(self, identity, row, resource=None):
        """Check one indicator alert with the value the Calculator gives for this price."""
        try:
            alert = self.store.get(identity)
            if alert['state'] != 'active':
                return
            condition = alert['condition']
            if condition['kind'] in INDICATOR_KINDS:
                value = await self.indicators.value(alert['symbol'], condition['indicator'], float(row['last']), row.get('observedAt'))
            else:  # a compare alert: each calculation its rules ask for, once
                value = {}
                for wanted in calculations(condition):
                    value[value_key(wanted)] = await self.indicators.value(alert['symbol'], wanted, float(row['last']), row.get('observedAt'))
            alert = self.store.get(identity)  # it may have changed while the values were asked for
            if alert['state'] != 'active' or alert['condition'] != condition:
                return
            now = self.store.now()
            started = moved_off(alert, resource) or alert
            fired, watch, detail = check(started, row, now, value)
            fired, watch = from_start(started, fired, watch, row, resource)
            fired = fired and not before_alert(alert, row)
            if fired and ready_again(alert, now):
                await self._fire(alert, watch, detail, resource, was=alert)
            else:
                self.store.remember(identity, watch, was=alert)
        except AlertError:
            pass  # removed meanwhile
        except Exception:
            LOG.exception('An indicator alert could not be checked')
        finally:
            self.computing.discard(identity)

    async def _fire(self, alert, watch, detail, resource=None, was=None):
        """Record a firing and have the Manager deliver it where the alert says. Off the computer it carries no more
        than the source of its price allows (`notices.cap` of the source's terms); an alert whose source can't be told
        (an analyst's, or a source whose card isn't known) sends nothing of it. With `was`, the copy the price was
        checked against: one paused, changed or removed since doesn't fire (store.fired)."""
        title, body = words.fired(alert, detail)
        record = self.store.fired(alert['id'], watch, detail, title, 'pending', was=was)
        if record is None:
            return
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
            self.forget()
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
            due = self.latest.due(self.feed.watching(), self.feed.down)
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
            # An alert paused, changed or removed while the read waited may leave none reading a symbol: its quote isn't
            # held, or a resumed alert would start from it days later (forget; the second review of #835).
            reading = self.read_now()
            await self.observe(resource, [row for row in fresh if (resource, str(row['ticker']).upper()) in reading])

    async def look(self):
        """One regular look: the tick, then the streams again when a source appeared that alerts wait for, or where they
        belong changed (feed.misplaced), the key's source being ready at last included."""
        await self.tick()
        await self.feed.ready_key()
        if self.feed.unplaced or self.feed.misplaced():
            await self.sync()
        self.read_quiet()
        self.recheck()  # a value that failed is asked again when its wait is over, though no new price came

    async def tick(self):
        if self.store.expire():
            await self.sync()
        self.store.flush()
        await self.feed.sources(force=False)
        await self.refresh_choices()
        await self.feed.review()
        self.read_analysts()
        if self.briefings is not None:
            try:
                await self.briefings.tick()   # queues what is owed; one briefing runs at a time, in a task of its own
            except Exception:
                LOG.exception('The briefings could not be checked')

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
        if self.briefings is not None and self.briefings.running is not None:
            self.briefings.running.cancel()
            await asyncio.gather(self.briefings.running, return_exceptions=True)
        await self.feed.close()
        self.store.flush()
