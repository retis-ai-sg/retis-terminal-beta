"""The Local Alerts pulser: the person's alerts on their own computer, used by this computer's Terminal and by the
devices its owner paired with Retis MAS Manager.

It never registers with Plaza and holds no key. It keeps the alerts and what fired in its state folder (store.py),
watches the prices a source on this computer streams (feed.py) and, for its analyst alerts, the sentiment and tags
Local Analyst keeps here (analyst.py), and has Retis MAS Manager show what fires (notify.py). What fired is also offered as plain notices
(`alerts_notices`) for a notification list that knows nothing of alerts.

Its briefings (release 0.3 #3, briefings.py) are messages at set times: a summary of the sentiment Local Analyst keeps
for some stocks, written by Local LLM when one runs here. Their trading days come from the person's Terminal: the
calendar operation answers with a data request when the kept schedule is old, and the Terminal calls again with it.
"""
from __future__ import annotations

import concurrent.futures
import logging
from pathlib import Path

from fastapi import HTTPException
from phemacast.agents.pulser import Pulser
from phemacast.core.data_requests import SUPPLIED, is_request
from phemacast.core.notices import DESTINATION_ID, OFF_COMPUTER

from . import briefing_words, operands, words
from .conditions import calculations
from .engine import before_alert
from .contracts import (ENVELOPE, KEYED, MAX_ALERTS, MAX_BRIEFINGS, MAX_BRIEFING_SYMBOLS, MAX_BRIEFING_TIMES, MAX_ANALYST_ALERTS, MAX_INDICATOR_ALERTS, MAX_SYMBOLS, NAME, ANALYST_KINDS, PERMISSION_GROUPS, PULSE,
                        check, check_operation, definition)
from .indicators import OFFERED as INDICATORS_OFFERED
from .notify import NO_ANSWER, NO_MANAGER, NOT_SENT, SHOWN, Sending
from .store import AlertError, AlertStore

LOG = logging.getLogger('local_alerts')
WAIT = 15  # seconds a call waits for the watcher (a test notification)
# What the view shows of an alert: everything but what it remembers between prices, which is the watcher's own.
SHOWN_FIELDS = ('id', 'symbol', 'condition', 'repeat', 'cooldown_minutes', 'name', 'note', 'expires_at', 'source', 'language',
                'origin', 'state', 'created_at', 'updated_at', 'fired_count', 'last_fired_at', 'deliver', 'style')
# What the view shows of a briefing: everything but where its runs were last settled, which is the runner's own.
SHOWN_BRIEFING = ('id', 'name', 'when', 'what', 'deliver', 'style', 'language', 'said', 'origin', 'state', 'created_at',
                  'updated_at', 'last_run_at', 'runs')


