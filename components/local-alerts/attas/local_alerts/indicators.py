"""Indicator values for indicator alerts: the Calculator computes, Local Alerts sends it the rows.

For one symbol and one indicator (`{calculation, parameters, component}`, a calculation the Calculator publishes):

1. **Daily bars** (`market.history.v1`: ticker, timestamp, close) come from a source on this computer, the way the
   Semiconductor Watch reads one (phemacast.core.model_plans): the Data Consultant's plan for that source is read
   through Retis MAS Manager's Plaza link, each planned vendor call is made on the source here (`data_fetch`), and the
   replies are mapped with the plan's mappings. Nothing here knows a vendor. Bars are read again every BARS_EVERY.
2. **The latest price** stands as today's close, so the value moves during the session.
3. **The Calculator** computes the latest value over those rows (`calculate`, scalar), reached through the Manager's
   Plaza link with the rows in the call: it fetches nothing itself and costs no points. A value is asked at most once
   every EVERY seconds for each symbol and indicator.

A step that cannot be done now leaves the value unknown with the reason, which the view shows on the alert.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import hashlib
import json
import logging
import time

from phemacast.core import model_plans as plans
from phemacast.network.own_programs import own_programs

LOG = logging.getLogger('local_alerts')
HISTORY = 'market.history.v1'
FIELDS = ['timestamp', 'close']
BARS_DAYS = 400          # enough daily bars for a 200-day average
BARS_EVERY = 1800        # seconds between two reads of a symbol's bars
EVERY = 60               # seconds between two values of one indicator on one symbol
FAILED_EVERY = 300       # seconds before a step that failed is tried again
MAX_ROWS = 2000          # rows one calculation takes (the Manager passes no more)
PLAN_PREFIX = 'bars'

# What an alert may ask of the Calculator from daily closes: its published calculations that take one value input.
# The Calculator checks each request against its own published schema; this list only fills the view's menu.
OFFERED = {
    'sma': {'parameters': {'period': 20}},
    'ema': {'parameters': {'period': 20}},
    'rsi': {'parameters': {'period': 14}},
    'macd': {'parameters': {'fast_period': 12, 'slow_period': 26, 'signal_period': 9},
             'components': ['macd', 'signal', 'histogram']},
    'bollinger_upper': {'parameters': {'period': 20, 'stddev': 2}},
    'bollinger_middle': {'parameters': {'period': 20, 'stddev': 2}},
    'bollinger_lower': {'parameters': {'period': 20, 'stddev': 2}},
}


def key_of(symbol, indicator):
    """One name for a symbol and indicator, the same for every alert that asks the same."""
    text = json.dumps({'symbol': symbol, **indicator}, sort_keys=True, separators=(',', ':'))
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def today_row(rows, symbol, price, observed_at):
    """The bars with the latest price as today's close: today's bar changed, or a new one after the last."""
    rows = sorted((dict(r) for r in rows if r.get('close') is not None and r.get('timestamp')), key=lambda r: str(r['timestamp']))
    day = str(observed_at or datetime.now(timezone.utc).isoformat())[:10]
    if rows and str(rows[-1]['timestamp'])[:10] == day:
        rows[-1]['close'] = price
    elif not rows or str(rows[-1]['timestamp'])[:10] < day:
        rows.append({'ticker': symbol, 'timestamp': day + 'T00:00:00Z', 'close': price})
    return rows[-MAX_ROWS:]


class Unavailable(Exception):
    """A step that cannot be done now, with the reason the view shows."""


class Indicators:
    def __init__(self, clients, plaza, *, clock=time.monotonic, today=None):
        self.clients, self.plaza, self.clock = clients, plaza, clock
        self.today = today or (lambda: datetime.now(timezone.utc).date())
        self.bars = {}      # symbol -> (until, rows, source name)
        self.values = {}    # key -> {value, at, state, reason}
        self.failed = {}    # symbol or key -> (until, reason)

    def state(self, symbol, indicator):
        """What the view shows on an indicator alert: its latest value and when, or why it has none."""
        found = self.values.get(key_of(symbol, indicator))
        return dict(found) if found else {'state': 'waiting', 'value': None, 'reason': ''}

    async def value(self, symbol, indicator, price, observed_at):
        """The indicator's latest value with `price` as today's close; None while it is not known (`state` says why).
        Asked again only after EVERY seconds; in between, the value last computed."""
        key, now = key_of(symbol, indicator), self.clock()
        known = self.values.get(key)
        if known and known.get('at') is not None and now - known['at'] < EVERY:
            return known.get('value')
        failed = self.failed.get(key)
        if failed and failed[0] > now:
            return None
        try:
            rows = today_row(await self._bars(symbol), symbol, price, observed_at)
            answer = await self.plaza.read('calculate', request={
                'calculation_name': indicator['calculation'],
                'parameters': {**indicator.get('parameters', {}),
                               **({'component': indicator['component']} if indicator.get('component') else {})},
                'mapping': {'rows': 'rows', 'value': 'close', 'timestamp': 'timestamp'},
                'result_type': 'scalar', 'data': {'rows': rows}})
        except Unavailable as error:
            return self._unknown(key, str(error))
        except Exception as error:  # the Manager or Plaza said no: its words, as the view shows them
            return self._unknown(key, str(getattr(error, 'detail', '') or error)[:200] or 'The Calculator did not answer.')
        result = (answer or {}).get('calculate') or {}
        value = result.get('result')
        if result.get('status') == 'warming_up' or value is None:
            self.values[key] = {'state': 'warming_up', 'value': None, 'at': now,
                                'reason': 'Not enough daily bars yet for this indicator.'}
            return None
        if not isinstance(value, (int, float)) or isinstance(value, bool):
            return self._unknown(key, 'The Calculator answered with a value Local Alerts cannot read.')
        self.failed.pop(key, None)
        self.values[key] = {'state': 'ready', 'value': float(value), 'at': now, 'reason': '',
                            'calculator': ((answer or {}).get('agent') or {}).get('name', '')}
        return float(value)

    def _unknown(self, key, reason):
        self.failed[key] = (self.clock() + FAILED_EVERY, reason)
        self.values[key] = {'state': 'unavailable', 'value': None, 'at': None, 'reason': reason}
        return None

    async def _bars(self, symbol):
        now = self.clock()
        kept = self.bars.get(symbol)
        if kept and kept[0] > now:
            return kept[1]
        failed = self.failed.get(symbol)
        if failed and failed[0] > now:
            raise Unavailable(failed[1])
        reason = 'No source on this computer gives daily bars now.'
        for row in await self._sources():
            try:
                rows = await self._read(row, symbol)
            except Unavailable as error:
                reason = str(error)
                continue
            except Exception as error:
                reason = str(getattr(error, 'detail', '') or error)[:200] or reason
                continue
            if rows:
                self.bars[symbol] = (now + BARS_EVERY, rows, row.get('name') or '')
                self.failed.pop(symbol, None)
                return rows
            reason = f'{row.get("name") or "The source"} has no daily bars for {symbol}.'
        self.failed[symbol] = (now + FAILED_EVERY, reason)
        raise Unavailable(reason)

    async def _sources(self):
        """Running sources on this computer that publish a data source the Data Consultant can plan for: those Local
        Alerts may use, its own MAS Manager's first."""
        try:
            described = await self.clients.all_described()
        except Exception:
            return []
        found = []
        for row in own_programs(described):
            if row.get('paired') or row.get('relay'):
                continue
            named = plans.published_source(row.get('resource') or {})
            if named:
                found.append({'id': row['id'], 'name': row.get('name') or 'Source', **named})
        return found

    async def _read(self, source, symbol):
        """The symbol's daily bars from one source here, through the Data Consultant's plan."""
        today = self.today()
        request = {'instruments': [symbol], 'fields': list(FIELDS),
                   'arguments': {'start': (today - timedelta(days=BARS_DAYS)).isoformat(),
                                 'end': (today + timedelta(days=1)).isoformat(), 'interval': '1d'}}
        answer = await self.plaza.read('plan', request={
            'agentId': source['id'], 'sourceId': source['sourceId'], **({'specHash': source['specHash']} if source.get('specHash') else {}),
            'model': HISTORY, 'model_request': request})
        try:
            plan = plans.plan_of({'status': 'completed', 'payload': (answer or {}).get('plan')})
        except (ValueError, KeyError) as error:
            raise Unavailable(str(error))
        answers = {}
        for item in plans.fetch_items(PLAN_PREFIX, {**plan, 'agentId': source['id']}):
            try:
                payload = await self.clients.call(source['id'], plans.FETCH_PULSE, item['parameters'])
            except Exception as error:
                raise Unavailable(f'{source["name"]} did not answer: {str(getattr(error, "detail", "") or error)[:160]}')
            answers[item['id']] = {'status': 'completed', 'payload': payload}
        try:
            result = plans.rows(plan, answers, prefix=PLAN_PREFIX, fields=list(FIELDS))
        except (ValueError, KeyError, TypeError) as error:
            raise Unavailable(str(error) or 'The bars could not be read.')
        return result['rows']  # one instrument was asked for
