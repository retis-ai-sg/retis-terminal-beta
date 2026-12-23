"""Which place answers when a service a person uses runs in more than one, and which one next when it fails.

Alvin, 2026-12-02: "make it retry through Plaza when the LAN call fails, and use the same services if two location has
the same one. for example, an llmpulser and model selected, first try local llmpulser, then pipelined, then own keyed,
then plaza provided. if two paired computer has the same model, use the one first connected", and "it's the same for any
local service including rss and yfinance".

Places are what the Terminal already knows of each agent; a service is the same when they publish the same thing. Nothing
here knows a vendor, a model or a source:
- a data source (yfinance, RSS, ...): the same `data_source.source_id`, the operation, and for a model request the exact
  model version (local_sources.serves);
- an LLM (`llm_chat`): the same model id, and the same provider when both name one. A program's models are what its
  `llm_models` lists; an agent's are what its card publishes (`llm_providers`).

The places, in order (PLACE):
1. this device: a program running on it;
2. other computers: a program a paired computer shares with this device, or one a computer's Retis MAS Manager shares
   through Plaza. The computer this device paired with first goes first, then the others in Plaza's order. The same
   program on a paired computer is reached on this network first, and through Plaza when that fails
   (phemacast.network.client);
3. the person's own key, straight to the vendor. For a data source the person's setting for that source still decides
   between its key and the source's agent (source_keys.route), as before;
4. the site's agent on Plaza, paid as before.

The agent a request names is asked first: a person's or a processor's choice is kept while it works (Alvin, 2026-11-10:
"Always the named source"). Only a layout's data panel left on automatic is asked in place order from the start. When
one place fails the next is asked; when every place fails, the first one's error is the answer.
"""
from __future__ import annotations

import asyncio
import logging
import time

import httpx
from fastapi import HTTPException

LOG = logging.getLogger(__name__)
THIS_DEVICE, OTHER_COMPUTER, OWN_KEY, PLAZA = range(4)
LLM_CHAT, LLM_MODELS = 'llm_chat', 'llm_models'
# At most this many other places are asked for one request.
MAX_PLACES = 8
# A program's model list is read again after this long.
MODELS_SECONDS = 60
MODELS_TIMEOUT = 10


def route(entry, connection, **extra):
    """One way to answer: `entry` (a directory row) by `connection`: 'local' (a program on this device or another
    computer), 'own' (the person's own key), 'source' (the agent on Plaza), or 'failed' (`error` says why)."""
    return {'entry': entry, 'connection': connection, **extra}


def place(item):
    entry, connection = item['entry'], item['connection']
    if connection == 'own':
        return OWN_KEY
    if entry.get('localId'):
        return OTHER_COMPUTER if entry.get('paired') or entry.get('relay') else THIS_DEVICE
    return PLAZA


def paired_since(network):
    """{computer id: when this device paired with it}, from this Terminal's own pairing records."""
    pairings = getattr(network, 'pairings', None)
    try:
        computers = pairings.state().get('computers') or {} if pairings is not None else {}
    except Exception:  # no records to read: Plaza's order stands
        return {}
    return {key: value['asked'] for key, value in computers.items()
            if isinstance(value, dict) and value.get('state') == 'approved' and isinstance(value.get('asked'), (int, float))}


def in_order(network, routes):
    """`routes` by place; another computer's by when this device paired with it (one it never paired with after
    those), each place otherwise in the order given."""
    since = paired_since(network)

    def key(pair):
        index, item = pair
        first = since.get(item['entry'].get('paired') or item['entry'].get('manager'))
        return place(item), first is None, first or 0, index
    return [item for _, item in sorted(enumerate(routes), key=key)]


def same(a, b):
    return a['entry'].get('id') == b['entry'].get('id') and a['connection'] == b['connection']


def published(entry):
    return {p.get('pulse_name') or p.get('name') for p in (entry.get('meta') or {}).get('supported_pulses') or [] if isinstance(p, dict)}


def named_route(store, user, agent, pulse):
    """How the agent a request names answers it: a program here, the person's own key, or the agent on Plaza."""
    from .source_keys import route as own_key
    if agent.get('localId'):
        return route(agent, 'local')
    try:
        own = own_key(store, user, agent) if pulse == 'data_fetch' else None
    except HTTPException as error:  # e.g. a source that needs the person's key, and none is saved
        return route(agent, 'failed', error=error)
    return route(agent, 'own', own=own) if own else route(agent, 'source')


