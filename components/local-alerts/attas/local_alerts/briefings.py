"""Briefings: a message at set times, on this computer, while the Terminal is closed too (release 0.3 #3,
docs/plans/release-0.3-3-briefings.md, decisions B1–B10).

At each of its times a briefing reads the sentiment Local Analyst keeps for its stocks (`analyst.stock_sentiment`,
free and local) and never starts scoring, which could spend the person's points (B6). Local LLM, a model on this
computer, writes a short summary from the scores alone, never a headline (B7); without it, or when it takes longer than
LLM_WAIT seconds, the plain list is sent (B10). Every message says it is not advice (B5). It goes where the briefing
says, through Retis MAS Manager as alerts do, and off the computer carries no more than Local Analyst's card terms allow.

Missed runs (B3): after the computer slept or Local Alerts was off, the newest run owed is sent if it is less than
LATEST late, marked late ("due 08:30, sent 09:12"); older ones become one "missed" line. A run more than LATE after its
time counts as late.

Time zones (B4): each briefing keeps its own zone; the schedule helper keeps clock times right across daylight saving.
A trading day is the market's own date in its zone. The trading days come from the market's schedule, which the person's
Terminal hands over when the Briefings tab opens and the kept one is old (B8); beyond them a briefing runs on weekdays and
says so. One briefing runs at a time (B10).
"""
from __future__ import annotations

import asyncio
from datetime import date, datetime, timedelta
import logging
import os
import time
from typing import Any, Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo

from phemacast.core import notices
from phemacast.core.data_requests import AGENTS, MODEL_SOURCES, REQUEST
from phemacast.network.own_programs import own_programs
from prompits.core import schedule

from . import briefing_words as words
from .contracts import DEFAULT_DELIVER, MARKETS, TRADING_DAYS_MODEL
from .notify import NO_MANAGER
from .store import AlertError

LOG = logging.getLogger('local_alerts')
ANALYST_PULSE, FETCH, SENTIMENT = 'analyst_local', 'data_fetch', 'analyst.stock_sentiment'
LLM_PULSE = 'llm_chat'
LLM_WAIT = 90                     # seconds Local LLM has to write a summary (B10)
DRAFT_WAIT = 30                   # seconds Local LLM has to read the words the rules could not (B9)
LATE = timedelta(minutes=5)       # a run sent more than this after its time is late (B3)
LATEST = timedelta(hours=12)      # a run owed for longer than this is missed, not sent (B3)
LOOK_EVERY = 60                   # seconds between looks for Local Analyst and Local LLM on this computer
CALENDAR_AGE = timedelta(days=30) # a kept calendar older than this is asked for again (B8)
CALENDAR_AHEAD = timedelta(days=60)
CALENDAR_RETRY = timedelta(days=1)
CALENDAR_FIELDS = ['eventAt', 'marketOpen', 'name', 'market']
SUMMARY = 600                     # characters of a summary kept


def computer_zone() -> str:
    """This computer's time zone by name (B4: a briefing keeps the computer's when it was made); UTC when unknown."""
    named = os.environ.get('TZ', '').lstrip(':')
    candidates = [named] if named else []
    try:
        link = os.path.realpath('/etc/localtime')
        if 'zoneinfo/' in link:
            candidates.append(link.split('zoneinfo/', 1)[1])
    except OSError:
        pass
    for name in candidates:
        try:
            schedule.zone_of(name)
            return name
        except ValueError:
            continue
    return 'UTC'


def rule(briefing: dict) -> schedule.When:
    when = briefing['when']
    kind = {'trading_days': schedule.BUSINESS_DAYS}.get(when['days'], when['days'])
    market = MARKETS.get(when.get('market') or '') if kind == schedule.BUSINESS_DAYS else None
    return schedule.When.of(times=when['times'], days=kind, zone=when['zone'], weekdays=when.get('weekdays') or (),
                            dates=when.get('dates') or (), until=when.get('until'),
                            day_zone=market['zone'] if market else None)


def market_calendar(kept: dict) -> schedule.WeekdayCalendar:
    days_off = [schedule.as_date(d) for d in kept.get('days_off') or []]
    return schedule.WeekdayCalendar.of(days_off=days_off)


def covers(kept: dict, day: date) -> bool:
    try:
        return schedule.as_date(kept['covered_from']) <= day <= schedule.as_date(kept['covered_until'])
    except (KeyError, TypeError, ValueError):
        return False


