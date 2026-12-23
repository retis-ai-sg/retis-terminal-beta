"""The child agents of this computer's Plaza links (AGENTS.md "Child agents"; Alvin, 2026-12-16: "make any agent can have
child agents which not registered as an agent in plaza ... each one should have their own id and permission";
docs/plans/forum-agent-members.md, phase K2). In both editions.

Each link is this computer's agent on its site. The components its owner switched on for Plaza are that agent's
children, and what a component runs for itself, such as the coding consultant's Codex and Claude Code, are its
component's. A child has its own id (`<link>/<key>`), its own approval and its own roles there, and no registration.

**Declaring.** A link tells its Plaza its whole current list (`PUT /api/agents/children`) when it comes up and when the
list changes (`declare`). Plaza drops the approval and the roles of a key the list leaves out at once, so the list
follows the owner's choices, never whether a program happens to run: a component that is stopped, or that this MAS
Manager hasn't heard since it started, stays on it with what it last said (kept with the links' state). A key leaves
the list only when the owner switches the component off for Plaza or removes it, or the component says it no longer has
that child.

**A component's own children** come from the descriptor it serves this computer: `meta.children`, rows of
`{key, name, kind}` with keys relative to itself, at any depth.

**A call as itself** (`mas_child_call`). A program here asks its MAS Manager to call one pulse of an agent on a linked
site as itself, or as a child it reported. Plaza decides for that child alone, with no person; the MAS Manager only
carries the call, and keeps nothing of it.

- The program says who it is with a note it signs with the key its MAS Manager gave it (`note_body`), so it names only
  itself. One no MAS Manager started has no key and can't call as a child.
- It may call only the pulses it declares (`meta.child_calls`).
"""
from __future__ import annotations

import asyncio
import json
import logging
import re
import time
import unicodedata
from itertools import zip_longest

from phemacast.network.service import read_caller
from prompits.components.manager import ManagerError
from prompits.core.tls import client_context, link_headers

from . import devices as D
from . import plaza_link as P  # each imports the other: used only inside functions

LOG = logging.getLogger(__name__)
NAME = 'mas_child_call'
SITES = 'mas_child_sites'
CHILDREN_PATH = '/api/agents/children'
COMPONENT_KIND = 'component'
# Plaza's limits for a declaration (prompits/core/child_agents.py). One row past them refuses the whole list, so what a
# component reports past them is left out here and never costs the others their place.
SEGMENT = re.compile(r'^[a-z0-9][a-z0-9-]{0,62}$')
MAX_KEY = 1024
MAX_CHILDREN = 500
MAX_NAME = 80
MAX_KIND = 24
MAX_LIST = 240_000  # bytes of the list as JSON; Plaza reads at most 262,144
# The pulses one program may declare it calls as itself.
MOST_CALLS = 16
PULSE_NAME = re.compile(r'^[a-z][a-z0-9_]{0,63}$')
# A site that takes no child agents yet is asked again after this long, or once the list changes.
ASK_AGAIN = 600
NOT_TAKEN = (403, 404, 405)
BUSY = 'This MAS Manager is busy with other calls; try again in a moment.'
NOT_CONNECTED = 'This computer is not connected to a site. Connect it in Retis MAS Manager first.'


# ----- what a component says of itself
def clean(value, limit: int) -> str:
    """Text Plaza takes as a child's name or kind: one line, with no control or hidden characters."""
    text = ''.join(' ' if unicodedata.category(c) == 'Cc' else '' if unicodedata.category(c)[0] == 'C' else c
                   for c in str(value if isinstance(value, str) else ''))
    return ' '.join(text.split())[:limit].strip()


