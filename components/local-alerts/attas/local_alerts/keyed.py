"""A source in real time with the owner's own key (AGENTS.md, the component-key exception: Alvin, 2026-12-03).

The owner types one data-provider key in Retis MAS Manager (this component's `provider_key` setting, write-only) and
chooses the source it is for (`key_source`): one on this computer (its id or its name as this computer lists it), or one
a Plaza this computer is linked to lists (`plaza:<source id>@<site>`; Alvin, 2026-12-14: "no hard wired Fugle, use any
data source"). The menu lists both (`key_choices`, offered through this component's health details).
Local Alerts reads both at start and keeps the key in memory only. Nothing here names a vendor (AGENTS.md, Components
on one computer share data): any source that publishes a live stream works. The key goes nowhere but the vendor hosts
pinned the first time Local Alerts used this key with that source, through phemacast's own-key executor (HTTPS/WSS, no
redirects, no proxies), as the Terminal's own calls do:

- the vendor API spec and stream protocol come from the chosen source's own publication (its `data_spec`): read on this
  computer, or through this computer's Plaza link (`mas_read_plaza`, `spec`) for a source on Plaza; its card publishes
  the vendor hosts; nothing here knows any vendor's API, and only descriptions travel, never the key or data;
- the mapping from the vendor's stream to canonical quote rows is the Data Consultant's, read through this computer's
  Plaza link in Retis MAS Manager (`mas_read_plaza`; Alvin, 2026-12-03: "Yes, add the read"), with the model
  definition it names; both are checked here before use.

Which symbols it covers: those the mapping's instrument rule takes and the stream then serves. A symbol that gets no row
within QUIET_FOR seconds of the stream connecting goes back to the keyless source for MISSED_FOR seconds (`missed`),
and is then tried again while the keyless source goes on watching it (`doubted`; feed.py): its market may have been
closed. One it priced once stays proven (`priced`). No market or vendor is assumed here.

What is made from the rows it reads with the key may leave this computer only as the source's card allows, or when the
owner switched on `key_leaves_computer` beside the key, since the owner's own contract with the vendor decides it.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import os
import re
import secrets
import time
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import HTTPException

from phemacast.core import own_key
from phemacast.network.own_programs import own_programs

from .contracts import QUOTES

LOG = logging.getLogger('local_alerts')
SETTING = 'provider_key'
SOURCE_SETTING = 'key_source'
TERMS_SETTING = 'key_leaves_computer'
# A source on a Plaza this computer is linked to, as the key's source names it: its published id and the site's host.
PLAZA_CHOICE = re.compile(r'^plaza:([A-Za-z0-9_.-]{1,120})@([A-Za-z0-9.-]{1,190}(:[0-9]{1,5})?)$')
MAX_CHOICES = 32
ALLOWED = {'derivedLeavesComputer': 'allowed'}
# Settings saved before 2026-12-10 named the vendor in the key's setting id; Local Alerts carries such a key over to
# `provider_key` at start (run_local_alerts.py), its source taken from the pins it was used with.
LEGACY_SETTING = 'fugle_key'
PINS = 'keyed-source.json'
PINS_SCHEMA = 'local-alerts/keyed-source/1'
MANAGER_PULSE = 'mas_manager_dispatch'
READ = 'mas_read_plaza'
# What the person is told when Retis MAS Manager can't read for Local Alerts (Alvin 2026-12-21,
# "Build the fix"): the MAS Manager that runs it isn't running (never another Terminal's, manager_programs.py), it took
# the request and didn't answer in time, or it refused an operation it doesn't know, as one of another version does
# (attas/mas_manager/agent.py: "Unknown operation <name>"). Those words go to the log only.
NOT_RUNNING = 'Retis MAS Manager is not running, so the Data Consultant\'s mapping cannot be read.'
NO_ANSWER = 'Retis MAS Manager didn\'t answer in time.'
OTHER_VERSION = 'Retis MAS Manager couldn\'t handle this request; it may be another version.'
NAMES_OPERATION = re.compile(r'^Unknown operation [A-Za-z0-9_.:-]+$')
QUIET_FOR = 90           # seconds after the stream connects a symbol may wait for its first row
MISSED_FOR = 1800        # seconds it stays there before the keyed stream is tried again
HOST = re.compile(r'^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?(\.[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?)+$')
CAPACITY = 12            # symbols one keyed stream carries (the executor's limit for one model request)
MAPPINGS_FOR = 600       # seconds the Data Consultant's mappings are reused
RETRY_AFTER = 60         # seconds before a failed read is tried again
# The executor names its caller in what it says, and stamps what it fetched (each process sets this once).
WORDS = {'key_home': 'Retis MAS Manager → Local Alerts & Briefings → Settings', 'yours': 'Local Alerts', 'here': 'Local Alerts'}
EXECUTION = 'local-alerts-own-key'

# What the view shows of the keyed stream: off (no key), then why it isn't streaming, or ready.
OFF, NO_SOURCE, NO_PLAZA, NO_MAPPING, READY = 'off', 'no-source', 'no-plaza', 'no-mapping', 'ready'


class Secret:
    """The key, held so that printing the object holding it never shows it."""
    __slots__ = ('_value',)

    def __init__(self, value):
        self._value = value or ''

    def __repr__(self):
        return '<key hidden>'

    def __bool__(self):
        return bool(self._value)

    def get(self):
        return self._value


def fingerprint(key: str) -> str:
    """Which key the pins were made for, without keeping the key: a short hash only."""
    return hashlib.sha256(('local-alerts:' + key).encode()).hexdigest()[:16]


def plaza_choice(value):
    """(source id, site address) for a key's source on Plaza (`plaza:<id>@<host>`), else None."""
    found = PLAZA_CHOICE.fullmatch(str(value or '').strip())
    return (found.group(1), 'https://' + found.group(2)) if found else None


