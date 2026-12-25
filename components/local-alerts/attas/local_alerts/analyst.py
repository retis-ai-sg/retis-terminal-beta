"""Analyst alerts: a stock's sentiment, and the tags analysts give new stories, watched on this computer while the
Terminal is closed too.

Alvin, 2026-12-09 ("News alert only from sentiment values generated in analystdatasource, not text news", then "Add
both sentiment and tags alert, build and refine analyst data source"): these alerts read only what Local Analyst keeps
on this computer, as its data source serves it (attas/data_agent_network/analyst/local/source.py):

- a sentiment alert asks for its stock's sentiment over a window (`analyst.stock_sentiment`): the average score its
  stock rules gave the stock's news, -100 to +100. It fires while the average is at or past its level, once for each
  newest opinion: a repeating alert fires again only after a newer opinion has come (and its cooldown has passed).
- a tag alert asks for the stories tagged with its tag since it last looked (`analyst.news_tags`), about its stock when
  it has one. It fires for stories tagged after it was set, or after its condition last changed.

Local Alerts finds Local Analyst on this computer (its own MAS Manager's, else one no MAS Manager started; never another
MAS Manager's or a paired computer's, as for prices and briefings) and asks it every CHECK_EVERY seconds through its
`data_fetch` pulse, which is free and local. Nothing here knows how a story is scored or tagged.
"""
from __future__ import annotations

import logging
import time

from phemacast.network.own_programs import own_programs

from .conditions import ready_again
from .contracts import ANALYST_KINDS, CHECK_EVERY, DEFAULT_HOURS, SENTIMENT_KINDS, TAG_KINDS

LOG = logging.getLogger('local_alerts')
ANALYST_PULSE = 'analyst_local'
FETCH = 'data_fetch'
SENTIMENT = 'analyst.stock_sentiment'
TAGS = 'analyst.news_tags'
SEEN = 300          # story keys one tag alert remembers
SHOWN = 3           # stories one notification names
OFF, NO_ANALYST, READY, FAILED = 'off', 'no-analyst', 'ready', 'failed'


def holds(condition, row):
    """Whether a sentiment row (one stock over the window) meets the condition."""
    if not row or not row.get('opinions'):
        return False
    average, level = float(row['average']), float(condition['level'])
    return average >= level if condition['kind'] == 'sentiment_above' else average <= level


def sentiment_query(alert):
    condition = alert['condition']
    query = {'instruments': [alert['symbol']], 'hours': int(condition.get('hours') or DEFAULT_HOURS)}
    if condition.get('min_confidence') is not None:
        query['min_confidence'] = condition['min_confidence']
    if condition.get('analyst'):
        query['analyst_id'] = condition['analyst']
    return query


def tag_queries(alert):
    """The tagged stories a tag alert asks for, from where it last looked, for its stock if any: one query for its tag
    and one for its words (either is enough, so each is asked on its own)."""
    watch, condition = alert.get('watch') or {}, alert['condition']
    base = {'start': watch.get('after') or alert.get('updated_at') or alert['created_at']}
    if alert.get('symbol'):
        base['instrument'] = alert['symbol']
    return [{**base, field: condition[field]} for field in ('tag', 'words') if condition.get(field)]


def merged(*answers):
    """The rows of each query's answer as one list, each story once, oldest first by when it was tagged."""
    rows = {}
    for answer in answers:
        for row in answer:
            if isinstance(row, dict):
                rows.setdefault(key(row), row)
    return sorted(rows.values(), key=lambda row: (str(row.get('tagged_at') or ''), key(row)))


def key(row):
    return str(row.get('rule') or '') + ':' + str(row.get('news_id') or '')


def fresh(alert, rows, start):
    """(new stories, watch to keep): tagged stories this alert has not been told, oldest first. The next look starts at
    the last story's time, or where this one started; the stories told at that time are remembered, so none is told
    twice."""
    watch = dict(alert.get('watch') or {})
    seen = list(watch.get('seen') or [])
    known = set(seen)
    found = [row for row in rows if isinstance(row, dict) and row.get('news_id') and key(row) not in known]
    watch['after'] = str(rows[-1]['tagged_at']) if rows and rows[-1].get('tagged_at') else (watch.get('after') or start)
    watch['seen'] = ([key(row) for row in reversed(found)] + seen)[:SEEN]
    return found, watch


def tag_detail(alert, stories):
    """What a tag alert's firing records and says: how many stories and the newest few."""
    newest = list(reversed(stories))
    condition = alert['condition']
    return {'kind': 'tag', **{field: condition[field] for field in ('tag', 'words') if condition.get(field)}, 'count': len(stories),
            'stories': [{'title': str(s.get('title') or '')[:300], 'url': str(s.get('url') or '')[:2048],
                         'publishedAt': str(s.get('published_at') or '')[:40], 'taggedAt': str(s.get('tagged_at') or '')[:40],
                         'analyst': str(s.get('analyst_name') or '')[:80]} for s in newest[:SHOWN]]}