class LocalAlerts(Pulser):
    LOCAL_PERMISSION_GROUPS = PERMISSION_GROUPS
    PIT_TYPE = 'Processor'

    def __init__(self, config, *, store: AlertStore, engine=None, briefings=None, **kwargs):
        self.store, self.engine, self.briefings = store, engine, briefings
        config = {**dict(config), 'supported_pulses': [definition()], 'role': 'processor', 'pit_type': self.PIT_TYPE}
        kwargs.setdefault('auto_register', False)
        super().__init__(config=config, **kwargs)

    def apply_pulser_config(self, config_data=None, **kwargs):
        super().apply_pulser_config({**dict(config_data or {}), 'pit_type': self.PIT_TYPE, 'role': 'processor'}, **kwargs)
        self.agent_card.update(pit_type=self.PIT_TYPE, role='processor')

    # ----- the pulse
    def get_pulse_data(self, input_data=None, pulse_name=None, pulse_address=None, output_schema=None):
        name = pulse_name or (pulse_address.removeprefix('attas:') if pulse_address else PULSE)
        if name != PULSE or not isinstance(input_data, dict):
            raise HTTPException(422, 'Choose a Local Alerts operation with object input.')
        # The data the person's Terminal supplies for a data request comes beside the envelope (phemacast data_requests).
        supplied = input_data.get(SUPPLIED) if isinstance(input_data.get(SUPPLIED), dict) else None
        try:
            value = check(ENVELOPE, {key: item for key, item in input_data.items() if key not in ('_caller', SUPPLIED)})
            operation = value['operation']
            parameters = check_operation(operation, value['parameters'])
        except ValueError as error:
            raise HTTPException(422, str(error))
        receipt = {'request_key': value['request_key'], 'channel_receipt': value['request_key']}
        try:
            response = self.dispatch(operation, parameters, supplied)
        except (AlertError, ValueError) as error:
            return {'operation': operation, 'error': str(error)[:300], **receipt}
        if is_request(response):
            return response  # the Terminal fetches each item and calls again with them
        return {'operation': operation, 'response': response, **receipt}

    def dispatch(self, operation: str, parameters: dict, supplied=None):
        store = self.store
        if operation.startswith('alerts_briefing'):
            return self.briefing(operation, parameters, supplied)
        if operation == 'alerts_list':
            return self.listing()
        if operation == 'alerts_destinations':
            return self.destinations()
        if operation == 'alerts_add':
            alert = store.add(parameters)
            self._resync(analyst=alert['condition']['kind'] in ANALYST_KINDS)
            return {'alert': shown(alert)}
        if operation == 'alerts_change':
            alert = store.change(parameters['id'], parameters['fields'])
            self._resync(analyst=alert['condition']['kind'] in ANALYST_KINDS)
            return {'alert': shown(alert)}
        if operation in ('alerts_pause', 'alerts_resume'):
            alert = store.set_state(parameters['id'], 'paused' if operation == 'alerts_pause' else 'active')
            self._resync()
            return {'alert': shown(alert)}
        if operation == 'alerts_remove':
            alert = store.remove(parameters['id'])
            self._resync()
            return {'removed': alert['id'], 'symbol': alert['symbol']}
        if operation == 'alerts_fired':
            events = store.events(parameters.get('id'), parameters.get('limit', 50), parameters.get('before'))
            return {'events': events, 'unread': store.unread()}
        if operation == 'alerts_notices':
            events = store.events(None, parameters.get('limit', 50), parameters.get('before'), bool(parameters.get('unread')))
            return {'notices': [words.notice(e, parameters.get('language') or 'en', kept(store, e['alert'])) for e in events],
                    'unread': store.unread()}
        if operation == 'alerts_read':
            changed = store.mark_read(None if parameters.get('all') else parameters['events'])
            return {'read': changed, 'unread': store.unread()}
        if operation == 'alerts_test':
            lang = parameters.get('language') or 'en'
            sending = Sending()
            try:
                delivered = self.engine.soon(self.engine.notifier.notify(words.said('test_title', lang), words.said('test_body', lang),
                                                                         sending=sending), WAIT) if self.engine else None
            except concurrent.futures.TimeoutError:
                # Still waiting for the MAS Manager (its call waits up to 120 s): a notice that went may yet be shown;
                # one still waiting for its description now never goes.
                delivered = NO_ANSWER if sending.give_up() else NOT_SENT
            return {'delivered': delivered or NO_MANAGER, 'shown': delivered == SHOWN}
        raise ValueError('Choose a Local Alerts operation.')

    # ----- briefings
    def briefing(self, operation: str, parameters: dict, supplied=None):
        runner = self.briefings
        if runner is None:
            raise ValueError('Briefings are not running in this Local Alerts.')
        store = runner.store
        if operation == 'alerts_briefings':
            return {'briefings': [self.shown_briefing(b) for b in store.list()], 'recent': store.runs(None, 20),
                    'limits': {'briefings': MAX_BRIEFINGS, 'times': MAX_BRIEFING_TIMES, 'symbols': MAX_BRIEFING_SYMBOLS},
                    **runner.report()}
        if operation == 'alerts_briefing_draft':
            return self.draft(parameters)
        if operation == 'alerts_briefing_add':
            briefing = store.add(parameters)
            return {'briefing': self.shown_briefing(briefing)}
        if operation == 'alerts_briefing_change':
            return {'briefing': self.shown_briefing(store.change(parameters['id'], parameters['fields']))}
        if operation in ('alerts_briefing_pause', 'alerts_briefing_resume'):
            state = 'paused' if operation == 'alerts_briefing_pause' else 'active'
            return {'briefing': self.shown_briefing(store.set_state(parameters['id'], state))}
        if operation == 'alerts_briefing_remove':
            briefing = store.remove(parameters['id'])
            return {'removed': briefing['id'], 'name': briefing.get('name') or ''}
        if operation == 'alerts_briefing_run':
            runner.now(parameters['id'])
            if self.engine:
                self.engine.soon(runner.tick())
            return {'queued': parameters['id']}
        if operation == 'alerts_briefing_runs':
            return {'runs': store.runs(parameters['id'], parameters.get('limit', 20), parameters.get('before'))}
        if operation == 'alerts_briefing_calendar':
            return runner.calendar(parameters.get('market') or 'TW', bool(parameters.get('force')), supplied)
        raise ValueError('Choose a Local Alerts operation.')

    def shown_briefing(self, briefing: dict) -> dict:
        row = {key: briefing.get(key) for key in SHOWN_BRIEFING}
        row['next_runs'] = self.briefings.next_runs(briefing)
        row['next_guessed'] = self.briefings.guessed(briefing, row['next_runs'])
        last = self.briefings.store.runs(briefing['id'], 1)
        row['last'] = last[0] if last else None
        return row

    def draft(self, parameters: dict) -> dict:
        """The briefing the person's words (or the fields already filled in) would make, and its next three runs;
        nothing is made (B9). What the rules can't read, Local LLM is asked for when it runs here (`read_by`: llm); what
        is still unread is named in `missing`, for the form to ask."""
        from zoneinfo import ZoneInfo
        from prompits.core.schedule import zone_of
        from .briefing_store import checked
        from .briefings import DRAFT_WAIT, computer_zone
        runner, lang = self.briefings, parameters.get('language') or 'en'
        zone = parameters.get('zone') or computer_zone()
        try:
            zone_of(zone)
        except ValueError:
            zone = computer_zone()
        text, read_by, reason = ' '.join(str(parameters.get('text') or '').split()), '', ''
        when, what, missing = parameters.get('when'), parameters.get('what'), []
        if text:
            today = runner.store.now().astimezone(ZoneInfo(zone)).date()
            found = briefing_words.parse(text, today=today, zone=zone, symbols=parameters.get('symbols'))
            unread = [field for field in found['missing'] if (what if field == 'symbols' else when) is None]
            if unread and self.engine:
                try:
                    more, reason = self.engine.soon(runner.understand(text, unread, today), DRAFT_WAIT + 5) or ({}, 'no-llm')
                except Exception as error:  # Local LLM could not be asked: the form asks the person instead
                    LOG.info('Local LLM could not read a briefing: %s', type(error).__name__)
                    more, reason = {}, 'slow'
                if more:
                    read_by = 'llm'
                    found['when'].update({**({'times': more['times']} if 'times' in more else {}), **more.get('days', {})})
                    if 'symbols' in more:
                        found['what']['symbols'] = more['symbols']
            when, what = when or found['when'], what or found['what']
        what = what or {'recipe': 'sentiment_summary'}
        missing = [field for field, present in (('times', when.get('times')), ('days', when.get('days')),
                                                ('symbols', what.get('symbols'))) if not present]
        draft = {**checked({'when': dict(when), 'what': dict(what)}), 'language': briefing_words.language(lang), 'said': text[:200]}
        runs = [] if {'times', 'days'} & set(missing) else runner.next_runs({**draft, 'state': 'active'})
        return {'draft': draft, 'missing': missing, 'next_runs': runs, 'next_guessed': runner.guessed(draft, runs),
                'read_by': read_by, 'llm': reason}

    def destinations(self) -> dict:
        """The owner's linked destinations, for the form's Send to: id, kind, label and state of each, as Retis MAS
        Manager reads them through its link ([] without the Manager or a link). Never an address."""
        try:
            rows = self.engine.soon(self.engine.notifier.destinations(), WAIT) if self.engine else None
        except Exception:   # the Manager or the site took too long: the form keeps this computer and phones
            rows = None
        kept = []
        for row in rows or []:
            identity, kind = str(row.get('id') or ''), str(row.get('kind') or '')
            if DESTINATION_ID.fullmatch(identity) and kind in OFF_COMPUTER:
                kept.append({'id': identity, 'kind': kind, 'label': str(row.get('label') or '')[:60],
                             'state': str(row.get('state') or 'active')[:20]})
        # Whether a paired phone takes the pushes, so the forms tick Paired phone only then (#703, #1169).
        phones = getattr(self.engine.notifier, 'phones', None) if rows is not None else None
        return {'destinations': kept[:12], **({'phones': min(phones, 99)} if isinstance(phones, int) else {})}

    def _resync(self, analyst=False):
        if self.engine:
            self.engine.soon(self.engine.sync())
            if analyst and self.engine.analyst is not None:
                # A new or changed analyst alert looks now rather than at the next round.
                self.engine.soon(self._first_look())

    async def _first_look(self):
        self.engine.read_analysts(force=True)

    def listing(self):
        engine = self.engine
        prices = dict(engine.prices) if engine else {}
        feed = engine.feed.report() if engine else {'sources': [], 'streams': [], 'unplaced': []}
        manager = bool(engine and engine.notifier.manager())
        unable = getattr(engine.notifier, 'unable', '') if engine and manager else ''
        alerts = []
        for alert in self.store.list():
            row = shown(alert)
            standing = getattr(engine.feed, 'standing', None) if engine else None
            waits = standing((alert.get('source') or {}).get('resource')) if standing else ''
            if waits:  # why it waits for the source it names
                row['source_waits'] = waits
            if alert['symbol'] in prices:
                row['quote'] = prices[alert['symbol']]
                if alert['state'] == 'active' and before_alert(alert, prices[alert['symbol']]):
                    # It counts only a price newer than itself (D11), and the newest is older: the page says it waits.
                    row['waits_newer'] = prices[alert['symbol']].get('observedAt')
            quiet = engine.quiet_reason(alert) if engine else ''
            if quiet:  # why its latest price could not be read while the stream brings none
                row['price_reason'] = quiet
                if engine.prices_stopped(alert):  # and the stream is stopped too: it can't fire now
                    row['prices_stopped'] = True
            indicators = getattr(engine, 'indicators', None) if engine else None
            if indicators is not None and alert['condition'].get('indicator'):
                row['indicator'] = indicators.state(alert['symbol'], alert['condition']['indicator'])
            if alert['condition']['kind'] in ANALYST_KINDS and 'average' in (alert.get('watch') or {}):
                # The stock's sentiment when Local Analyst was last asked: its average and how many opinions it has.
                row['sentiment'] = {key: alert['watch'].get(key) for key in ('average', 'opinions')}
            if indicators is not None and calculations(alert['condition']):
                row['calculations'] = [{'calculation': wanted, **indicators.state(alert['symbol'], wanted)}
                                       for wanted in calculations(alert['condition'])]
            alerts.append(row)
        analyst = engine.analyst.report() if engine and engine.analyst is not None else {'state': 'off', 'reason': '', 'source': '', 'alerts': 0}
        return {'alerts': alerts, 'recent': self.store.events(None, 20), 'unread': self.store.unread(),
                'feed': feed, 'choices': choices(engine), 'analyst': analyst, 'manager': manager,
                **({'notifier': unable} if unable else {}), 'limits': {'alerts': MAX_ALERTS, 'symbols': MAX_SYMBOLS, 'indicators': MAX_INDICATOR_ALERTS, 'analyst': MAX_ANALYST_ALERTS},
                'offered': INDICATORS_OFFERED, 'operands': operands.catalog()}


