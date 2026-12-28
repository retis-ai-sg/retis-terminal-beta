"""Plaza discovery and strictly registered-source transport."""

# OBSOLETE BUSINESS BRANCHES — remove after their owning-agent cutovers.
# Keep only generic container/transport primitives; do not extend domain branches.
# See BUSINESS_LOGIC_OBSOLETE.json. This marker does not retire live routes.
from __future__ import annotations

import asyncio
import copy
import hashlib
import os
import time
import json
import logging
import re
import secrets

from urllib.parse import urlsplit

import httpx
from fastapi import HTTPException


def unwrap(value):
    for _ in range(5):
        if not isinstance(value, dict):
            break
        if any(k in value for k in ('endpoints', 'datasets', 'canonical_data', 'sources')):
            break
        key = next((k for k in ('result', 'payload', 'output', 'content') if isinstance(value.get(k), dict)), None)
        if not key:
            break
        value = value[key]
    return value


def pulse_title(record):
    """A pulse's readable name as its owner publishes it: the definition's `title`, and its translations in the
    definition's own phemacast:ui catalog. The page picks the window's language; without them the pulse name stands."""
    title = record.get('title')
    result = {'title': title[:200]} if isinstance(title, str) and title.strip() else {}
    bundle = (record.get('extensions') or {}).get('phemacast:ui') if isinstance(record.get('extensions'), dict) else None
    if not (isinstance(bundle, dict) and bundle.get('version') == 1 and isinstance(bundle.get('defaultLocale'), str)
            and isinstance(bundle.get('messages'), dict) and len(bundle['messages']) <= 200):
        return result
    messages = {key: values for key, values in bundle['messages'].items()
                if isinstance(key, str) and len(key) <= 200 and isinstance(values, dict) and len(values) <= 20
                and all(isinstance(lang, str) and isinstance(text, str) and 0 < len(text) <= 200 for lang, text in values.items())}
    return {**result, 'ui': {'version': 1, 'defaultLocale': bundle['defaultLocale'], 'messages': messages}} if messages else result

LOCAL = 'local-'  # a program on this computer, or one another computer shares with it: never on Plaza
SEARCH_TTL = 15   # seconds a directory search's answer is kept for its viewer
FORCED_TTL = 10   # a forced read takes an answer at most this old
SEARCH_CACHE = 256
SEARCH_LIMIT = 50  # Plaza answers at most 50 agents a search, and looks up at most 50 ids at once
SEARCH_FAILED_EVERY = 60  # a failed Plaza search is written to terminal.log at most once a minute
LOG = logging.getLogger(__name__)
PLAZA_ONLY = ('owner', 'address', 'role', 'practice', 'party')  # what only Plaza's records say, never a local program's
# An agent id as Plaza holds one (prompits.core.directory_search): any other id names no agent on Plaza.
AGENT_ID = re.compile(r'^[A-Za-z0-9](?:[A-Za-z0-9._:@-]{0,126}[A-Za-z0-9])?$')


def search_params(view, key, narrowing):
    """One directory search's query, checked here as Plaza checks it (prompits.core.directory_search): narrowed, at most
    50 ids, in one named view."""
    from prompits.core import directory_search
    narrowing = dict(narrowing)
    ids = narrowing.pop('id', None)
    ids = [ids] if isinstance(ids, str) else list(ids or [])
    unknown = set(narrowing) - set(directory_search.NARROWING)
    if unknown:
        raise HTTPException(422, f'Unknown directory search parameter: {sorted(unknown)[0]}.')
    params = directory_search.params(ids=list(dict.fromkeys(str(item) for item in ids if item)), view=view,
                                     **narrowing, **({'key': key} if key else {}))
    try:
        directory_search.parse(params)
    except directory_search.SearchRefused as exc:
        raise HTTPException(422, str(exc)) from None
    return params


def entries_of(payload, view, key=None, pulse=None):
    """One directory search's answer as Terminal entries: identity, address and the view's own fields, never a card or a
    whole meta (AGENTS.md, Plaza directory search). `_views` names what an entry carries, so a later need asks Plaza only
    for the rest (Network.published_pulse, Network.route)."""
    from prompits.core.plaza_directory_trust import directory_entries
    rows = [row for row in payload.get('agents') or [] if isinstance(row, dict) and isinstance(row.get('agent_id'), str) and row['agent_id']]
    # The name people read, when the card gives one (a source's name without "DataSource"); lookups keep `name`.
    shown = {row['agent_id']: row['display_name'].strip()[:120] for row in rows
             if isinstance(row.get('display_name'), str) and row['display_name'].strip()}
    if view == 'trust':
        types = {row['agent_id']: row.get('pit_type') for row in rows}
        entries = directory_entries(payload)
        for entry in entries:
            entry['pit_type'] = types.get(entry['id'])
            entry['card'] = {**entry['card'], 'pit_type': entry['pit_type']}
            entry['_views'] = ['trust']
            if entry['id'] in shown:
                entry['displayName'] = shown[entry['id']]
        return entries
    label = 'pulse:' + str(pulse) if view == 'pulse' else 'meta:' + str(key) if view == 'meta' else view
    entries = []
    for row in rows:
        address = str(row.get('address') or '').rstrip('/')
        card = {'name': row.get('name'), 'pit_type': row.get('pit_type'), **({'address': address} if address else {})}
        meta = {}
        if view == 'pulses':
            meta['supported_pulses'] = [record for record in row.get('pulses') or [] if isinstance(record, dict)]
        elif view == 'pulse':
            meta['supported_pulses'] = [row['pulse']] if isinstance(row.get('pulse'), dict) else []
        elif view == 'endpoints':
            meta['network_endpoints'] = row.get('network_endpoints') or []
            meta['endpoints'] = row.get('endpoints') or []
            card.update({name: row[name] for name in ('connectivity_mode', 'accepts_direct_call', 'accepts_inbound_from_plaza')
                         if row.get(name) is not None})
        elif view == 'meta':
            section = row['meta'].get(key) if isinstance(row.get('meta'), dict) else None
            if section is not None:
                meta[key] = section
        elif view == 'practices':
            card.update(practices=[item for item in row.get('practices') or [] if isinstance(item, dict)],
                        role=row.get('role'), party=row.get('party'))
        entries.append({'id': row['agent_id'], 'name': row.get('name'), 'pit_type': row.get('pit_type'), 'address': address,
                        **({'displayName': shown[row['agent_id']]} if row['agent_id'] in shown else {}),
                        'availability': row.get('availability'), 'card': card, 'meta': meta, '_views': [label]})
    return entries


def pulse_key(record):
    return record.get('pulse_name') or record.get('name') or record.get('pulse_id')