def owed(when: schedule.When, since: datetime, now: datetime, calendar=None) -> Tuple[Optional[Tuple[datetime, bool]], List[datetime]]:
    """(the run to send now: (its time, late) or None, the runs missed): B3."""
    due = schedule.missed(when, since, now, calendar)
    if not due:
        return None, []
    newest = due[-1]
    if now - newest > LATEST:
        return None, due
    return (newest, now - newest > LATE), due[:-1]


class Briefings:
    def __init__(self, store, clients, notifier, *, clock=time.monotonic, llm_wait: float = LLM_WAIT):
        self.store, self.clients, self.notifier, self.clock, self.llm_wait = store, clients, notifier, clock, llm_wait
        self.queue: List[Tuple[str, datetime, str]] = []   # (briefing id, its time, 'due' / 'late' / 'now')
        self.running: Optional[asyncio.Task] = None
        self.looked_at: Optional[float] = None
        self.analyst: Optional[dict] = None   # Local Analyst as described here, when it runs
        self.llm: Optional[dict] = None       # Local LLM as described here, when it runs
        self.extra_notes: Dict[str, List[str]] = {}  # briefing id -> the missed line its next run says

    # ---- what the view shows --------------------------------------------------------------------------------------

    def calendar_of(self, briefing: dict):
        market = briefing['when'].get('market') if briefing['when']['days'] == 'trading_days' else None
        return market_calendar(self.store.calendar(market)) if market else None

    def next_runs(self, briefing: dict, count: int = 3) -> List[str]:
        if briefing.get('state') != 'active':
            return []
        try:
            runs = schedule.next_runs(rule(briefing), self.store.now(), self.calendar_of(briefing), count)
        except ValueError:
            return []
        return [moment.isoformat(timespec='minutes') for moment in runs]

    def guessed(self, briefing: dict, runs: List[str]) -> List[str]:
        """Those of a trading-day briefing's `runs` on days the kept schedule doesn't cover, so counted as weekdays: a
        market's schedule can name only the next year while this one still has days off. None while nothing is kept."""
        when = briefing['when']
        kept = self.store.calendar(when.get('market') or '') if when.get('days') == 'trading_days' else {}
        if not kept.get('fetched_at'):
            return []
        zone = ZoneInfo(MARKETS[when['market']]['zone'])
        return [at for at in runs if not covers(kept, datetime.fromisoformat(at).astimezone(zone).date())]

    def report(self) -> dict:
        today = self.store.now().date()
        calendars = {}
        for market in MARKETS:
            kept = self.store.calendar(market)
            calendars[market] = {'covered_from': kept.get('covered_from'), 'covered_until': kept.get('covered_until'),
                                 'fetched_at': kept.get('fetched_at'), 'source': kept.get('source') or '',
                                 'days_off': [d for d in kept.get('days_off') or [] if d >= today.isoformat()][:40],
                                 'stale': self.calendar_stale(kept)}
        return {'analyst': (self.analyst or {}).get('name') or '', 'llm': (self.llm or {}).get('name') or '',
                'calendars': calendars, 'zone': computer_zone(), 'running': bool(self.running and not self.running.done()),
                'queued': len(self.queue)}

    # ---- the tick -------------------------------------------------------------------------------------------------

    async def look(self, force: bool = False) -> None:
        """Find Local Analyst and Local LLM on this computer (never a paired one): this MAS Manager's own, else one no
        MAS Manager started (own_programs), never another MAS Manager's. Once a minute, or now."""
        if not force and self.looked_at is not None and self.clock() - self.looked_at < LOOK_EVERY:
            return
        self.looked_at = self.clock()
        try:
            described = await self.clients.all_described()
        except Exception:
            described = []
        here = own_programs([row for row in described if not row.get('paired') and not row.get('relay')])
        self.analyst = next((row for row in here if {ANALYST_PULSE, FETCH} <= set(row.get('operations') or [])), None)
        self.llm = next((row for row in here if LLM_PULSE in (row.get('operations') or [])), None)

    def due(self) -> None:
        """Queue each active briefing's run owed now; record the ones missed (B3)."""
        now = self.store.now()
        for briefing in self.store.list():
            if briefing.get('state') != 'active' or any(item[0] == briefing['id'] for item in self.queue):
                continue
            try:
                when = rule(briefing)
                since = datetime.fromisoformat(str(briefing.get('since') or briefing['created_at']).replace('Z', '+00:00'))
                run, missed = owed(when, since, now, self.calendar_of(briefing))
            except (ValueError, KeyError) as error:
                LOG.info('a briefing could not be read: %s', error)
                continue
            if not run and not missed:
                continue
            zone = ZoneInfo(briefing['when']['zone'])
            if missed:
                line = (words.said('missed_one', briefing.get('language'), first=words.clock(missed[0], zone)) if len(missed) == 1
                        else words.said('missed_more', briefing.get('language'), count=len(missed),
                                        first=missed[0].astimezone(zone).strftime('%m/%d %H:%M'),
                                        last=missed[-1].astimezone(zone).strftime('%m/%d %H:%M')))
                self.store.ran(briefing, missed[-1], 'missed', words.title(briefing, missed[-1], zone), line,
                               {'missed': [m.isoformat() for m in missed[-20:]], 'count': len(missed)})
                self.extra_notes[briefing['id']] = [line]
            last = run[0] if run else missed[-1]
            self.store.handled(briefing['id'], last, ran=False)
            if run:
                self.queue.append((briefing['id'], run[0], 'late' if run[1] else 'due'))

    def now(self, identity: str) -> None:
        """Send a briefing now (Run now), after any run under way."""
        self.store.get(identity)
        self.queue.append((identity, self.store.now(), 'now'))

    async def tick(self) -> None:
        await self.look()
        self.due()
        if self.queue and (self.running is None or self.running.done()):
            self.running = asyncio.get_running_loop().create_task(self.drain())

    async def drain(self) -> None:
        while self.queue:
            identity, at, kind = self.queue.pop(0)
            try:
                await self.run(identity, at, kind)
            except AlertError:
                pass  # removed meanwhile
            except Exception:
                LOG.exception('A briefing could not be sent')

    # ---- one run --------------------------------------------------------------------------------------------------

    async def run(self, identity: str, at: datetime, kind: str) -> dict:
        briefing = self.store.get(identity)
        lang, zone, what = briefing.get('language') or 'en', ZoneInfo(briefing['when']['zone']), briefing['what']
        now = self.store.now()
        title = words.title(briefing, at, zone)
        if kind == 'late':
            title = (title + ' · ' + words.said('late', lang, due=words.clock(at, zone), ran=words.clock(now, zone)))[:80]
        elif kind == 'now':
            title = (title + ' · ' + words.said('now', lang))[:80]
        await self.look()
        rows, terms, failed = await self.sentiment(what)
        lines = list(self.extra_notes.pop(identity, []))
        detail: Dict[str, Any] = {'symbols': list(what['symbols']), 'hours': int(what['hours']), 'kind': kind,
                                  'scores': [{k: r.get(k) for k in ('instrument', 'average', 'opinions', 'latest_at')} for r in rows]}
        if briefing['when']['days'] == 'trading_days':
            market = briefing['when'].get('market') or ''
            day = at.astimezone(ZoneInfo(MARKETS[market]['zone'])).date()
            if not covers(self.store.calendar(market), day):
                lines.append(words.said('weekdays_only', lang))
                detail['calendar'] = 'weekdays'
        summary, model = None, ''
        if failed:
            text, note = words.said('no_analyst', lang) if failed == 'no-analyst' else failed, words.said('plain_note', lang)
            detail['analyst'] = failed
        elif not any(r.get('opinions') for r in rows):
            text, note = words.said('none_kept', lang, hours=int(what['hours'])), words.said('plain_note', lang)
        else:
            newest = max((r.get('latest_at') for r in rows if r.get('latest_at')), default=None)
            if what.get('ai', True):
                summary, model, problem = await self.write(rows, what, lang)
                if problem:
                    detail['llm'] = problem
            if summary:
                text, note = summary, words.said('ai_note', lang)
                detail['model'] = model
            else:
                text, note = words.plain(rows, list(what['symbols']), lang), words.said('plain_note', lang)
            if newest:
                try:
                    seconds = (now - datetime.fromisoformat(str(newest).replace('Z', '+00:00'))).total_seconds()
                    text = text + ' ' + words.said('newest', lang, age=words.age(seconds, lang))
                except ValueError:
                    pass
        full = ' '.join([text, *lines]).strip()
        body = words.body(full, note)
        state = {'due': 'sent', 'late': 'late', 'now': 'now'}[kind]
        record = self.store.ran(briefing, at, state, title, full + '\n' + note, detail, 'pending')
        deliver = list(briefing.get('deliver') or DEFAULT_DELIVER)
        if set(deliver) == set(DEFAULT_DELIVER):
            deliver = None  # the desktop and the phones: the call every Manager takes
        # Off the computer: no more than Local Analyst's card terms allow (B7); a message made from no source's data
        # (Local Analyst not running) may leave in full.
        limit = notices.cap([terms] if not failed else [])
        delivered, sent = await self.notifier.deliver(title, body, destinations=deliver,
                                                      style=briefing.get('style') or notices.DEFAULT_STYLE,
                                                      brief={'title': title, 'body': body}, cap=limit)
        self.store.delivered(record['run'], delivered, sent)
        if kind != 'now':
            self.store.handled(identity, at, ran=True)
        if delivered == NO_MANAGER:
            LOG.warning('A briefing was due but Retis MAS Manager is not running to show it; it is kept in Local Alerts.')
        return self.store.run(record['run'])

    async def sentiment(self, what: dict) -> Tuple[List[dict], Optional[dict], str]:
        """(rows, Local Analyst's card terms, '' or why nothing could be read)."""
        source = self.analyst
        if source is None:
            return [], None, 'no-analyst'
        query = {'instruments': list(what['symbols']), 'hours': int(what['hours'])}
        if what.get('min_confidence') is not None:
            query['min_confidence'] = what['min_confidence']
        if what.get('analyst'):
            query['analyst_id'] = what['analyst']
        try:
            answer = await self.clients.call(source['id'], FETCH, {'endpoint_id': SENTIMENT, 'parameters': query, 'canonical': False})
            if not isinstance(answer, dict) or answer.get('status') == 'failed' or answer.get('error'):
                raise ValueError(str((answer or {}).get('error') or 'Local Analyst could not answer.')[:200])
            data = answer.get('data') if isinstance(answer.get('data'), dict) else {}
        except Exception as error:
            return [], None, str(getattr(error, 'detail', None) or error or type(error).__name__)[:200]
        rows = [r for r in data.get('items') or [] if isinstance(r, dict)]
        terms = (((source.get('resource') or {}).get('meta') or {}).get('data_source') or {}).get('terms')
        return rows, dict(terms) if isinstance(terms, dict) else None, ''

    async def write(self, rows: List[dict], what: dict, lang: str) -> Tuple[Optional[str], str, str]:
        """(summary or None, the model, '' or why Local LLM gave none)."""
        return await self.ask(words.prompt(rows, list(what['symbols']), int(what['hours']), lang), what.get('model'),
                              self.llm_wait)

    async def ask(self, prompt: str, model: Optional[str], wait: float, tokens: int = 400) -> Tuple[Optional[str], str, str]:
        """Local LLM's answer: (text or None, the model, '' or why there is none: no-llm, slow, cut, or what it said).
        No thinking is asked for: a thinking model spent the whole limit on it, so its answer was cut or never began."""
        if self.llm is None:
            return None, '', 'no-llm'
        parameters = {'prompt': prompt, 'max_tokens': tokens, 'reasoning_effort': 'none'}
        if model:
            parameters['model'] = model
        try:
            answer = await asyncio.wait_for(self.clients.call(self.llm['id'], LLM_PULSE, parameters), wait)
        except asyncio.TimeoutError:
            return None, '', 'slow'
        except Exception as error:
            return None, '', str(getattr(error, 'detail', None) or error or type(error).__name__)[:200]
        found = answer if isinstance(answer, dict) else {}
        for key in ('data', 'result', 'output'):
            if isinstance(found.get(key), dict):
                found = found[key]
        text = found.get('response') or found.get('text') or found.get('content')
        if not isinstance(text, str) or not text.strip():
            return None, '', str(found.get('error') or 'empty')[:200]
        if found.get('stop_reason') == 'length':
            return None, '', 'cut'  # it stopped mid-sentence at the limit: the plain list says it all instead
        return ' '.join(text.split())[:SUMMARY], str(found.get('model') or model or '')[:120], ''

    async def understand(self, text: str, missing: List[str], today: date) -> Tuple[dict, str]:
        """What Local LLM read in the person's words of the fields the rules could not (B9): ({times, days …, symbols},
        '' or why there is nothing). Only what `missing` names is asked for and taken, and each is checked as the rules'
        own are; the person sees it in the draft before anything is made."""
        await self.look()
        answer, _, problem = await self.ask(words.ask(text, today), None, DRAFT_WAIT, 200)
        if problem:
            return {}, problem
        return words.answered(answer, missing, today), ''

    # ---- trading days (B8) ----------------------------------------------------------------------------------------

    def calendar_stale(self, kept: dict) -> bool:
        if not kept.get('fetched_at'):
            return True
        now = self.store.now()
        try:
            fetched = datetime.fromisoformat(str(kept['fetched_at']).replace('Z', '+00:00'))
            until = schedule.as_date(kept['covered_until'])
        except (TypeError, ValueError, KeyError):
            return True
        if now - fetched < CALENDAR_RETRY:
            return False  # asked lately: not again today, though the next year's schedule isn't out yet
        return now - fetched > CALENDAR_AGE or until < (now + CALENDAR_AHEAD).date()

    def calendar(self, market: str, force: bool, supplied: Optional[dict]) -> dict:
        """The market's trading days kept, or a data request the person's Terminal answers with its schedule: the
        sources that publish market.trading-days.v1 and the Data Consultant's plan for one of them, then the plan's
        calls. The result is kept with how far it reaches."""
        kept = self.store.calendar(market)
        if not force and not self.calendar_stale(kept):
            return {'calendar': self.report()['calendars'][market]}
        supplied = supplied if isinstance(supplied, dict) else {}
        feed = MARKETS[market]['feed']
        first = [{'id': 'cal-sources', 'kind': MODEL_SOURCES, 'models': [TRADING_DAYS_MODEL]},
                 {'id': 'cal-planner', 'kind': AGENTS, 'pulses': ['data_model_plan']}]
        missing = [item for item in first if item['id'] not in supplied]
        if missing:
            return {'schema': REQUEST, 'requests': missing}
        sources = [s for s in (supplied['cal-sources'] or {}).get('sources') or [] if isinstance(s, dict)
                   and isinstance(s.get('agentId'), str) and s.get('available') is not False
                   and any(isinstance(m, dict) and m.get('schema') == TRADING_DAYS_MODEL for m in s.get('models') or [])]
        sources.sort(key=lambda s: (s.get('local') is not True, s['agentId']))
        planners = [a for a in (supplied['cal-planner'] or {}).get('agents') or [] if isinstance(a, dict) and isinstance(a.get('agentId'), str)]
        if not sources:
            return {'calendar': self.report()['calendars'][market], 'error': "No source you can use publishes this market's trading days."}
        if not planners:
            return {'calendar': self.report()['calendars'][market], 'error': 'No Data Consultant plans the trading days for you.'}
        from phemacast.core import model_plans
        source = sources[0]
        plan_item = model_plans.plan_item('cal-plan', planners[0]['agentId'], source['agentId'], TRADING_DAYS_MODEL,
                                          {'instruments': [feed], 'fields': list(CALENDAR_FIELDS)}, source=source)
        if 'cal-plan' not in supplied:
            return {'schema': REQUEST, 'requests': [plan_item]}
        try:
            plan = model_plans.plan_of(supplied['cal-plan'])
            calls = model_plans.fetch_items('cal', {**plan, 'agentId': source['agentId']})
            waiting = [call for call in calls if call['id'] not in supplied]
            if waiting:
                return {'schema': REQUEST, 'requests': waiting}
            rows = model_plans.rows(plan, supplied, prefix='cal', fields=list(CALENDAR_FIELDS))['rows']
        except (ValueError, KeyError, TypeError) as error:
            return {'calendar': self.report()['calendars'][market], 'error': 'The trading days could not be read: ' + str(error)[:200]}
        return {'calendar': self.keep(market, rows, str(source.get('name') or ''))}

    def keep(self, market: str, rows: List[dict], source: str) -> dict:
        """Keep the days a schedule's rows name: closed, or named as trading days. It covers each whole year it names;
        what was kept for the days before its first year stays (a market publishes next year's late in the year), and
        the coverage reaches back over it only while the two meet: the days between them are not known (#1167)."""
        days_off, trading = set(), set()
        for row in rows:
            try:
                day = schedule.as_date(row.get('eventAt'))
            except (TypeError, ValueError):
                continue
            if row.get('marketOpen') is True:
                trading.add(day)
            elif row.get('marketOpen') is False:
                days_off.add(day)
        named = days_off | trading
        if not named:
            return {**self.report()['calendars'][market], 'error': 'The schedule named no days.'}
        start, end = date(min(named).year, 1, 1), date(max(named).year, 12, 31)
        kept = self.store.calendar(market)
        earlier = lambda days: {d for d in map(schedule.as_date, days or []) if d < start}
        days_off |= earlier(kept.get('days_off'))
        trading |= earlier(kept.get('trading'))
        try:
            kept_from, kept_until = schedule.as_date(kept['covered_from']), schedule.as_date(kept['covered_until'])
        except (KeyError, TypeError, ValueError):
            kept_from = kept_until = None
        if kept_from and kept_from < start <= kept_until + timedelta(days=1):
            start = kept_from
        self.store.keep_calendar(market, days_off, trading, start, end, source)
        return self.report()['calendars'][market]


__all__ = ['Briefings', 'DRAFT_WAIT', 'LATE', 'LATEST', 'LLM_WAIT', 'computer_zone', 'owed', 'rule']