def sentiment_detail(alert, row):
    condition = alert['condition']
    return {'kind': condition['kind'], 'level': float(condition['level']), 'average': float(row['average']),
            'opinions': int(row['opinions']), 'hours': int(condition.get('hours') or DEFAULT_HOURS),
            'latestAt': str(row.get('latest_at') or '')[:40], 'latestScore': row.get('latest_score')}


class AnalystWatcher:
    def __init__(self, clients, store, fire, *, clock=time.monotonic):
        self.clients, self.store, self.fire, self.clock = clients, store, fire, clock
        self.asked = {}      # alert id -> when it last asked Local Analyst
        self.status = {'state': OFF, 'reason': '', 'source': ''}

    def active(self):
        return [a for a in self.store.list() if a['state'] == 'active' and a['condition']['kind'] in ANALYST_KINDS]

    async def places(self):
        """Local Analyst on this computer (never a paired one): this MAS Manager's own, then one no MAS Manager
        started (own_programs), never another MAS Manager's."""
        try:
            described = await self.clients.all_described()
        except Exception:
            return []
        return [row for row in own_programs(described) if {ANALYST_PULSE, FETCH} <= set(row.get('operations') or [])
                and not row.get('paired') and not row.get('relay')]

    async def check(self, *, force=False):
        """Ask Local Analyst for every active analyst alert that is due, and fire those whose condition is met."""
        alerts = self.active()
        if not alerts:
            self.status = {'state': OFF, 'reason': '', 'source': ''}
            return
        now = self.clock()
        due = [a for a in alerts if force or now - self.asked.get(a['id'], float('-inf')) >= CHECK_EVERY]
        if not due:
            return
        found = await self.places()
        if not found:
            self.status = {'state': NO_ANALYST, 'reason': 'Local Analyst is not running on this computer.', 'source': ''}
            return
        source = found[0]
        failed = ''
        for alert in due:
            self.asked[alert['id']] = now
            try:
                if alert['condition']['kind'] in SENTIMENT_KINDS:
                    data = await self.fetch(source['id'], SENTIMENT, sentiment_query(alert))
                    row = next((r for r in data.get('items') or [] if isinstance(r, dict) and r.get('instrument') == alert['symbol']), None)
                    await self.consider_sentiment(alert['id'], row)
                else:
                    queries = tag_queries(alert)
                    answers = [(await self.fetch(source['id'], TAGS, query)).get('items') or [] for query in queries]
                    await self.consider_tags(alert['id'], merged(*answers), queries[0]['start'])
            except Exception as error:
                failed = str(getattr(error, 'detail', None) or error or type(error).__name__)[:200]
                LOG.info('an analyst alert could not ask Local Analyst: %s', failed)
        self.status = {'state': FAILED if failed else READY, 'reason': failed, 'source': source.get('name') or 'Local Analyst'}

    async def fetch(self, resource, endpoint, parameters):
        answer = await self.clients.call(resource, FETCH, {'endpoint_id': endpoint, 'parameters': parameters, 'canonical': False})
        if not isinstance(answer, dict):
            raise ValueError('Local Analyst answered with something Local Alerts cannot read.')
        if answer.get('status') == 'failed' or answer.get('error'):
            raise ValueError(str(answer.get('error') or 'Local Analyst could not answer.')[:200])
        return answer.get('data') if isinstance(answer.get('data'), dict) else {}

    def current(self, identity, kinds):
        """The alert as it is now, read again after Local Analyst answered; it fires only if it is still so when its
        firing is recorded (store.fired `was`): the person may pause or change it on the pulse's thread meanwhile."""
        try:
            alert = self.store.get(identity)
        except ValueError:
            return None  # removed meanwhile
        return alert if alert['state'] == 'active' and alert['condition']['kind'] in kinds else None

    async def consider_sentiment(self, identity, row):
        alert = self.current(identity, SENTIMENT_KINDS)
        if alert is None:
            return
        watch = dict(alert.get('watch') or {})
        watch['average'] = None if not row else float(row['average'])
        watch['opinions'] = 0 if not row else int(row['opinions'])
        latest = str((row or {}).get('latest_at') or '')
        if holds(alert['condition'], row) and latest != watch.get('told') and ready_again(alert, self.store.now()):
            await self.fire(alert, {**watch, 'told': latest}, sentiment_detail(alert, row), was=alert)
        else:
            self.store.remember(identity, watch)

    async def consider_tags(self, identity, rows, start):
        alert = self.current(identity, TAG_KINDS)
        if alert is None:
            return
        found, watch = fresh(alert, rows, start)
        if not found:
            self.store.remember(identity, watch)
        elif ready_again(alert, self.store.now()):
            await self.fire(alert, watch, tag_detail(alert, found), was=alert)
        # else: still cooling down; the stories stay new and are told together once it has passed

    def report(self):
        return {**self.status, 'alerts': len(self.active())}


__all__ = ['AnalystWatcher', 'fresh', 'holds', 'sentiment_query', 'tag_query']