def reported(descriptor) -> list[dict]:
    """The children a component's descriptor reports (`meta.children`), keys relative to it, each parent before its
    children. A row without a proper key, or whose parent isn't reported, is left out."""
    raw = D._declared(descriptor or {}, 'children')
    rows = {}
    for item in raw if isinstance(raw, list) else []:
        key = item.get('key') if isinstance(item, dict) else None
        if isinstance(key, str) and len(key) <= MAX_KEY and all(SEGMENT.fullmatch(part) for part in key.split('/')):
            rows.setdefault(key, {'key': key, 'name': clean(item.get('name'), MAX_NAME) or key.rsplit('/', 1)[-1],
                                  'kind': clean(item.get('kind'), MAX_KIND) or 'agent'})
    kept = {}
    for key in sorted(rows, key=lambda key: (key.count('/'), key)):
        if '/' not in key or key.rsplit('/', 1)[0] in kept:
            kept[key] = rows[key]
    return list(kept.values())[:MAX_CHILDREN]


def child_calls(descriptor) -> list[str]:
    """The pulses a program declares it calls on a site as itself or as one of its children (`meta.child_calls`), as it
    declares `remote_calls`. One that declares none can't call that way at all."""
    raw = D._declared(descriptor or {}, 'child_calls')
    names = [name for name in raw if isinstance(name, str)] if isinstance(raw, list) else []
    return [name for name in dict.fromkeys(names) if PULSE_NAME.fullmatch(name)][:MOST_CALLS]


# ----- what each component last said, kept with the links' state (`children`: {component: {name, children}})
def heard(state, component: str, descriptor) -> None:
    """Keep what a component says now: its name and its children. Written only when it changed."""
    said = {'name': clean(descriptor.get('name') if isinstance(descriptor, dict) else '', MAX_NAME),
            'children': reported(descriptor)}
    kept = dict(state.get('children') or {})
    if kept.get(component) == said:
        return
    raw = D._declared(descriptor or {}, 'children')
    if isinstance(raw, list) and len(raw) > len(said['children']):
        LOG.warning('%s reports %d children; %d of them can be told to Plaza.', component, len(raw), len(said['children']))
    kept[component] = said
    state.update(children=kept)


def told(state, component: str) -> dict:
    """What a component last said: {name, children}; its id and no children until it has said anything."""
    kept = (state.get('children') or {}).get(component)
    kept = kept if isinstance(kept, dict) else {}
    return {'name': kept.get('name') or component, 'children': [dict(row) for row in kept.get('children') or []]}


def children_of(state, components) -> list[dict]:
    """The whole list a link declares for `components` (those switched on for Plaza and installed here): each one, then
    their own children, a child of each in turn, so one component's long list never pushes out another's children."""
    said = {component: told(state, component) for component in dict.fromkeys(components)}
    rows = [{'key': component, 'name': about['name'], 'kind': COMPONENT_KIND} for component, about in said.items()]
    below = [[{**row, 'key': f'{component}/{row["key"]}'} for row in about['children']] for component, about in said.items()]
    rows += [row for turn in zip_longest(*below) for row in turn if row is not None and len(row['key']) <= MAX_KEY]
    kept, keys, size = [], set(), 0
    for row in rows:
        size += len(json.dumps(row)) + 2
        if len(kept) >= MAX_CHILDREN or size > MAX_LIST:
            break
        if '/' not in row['key'] or row['key'].rsplit('/', 1)[0] in keys:
            kept.append(row)
            keys.add(row['key'])
    return kept


def names(link, component: str) -> list[str]:
    """The names of a component's own children, for the page ([] when it has none)."""
    state = getattr(link, 'state', None)
    return [row['name'] for row in told(state, component)['children']] if state is not None else []


def removed(links) -> None:
    """A component was removed here: each link tells its Plaza now, instead of at its next round."""
    refresh = getattr(links, '_refresh_all', None)
    if refresh is not None:
        refresh()


# ----- telling a link's Plaza
def choices(link):
    """The state that holds what the components said: every link's own when it belongs to several (`PlazaLinks`)."""
    return link.common.state if link.common is not None else link.state


