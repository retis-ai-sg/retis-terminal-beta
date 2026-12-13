"""Fugle in real time with the owner's own key (AGENTS.md, the component-key exception: Alvin, 2026-12-03).

The owner types the key in Retis MAS Manager (this component's `fugle_key` setting, write-only); Local Alerts reads it
at start and keeps it in memory only. It goes nowhere but the vendor hosts pinned the first time Local Alerts saw this
key, through phemacast's own-key executor (HTTPS/WSS, no redirects, no proxies), as the Terminal's own calls do:

- the vendor API spec and stream protocol come from Local Fugle on this computer (its `data_spec`), which also
  publishes the vendor hosts; nothing here knows Fugle's API;
- the mapping from the vendor's stream to canonical quote rows is the Data Consultant's, read through this computer's
  Plaza link in Retis MAS Manager (`mas_read_plaza`; Alvin, 2026-12-03: "Yes, add the read"), with the model
  definition it names; both are checked here before use.

A symbol the mapping does not cover (Fugle streams Taiwan listings) stays with the keyless source.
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

from fastapi import HTTPException

from phemacast.core import own_key

from .contracts import QUOTES

LOG = logging.getLogger('local_alerts')
SOURCE_ID = 'fugle'
SETTING = 'fugle_key'
PINS = 'keyed-source.json'
PINS_SCHEMA = 'local-alerts/keyed-source/1'
MANAGER_PULSE = 'mas_manager_dispatch'
READ = 'mas_read_plaza'
# Fugle streams Taiwan listings; its mapping's instrument rule would take any ticker, so a symbol must be one of these.
TAIWAN = re.compile(r'^[0-9A-Z]{4,6}\.(TW|TWO)$')
HOST = re.compile(r'^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?(\.[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?)+$')
CAPACITY = 12            # symbols one keyed stream carries (the executor's limit for one model request)
MAPPINGS_FOR = 600       # seconds the Data Consultant's mappings are reused
RETRY_AFTER = 60         # seconds before a failed read is tried again
# The executor names its caller in what it says, and stamps what it fetched (each process sets this once).
WORDS = {'key_home': 'Retis MAS Manager → Local Alerts → Settings', 'yours': 'Local Alerts', 'here': 'Local Alerts'}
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


class ManagerPlaza:
    """The executor's `network`: Local Fugle on this computer for the spec; the Manager's Plaza link for the Data
    Consultant's mappings and the model definitions. Nothing else is asked of Plaza."""

    def __init__(self, clients, *, sender='local-alerts', clock=time.monotonic):
        self.clients, self.sender, self.clock = clients, sender, clock
        self.kept = None  # (until, [{id, name, mappings}])

    def manager(self):
        """The Retis MAS Manager on this computer that runs Local Alerts (phemacast/network/binding.py), or None."""
        from phemacast.network.binding import runner_manager
        try:
            rows = self.clients.discovery.resources()
        except Exception:
            return None
        return runner_manager(rows)

    async def read(self, kind, refs=(), *, request=None):
        row = self.manager()
        if row is None:
            raise HTTPException(503, 'Retis MAS Manager is not running, so the Data Consultant\'s mapping cannot be read.')
        envelope = {'operation': READ, 'request_key': 'alerts-' + secrets.token_hex(8),
                    'parameters': {'sender': self.sender, 'read': kind, **({'refs': list(refs)} if refs else {}),
                                   **({'request': request} if request is not None else {})}}
        answer = await self.clients.call(row['id'], MANAGER_PULSE, envelope)
        if isinstance(answer, dict) and answer.get('error'):
            raise HTTPException(503, str(answer['error'])[:200])
        response = answer.get('response') if isinstance(answer, dict) and isinstance(answer.get('response'), dict) else answer
        if not isinstance(response, dict):
            raise HTTPException(502, 'Retis MAS Manager gave an unexpected answer.')
        return response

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
        if name == own_key.MAPPINGS_PULSE:
            found = next((c for c in await self.consultants() if c['id'] == agent.get('id')), None)
            if found is None:
                raise HTTPException(404, 'That Data Consultant is no longer listed.')
            return found['mappings']
        raise HTTPException(403, 'Local Alerts asks Plaza only for the Data Consultant\'s mappings.')

    async def schema_query(self, request, token=''):
        refs = request.get('refs') if isinstance(request, dict) else None
        if not isinstance(refs, list) or not refs:
            raise HTTPException(422, 'Name the models to read.')
        return await self.read('models', refs)