async def source_routes(network, store, user, agent, pulse, parameters, *, named=True):
    """Every place to ask for one data source request, in order. `named`: the agent the request names first;
    otherwise (a data panel left on automatic) place order from the start, that agent first within its place."""
    from .local_sources import serves, serves_model
    from .source_keys import route as own_key, source_of
    first = named_route(store, user, agent, pulse)
    source = source_of(agent).get('source_id')
    directory = getattr(network, 'directory', None)
    if not isinstance(source, str) or not source or not isinstance(parameters, dict) or directory is None:
        return [first]
    others, own_found = [], first['connection'] == 'own'
    local = bool(getattr(network, 'local_clients', None))
    # The agents Plaza trusts for this account that offer this pulse, with each one's source, and this computer's
    # programs that offer it. For a data_fetch, also the trusted sources that publish only their definitions, as the
    # source list finds them (network.data_sources, its two narrowed searches): such a source answers nothing itself, but
    # the person's own key reads its vendor, so it is asked only that way (a local copy that holds no key, such as Local
    # Fugle, never reached FugleDataSource on the person's own key; Alvin: "Approve it", 2026-12-14).
    listing = getattr(network, 'data_sources', None)
    if pulse == 'data_fetch' and listing is not None:
        entries = await listing(user['token'])
    else:
        entries = await directory(user['token'], pulse=pulse, trusted=True, view='pulse', keys=('data_source',))
    for entry in entries:
        if entry.get('id') == agent.get('id') or source_of(entry).get('source_id') != source:
            continue
        fetches = serves(entry, pulse, parameters)
        if entry.get('localId'):
            if local and fetches:  # programs are listed only where this Terminal finds them
                others.append(route(entry, 'local'))
            continue
        # A source on Plaza: the person's own key when their setting for this source says so (one key, asked once),
        # else that agent, when it answers this pulse itself. A source that needs a key no one saved is left out, as it
        # is asked nothing without one.
        try:
            own = own_key(store, user, entry) if pulse == 'data_fetch' else None
        except HTTPException:
            continue
        if own and not own_found and serves_model(entry, parameters):
            own_found = True
            others.append(route(entry, 'own', own=own))
        elif not own and fetches:
            others.append(route(entry, 'source'))
    others = in_order(network, others)[:MAX_PLACES]
    if named:
        return [first, *others]
    return in_order(network, [first, *others])


async def program_models(network, user, entry):
    """The models a program on this device or another computer lists now ({model, provider}), read at most once a
    minute; [] when it does not answer."""
    seen = getattr(network, 'program_models', None)
    if seen is None:
        seen = network.program_models = {}
    cached = seen.get(entry['id'])
    if cached and time.monotonic() - cached[0] < MODELS_SECONDS:
        return cached[1]
    try:
        answer = await asyncio.wait_for(network.pulse(entry, LLM_MODELS, {}, user['token']), MODELS_TIMEOUT)
        rows = answer.get('models') if isinstance(answer, dict) else None
        models = [row for row in rows or [] if isinstance(row, dict) and isinstance(row.get('model'), str)][:200]
    except (HTTPException, httpx.HTTPError, asyncio.TimeoutError, ValueError, KeyError):
        models = []
    seen[entry['id']] = (time.monotonic(), models)
    while len(seen) > 64:
        seen.pop(next(iter(seen)))
    return models


def serves_model(model, provider, row_model, row_provider):
    return row_model == model and (not provider or not row_provider or row_provider == provider)


async def llm_others(network, store, user, agent, model, provider=''):
    """The other places that run `model` (from `provider`, when named), in order: programs on this device, then on
    other computers, then the person's own key at an agent publishing that provider, then that agent's site model."""
    from .data_requests import llm_publication
    from .source_keys import own_llm_key_ready
    routes, own_found = [], set()
    directory = getattr(network, 'directory', None)
    # The named agent stays in: its other way to answer (its site model after the own key) is a place too; `answer`
    # skips the way already tried.
    entries = list(await directory(user['token'], pulse=LLM_CHAT, trusted=True, view='pulse',
                                   keys=('llm_providers', 'llm_site'))) if directory else []
    programs = in_order(network, [route(entry, 'local') for entry in entries
                                  if entry.get('localId') and {LLM_CHAT, LLM_MODELS} <= published(entry)])[:MAX_PLACES]
    lists = await asyncio.gather(*(program_models(network, user, item['entry']) for item in programs))
    for item, models in zip(programs, lists):
        if any(serves_model(model, provider, row['model'], str(row.get('provider') or '')) for row in models):
            routes.append(item)
    for entry in entries:
        if entry.get('localId') or LLM_CHAT not in published(entry):
            continue
        llm = llm_publication(entry.get('meta') or {}) or {}
        site = llm.get('site') or {}
        for offered in llm.get('providers') or []:
            if (provider and offered['id'] != provider) or not any(row['id'] == model for row in offered['models']):
                continue
            if offered['id'] not in own_found and own_llm_key_ready(store, user, entry, offered['id']):
                own_found.add(offered['id'])
                routes.append(route(entry, 'own', provider=offered['id']))
            if site.get('provider') == offered['id']:
                routes.append(route(entry, 'source', provider=offered['id']))
    return in_order(network, routes)[:MAX_PLACES]


def name(item):
    entry = item['entry']
    label = ' (this device)' if (item.get('own') or {}).get('device') else {'own': ' (own key)'}.get(item['connection'], '')
    return str(entry.get('name') or entry.get('id') or 'agent')[:80] + label


async def answer(routes, run, more=None):
    """`run(route)` on each route in turn until one answers. `more()` gives the routes after these, worked out only
    when these all fail. When none answers, the first one's error is raised."""
    errors, tried, pending = [], [], list(routes)
    while True:
        while pending:
            item = pending.pop(0)
            if any(same(item, done) for done in tried):
                continue
            tried.append(item)
            try:
                if item['connection'] == 'failed':
                    raise item['error']
                return await run(item)
            except (HTTPException, httpx.HTTPError, ValueError, KeyError) as error:
                errors.append(error)
                LOG.info('%s did not answer (%s); trying the same service elsewhere', name(item),
                         str(getattr(error, 'detail', None) or error)[:200])
        if more is None:
            break
        try:
            pending, more = list(await more()), None
        except (HTTPException, httpx.HTTPError) as error:  # nowhere else to ask: the first error stands
            LOG.info('Could not list other places for this request: %s', str(getattr(error, 'detail', None) or error)[:200])
            break
    raise errors[0] if errors else HTTPException(502, 'No place answered this request.')


__all__ = ['answer', 'in_order', 'llm_others', 'named_route', 'route', 'source_routes']