def plaza_value(source_id, site):
    """How the key's source names a source a linked Plaza lists."""
    return f'plaza:{source_id}@{urlsplit(site).netloc}'


def streams_for_key(card):
    """Whether a source's card publishes a live stream and the vendor hosts a person's own key goes to."""
    access = card.get('directAccess') if isinstance(card, dict) and isinstance(card.get('directAccess'), dict) else {}
    return access.get('streams') is True and any(isinstance(h, str) and HOST.fullmatch(h) for h in access.get('hosts') or [])


async def key_choices(clients, network):
    """Every source the key may be for, as the owner's menu lists them: first those on this computer that publish a live
    stream and their vendor hosts (by the name this computer lists them by; never another MAS Manager's), then those each
    linked Plaza lists, named with the site. Nothing here names a vendor; a Plaza that can't be read now lists nothing."""
    rows, seen = [], set()
    try:
        described = await clients.all_described()
    except Exception:
        described = []
    for row in own_programs(described):
        card = ((row.get('resource') or {}).get('meta') or {}).get('data_source') or {}
        if row.get('paired') or row.get('relay') or not isinstance(card.get('source_id'), str) or not streams_for_key(card):
            continue
        name = ' '.join(str(row.get('name') or card['source_id']).split())[:80]
        if name not in seen:
            seen.add(name)
            rows.append({'value': name, 'name': name})
    try:
        answer = await network.read('sources')
    except Exception:
        answer = {}
    for site in answer.get('sites') or [] if isinstance(answer, dict) else []:
        address = str((site or {}).get('site') or '')
        for source in (site or {}).get('sources') or []:
            if not isinstance(source, dict) or not isinstance(source.get('source_id'), str):
                continue
            value = plaza_value(source['source_id'], address)
            if plaza_choice(value) and value not in seen:
                seen.add(value)
                name = ' '.join(str(source.get('name') or source['source_id']).split())[:80]
                rows.append({'value': value, 'name': f'{name} · {urlsplit(address).netloc}'})
    return rows[:MAX_CHOICES]