def merge(entries, more):
    """Add another view of the same agents to `entries`, by id: a fuller pulse record replaces its summary."""
    found = {entry['id']: entry for entry in more}
    for entry in entries:
        extra = found.get(entry['id'])
        if extra is None:
            continue
        pulses = extra['meta'].get('supported_pulses')
        entry['meta'] = {**entry['meta'], **{k: v for k, v in extra['meta'].items() if k != 'supported_pulses'}}
        if pulses is not None:
            kept = {pulse_key(record): record for record in entry['meta'].get('supported_pulses') or []}
            for record in pulses:
                kept[pulse_key(record)] = {**kept.get(pulse_key(record), {}), **record}
            entry['meta']['supported_pulses'] = list(kept.values())
        entry['card'] = {**entry['card'], **{k: v for k, v in extra['card'].items() if v is not None}}
        for name, value in extra.items():
            if name.startswith('_plaza') or name not in ('meta', 'card', '_views') and value not in (None, ''):
                entry[name] = value
        entry['_views'] = [*entry['_views'], *(view for view in extra['_views'] if view not in entry['_views'])]
    return entries


def pulse_names(entry):
    return {name for record in (entry.get('meta') or {}).get('supported_pulses') or [] if isinstance(record, dict)
            for name in (record.get('pulse_name'), record.get('name'), record.get('pulse_id')) if name}


def pulse_records(entry, text=''):
    """The pulse records an entry offers; with `text`, only those whose name, title or description holds it (as Plaza's
    pulse_q narrows)."""
    from prompits.core.directory_search import pulse_text_matches
    return [record for record in (entry.get('meta') or {}).get('supported_pulses') or []
            if isinstance(record, dict) and (not text or pulse_text_matches(record, text))]


CATALOG_SUMMARY = ('name', 'description', 'mode', 'category')


def catalog_listing(agents, *, only=None, summary=False, keep=None):
    """Publishers and their pulses as the Terminal's catalog lists them. A summary (a search's answer) carries no
    schemas, fields or templates: a picker reads the chosen pulse by its id. `keep(agent, record)` picks records."""
    publishers, pulses = [], []
    for agent in agents:
        if only is not None and agent['id'] != only:
            continue
        publishers.append({'id': agent['id'], 'name': agent['name'],
                           'type': agent.get('pit_type', 'agent'), 'activity': agent.get('availability', 'unknown')})
        advertised = [*agent.get('meta', {}).get('supported_pulses', []), *agent.get('card', {}).get('supported_pulses', [])]
        seen = set()
        for record in advertised:
            if not isinstance(record, dict):
                continue
            name = record.get('pulse_name') or record.get('name')
            if not name or name in seen or (keep and not keep(agent, record)):
                continue
            seen.add(name)
            row = {'id': agent['id'] + ':' + name, 'name': record.get('name') or name,
                   'description': record.get('description', ''), 'publisherId': agent['id'],
                   'operation': name, 'provenance': {'agentId': agent['id'], 'endpointId': name},
                   'mode': record.get('mode', 'snapshot'), 'category': record.get('category', 'Pulse'),
                   'executionKind': 'pulse',
                   # The owner's readable name and its translations, as a Phema names itself (phemacast:ui).
                   **pulse_title(record)}
            if summary:
                row['summary'] = True
            else:
                row.update({'inputSchema': record.get('input_schema', {}), 'outputSchema': record.get('output_schema', {}),
                            'fields': record.get('fields', []), 'schema': record.get('schema', ''),
                            'templates': record.get('templates', [])})
            pulses.append(row)
    return publishers, pulses


def search_failure(error):
    """What failed, for terminal.log: Plaza's HTTP status, else the error's kind (such as a timeout); never the address,
    an id or a token, which the error's own text may carry."""
    response = error.response if isinstance(error, httpx.HTTPStatusError) else None
    return f'HTTP {response.status_code}' if response is not None else type(error).__name__


def local_match(entry, narrowing):
    """Whether a program on this computer fits a search: by id, name, pulse or type; a trusted search includes it (being on
    this computer is its trust). Owner, address, role, practice and party are Plaza's records, which never list one."""
    for name, value in narrowing.items():
        if name == 'id':
            if entry['id'] not in ({value} if isinstance(value, str) else set(value)):
                return False
        elif name == 'q':
            text = str(value).lower()
            if text not in entry['id'].lower() and text not in str(entry.get('name') or '').lower():
                return False
        elif name == 'pulse':
            if value not in pulse_names(entry):
                return False
        elif name == 'pulse_q':
            if not pulse_records(entry, str(value).lower()):
                return False
        elif name == 'pit_type':
            if value not in (entry.get('pit_type'), (entry.get('meta') or {}).get('pit_type')):
                return False
        elif name in PLAZA_ONLY:
            return False
    return True


class SiteBusy(HTTPException):
    """The site gateway refused a source call at one of its limits: the site is busy, not the source."""
    failure_category = 'site-busy'

    def __init__(self, busy):
        super().__init__(503, busy['detail'], headers={'Retry-After': str(busy['retryAfter'])})


class NotRunning(HTTPException):
    """The 403 for a program on this computer that discovery doesn't list now. It stopped or is restarting, which is not
    a 'no': `program` names it, so a scheduled run waits for it (scheduled_runs.execute). A program that went away between
    the trust check and the call paused its run for good (downloads after a restart of Retis MAS Manager, 2026-12-22).
    The same goes for one too busy to read a call in time (`detail`; client.ReadTooLate, a download on 2026-12-23)."""
    def __init__(self, program, detail='This local resource is not running on this computer.'):
        super().__init__(403, detail)
        self.program = program