def listed(link) -> list[dict]:
    """The children `link` declares now: the components switched on for Plaza that are installed here, and theirs."""
    installed, state = set(link.door._installed()), choices(link)
    kept = state.get('children') or {}
    if set(kept) - installed:  # a removed component's last words go with it
        state.update(children={component: said for component, said in kept.items() if component in installed} or None)
    return children_of(state, [component for component in link.shared() if component in installed])


async def declare(link) -> bool:
    """Tell the link's Plaza its children when the list changed, or the link registered again, since it last took it.
    True when it took this list now. A site that takes no child agents yet is left alone for ASK_AGAIN seconds."""
    import httpx
    async with link.children_lock:
        agent = link.link_agent
        if not link.reading():
            return False
        rows, token = listed(link), agent.plaza_token
        mark = (agent.agent_id, token, json.dumps(rows, sort_keys=True))
        if link.children_taken == mark:
            return False
        if not rows and not link.state.get('children_declared'):
            return False  # nothing is switched on, and this site was never told of any
        refused = link.children_refused
        if refused and refused[0] == mark[2] and time.monotonic() - refused[1] < ASK_AGAIN:
            return False
        async with httpx.AsyncClient(timeout=httpx.Timeout(P.READ_TIMEOUT, connect=5), follow_redirects=False,
                                     trust_env=False, verify=client_context(), headers=link_headers()) as client:
            response = await client.put(agent.plaza_url.rstrip('/') + CHILDREN_PATH, json={'children': rows},
                                        headers={'Authorization': 'Bearer ' + token, 'X-Agent-Token': token, **P.AGENT_CALLER})
        if response.status_code in NOT_TAKEN:
            if not refused:
                LOG.warning('%s (%s)', P.refusal(response, 'This site takes no child agents yet'), link.state.get('site') or '')
            link.children_taken, link.children_refused = None, (mark[2], time.monotonic())
            return False
        response.raise_for_status()
        link.children_taken, link.children_refused = mark, None
        if bool(rows) != bool(link.state.get('children_declared')):
            link.state.update(children_declared=bool(rows) or None)
        return True


def taken(link) -> dict[str, dict]:
    """The children the link's Plaza last took from it, by key ({} when it took none since it came up)."""
    mark = link.children_taken
    return {row['key']: row for row in json.loads(mark[2])} if mark else {}


# ----- a call as a child
def note_body(parameters: dict) -> bytes:
    """What a program signs for one `mas_child_call`: the call's parameters without the note, as JSON with sorted keys.

    The program signs it with the key its MAS Manager started it with and its own component id
    (`phemacast.network.caller_notes.child_call_note`), which also dates it, so a note is good for this one call for a minute."""
    from phemacast.network.caller_notes import child_call_body
    return child_call_body(parameters)


def signed(door, parameters: dict) -> bool:
    """Whether the call's note is the sender's own, for this call, now."""
    from .door import component_key
    sender = parameters['sender']
    try:
        return read_caller(parameters['note'], note_body(parameters), component_key(door.caller_master, sender))['id'] == sender
    except (PermissionError, ValueError, TypeError):
        return False


async def _through(links: list, sender: str, descriptor: dict, target: str, pulse: str, params: dict, key: str) -> dict:
    """The call on the first of `links` whose site publishes the agent, once that site has taken the child. It is sent
    once, never to a second site. With no `target`, the agent is the one each site's Plaza trusts for this computer that
    offers `pulse`."""
    why = None
    for link in links:
        site = link.state.get('site') or ''
        try:
            agent = target or await link.trusted_agent(pulse)
            if not agent or not await link._published_endpoint(agent):
                continue
            heard(choices(link), sender, descriptor)  # a child it has just gained is declared before its call
            await declare(link)
        except Exception as error:  # noqa: BLE001 - another site may publish it
            why = why or P.plain_error(error, site)
            continue
        child = taken(link).get(key)
        if child is None:
            # Never asked for: a Plaza that doesn't know child agents would answer with a grant for the link itself.
            why = why or 'That site takes no child agents yet.'
            continue
        try:
            return await link._ask({'id': agent, 'name': 'The agent'}, pulse, params, child=child)
        except Exception as error:  # noqa: BLE001 - the reason, as the program is told it
            raise P.ReadRefused(P.plain_error(error, site)) from error
    raise P.ReadRefused(why or 'No site this computer is connected to publishes that agent.')