class ManagerPlaza:
    """The executor's `network`: the chosen source's own spec, on this computer or (a source on Plaza) through the
    Manager's Plaza link; the link for the Data Consultant's mappings and the model definitions. Nothing else is asked
    of Plaza."""

    def __init__(self, clients, *, sender='local-alerts', clock=time.monotonic):
        self.clients, self.sender, self.clock = clients, sender, clock
        self.kept = None  # (until, [{id, name, mappings}])
        self.logged = ''  # the MAS Manager's last words that named an operation, written to the log once

    def manager(self):
        """The Retis MAS Manager on this computer that runs Local Alerts (phemacast/network/binding.py), or None."""
        from phemacast.network.manager_programs import runner_manager
        try:
            rows = self.clients.discovery.resources()
        except Exception:
            return None
        return runner_manager(rows)

    async def read(self, kind, refs=(), *, request=None):
        from phemacast.network.client import Unreachable
        row = self.manager()
        if row is None:
            raise HTTPException(503, NOT_RUNNING)
        envelope = {'operation': READ, 'request_key': 'alerts-' + secrets.token_hex(8),
                    'parameters': {'sender': self.sender, 'read': kind, **({'refs': list(refs)} if refs else {}),
                                   **({'request': request} if request is not None else {})}}
        try:
            answer = await self.clients.call(row['id'], MANAGER_PULSE, envelope)
        except Unreachable as error:  # it stopped and this computer still lists it for a moment, or it took too long
            raise HTTPException(503, NO_ANSWER if error.sent else NOT_RUNNING) from None
        except HTTPException as error:
            if NAMES_OPERATION.search(str(error.detail or '').strip()):
                raise HTTPException(error.status_code, self.said(error.detail)) from None
            raise
        if isinstance(answer, dict) and answer.get('error'):
            raise HTTPException(503, self.said(answer['error']))
        response = answer.get('response') if isinstance(answer, dict) and isinstance(answer.get('response'), dict) else answer
        if not isinstance(response, dict):
            raise HTTPException(502, 'Retis MAS Manager gave an unexpected answer.')
        return response

    def said(self, words):
        """The MAS Manager's words as the person sees them: never an operation's name, which only the log keeps,
        once while the words stay the same."""
        text = str(words or '')[:200]
        if not NAMES_OPERATION.search(text.strip()):
            return text
        if text != self.logged:
            self.logged = text
            LOG.warning('Retis MAS Manager could not read for Local Alerts: %s', text)
        return OTHER_VERSION

    async def consultants(self):
        if self.kept and self.kept[0] > self.clock():
            return self.kept[1]
        answer = await self.read('mappings')
        rows = [c for c in answer.get('consultants') or [] if isinstance(c, dict) and isinstance(c.get('id'), str)
                and isinstance(c.get('mappings'), dict)]
        self.kept = (self.clock() + MAPPINGS_FOR, rows)
        return rows

    # --- what own_key asks of its network
    async def trusted_agents(self, token='', *, pulse=None, view=None, local=False):
        # The Manager passes on only the consultants Plaza says this computer may trust, and only for their mappings.
        if pulse != own_key.MAPPINGS_PULSE:
            return []
        return [{'id': c['id'], 'name': c.get('name') or 'Data Consultant', '_plazaTrusted': True,
                 'meta': {'supported_pulses': [{'pulse_name': own_key.MAPPINGS_PULSE}]}} for c in await self.consultants()]

    async def pulse(self, agent, name, parameters, token=''):
        if agent.get('localId'):
            return await self.clients.call(agent['localId'], name, parameters)
        if agent.get('site') and name == 'data_spec':
            page = {key: parameters[key] for key in ('limit', 'offset', 'endpoint_id') if key in (parameters or {})}
            answer = await self.read('spec', request={'site': agent['site'], 'source': agent['source'], 'page': page})
            return answer.get('spec') if isinstance(answer.get('spec'), dict) else {}
        if name == own_key.MAPPINGS_PULSE:
            found = next((c for c in await self.consultants() if c['id'] == agent.get('id')), None)
            if found is None:
                raise HTTPException(404, 'That Data Consultant is no longer listed.')
            return found['mappings']
        raise HTTPException(403, 'Local Alerts asks Plaza only for the Data Consultant\'s mappings and a source\'s published description.')

    async def schema_query(self, request, token=''):
        refs = request.get('refs') if isinstance(request, dict) else None
        if not isinstance(refs, list) or not refs:
            raise HTTPException(422, 'Name the models to read.')
        return await self.read('models', refs)