def choices(engine):
    """The sources an alert may choose, for the forms' Source menus: the key's source first (wherever it is now), then
    each source running on this computer that streams quotes and Local Alerts may use (feed.py: never another MAS
    Manager's), no two with one name. An alert that names none takes the first one running."""
    if engine is None:
        return []
    feed, rows = engine.feed, []
    keyed = getattr(feed, 'keyed', None)
    if keyed is not None:
        name = (keyed.source or {}).get('name') or keyed.named or ''
        rows.append({'resource': KEYED, 'name': str(name)[:80], 'keyed': True, 'state': keyed.state})
    for row in getattr(feed, 'known', None) or []:
        rows.append({'resource': row['resource'], 'name': str(row.get('name') or 'Source')[:80]})
    return rows[:16]


def shown(alert):
    return {key: alert.get(key) for key in SHOWN_FIELDS}


def kept(store, identity):
    """The alert a firing came from, or None once it was removed."""
    try:
        return store.get(identity)
    except Exception:
        return None


def notices(store):
    """What fired, for this computer's Terminal's notification centre (phemacast/core/notices.py). The Terminal keeps the
    notices it gets in its own inbox; the alerts and their firings stay here. The cursor is the last firing's number."""
    from phemacast.core import notices as contract

    async def answer(parameters, caller=None):
        try:
            asked = contract.asked(parameters)
        except ValueError as error:
            raise HTTPException(422, str(error))
        since = asked['since']
        start = int(since) if since and since.isdigit() else 0
        rows = store.after(start, asked['limit'])
        said = []
        for row in rows:
            try:
                body = words.fired(store.get(row['alert']), row['detail'])[1]
            except Exception:  # the alert was removed since: its name still says what fired
                body = row['symbol']
            said.append(contract.notice('fired-' + str(row['event']), row['at'], row['name'], body, 'alert'))
        return contract.answer(said, str(rows[-1]['event']) if rows else (since or None))
    return answer