class KeyedSource:
    """The keyed quote stream: which symbols it covers, and the stream itself."""

    def __init__(self, clients, key, state, *, network=None, connect=None, clock=time.monotonic):
        own_key.WORDS.update(WORDS)
        own_key.EXECUTION['stamp'] = EXECUTION
        self.clients, self.clock = clients, clock
        self.__key = Secret(key)
        self.path = Path(state) / PINS
        self.network = network or ManagerPlaza(clients, clock=clock)
        self.connect = connect or own_key.connector
        self.state, self.reason = (OFF, '') if not self.__key else (NO_SOURCE, '')
        self.source = None       # Local Fugle as discovery lists it: {resource, name}
        self.projection = None   # the Data Consultant's live quote mapping
        self.model_ref = None
        self.hosts = []
        self.checked_at = None
        self.capacity = CAPACITY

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

    def covers(self, symbol):
        if not self.ready() or not TAIWAN.fullmatch(str(symbol)):
            return False
        try:
            return own_key.covers(self.projection, symbol, None)
        except HTTPException:
            return False

    # --- getting ready
    def _pins(self, published):
        """The vendor hosts this key may reach: those pinned when this key was first seen, else Local Fugle's now."""
        mark = fingerprint(self.__key.get())
        try:
            kept = json.loads(self.path.read_text())
        except (OSError, ValueError):
            kept = {}
        if isinstance(kept, dict) and kept.get('schema') == PINS_SCHEMA and kept.get('key') == mark and kept.get('source') == SOURCE_ID:
            return [h for h in kept.get('hosts') or [] if isinstance(h, str) and HOST.fullmatch(h)]
        hosts = sorted({h for h in published if isinstance(h, str) and HOST.fullmatch(h)})[:8]
        if hosts:
            document = {'schema': PINS_SCHEMA, 'source': SOURCE_ID, 'key': mark, 'hosts': hosts,
                        'pinned_at': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}
            temporary = self.path.with_name(self.path.name + '.tmp')
            fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, 'w') as handle:
                json.dump(document, handle)
            os.replace(temporary, self.path)
            LOG.info('Local Alerts pinned the vendor hosts for the Fugle key: %s', ', '.join(hosts))
        return hosts

    async def prepare(self, *, force=False):
        """Find Local Fugle, pin the hosts, and read the live quote mapping; at most once a minute unless forced."""
        if not self.__key:
            return self.report()
        if not force and self.checked_at is not None and self.clock() - self.checked_at < (MAPPINGS_FOR if self.ready() else RETRY_AFTER):
            return self.report()
        self.checked_at = self.clock()
        try:
            described = await self.clients.all_described()
        except Exception:
            described = []
        row = next((r for r in described if not r.get('paired') and not r.get('relay')
                    and ((r.get('resource') or {}).get('meta') or {}).get('data_source', {}).get('source_id') == SOURCE_ID), None)
        if row is None:
            self.source, self.state, self.reason = None, NO_SOURCE, 'Local Fugle is not running on this computer.'
            return self.report()
        access = ((row['resource'].get('meta') or {}).get('data_source') or {}).get('directAccess') or {}
        self.source = {'resource': row['id'], 'name': row.get('name') or 'Local Fugle'}
        if access.get('streams') is not True:
            self.state, self.reason = NO_SOURCE, 'Local Fugle does not publish a live stream.'
            return self.report()
        self.hosts = self._pins(access.get('hosts') or [])
        if not self.hosts:
            self.state, self.reason = NO_SOURCE, 'Local Fugle publishes no vendor host for the key.'
            return self.report()
        try:
            mappings = await own_key.model_mappings(self.network, '')
        except HTTPException as error:
            self.state, self.reason = NO_PLAZA, str(error.detail)[:200]
            return self.report()
        except Exception as error:
            self.state, self.reason = NO_PLAZA, type(error).__name__
            return self.report()
        source = next((s for s in mappings['sources'] if isinstance(s, dict) and s.get('sourceId') == SOURCE_ID), {})
        model = next((m for m in source.get('models') or [] if isinstance(m, dict) and m.get('schema') == QUOTES
                      and 'stream' in (m.get('delivery') or [])), None)
        projection = next((p for p in (model or {}).get('projections') or [] if isinstance(p, dict)
                           and p.get('transport') == 'websocket' and isinstance(p.get('instrument'), dict)), None)
        if projection is None:
            self.state, self.reason = NO_MAPPING, 'The Data Consultant publishes no live quote mapping for Fugle.'
            return self.report()
        self.model_ref, self.projection = model['modelRef'], projection
        self.state, self.reason = READY, ''
        return self.report()

    # --- the stream
    async def stream(self, symbols):
        """Quote rows for these symbols, as the feed reads any source's stream: {status, rows}."""
        if not self.ready():
            raise HTTPException(409, self.reason or 'The Fugle key is not ready.')
        resource = self.source['resource']
        agent = {'id': 'local-' + resource, 'localId': resource, 'address': 'phemacast-local://' + resource,
                 'name': self.source['name']}
        inputs = {'target_model': self.model_ref, 'model_request': {'instruments': sorted(symbols)[:CAPACITY]}}
        own = {'source': SOURCE_ID, 'key': self.__key.get(), 'hosts': list(self.hosts)}
        try:
            async for value in own_key.live_values(self.network, agent, {'token': ''}, inputs, own, connect=self.connect):
                data = value.get('data') if isinstance(value, dict) else None
                yield {'status': value.get('status'), 'rows': (data or {}).get('items') or []}
        except PermissionError as error:
            # The vendor refused the key or its entitlement: passed over, and said so; the key itself never is.
            raise HTTPException(403, str(error)) from None
        except asyncio.CancelledError:
            raise