def sites(agent, parameters: dict) -> dict:
    """`mas_child_sites`: the sites the sender may call through now (`mas_child_call` with `site`), each by its address
    and named by its host, in the links' order: those this computer is connected to, while the owner shares the sender on
    Plaza. None when it isn't connected or shared: the program then says so where it lists them."""
    from urllib.parse import urlsplit
    sender = parameters['sender']
    agent._served(sender)
    if not signed(agent.door, parameters):
        raise ManagerError(f'{sender} must sign its call with the key this MAS Manager started it with.')
    links = agent.plaza_link
    if links is None or not links.is_shared(sender):
        return {'sites': [], 'shared': False}
    rows = []
    for link in links._connected():
        site = link.state.get('site') if getattr(link.access, 'site', '') else ''
        if site:
            rows.append({'site': site, 'name': urlsplit(site).netloc or site})
    return {'sites': rows, 'shared': True}


def call(agent, parameters: dict) -> dict:
    """`mas_child_call` from a worker thread: one pulse the sender declares, called as the sender or a child it
    reported, on the site named or the first connected one that publishes the agent. Its answer as the agent gave it."""
    sender, pulse, child = parameters['sender'], parameters['pulse'], parameters.get('child') or ''
    descriptor = agent._served(sender)
    if not signed(agent.door, parameters):
        raise ManagerError(f'{sender} must sign its call with the key this MAS Manager started it with.')
    if pulse not in child_calls(descriptor):
        raise ManagerError(f'{sender} does not declare {pulse} among the calls it makes as itself.')
    if child and child not in {row['key'] for row in reported(descriptor)}:
        raise ManagerError(f'{sender} does not report a child named {child}.')
    links = agent.plaza_link
    loop = getattr(links, 'loop', None)
    if links is None or loop is None or not loop.is_running():
        raise ManagerError(NOT_CONNECTED)
    if not links.is_shared(sender):
        raise ManagerError(f'{sender} is not switched on for Plaza. Switch it on in Retis MAS Manager (Sharing) first.')
    # Only through a site, with a grant for the call: never at the address an agent registered.
    connected = [link for link in links._connected() if getattr(link.access, 'site', '')]
    if parameters.get('site'):
        try:
            wanted = P.site_url(parameters['site'])
        except ValueError as error:
            raise ManagerError(str(error)) from None
        connected = [link for link in connected if link.state.get('site') == wanted]
    if not connected:
        raise ManagerError(NOT_CONNECTED)
    if not agent.remote_slots.acquire(blocking=False):  # with the calls to other computers, so the page keeps its own
        raise ManagerError(BUSY)
    key = f'{sender}/{child}' if child else sender
    LOG.info('%s calls %s on a site as itself', key, pulse)
    running = asyncio.run_coroutine_threadsafe(
        _through(connected, sender, descriptor, parameters.get('agent') or '', pulse, parameters.get('params') or {}, key),
        loop)
    try:
        answer = running.result(P.READ_TIMEOUT * 2 + 5)
    except TimeoutError:
        running.cancel()
        raise ManagerError("The agent didn't answer in time.") from None
    except Exception as error:  # noqa: BLE001 - said to the program; the call is its own to try again
        raise ManagerError(str(error)[:300]) from error
    finally:
        agent.remote_slots.release()
    return answer if isinstance(answer, dict) else {'answer': answer}