def build(network, state, *, clients=None, key='', source='', leaves=False, connect=None):
    """The pulser for this computer, its watcher and its local resource, serving the Alerts view and Phema. `state` is
    the component's state folder: the alerts, what fired and the view release are kept there. `key` is the owner's
    data-provider key from this component's settings in Retis MAS Manager, `source` the source it is for, here or on a
    linked Plaza, and `leaves` the owner's switch beside it (keyed.py); the key stays in memory. While it holds one,
    Local Alerts offers what it reads with it to the other components on this computer as a `quotes` stream
    (share.py)."""
    from phemacast.network.client import LocalClients
    from phemacast.network.pulser import install_pulser_local
    from phemacast.network.service import endpoint
    from .engine import AlertEngine
    from .feed import QuoteFeed
    from .indicators import Indicators
    from .latest import LatestPrices
    from .keyed import KeyedSource, ManagerPlaza, key_choices
    from .analyst import AnalystWatcher
    from .notify import ManagerNotifier
    from .release import VIEW, shipped
    from .share import SharedRows
    from .contracts import QUOTE_STREAM
    state = Path(state)
    store = AlertStore(state)
    clients = clients or LocalClients()
    plaza = ManagerPlaza(clients)
    keyed = KeyedSource(clients, key, state, source=source, leaves=leaves, network=plaza, connect=connect) if key else None
    shared = SharedRows() if keyed is not None else None
    indicators = Indicators(clients, plaza)
    notifier = ManagerNotifier(clients)  # one for alerts and briefings: what it learns of this computer's notifier is shared
    engine = AlertEngine(store, lambda observe: QuoteFeed(clients, observe, keyed=keyed, shared=shared,
                                                          own=network.get('resourceId')),
                         notifier, indicators,
                         lambda fire: AnalystWatcher(clients, store, fire), LatestPrices(clients, plaza))
    from .briefing_store import BriefingStore
    from .briefings import Briefings
    briefings = Briefings(BriefingStore(state), clients, notifier)
    engine.briefings = briefings
    engine.clients = clients
    engine.list_choices = lambda: key_choices(clients, plaza)
    pulser = LocalAlerts({'name': NAME, 'host': '127.0.0.1', 'port': network['port'], 'plaza_url': '',
                          'description': 'Keeps your price and analyst alerts and your briefings on this computer, watches '
                                         'the prices a source here streams and the sentiment and tags Local Analyst keeps, '
                                         'shows a notification when one fires, and sends each briefing at its times.',
                          'local_network': network}, store=store, engine=engine, briefings=briefings)
    publisher = 'local-' + network['resourceId']
    directory, manifest = VIEW.capture(publisher, endpoint(network)['url'].rstrip('/'), state / 'releases', dependencies=None)
    VIEW.advertise(pulser.agent_card, manifest)
    from phemacast.core.notices import OPERATION as NOTICES
    pulser.shared = shared
    return pulser, install_pulser_local(pulser, views={manifest['release']: directory}, phemas=shipped(publisher),
                                        handlers={NOTICES: notices(store)},
                                        streams={QUOTE_STREAM: shared.stream} if shared is not None else None)
