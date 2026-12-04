"""Which agents this account trusts now, and the connections it made, as Plaza decides and records them.

Generic container infrastructure: the Terminal shows Plaza's own answers and keeps none of them.
Agents and accounts show by name, never by id.
"""
from urllib.parse import urlsplit

import httpx
from fastapi import HTTPException

SCOPES = {'owner': 'own', 'practice': 'plaza-owner', 'account': 'trusted-account'}


async def plaza_get(network, user, path, params=None):
    try:
        response = await network.client.get(network.plaza + path, headers={'Authorization': 'Bearer ' + user['token']},
                                            params=params or {}, timeout=30)
    except httpx.RequestError:
        raise HTTPException(502, 'Plaza is temporarily unavailable. Try again.') from None
    if response.status_code in (401, 403):
        raise HTTPException(401, 'Your Plaza session expired. Sign in to see your trusted agents.')
    if not response.is_success:
        raise HTTPException(502, 'Plaza is temporarily unavailable. Try again.')
    return response.json()


def own_name(user):
    """How the signed-in account is shown to itself: its own name or email (never its id); '' when it has neither."""
    for value in (user.get('display_name'), user.get('name'), user.get('username'), user.get('email')):
        if isinstance(value, str) and value.strip() and value != user.get('id'):
            return value.strip()[:80]
    return ''


def agent_row(row, registration, user=None):
    """One trusted agent by name. This Terminal shows by the name its owner gave it, not its registered id, and an
    owner that published no name says so rather than leave a bare account suffix unexplained."""
    from prompits.core.account_labels import UNNAMED  # not account_trust, which would bring Plaza's server into the kit
    owner = str(row.get('_plazaOwnerName') or '')
    own = getattr(registration, 'agent_id', None)
    current = bool(own) and row.get('id') == own
    name = row.get('name')
    if current:
        given = getattr(registration, 'display_name', None)
        name = (given() if callable(given) else given) or name
    # The verified (Plaza-signed) owner is this account: it sees its own name, even one it never published.
    mine = bool(user) and bool(row.get('_plazaOwner')) and str(row['_plazaOwner']) == str(user.get('id'))
    # The agent's Plaza id, never shown: a row opens the agent's detail and its See and Use lists by it.
    agent = {'agentId': str(row['id'])} if isinstance(row.get('id'), str) and row['id'] else {}
    if mine and own_name(user):
        return {'name': str(name or 'Agent'), **agent, **({'current': True} if current else {}), 'owner': own_name(user),
                'ownerIsYou': True, 'reason': SCOPES.get(row.get('_plazaScope'), 'plaza-owner'),
                'online': str(row.get('availability') or '').strip().lower() != 'offline'}
    return {'name': str(name or 'Agent'), **agent, **({'current': True} if current else {}), 'owner': owner,
            **({'ownerUnnamed': True} if owner.startswith(UNNAMED) else {}),
            'reason': SCOPES.get(row.get('_plazaScope'), 'plaza-owner'),
            'online': str(row.get('availability') or '').strip().lower() != 'offline'}


async def link_entries(network, token):
    """Each MAS Manager link this account trusts, by its agent id: one trusted search of the links' `mas_manager`
    sections, then by their ids each one's `computer` section (Network.manager_links, kept 15 seconds). Plaza's trust
    view carries no card meta, so it never names what a Manager shares. Links that can't be read now leave the agents
    list as it was."""
    from phemacast.network.relay import link_card
    links = getattr(network, 'manager_links', None)
    if links is None:
        return {}
    try:
        entries = await links(token)
    except Exception:
        return {}
    return {str(entry['id']): entry for entry in entries if entry.get('id') and link_card(entry)}


async def trusted(network, user):
    # The agents Plaza trusts for this account: one narrowed search in the trust view, at most 50 agents.
    rows = await network.plaza_trust.trusted_entries(user['token'])
    registration = getattr(network, 'registration', None)
    trusted_rows = [row for row in rows if row.get('_plazaTrusted') is True and row.get('_plazaViewer') == user['id']]
    agents = [agent_row(row, registration, user) for row in trusted_rows]
    # What another computer's Retis MAS Manager shares through Plaza (phemacast/network/relay.py): each component
    # beside its computer's Manager, named for where it runs (LLM@AlvinMini1), with the Manager's owner and trust.
    from phemacast.network.relay import at_name, link_card
    full = await link_entries(network, user['token'])
    # A program this Terminal reaches directly on this computer is listed there, never again through Plaza.
    clients = getattr(network, 'local_clients', None)
    direct = {str(row.get('id')) for row in clients.discovery.resources()
              if not row.get('paired') and not row.get('relay')} if clients is not None else set()
    through_plaza = set()
    for row in trusted_rows:
        link = link_card(row) or link_card(full.get(str(row.get('id'))) or {})
        if link:
            place = link['location'] or link['computer']
            shown = agent_row(row, registration, user)
            shown.pop('current', None)
            # A component the Manager shares has no Plaza lists of its own: its detail has none.
            shown.pop('agentId', None)
            # The Manager itself, named as its components are (Plaza keeps the computer's name, which never changes).
            for agent in agents:
                if agent is not shown and agent['name'] == str(row.get('name') or ''):
                    agent['name'] = at_name('MAS Manager', place)
            agents.extend({**shown, 'name': at_name(str(item.get('name') or item.get('component') or ''), place)}
                          for item in link['components'] if str(item.get('resourceId') or '') not in direct)
            through_plaza.update(str(item.get('resourceId') or '') for item in link['components'])
    # What a computer paired with this device shares with it on this network (paired.py): its owner approved this
    # device there, so these are trusted by pairing, not by Plaza. One reached through Plaza too is listed once.
    if clients is not None:
        listed = {agent['name'] for agent in agents}
        for row in clients.discovery.resources():
            if row.get('paired') and not row.get('relay') and row.get('computer') and row.get('id') not in through_plaza:
                name = at_name(str(row.get('name') or ''), row.get('location') or row['computer'])
                if name not in listed:
                    listed.add(name)
                    agents.append({'name': name, 'owner': '', 'reason': 'paired', 'online': True})
    # The site's gateway names Plaza's agent-trust routes /api/client-enrollment for Terminals.
    listed = await plaza_get(network, user, '/api/client-enrollment/accounts')
    accounts = [{'name': str(a.get('name') or ''), 'agentCount': int(a.get('agentCount') or 0)} for a in listed.get('accounts') or []]
    # Plaza's own Agent trust page, where trusted accounts are added and removed.
    site = urlsplit(network.plaza)
    return {'agents': sorted(agents, key=lambda a: (a['reason'], a['name'].casefold())), 'accounts': accounts,
            'trustPage': site.scheme + '://' + site.netloc + '/trusted-agents/accounts'}


async def history(network, user, *, limit=10, before=None):
    params = {'limit': limit, **({'before': before} if before else {})}
    value = await plaza_get(network, user, '/api/call-grants/history', params)
    keys = ('issuedAt', 'agent', 'agentOnline', 'caller', 'operation', 'basis', 'onward', 'outcome')
    return {'entries': [{k: entry.get(k) for k in keys} for entry in value.get('entries') or []],
            'next': value.get('next'), 'keptDays': value.get('keptDays')}
