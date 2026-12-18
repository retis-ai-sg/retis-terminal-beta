"""Authenticated Plaza trust decisions, bound to current peer identity and origin.

Directory/card declarations are descriptive. Plaza's authenticated owner decision
authorizes a remote connection; no local or per-agent allowlist is required.
"""
import asyncio
import copy
import hashlib
import json
import time
from urllib.parse import urlsplit

import httpx
from fastapi import HTTPException

from . import directory_search
from .approved_access import BASIS, TRUSTED_ACCOUNT


def from_search(payload):
    """A /api/directory/search answer in the trust view, in the listing shape directory_entries reads.

    A row carries no card beyond its address and name: the trust view has nothing else, by design."""
    rows = [{'agent_id': row.get('agent_id'), 'card': {'address': row.get('address'), 'name': row.get('name')},
             'availability': row.get('availability'),
             **{key: row.get(key) for key in directory_search.TRUST_FIELDS}}
            for row in payload.get('agents') or [] if isinstance(row, dict)]
    evaluated = payload.get('trust_evaluated') is True
    return {'trust_evaluated': evaluated, 'plazas': [{'online': True, 'trust_evaluated': evaluated, 'agents': rows}]}


def directory_entries(payload):
    if 'agents' in payload and 'plazas' not in payload:
        payload = from_search(payload)
    entries = []
    for plaza in payload.get('plazas', []):
        if plaza.get('online') is not True:
            continue
        for record in plaza.get('agents', []):
            card = record.get('card') or {}
            address = str(card.get('address') or '').rstrip('/')
            try:
                url = urlsplit(address)
                valid = (url.scheme in ('http', 'https') and url.hostname and url.port != 0
                         and not any((url.username, url.password, url.path, url.query, url.fragment))
                         and not any(c.isspace() for c in address) and '\\' not in address)
            except ValueError:
                valid = False
            identity = record.get('agent_id')
            if not valid or not isinstance(identity, str) or not identity:
                continue
            # Plaza resets these top-level fields after evaluating this viewer.
            # Never read trust from the publisher's card/meta or a bare boolean.
            decision = record.get('connection_decision') or {}
            accepted = (decision.get('schema') == 'plaza-connection-decision/1'
                        and decision.get('accepted') is True
                        and decision.get('agent') == identity and decision.get('origin') == address
                        and isinstance(decision.get('viewer'), str) and bool(decision['viewer']))
            owned = accepted and decision.get('basis') == 'registered_owner' and decision.get('owner') == decision['viewer']
            # Plaza-owner approval of the viewer's agent: practices only, never UI or configuration.
            approved = (accepted and decision.get('basis') == BASIS
                        and bool(decision.get('owner')) and decision.get('owner') != decision['viewer'])
            # Another account the viewer chose to trust on Plaza's Agent trust page.
            # Plaza names the verified registrant; card owner fields never count.
            account = (accepted and decision.get('basis') == TRUSTED_ACCOUNT
                       and bool(decision.get('owner')) and decision.get('owner') != decision['viewer'])
            # Plaza could not look up this viewer's trust: no decision either way, not a 'no'.
            evaluated = (payload.get('trust_evaluated') is True
                         and plaza.get('trust_evaluated') is True
                         and record.get('trust_evaluated') is True)
            trusted = (evaluated
                       and (record.get('trust_source') == 'registered_owner' and owned
                            or record.get('trust_source') == BASIS and approved
                            or record.get('trust_source') == TRUSTED_ACCOUNT and account)
                       and record.get('trust_level') in ('trusted', 'approved'))
            scope = 'owner' if owned else 'account' if account else 'practice'
            entries.append({'id': identity, 'name': card.get('name'), 'address': address,
                            'card': card, 'meta': card.get('meta') or {},
                            'availability': record.get('availability'),
                            '_plazaViewer': decision.get('viewer'),
                            '_plazaOwner': decision.get('owner') or None,
                            '_plazaOwnerName': (decision.get('ownerName') or None) if decision.get('owner') else None,
                            '_plazaTrusted': trusted,
                            '_plazaEvaluated': evaluated,
                            '_plazaScope': scope if trusted else None})
    return entries