class KeyedSource:
    """The keyed quote stream: which symbols it covers, and the stream itself."""

    def __init__(self, clients, key, state, *, source='', leaves=False, network=None, connect=None, clock=time.monotonic):
        own_key.WORDS.update(WORDS)
        own_key.EXECUTION['stamp'] = EXECUTION
        self.clients, self.clock = clients, clock
        self.__key = Secret(key)
        self.named = str(source or '').strip()   # the source the owner chose for the key: its id or name here, or on Plaza
        self.plaza = plaza_choice(self.named)    # (source id, site) for a source a linked Plaza lists
        self.leaves = leaves is True             # the owner allows what is made from these rows to leave this computer
        self.path = Path(state) / PINS
        self.network = network or ManagerPlaza(clients, clock=clock)
        self.connect = connect or own_key.connector
        self.state, self.reason = (OFF, '') if not self.__key else (NO_SOURCE, '')
        self.source = None       # the chosen source: {resource, name, id}, and its site for one on Plaza
        self.terms = {}          # its vendor's terms (its card's, or the owner's), passed on with shared rows
        self.projection = None   # the Data Consultant's live quote mapping
        self.model_ref = None
        self.hosts = []
        self.checked_at = None
        self.capacity = CAPACITY
        self.misses = {}         # symbol that went without rows -> until when it isn't tried again; kept until priced
        self.priced = set()      # symbols the keyed stream has priced: proven covered (upper case)

    @property
    def on(self):
        return bool(self.__key)

    @property
    def resource(self):
        return 'keyed:' + self.source['resource'] if self.source else None

    def ready(self):
        return self.state == READY

    def report(self):
        return {'state': self.state, 'reason': self.reason, 'hosts': list(self.hosts),
                'name': (self.source or {}).get('name', '')}

    def origin(self):
        """What a component reading the shared rows is told of where they come from (share.py): the source's name, its
        terms as its card publishes them, and live, since only a source that publishes a live stream is ready."""
        return {'source': (self.source or {}).get('name', ''), 'terms': dict(self.terms), 'data': 'live'}

    def covers(self, symbol):
        """Whether this symbol goes on the keyed stream: the mapping's instrument rule takes it, and it hasn't lately
        gone without rows."""
        if not self.ready() or self.misses.get(symbol, 0) > self.clock():
            return False
        try:
            return own_key.covers(self.projection, symbol, None)
        except HTTPException:
            return False

    def missed(self, symbols):
        """These symbols got no row from the keyed stream: they go back to the keyless source for a while. A new key
        or source starts with a fresh KeyedSource, so nothing learned here outlives either."""
        until = self.clock() + MISSED_FOR
        for symbol in symbols:
            self.misses[symbol] = until
        if symbols:
            LOG.info('%d symbols got no price from %s; the keyless source watches them for now',
                     len(symbols), (self.source or {}).get('name', 'the keyed source'))

    def doubted(self, symbol):
        """Whether this symbol went without rows the last time it was on the keyed stream, and hasn't been priced since."""
        return symbol in self.misses

    def served(self, tickers):
        """The keyed stream priced these: proven covered. Returns the ones that had been doubted."""
        self.priced.update(tickers)
        proven = {symbol for symbol in self.misses if symbol.upper() in tickers}
        for symbol in proven:
            del self.misses[symbol]
        return proven

    # --- getting ready
    def _pins(self, source_id, published):
        """The vendor hosts this key may reach with this source: those pinned when the key was first used with it, else
        the ones the source publishes now (the owner named the source for the key)."""
        mark = fingerprint(self.__key.get())
        try:
            kept = json.loads(self.path.read_text())
        except (OSError, ValueError):
            kept = {}
        if isinstance(kept, dict) and kept.get('schema') == PINS_SCHEMA and kept.get('key') == mark and kept.get('source') == source_id:
            return [h for h in kept.get('hosts') or [] if isinstance(h, str) and HOST.fullmatch(h)]
        hosts = sorted({h for h in published if isinstance(h, str) and HOST.fullmatch(h)})[:8]
        if hosts:
            document = {'schema': PINS_SCHEMA, 'source': source_id, 'key': mark, 'hosts': hosts,
                        'pinned_at': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}
            temporary = self.path.with_name(self.path.name + '.tmp')
            fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, 'w') as handle:
                json.dump(document, handle)
            os.replace(temporary, self.path)
            LOG.info('Local Alerts pinned the vendor hosts for the key with %s: %s', source_id, ', '.join(hosts))
        return hosts

    def pinned_source(self):
        """The source id this key's hosts were pinned with, for this key only; else None."""
        try:
            kept = json.loads(self.path.read_text())
        except (OSError, ValueError):
            return None
        if isinstance(kept, dict) and kept.get('schema') == PINS_SCHEMA and kept.get('key') == fingerprint(self.__key.get()):
            return kept.get('source') if isinstance(kept.get('source'), str) else None
        return None

    async def moved(self):
        """(source id, site) of the source the key was pinned with, on the first linked Plaza that lists it; else None.
        Its hosts stay the ones pinned, since the pins go by source id."""
        source_id = self.pinned_source()
        if not source_id:
            return None
        try:
            answer = await self.network.read('sources')
        except Exception:
            return None
        for site in (answer.get('sites') if isinstance(answer, dict) else None) or []:
            address = str((site or {}).get('site') or '')
            if address.startswith('https://') and any(isinstance(s, dict) and s.get('source_id') == source_id for s in site.get('sources') or []):
                return source_id, address
        return None

    def named_row(self, described):
        """The source the owner named for the key, as this computer lists it: by its id (data_source.source_id) or its
        name, never one on another computer or another MAS Manager's."""
        wanted = self.named.casefold()
        for row in own_programs(described):
            card = ((row.get('resource') or {}).get('meta') or {}).get('data_source') or {}
            if row.get('paired') or row.get('relay') or not isinstance(card.get('source_id'), str):
                continue
            if wanted in (card['source_id'].casefold(), str(row.get('name') or '').casefold()):
                return row, card
        return None, None

    async def prepare(self, *, force=False):
        """Find the named source, pin the hosts, and read the live quote mapping; at most once a minute unless forced."""
        if not self.__key:
            return self.report()
        if not force and self.checked_at is not None and self.clock() - self.checked_at < (MAPPINGS_FOR if self.ready() else RETRY_AFTER):
            return self.report()
        self.checked_at = self.clock()
        if not self.named:
            self.source, self.state = None, NO_SOURCE
            self.reason = 'Choose the source this key is for in Retis MAS Manager → Local Alerts & Briefings → Settings.'
            return self.report()
        row = card = None
        plaza = self.plaza
        if not plaza:
            try:
                described = await self.clients.all_described()
            except Exception:
                described = []
            row, card = self.named_row(described)
            if row is None:
                # A source here that no longer runs: the same source a linked Plaza lists, by the id the key was
                # pinned with (the plan's P1, 2026-12-14); the setting stays as the owner left it.
                plaza = await self.moved()
                if plaza is None:
                    self.source, self.state, self.reason = None, NO_SOURCE, f'{self.named[:60]} is not running on this computer.'
                    return self.report()
        if plaza:
            source_id, site = plaza
            host = urlsplit(site).netloc
            try:
                answer = await self.network.read('spec', request={'site': site, 'source': source_id})
            except HTTPException as error:
                self.source, self.state, self.reason = None, NO_PLAZA, str(error.detail)[:200]
                return self.report()
            except Exception as error:
                self.source, self.state, self.reason = None, NO_PLAZA, type(error).__name__
                return self.report()
            found = answer.get('source') if isinstance(answer.get('source'), dict) else {}
            card = found.get('card') if isinstance(found.get('card'), dict) else {}
            if found.get('source_id') != source_id:
                self.source, self.state, self.reason = None, NO_SOURCE, f'{host} lists no source {source_id} now.'
                return self.report()
            name = str(found.get('name') or source_id)[:80]
            self.source = {'resource': f'plaza:{source_id}@{host}', 'name': f'{name} · {host}', 'id': source_id, 'site': site}
        else:
            name = str(row.get('name') or card['source_id'])[:80]
            self.source = {'resource': row['id'], 'name': name, 'id': card['source_id']}
        access = card.get('directAccess') or {}
        # The owner's switch beside the key allows what is made from these rows to leave; else the card's own terms.
        self.terms = dict(ALLOWED) if self.leaves else dict(card['terms']) if isinstance(card.get('terms'), dict) else {}
        if access.get('streams') is not True:
            self.state, self.reason = NO_SOURCE, f'{name} does not publish a live stream.'
            return self.report()
        self.hosts = self._pins(self.source['id'], access.get('hosts') or [])
        if not self.hosts:
            self.state, self.reason = NO_SOURCE, f'{name} publishes no vendor host for the key.'
            return self.report()
        try:
            mappings = await own_key.model_mappings(self.network, '')
        except HTTPException as error:
            self.state, self.reason = NO_PLAZA, str(error.detail)[:200]
            return self.report()
        except Exception as error:
            self.state, self.reason = NO_PLAZA, type(error).__name__
            return self.report()
        source = next((s for s in mappings['sources'] if isinstance(s, dict) and s.get('sourceId') == self.source['id']), {})
        model = next((m for m in source.get('models') or [] if isinstance(m, dict) and m.get('schema') == QUOTES
                      and 'stream' in (m.get('delivery') or [])), None)
        projection = next((p for p in (model or {}).get('projections') or [] if isinstance(p, dict)
                           and p.get('transport') == 'websocket' and isinstance(p.get('instrument'), dict)), None)
        if projection is None:
            self.state, self.reason = NO_MAPPING, f'The Data Consultant publishes no live quote mapping for {name}.'
            return self.report()
        self.model_ref, self.projection = model['modelRef'], projection
        self.state, self.reason = READY, ''
        return self.report()

    # --- the stream
    async def stream(self, symbols):
        """Quote rows for these symbols, as the feed reads any source's stream: {status, rows}."""
        if not self.ready():
            raise HTTPException(409, self.reason or 'The key is not ready.')
        resource = self.source['resource']
        if self.source.get('site'):  # a source on Plaza: its spec comes through the Manager's link (ManagerPlaza.pulse)
            agent = {'id': resource, 'address': self.source['site'], 'name': self.source['name'],
                     'site': self.source['site'], 'source': self.source['id']}
        else:
            agent = {'id': 'local-' + resource, 'localId': resource, 'address': 'phemacast-local://' + resource,
                     'name': self.source['name']}
        inputs = {'target_model': self.model_ref, 'model_request': {'instruments': sorted(symbols)[:CAPACITY]}}
        own = {'source': self.source['id'], 'key': self.__key.get(), 'hosts': list(self.hosts)}
        try:
            async for value in own_key.live_values(self.network, agent, {'token': ''}, inputs, own, connect=self.connect):
                data = value.get('data') if isinstance(value, dict) else None
                yield {'status': value.get('status'), 'rows': (data or {}).get('items') or []}
        except PermissionError as error:
            # The vendor refused the key or its entitlement: passed over, and said so; the key itself never is.
            raise HTTPException(403, str(error)) from None
        except asyncio.CancelledError:
            raise