class Network:
    @property
    def registration(self):
        """The registration calls use: the current request's account's own, else the installation's."""
        from .account_access import CURRENT, NotApproved, NOT_APPROVED
        current = CURRENT.get()
        if isinstance(current, NotApproved):
            raise HTTPException(403, NOT_APPROVED)
        return current or self._registration

    @registration.setter
    def registration(self, value):
        self._registration = value

    def bind_account(self, account):
        """Calls made from here on, in this task, use `account`'s own registration when it has one."""
        if self.accounts:
            self.accounts.bind(account)

    def __init__(self, plaza, registration, client):
        self.plaza, self.registration, self.client = plaza, registration, client
        # Per-account registrations (account_access.py); None leaves every call on the installation's own.
        self.accounts = None
        self.local_clients = None
        # Components other computers' Managers share through Plaza (phemacast/network/relay.py), kept per registration
        # of the account that found them, so a window uses only what its own account may: {agent id: [rows]}.
        self.relay_rows = {}
        self.relay_shared = {}
        # The signed-in account behind each recent token, for calls that must name it (owner-limited delegation).
        self.token_accounts = {}
        # And, for a Plaza account, what a program on this computer is told of it: {id, name, owner} (local_call).
        self.token_callers = {}
        self.local_only = False
        # Narrowed directory searches, kept per viewer and search ({scope: (when, entries)}), and the ones on their way.
        self.searches = {}
        self.directory_pending = {}
        # When each account last looked at what other computers share through Plaza (refresh_relays).
        self.relays_checked = {}
        self.relay_pending = {}
        self.limit = asyncio.Semaphore(6)
        self.payment_locks = {}
        self.public_transport = getattr(client, 'public_network', None)
        from prompits.core.plaza_directory_trust import PlazaDirectoryTrust
        # Reuse each account's Plaza trust answer for 10 seconds; Plaza stays the authority. Every answer is about one
        # agent, by its id (AGENTS.md, Plaza directory search).
        self.plaza_trust = PlazaDirectoryTrust(plaza, client, ttl=10, narrowed=True)
        from .local_transport import local_source_origins
        self.local_source_origins = local_source_origins(plaza_url=self.plaza)
        # Agents come from this window's Plaza alone: no deployment manifest adds Plazas, origins or source lists.
        self.consultant_archive_origin = None

    def account_of(self, token):
        return self.token_accounts.get(hashlib.sha256(token.encode()).hexdigest())

    def remember_account(self, token, account, *, name=None, owner=False):
        """The account signed in behind `token`. A Plaza account's `name` (and whether it owns this Terminal) is what
        programs on this computer are told of the window that asked (local_call); a device without Plaza gives none."""
        digest = hashlib.sha256(token.encode()).hexdigest()
        self.token_accounts[digest] = account
        while len(self.token_accounts) > 16:self.token_accounts.pop(next(iter(self.token_accounts)))
        if name is not None:
            # Most recently used last, so a window in use is never the one let go.
            self.token_callers.pop(digest, None)
            self.token_callers[digest] = {'id': str(account), 'name': str(name)[:80], 'owner': owner is True}
            while len(self.token_callers) > 64:self.token_callers.pop(next(iter(self.token_callers)))

    def local_caller(self, token):
        """The Plaza account signed in behind `token`, as a program on this computer is told of it, or None."""
        return self.token_callers.get(hashlib.sha256(token.encode()).hexdigest()) if token else None

    async def local_call(self, agent, operation, parameters, token=''):
        """Call a local resource on this computer. It needs no account: being on this computer is its trust. It is
        told which Plaza account is signed in to the window that asked, when it can check that (Office LLM phase 5)."""
        from phemacast.network.client import ReadTooLate, UNREACHABLE
        await self.require_trusted(agent, token)
        try:
            return await self.local_clients.call(agent['localId'], operation, parameters, caller=self.local_caller(token))
        except ReadTooLate as error:
            raise NotRunning(agent['id'], UNREACHABLE) from error

    async def require_trusted(self, agent, token=''):
        if agent.get('localId'):
            # A program on this computer, listed by discovery now. Plaza never lists it and isn't asked.
            if (not self.local_clients
                    or agent.get('id') != 'local-' + agent['localId']
                    or agent.get('address') != 'phemacast-local://' + agent['localId']):
                raise HTTPException(403, 'This local resource is not running on this computer.')
            if not self.local_clients.running(agent['localId']):
                raise NotRunning(agent['id'])
            return agent
        return await self.plaza_trust.require(agent, token)

    def viewer(self, token=''):
        """The token a directory search goes out with: the window's own, or this agent's own while it serves a verified
        call (a call grant is audience-bound to this agent, not a Plaza login)."""
        from .account_access import CURRENT, NotApproved, NOT_APPROVED
        if isinstance(CURRENT.get(), NotApproved):
            # An account that has not approved this Terminal calls no agent: not even to list them.
            raise HTTPException(403, NOT_APPROVED)
        if token.startswith('pc-call-'):
            from prompits.core.call_grants import CURRENT
            parent = CURRENT.get()
            if not parent or parent.get('token') != token:
                raise HTTPException(403, 'Directory lookup requires a verified call context.')
            # Discovery uses the agent identity; source calls still require a
            # child grant constrained by the verified parent authorization.
            token = self.registration._token or ''
            if not token:
                raise HTTPException(503, 'Agent Plaza connection is unavailable for source discovery.')
        return token

    async def trusted_agents(self, token='', *, view='trust', key=None, keys=(), also=(), local=True, partial=True, **narrowing):
        """The agents Plaza trusts for this account now, narrowed further by what the caller needs (a pulse, a type, an
        owner, ids), at most 50, with this computer's own programs. Discovery caches never grant connection authority:
        execution performs a fresh Plaza lookup even when a caller holds an older row."""
        rows = await self.directory(token, True, view=view, key=key, keys=keys, also=('trust', *also), local=local,
                                    partial=partial, trusted=True, **narrowing)
        return [row for row in rows if row.get('_plazaTrusted') is True or row.get('localId')]

    async def directory(self, token='', force=False, *, view='trust', key=None, keys=(), also=(), local=True, partial=True, **narrowing):
        """The agents one need names, from one narrowed Plaza search in the view it reads, and this computer's programs
        that fit it. Plaza is never asked for every agent (AGENTS.md, Plaza directory search): narrow by id (one or a list),
        q, pit_type, pulse, owner, trusted, address, role, practice, party or has (a meta section the card carries). `keys`
        adds those meta sections of the agents found, and `also` other views of them ('trust', 'pulses', 'endpoints',
        'practices'), each asked by their ids.
        Answers are kept per viewer and search for 15 seconds; a forced read takes one at most 10 seconds old.
        When Plaza can't be read, this computer's programs are still listed. A caller that shows the list as everything
        there is (the Phema chooser's libraries) passes partial=False: Plaza's failure, the site gateway's refusal at one
        of its limits included, then reaches it, so it can say why and when to try again."""
        token = self.viewer(token)
        narrowing = {name: value for name, value in narrowing.items() if value not in (None, False, '', (), [])}
        if not narrowing:
            raise HTTPException(422, 'Name what to look up: Plaza never lists every agent.')
        ids = narrowing.get('id')
        if ids is not None:
            ids = list(dict.fromkeys(str(item) for item in ([ids] if isinstance(ids, str) else ids) if item))
            narrowing['id'] = ids
        listed = []
        plaza_ids = [item for item in ids if not item.startswith(LOCAL) and AGENT_ID.fullmatch(item)] if ids is not None else None
        if not self.local_only and (plaza_ids is None or plaza_ids):
            try:
                for chunk in ([plaza_ids[i:i + SEARCH_LIMIT] for i in range(0, len(plaza_ids), SEARCH_LIMIT)]
                              if plaza_ids is not None else [None]):
                    asked = {**narrowing, **({'id': chunk} if chunk is not None else {})}
                    listed.extend(await self.looked_up(token, force, view, key, keys, also, asked))
            except httpx.HTTPError as error:
                # Release 0.3.1 (H11): the failure was dropped with no trace, and a view said its agent wasn't there.
                self.note_search_failure(error, view, key)
                # Plaza is down or the site gateway refused the search: this computer's own resources still work.
                if not (partial and local and self.local_clients and self.local_clients.discovery.resources()):
                    raise
                listed = []
        if local and self.local_clients:
            listed.extend(entry for entry in await self.local_entries(token) if local_match(entry, narrowing))
        return listed

    search_failed_at = None

    def note_search_failure(self, error, view, key):
        """One line in terminal.log, at most once a minute, when a Plaza directory search fails: what failed and the view
        it searched, with no ids, tokens or addresses."""
        now = time.monotonic()
        if self.search_failed_at is not None and now - self.search_failed_at < SEARCH_FAILED_EVERY:
            return
        self.search_failed_at = now
        LOG.warning('Plaza directory search failed: %s (view %s%s).', search_failure(error), view, f', {key}' if key else '')

    async def looked_up(self, token, force, view, key, keys, also, narrowing):
        """One search, then the other views and meta sections of exactly the agents it found, by their ids."""
        found = await self.find(token, view=view, key=key, force=force, **narrowing)
        extra = [(name, None) for name in dict.fromkeys(also) if name != view]
        extra += [('meta', section) for section in dict.fromkeys(keys) if not (view == 'meta' and section == key)]
        if not found or not extra:
            return found
        ids = [entry['id'] for entry in found]
        answers = await asyncio.gather(*(self.find(token, view=name, key=section, force=force, id=ids) for name, section in extra))
        for (name, _), more in zip(extra, answers):
            merge(found, more)
            if name == 'trust':
                # Plaza's decision for this viewer, and an address it accepts, or the agent is left out.
                decided = {entry['id'] for entry in more}
                found = [entry for entry in found if entry['id'] in decided]
        return found

    async def find(self, token='', *, view='default', key=None, force=False, **narrowing):
        """One narrowed Plaza directory search in one view (`/api/directory/search`): at most 50 agents, as Terminal entries.

        Kept per viewer and search for 15 seconds (10 for a forced read); searches for the same viewer at the same time
        share one request. Never filled by walking the directory."""
        token = self.viewer(token)
        if self.local_only:
            return []
        params = search_params(view, key, narrowing)
        scope = hashlib.sha256(json.dumps([token, params]).encode()).hexdigest()
        hit = self.searches.get(scope)
        if hit and time.monotonic() - hit[0] < (FORCED_TTL if force else SEARCH_TTL):
            return copy.deepcopy(hit[1])
        loop = asyncio.get_running_loop()
        task = self.directory_pending.get((scope, id(loop)))
        if task is None:
            task = self.directory_pending[(scope, id(loop))] = loop.create_task(self.search(token, params, view, key, narrowing.get('pulse'), scope))
            task.add_done_callback(lambda done, key=(scope, id(loop)): self.directory_pending.pop(key, None))
        return copy.deepcopy(await asyncio.shield(task))

    async def search(self, token, params, view, key, pulse, scope):
        from prompits.core import directory_search
        response = await self.client.get(self.plaza + directory_search.PATH, headers={'Authorization': f'Bearer {token}'} if token else {},
                                         params=params, timeout=httpx.Timeout(20, connect=5), follow_redirects=False)
        response.raise_for_status()
        entries = entries_of(response.json(), view, key, pulse)
        if self.public_transport and view == 'endpoints':
            for entry in entries:
                self.public_transport.update_endpoints(entry['address'], entry['id'], entry['meta'].get('network_endpoints', []))
        now = time.monotonic()
        if len(self.searches) >= SEARCH_CACHE:
            self.searches = {k: v for k, v in self.searches.items() if now - v[0] < SEARCH_TTL}
            while len(self.searches) >= SEARCH_CACHE:
                self.searches.pop(next(iter(self.searches)))
        self.searches[scope] = (now, entries)
        return entries

    def forget_cached(self):
        """Look again at the next need: after a rescan, or a pairing that changed what another computer shares."""
        self.searches.clear()
        self.relays_checked.clear()

    async def local_entries(self, token=''):
        """Programs on this computer, found by Bonjour: listed for every account and window, free, no pairing. Then what
        this account may use of other computers' components through Plaza (refresh_relays) or pairing. Plaza never
        lists any of them."""
        token = self.viewer(token)
        if not self.local_clients:
            return []
        if token:
            await self.refresh_relays(token)
        entries = []
        for row in await self.local_clients.all_described():
            id = LOCAL + row['id']
            address = 'phemacast-local://' + row['id']
            meta = row['resource'].get('meta', {})
            if meta.get('data_source'):
                source = dict(meta['data_source'])
                if 'data_fetch' not in row['operations']:source['modelSupport'] = []
                if 'quotes' not in row.get('streams', []):source.pop('streaming', None)
                meta = {**meta, 'data_source':source, 'supported_pulses': [{**p, 'cost': 0} for p in meta.get('supported_pulses', []) if (p.get('pulse_name') or p.get('name')) in row['operations']]}
            entries.append({'id': id, 'localId': row['id'], 'local': True, 'name': row['name'], 'address': address,
                            **({'displayName': str(row['display_name'])[:120]} if isinstance(row.get('display_name'), str) and row['display_name'].strip() else {}),
                            'meta': meta, 'card': {'meta': meta}, 'phemas': row.get('phemas', []), 'availability': 'available',
                            # Shared with this device by a paired computer (its Manager decides each call), not on this one.
                            **({'paired': row['paired'], 'computer': row.get('computer', '')} if row.get('paired') else {}),
                            # Reached through Plaza and Pipeline: that computer's Manager and Plaza decide each call.
                            **({'relay': row['relay'], 'computer': row.get('computer', ''), 'location': row.get('location', ''),
                                **({'manager': row['manager']} if row.get('manager') else {})} if row.get('relay') else {})})
        return entries

    async def data_sources(self, token=''):
        """The data sources this account may draw from: those Plaza trusts that offer `data_fetch`, each with that pulse's
        record, its `data_source` section and Plaza's decision, and this computer's programs that offer it. Then those
        Plaza trusts that publish only their definitions, for the person's own key (no `data_fetch`): each with its
        `data_source` section and Plaza's decision, from one more narrowed search of the trusted agents whose card
        carries that section. Each search answers at most 50 agents; neither reads the directory."""
        fetching, defining = await asyncio.gather(
            self.directory(token, pulse='data_fetch', trusted=True, view='pulse', keys=('data_source',), also=('trust',)),
            self.directory(token, has='data_source', trusted=True, view='meta', key='data_source', also=('trust',), local=False),
            return_exceptions=True)
        if isinstance(fetching, BaseException):
            raise fetching
        if isinstance(defining, (httpx.HTTPError, HTTPException)):
            # Plaza is down or does not search by section, or the search was refused (a Browser process's broker, the
            # site gateway): the sources that fetch still list.
            defining = []
        elif isinstance(defining, BaseException):
            raise defining
        listed = {entry['id'] for entry in fetching}
        return [*fetching, *(entry for entry in defining if entry['id'] not in listed)]

    async def manager_links(self, token, *, endpoints=False):
        """The Retis MAS Manager links Plaza trusts for this account (one search of their `mas_manager` section), then by
        their ids each one's `computer` section and, to call through it, Plaza's decision and its Pipeline route."""
        from phemacast.network.relay import link_card
        found = await self.find(token, view='meta', key='mas_manager', trusted=True, role='manager')
        ids = [entry['id'] for entry in found if link_card(entry)]
        if not ids:
            return []
        links = await self.directory(token, view='trust' if endpoints else 'meta', key=None if endpoints else 'computer',
                                     keys=('mas_manager', 'computer'), also=('endpoints',) if endpoints else (), local=False, id=ids)
        return [entry for entry in links if link_card(entry)]

    async def refresh_relays(self, token, force=False):
        """What other computers' Managers share with this account through Plaza (keep_relays), looked at again at most
        every 15 seconds per account; requests made at the same time share one look."""
        key = self.relay_key()
        if not key or not token or not self.local_clients:
            return
        scope = (key, hashlib.sha256(token.encode()).hexdigest())
        checked = self.relays_checked.get(scope)
        if not force and checked is not None and time.monotonic() - checked < SEARCH_TTL:
            return
        loop = asyncio.get_running_loop()
        task = self.relay_pending.get((scope, id(loop)))
        if task is None:
            task = self.relay_pending[(scope, id(loop))] = loop.create_task(self.look_at_relays(token, scope))
            task.add_done_callback(lambda done, key=(scope, id(loop)): self.relay_pending.pop(key, None))
        await asyncio.shield(task)

    async def look_at_relays(self, token, scope):
        try:
            links = [] if self.local_only else await self.manager_links(token, endpoints=True)
        except (httpx.HTTPError, HTTPException):
            links = []  # Plaza is down: no relay until it answers again
        await self.keep_relays(links, token)
        self.relays_checked[scope] = time.monotonic()
        while len(self.relays_checked) > 64:
            self.relays_checked.pop(next(iter(self.relays_checked)))

    def relay_key(self):
        """The registration the current request acts for: its account's own, or the installation's."""
        try:
            registration = self.registration
        except HTTPException:
            return None  # an account that has not approved this Terminal uses nothing through it
        return getattr(registration, 'agent_id', None) or None

    def relay_rows_now(self):
        """The relayed rows of the account the current request acts for (RelayDiscovery)."""
        key = self.relay_key()
        return list(self.relay_rows.get(key) or ()) if key else []

    async def keep_relays(self, entries, token):
        """From the MAS Manager links Plaza trusts for this account (manager_links): the components other computers'
        Retis MAS Managers share through Plaza (each link's `mas_manager` section), used through Pipeline under Plaza's
        grant for this account; and for a computer this device
        paired with, what it shares with this device, through the same link with the device's signature (its role
        decides). A component this Terminal reaches directly always wins; its relay rows stay behind it as the route a
        call takes when the direct one does not answer (phemacast.network.client)."""
        from phemacast.network import relay
        from prompits.core.peer_transport import ScopedPeerTransport, pipeline_route
        key = self.relay_key()
        if not key:
            return
        registration = self.registration
        account = self.account_of(token) if token else None
        rows, links = [], {}
        for entry in entries:
            link = relay.link_card(entry)
            if not link or not link['agent'] or not pipeline_route(entry):
                continue
            def opener(operation, body, timeout, entry=entry, **options):
                return ScopedPeerTransport(self.plaza, registration, self.client).pipeline_stream(
                    entry, [operation], 'POST', relay.RELAY_PATH, json_body=body, token=token, timeout=timeout, **options)
            # Another account's computer: what it shares is used, but the Phemas its components ship never count as
            # this account's own (native_trust), as they would for a program this account runs itself.
            own = bool(account and entry.get('_plazaOwner') and str(entry['_plazaOwner']) == str(account))
            links[link['manager']] = (link, opener)
            rows.extend({**row, **({} if own else {'foreign': True})} for row in relay.component_rows(link, opener))
        rows.extend(await self._paired_through_relays(links))
        self.relay_rows[key] = rows
        while len(self.relay_rows) > 32:
            self.relay_rows.pop(next(iter(self.relay_rows)))

    async def _paired_through_relays(self, links):
        pairings = getattr(self, 'pairings', None)
        if pairings is None or not links:
            return []
        from phemacast.network import paired, relay
        rows = []
        for computer in list(pairings.state()['computers'].values()):
            found = links.get(computer.get('id'))
            online = pairings.online.get(computer.get('id'))
            if not found or computer.get('state') != 'approved' or online is None:
                continue  # not paired, no link on Plaza, or not asked yet
            link, opener = found
            # The device's signature, as on the LAN (its device key where it has one); the address is never used.
            signer = pairings.signer(computer)
            reads = sorted({name for item in link['components'] for name in item.get('reads') or ()})
            session = relay.RelaySession(opener, reads, signer=signer, base=relay.base_url(link['agent']))
            if online:
                # On this network now: what it shares here (Pairings.rows), also through Plaza, behind the LAN rows, for
                # when a call on this network fails (Alvin, 2026-12-02: "retry through Plaza when the LAN call fails").
                # Nothing is asked of Plaza until then.
                for row in pairings.rows():
                    if row.get('paired') == computer['id']:
                        path = urlsplit(row['url']).path  # the door's path: /manager or /components/<component>
                        rows.append({**row, 'url': session.base + path, 'session': session, 'relay': link['agent'],
                                     'location': link['location'] or row.get('location', '')})
                continue
            cached = self.relay_shared.get(computer['id'])
            if cached and time.monotonic() - cached[0] < 60:
                shared = cached[1]
            else:
                try:
                    shared = await session.send('GET', '/shared', timeout=15)
                except Exception:  # not reachable through Plaza either: its rows stay away until the next listing
                    continue
                self.relay_shared[computer['id']] = (time.monotonic(), shared)
            for row in paired.shared_rows(computer, session, shared):
                rows.append({**row, 'relay': link['agent'], 'location': link['location']})
        return rows

    async def agent(self, id, token='', *, pulse=None, keys=(), practices=False):
        """One agent by its exact id, with Plaza's decision for this account and only what the caller reads: the record
        of `pulse`, the meta sections in `keys`, its practices. A program on this computer comes from discovery. An id
        Plaza does not know may be a consultant's own logical id (`data_terminal.id`), looked for among the agents
        this account trusts."""
        if not isinstance(id, str) or not id:
            raise HTTPException(404, 'Agent is not available in Plaza.')
        if id.startswith(LOCAL):
            result = next((entry for entry in await self.local_entries(token) if entry['id'] == id), None)
            if not result:
                raise HTTPException(404, 'Agent is not available in Plaza.')
            return result
        also = ('practices',) if practices else ()
        try:
            found = await self.directory(token, id=id, keys=keys, also=also, local=False)
        except HTTPException as error:
            if error.status_code != 422:
                raise
            found = []  # not an id Plaza could hold
        result = next((entry for entry in found if entry['id'] == id), None)
        if result is None:
            # Only the trusted agents whose card carries a `data_terminal` section: a trusted search stops at 50 by name.
            named = await self.directory(token, trusted=True, has='data_terminal', view='meta', key='data_terminal', local=False)
            logical = next((entry['id'] for entry in named if (entry['meta'].get('data_terminal') or {}).get('id') == id), None)
            if logical:
                found = await self.directory(token, id=logical, keys=('data_terminal', *keys), also=also, local=False)
                result = next((entry for entry in found if entry['id'] == logical), None)
        if not result:
            raise HTTPException(404, 'Agent is not available in Plaza.')
        if pulse:
            merge([result], await self.directory(token, id=result['id'], view='pulse', pulse=pulse, local=False))
        return result

    async def published_pulse(self, agent, name, token=''):
        """The record of one pulse this exact agent publishes, schemas included: from its own entry when that carries it
        whole (a program on this computer, or a pulse view of it), else Plaza's pulse view of that agent alone."""
        views = agent.get('_views')
        listed = next((record for record in (agent.get('meta') or {}).get('supported_pulses') or []
                       if isinstance(record, dict) and name in {record.get('pulse_name'), record.get('name'), record.get('pulse_id')}), None)
        if agent.get('localId') or views is None or 'pulse:' + name in views:
            return listed
        found = await self.directory(token, id=agent['id'], view='pulse', pulse=name, local=False)
        row = next((entry for entry in found if entry['id'] == agent['id']
                    and entry['address'] == str(agent.get('address') or '').rstrip('/')), None)
        return next(iter(row['meta'].get('supported_pulses') or []), None) if row else None

    async def listed_pulse(self, agent, name, token=''):
        """A pulse's listing (name, cost and the like) as an entry carries it, else as Plaza publishes it now."""
        listed = next((record for record in (agent.get('meta') or {}).get('supported_pulses') or []
                       if isinstance(record, dict) and (record.get('pulse_name') or record.get('name')) == name), None)
        if listed is not None or agent.get('localId') or agent.get('_views') is None:
            return listed
        return await self.published_pulse(agent, name, token)

    async def route(self, agent, token=''):
        """The Pipeline endpoint to call an agent through (one that takes no inbound connections), or None to call it
        directly: from its entry when that carries its endpoints, else Plaza's endpoints view of that agent alone."""
        from prompits.core.peer_transport import pipeline_route
        views = agent.get('_views')
        if agent.get('localId') or views is None or 'endpoints' in views:
            return pipeline_route(agent)
        found = await self.directory(token, id=agent['id'], view='endpoints', local=False)
        row = next((entry for entry in found if entry['id'] == agent['id']), None)
        return pipeline_route(row) if row else None


    async def call_headers(self, agent, token, method, path, body=None, query=None, *, operation='', compile_onward=True):
        """Ordinary account and agent credentials travel only to Plaza."""
        from prompits.core.call_grants import binding, CURRENT
        await self.require_trusted(agent, token)
        query_string=str(httpx.QueryParams(query or {}))
        delegates=[]
        # Legacy source/analysis delegation. Application execution authority
        # belongs to publisher operation contracts and the generic broker.
        allowed={'data_fetch','historical_prices','llm_chat',
                 'resolve_symbols','resolve','symbol_convert','channel_content','articles_comment'}
        parent=CURRENT.get()
        # The operation's own record, as this exact publisher publishes it now (Plaza's pulse view of it alone).
        record=await self.published_pulse(agent,operation,token) if operation and not parent and token and compile_onward else None
        declaration=((record or {}).get('extensions') or {}).get('prompits:call_dependency_compiler')
        if not parent and token and compile_onward and declaration:
            from prompits.core.declared_dependencies import compile_dependencies
            content=(body or {}).get('content',{})
            publisher={**agent,'meta':{**(agent.get('meta') or {}),'supported_pulses':[record]}}
            try:
                delegates=await compile_dependencies(self,publisher,operation,content.get('params',{}),
                    token=token,user_id=self.account_of(token))
            except PermissionError as exc:
                raise HTTPException(403,'Publisher dependencies do not match this account and request.') from exc
            named=sorted({dependency['agentId'] for dependency in delegates})
            peers={p['id']:p for p in await self.directory(token,id=named)} if named else {}
            for dependency in delegates:
                peer=peers.get(dependency['agentId'])
                if peer is None:raise HTTPException(403,'Declared dependency is unavailable.')
                await self.require_trusted(peer, token)
        elif not parent and token and compile_onward and self.account_of(token):
            # Transitive calls are limited to the signed-in owner's agents (owner narrows the search to them), and
            # only those Plaza trusts for this account. A selected third-party source gets this one call, not general
            # authority to forward its inputs to other recipients. Plaza checks the owner again at issuance.
            for candidate in await self.directory(token,owner=self.account_of(token),view='pulses',also=('trust',),local=False):
                if candidate.get('_plazaTrusted') is not True:
                    continue
                for pulse in candidate['meta'].get('supported_pulses',[]):
                    name=pulse.get('pulse_name') or pulse.get('name')
                    if name in allowed:
                        delegates.append({'agentId':candidate['id'],'operation':name})
        grant_headers={
            # The parent grant authorizes this dependency in the JSON body.
            # It is not a reusable Plaza login or an audience grant for Plaza.
            'Authorization':'Bearer '+((self.registration._token or '') if parent else (token or self.registration._token or '')),
            'X-Agent-Token':self.registration._token or ''}
        grant_body={
            'audience':agent['id'],'binding':binding(method,path,body,query_string),'operation':operation or path,
            'delegates':delegates[:128],**({'parent':parent['token']} if parent else {})}
        response=await self.client.post(self.plaza+'/api/call-grants',headers=grant_headers,json=grant_body,timeout=10)
        if response.status_code == 401 and callable(getattr(self.registration, 'register_once', None)):
            # Scope issuance has not executed the provider operation. Repair a
            # revoked/renewed caller token once, preserving its durable identity.
            previous_id = self.registration.agent_id
            result = await self.registration.register_once()
            if result == 'success':
                if self.registration.agent_id != previous_id:
                    raise HTTPException(409, 'Caller identity changed. Refresh before retrying.')
                grant_headers['X-Agent-Token'] = self.registration._token or ''
                if parent or not token:
                    grant_headers['Authorization'] = 'Bearer ' + (self.registration._token or '')
                response=await self.client.post(self.plaza+'/api/call-grants',headers=grant_headers,json=grant_body,timeout=10)
        response.raise_for_status()
        scoped=response.json().get('token','')
        if not scoped.startswith('pc-call-'):raise HTTPException(403,'Scoped remote authorization is unavailable.')
        return {'Authorization':'Bearer '+scoped,'Cache-Control':'no-store'}

    async def agent_request(self, agent, token, method, path, *, json=None, params=None, timeout=30):
        headers=await self.call_headers(agent,token,method,path,json,params)
        return await self.client.request(method,agent['address']+path,headers=headers,
            **({'json':json} if json is not None else {}),params=params,timeout=timeout,follow_redirects=False)

    async def pulse(self, agent, name, parameters, token='', *, practice='get_pulse_data', billing=None, compile_onward=True):
        return await self._pulse(agent, name, parameters, token, practice=practice, billing=billing,
                                 compile_onward=compile_onward)

    async def _pulse(self, agent, name, parameters, token='', *, practice='get_pulse_data', billing=None, compile_onward=True):
        await self.require_trusted(agent, token)
        if agent.get('localId'):
            if practice != 'get_pulse_data' or billing:raise HTTPException(403, 'Plaza payment cannot be delegated to a local resource.')
            return await self.local_call(agent, name, parameters, token)
        # 'strategy_consultation' is the Strategy Consultant's consultation pulse (strategy_consultant.contracts).
        # 'llm_chat' is an LLM agent's model call: it may read and search pages before it answers, and the
        # viewer's own-key calls already wait up to 120 s (phemacast.core.own_key.LLM_TIMEOUT).
        execution_timeouts = {'strategy_consultation': 250, 'historical_prices': 90, 'llm_chat': 120}
        timeout = execution_timeouts.get(name, 40) if practice == 'get_pulse_data' else 40
        from prompits.core.peer_transport import ScopedPeerTransport
        if await self.route(agent, token):
            # An agent that takes no inbound connections (someone's own agent on another computer) is reached through
            # its Pipeline node, with Plaza's connection grant for this account; the site's gateway has no route to it.
            return await ScopedPeerTransport(self.plaza, self.registration, self.client).pipeline_pulse(
                agent, name, parameters, token, timeout=timeout, practice=practice, billing=billing)
        path='/use_practice/'+practice
        payload={
            'sender':self.registration.agent_id,'receiver':agent['id'],
            'content':{'pulse_name':name,'params':parameters},'msg_type':'get_pulse_data',
            'caller_agent_name':self.registration.agent_name,
            'caller_agent_address':{'pit_id':self.registration.agent_id,'plazas':[]},
            'caller_agent_url':self.registration.public_url,'caller_protocol_version':'1.0',
            'billing':billing}
        headers=await self.call_headers(agent,token,'POST',path,payload,operation=name,compile_onward=compile_onward)
        scoped=headers['Authorization'].removeprefix('Bearer ')
        payload.update(caller_plaza_token=scoped,caller_user_token=scoped if token else None)
        async with self.limit:
            response=await self.client.post(agent['address']+path,headers=headers,json=payload,timeout=timeout,follow_redirects=False)
            response.raise_for_status()
            return unwrap(response.json())

    async def execute(self, agent, name, parameters, user, store, *, _symbols_prepared=False):
        # Remote delegation needs the verified account identity.
        self.remember_account(user['token'],user['id'])
        if agent.get('localId'):
            # A program on this computer: free, no quote and no Plaza payment.
            result = await self.local_call(agent, name, parameters, user['token'])
            return {**result, '_billing': {'points': 0, 'state': 'free'}} if isinstance(result, dict) else {'result': result}
        from .billing import execute, budget_ceiling
        from .window_sessions import preferences as window_preferences
        preferences = window_preferences(store,user)
        # A published zero-cost operation goes straight to the agent, with no quote first and outside the account's
        # payment queue: it carries no payment scope, so no points can move. An agent that prices this one request
        # (e.g. by strategy) refuses it with 402 before any work (prompits BaseAgent), and the read then pays through
        # Plaza below, quote first. Trust and the call's own scoped grant are checked as for every call. (Walk of
        # 2026-12-10: a quote's own call grant was half of the account's calls in the minute Wealth adviser opened.)
        try:
            listed = await self.listed_pulse(agent, name, user['token'])
        except httpx.HTTPError:
            listed = None  # Plaza could not say now: the priced path asks for its quote
        if isinstance(listed, dict) and type(listed.get('cost')) is int and listed['cost'] == 0:
            try:
                result = await self.pulse(agent, name, parameters, user['token'])
            except httpx.HTTPStatusError as error:
                if error.response.status_code != 402 or not error.request.url.path.endswith('/use_practice/get_pulse_data'):
                    raise
            else:
                return {**result, '_billing': {'points': 0, 'state': 'free'}} if isinstance(result, dict) else {'result': result}
        lock=self.payment_locks.setdefault(user['id'],asyncio.Lock())
        async with lock:
            # The Phema's per-call grant applies in execute; a daily limit applies only when turned on.
            return await execute(self, store, user, agent, name, parameters, budget_ceiling(preferences))

    async def resolve_reference(self, reference, inputs, user, store):
        from .content_references import resolve_reference
        try:
            return await resolve_reference(self, store, user, reference, inputs)
        except httpx.HTTPStatusError as error:
            # A 429 the site gateway gave itself names the site, so the panel does not say the source is busy (walk of
            # 2026-12-10: the account's 600 a minute read as "The source is busy" while the source had one request).
            from .public_transport import site_refusal
            busy = site_refusal(error.response)
            if busy:
                raise SiteBusy(busy) from None
            raise


    async def consultants(self, token=''):
        agents = await self.data_terminal_agents(token, 'app-consultant')
        # Do not keep an empty startup directory cached after consultants have
        # registered. Revalidate once; preserve account scope and origin checks.
        if not agents:
            agents = await self.data_terminal_agents(token, 'app-consultant')
        return agents

    async def data_terminal_agents(self, token, *kinds):
        """The agents of these kinds this account trusts now (App Consultants, Terminals): one trusted search of each
        agent's `data_terminal` section, of only the agents that carry one (a trusted search stops at 50 by name), then
        by id Plaza's decision and the feature name a consultant shows."""
        listed = await self.directory(token, True, trusted=True, has='data_terminal', view='meta', key='data_terminal', local=False)
        ids = [entry['id'] for entry in listed if (entry['meta'].get('data_terminal') or {}).get('kind') in kinds]
        if not ids:
            return []
        rows = await self.trusted_agents(token, id=ids, keys=('data_terminal', 'phemar_feature_descriptor'), local=False)
        return [row for row in rows if (row['meta'].get('data_terminal') or {}).get('kind') in kinds]

    async def pulse_catalog(self, agent, token='', *, pulse=None):
        return await self.catalog(token, agent_id=agent['id'], pulse=pulse)

    async def catalog(self, token='', *, agent_id=None, pulse=None, query='', ids=()):
        """The pulses a window asks for, never every agent's (AGENTS.md, Plaza directory search).

        - `agent_id`: that agent's pulses, from Plaza's pulses view of it (with `pulse`, that pulse's whole record).
        - `ids`: whole pulse records by their catalog ids (`<agent id>:<pulse name>`), at most 50: one pulse-view
          search per pulse name, of the agents named with it.
        - `query`: what a picker searches as the person types. Its longest word names two narrowed searches of at most
          50 agents each (agents whose name holds it, and pulses that hold it), answered as summaries; every word must
          then appear in the pulse or its publisher. The picker reads the chosen pulse by its id.
        With none of them nothing is read and the catalog is empty."""
        if agent_id is not None:
            if str(agent_id).startswith(LOCAL):
                agents = [entry for entry in await self.local_entries(token) if entry['id'] == agent_id]
            else:
                agents = await self.directory(token, True, id=agent_id, view='pulse' if pulse else 'pulses', pulse=pulse, local=False)
            publishers, pulses = catalog_listing(agents, only=agent_id)
            return {'publishers': publishers, 'pulses': pulses, 'warnings': []}
        if ids:
            return await self.pulse_records_by_id(token, ids)
        terms = str(query or '').lower().split()
        if not terms:
            return {'publishers': [], 'pulses': [], 'warnings': [], 'searchRequired': True}
        word = max(terms, key=len)[:128]
        named, offering = await asyncio.gather(self.directory(token, view='pulses', q=word),
                                               self.directory(token, view='pulses', pulse_q=word))
        from prompits.core.directory_search import pulse_text_matches
        agents = {entry['id']: entry for entry in offering}
        for entry in named:
            agents[entry['id']] = entry
        named_ids = {entry['id'] for entry in named}

        def keep(agent, record):
            # Agents found by name list every pulse; agents found by a pulse list the pulses that hold the word.
            if agent['id'] not in named_ids and not pulse_text_matches(record, word):
                return False
            text = ' '.join(str(value or '') for value in (record.get('pulse_name'), record.get('name'), record.get('title'),
                            record.get('description'), record.get('category'), agent.get('name'), agent['id'])).lower()
            return all(term in text for term in terms)

        publishers, pulses = catalog_listing(agents.values(), summary=True, keep=keep)
        offered = {row['publisherId'] for row in pulses}
        truncated = any(len([entry for entry in found if not entry.get('local')]) >= SEARCH_LIMIT for found in (named, offering))
        return {'publishers': [row for row in publishers if row['id'] in offered], 'pulses': pulses, 'warnings': [],
                'truncated': truncated}

    async def pulse_records_by_id(self, token, ids):
        """Whole pulse records by catalog id (`<agent id>:<pulse name>`): one pulse-view search per pulse name."""
        wanted = {}
        for item in list(dict.fromkeys(str(item) for item in ids if item))[:SEARCH_LIMIT]:
            agent_id, _, name = item.partition(':')
            if agent_id and name and AGENT_ID.fullmatch(agent_id):
                wanted.setdefault(name, []).append(agent_id)
        names = list(wanted)
        local = await self.local_entries(token) if any(
            agent.startswith(LOCAL) for agents in wanted.values() for agent in agents) else []
        found = await asyncio.gather(*(self.directory(token, True, id=[agent for agent in wanted[name] if not agent.startswith(LOCAL)],
                                                      view='pulse', pulse=name, local=False)
                                       if any(not agent.startswith(LOCAL) for agent in wanted[name]) else asyncio.sleep(0, [])
                                       for name in names))
        publishers, pulses, seen = [], [], set()
        for name, agents in zip(names, found):
            agents = [*agents, *(entry for entry in local if entry['id'] in wanted[name])]
            rows, records = catalog_listing(agents, keep=lambda agent, record, name=name: (record.get('pulse_name') or record.get('name')) == name)
            for row in rows:
                if row['id'] not in seen:
                    seen.add(row['id'])
                    publishers.append(row)
            pulses.extend(row for row in records if row['publisherId'] in wanted[name])
        return {'publishers': publishers, 'pulses': pulses, 'warnings': []}


    async def schema_query(self, request, token=''):
        result = {'records': []}
        if not self.local_only:
            try:
                response = await self.client.post(self.plaza+'/api/schema-query', headers={'Authorization':'Bearer '+token} if token else {},json=request,timeout=8)
                response.raise_for_status(); result = response.json()
            except httpx.HTTPError:
                if not self.local_clients:raise
        if self.local_clients:
            index = {(r['ref']['id'], r['ref']['version']): r for r in result.get('records', [])}
            for agent in await self.local_entries(token):
                try:
                    extra = await self.local_call(agent, 'schema_query', request, token)
                except (HTTPException, httpx.HTTPError):continue
                for row in extra.get('records', []):
                    key = (row['ref']['id'], row['ref']['version'])
                    if key in index and index[key]['ref'] != row['ref']:
                        raise HTTPException(409, 'Local publishers disagree on this model version; choose an explicit model revision.')
                    index[key] = row
            result = {**result, 'records': list(index.values())}
        return result