def decision(row):
    # Copying a whole directory row on every check costs more than the check: one card can be megabytes.
    # The owner stays: a Phema stamped by an agent is accepted only when Plaza names that agent's owner.
    # Whether Plaza evaluated this viewer's trust at all tells a 'not trusted' from a 'could not tell'.
    return {key: row.get(key) for key in ('id', 'address', '_plazaViewer', '_plazaTrusted', '_plazaEvaluated', '_plazaScope', '_plazaOwner')}


class PlazaDirectoryTrust:
    def __init__(self, plaza, client, *, ttl=0, narrowed=False):
        self.plaza, self.client = plaza.rstrip('/'), client
        # Optional: reuse each account's answer for `ttl` seconds and share requests
        # made at the same time. Plaza stays the authority; a revoked trust takes
        # effect within `ttl`. Without it, every check asks Plaza.
        self.ttl, self.cached, self.pending = ttl, {}, {}
        # Narrowed: every answer is one search for one agent, never Plaza's whole listing (AGENTS.md, Plaza directory
        # search). Without it a cached caller still shares one whole compact listing across agents: migration debt
        # kept only for the Terminal, which moves when Alvin approves that change.
        self.narrowed = narrowed

    async def entries(self, token, *, agent_id=None):
        listed = await self.answer(token, agent_id=agent_id)
        return copy.deepcopy(listed) if self.ttl else listed

    async def trusted_entries(self, token):
        """The agents Plaza trusts for this account: one narrowed search in the trust view, at most 50 agents."""
        self.check(token)
        return await self.fetch(token, trusted=True)

    async def decisions(self, token, agent_ids=None):
        """Plaza's current decision for each listed agent, or each named one, without copying any agent's card."""
        if agent_ids is None:
            return [decision(row) for row in await self.answer(token)]
        # The named agents in one trust-view search of at most 50 ids each, never the directory; one id reuses the
        # shared per-agent answer when `ttl` keeps one.
        wanted = sorted({str(item) for item in agent_ids if item})
        if len(wanted) == 1:
            return [decision(row) for row in await self.answer(token, agent_id=wanted[0])]
        self.check(token)
        rows = []
        for start in range(0, len(wanted), directory_search.LIMIT):
            chunk = wanted[start:start + directory_search.LIMIT]
            rows.extend(row for row in await self.several(token, chunk) if row['id'] in chunk)
        return [decision(row) for row in rows]

    async def several(self, token, ids):
        """One trust-view search for these agents. With `ttl`, shared per account and set of agents, as one agent's is.

        A panel whose Phema calls three agents asked Plaza for the same three at every read (walk of 2026-12-10: 74 of
        the account's 600 calls a minute while a role workspace opened)."""
        if not self.ttl:
            return await self.fetch(token, ids=ids)
        return await self.shared((hashlib.sha256(token.encode()).hexdigest(), tuple(ids)),
                                 lambda: self.fetch(token, ids=ids))

    @staticmethod
    def check(token):
        if not token or token.startswith('pc-call-'):
            raise HTTPException(403, 'Current Plaza account trust is required for this connection.')

    async def answer(self, token, *, agent_id=None):
        # With `ttl`, the answer is shared by every check for this account (and agent); callers only read it.
        self.check(token)
        if self.narrowed and not agent_id:
            raise HTTPException(403, 'An exact registered agent identity is required.')
        if not self.ttl:
            return await self.fetch(token, agent_id)
        return await self.shared((hashlib.sha256(token.encode()).hexdigest(), agent_id), lambda: self.fetch(token, agent_id))

    async def shared(self, key, ask):
        """With `ttl`: one answer per key, reused for `ttl` seconds and shared by every check made while it is on its way."""
        hit = self.cached.get(key)
        if hit and hit[0] > time.monotonic():
            return hit[1]
        loop = asyncio.get_running_loop()
        task = self.pending.get((key, id(loop)))
        if task is None:
            task = self.pending[(key, id(loop))] = loop.create_task(ask())
            task.add_done_callback(lambda done, key=key, loop=loop: self.settle(key, loop, done))
        return await asyncio.shield(task)

    def settle(self, key, loop, task):
        self.pending.pop((key, id(loop)), None)
        if task.cancelled() or task.exception():
            return  # failures are never reused
        now = time.monotonic()
        if len(self.cached) >= 256:
            self.cached = {k: v for k, v in self.cached.items() if v[0] > now}
        self.cached[key] = (now + self.ttl, task.result())

    async def fetch(self, token, agent_id=None, *, trusted=False, ids=()):
        headers = {'Authorization': 'Bearer ' + token}
        timeout = httpx.Timeout(20, connect=5)
        ids = [agent_id] if agent_id else list(ids)
        if ids or trusted:
            # One narrowed search in the trust view: identity, address and Plaza's decision for this viewer, nothing
            # else (AGENTS.md, Plaza directory search).
            params = directory_search.params(ids=ids, trusted=trusted, view='trust')
            response = await self.client.get(self.plaza + directory_search.PATH, headers=headers, params=params,
                                             timeout=timeout, follow_redirects=False)
            if response.status_code != 404 or trusted:
                response.raise_for_status()
                return directory_entries(response.json())
            # A Plaza from before the search: its compact listing, which reads the same for this agent.
        # Migration debt (AGENTS.md, Plaza directory search): the whole compact listing, read only by a caller that
        # is not narrowed yet (the Terminal) or from a Plaza that has no search.
        response = await self.client.get(self.plaza + '/api/plazas_status', headers=headers,
                                         params={'compact': 'true'}, timeout=timeout, follow_redirects=False)
        response.raise_for_status()
        listed = directory_entries(response.json())
        return [row for row in listed if row['id'] in ids] if ids else listed

    async def owner(self, token, record):
        """Plaza's current answer for a content owner record: genuine, and whether this account trusts its owner.

        Reused for `ttl` seconds per account and record, like the directory, and shared by the checks made while it is
        on its way (walk of 2026-12-10: a role workspace's panels opening together asked 76 times in a minute); failures
        are never reused. The key is the whole record, never its signature alone: a record changed under a genuine
        signature is asked about on its own, and Plaza says it is not genuine.
        """
        self.check(token)
        if not self.ttl:
            return await self.verify_owner(token, record)
        whole = hashlib.sha256(json.dumps(record, sort_keys=True, separators=(',', ':'), default=str).encode()).hexdigest()
        key = ('owner', hashlib.sha256(token.encode()).hexdigest(), whole)
        return dict(await self.shared(key, lambda: self.verify_owner(token, record)))

    async def verify_owner(self, token, record):
        response = await self.client.post(self.plaza + '/api/owner-records/verify', headers={'Authorization': 'Bearer ' + token},
                                          json={'record': record}, timeout=httpx.Timeout(20, connect=5), follow_redirects=False)
        response.raise_for_status()
        return dict(response.json())

    async def require(self, agent, token):
        identity, address = agent.get('id'), agent.get('address')
        if not identity or not address:
            raise HTTPException(403, 'An exact registered agent identity and address are required.')
        # A narrowed caller asks about this agent alone. A cached caller that is not narrowed yet (the Terminal) still
        # shares one whole compact listing across agents: migration debt.
        listed = await (self.answer(token) if self.ttl and not self.narrowed else self.answer(token, agent_id=identity))
        rows = [row for row in listed if row['id'] == identity]
        if len(rows) != 1 or rows[0]['address'] != address:
            raise HTTPException(403, 'The agent registration changed or is unavailable in Plaza.')
        if rows[0]['_plazaTrusted'] is not True:
            raise HTTPException(403, 'Plaza could not verify an accepted connection to this agent for this account.')
        return decision(rows[0])
