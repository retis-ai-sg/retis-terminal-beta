"""Tabs that follow the agent a window's Phema names (phemacast/core/agent_tabs.py).

The window's Phema declares a panel and the page parameter that names an agent. This lists the views that agent
advertises on its card and describes as tabs, and opens each as its own Browser from a one-panel Phema built from the
view's own manifest. That Browser is an ordinary one: its own permission review, the broker's reference checks, and
Plaza's trust decision on every call. The window's own Phema, references and approval never change, so its views keep
running while the tabs change. Generic container code: it names no application view.
"""
import asyncio
import json
import logging
import time

from fastapi import HTTPException

LOG = logging.getLogger(__name__)
MANIFEST_LIMIT = 512000
LISTED_LIMIT = 32


async def offered_views(network, agent_id, declared, token):
    """[(listed tab, its Phema)] for the views this agent offers as tabs; [] unless Plaza trusts the agent now.

    Each manifest is read from the agent's registered address at the path its card advertises and must match the
    advertised digest and name this agent and view, as mounting a view requires. A view that fails is left out."""
    from phemacast.core import agent_tabs
    from phemacast.agent_view.contracts import manifest_digest, validate_manifest
    from phemacast.agent_view.transport import PinnedPublisherTransport
    # A program on this computer or a paired one offers no tabs yet: it is not on Plaza's card listing.
    if not isinstance(agent_id, str) or not 1 <= len(agent_id) <= 200 or agent_id.startswith('local-'):
        return []
    # One narrowed search: this agent by its exact id, with Plaza's decision and its card's views section.
    try:
        peers = await network.directory(token, force=True, id=agent_id, keys=('phemacast_agent_views',), local=False)
    except HTTPException:
        return []  # not an id Plaza could hold
    peer = next((row for row in peers if isinstance(row, dict) and row.get('id') == agent_id and not row.get('localId')), None)
    if not peer:
        return []
    try:
        await network.require_trusted(peer, token)
    except HTTPException:
        return []
    listed = ((peer.get('meta') or {}).get('phemacast_agent_views') or {}).get('views') or []
    transport = PinnedPublisherTransport(peer['id'], peer['address'], client=network.client, allow_local=True)
    found, seen = [], set()
    for row in listed[:LISTED_LIMIT]:
        if len(found) >= agent_tabs.MAX_TABS - 1:
            break
        view_id = row.get('viewId') if isinstance(row, dict) else None
        if not isinstance(view_id, str) or view_id in declared['exclude'] or view_id in seen:
            continue
        seen.add(view_id)
        try:
            manifest = json.loads(await transport.manifest(row.get('manifestPath'), MANIFEST_LIMIT))
            if manifest_digest(manifest) != row.get('manifestDigest'):
                raise PermissionError('Its manifest differs from the one the card advertises.')
            validate_manifest(manifest, allow_local=True)
            if manifest['publisher']['agentId'] != peer['id'] or manifest['viewId'] != view_id:
                raise PermissionError('Its manifest names another agent or view.')
            described = agent_tabs.offered(manifest, declared)
            if described:
                found.append((agent_tabs.tab(view_id, described), agent_tabs.tab_phema(peer['id'], manifest, described)))
        except Exception as exc:  # one view failing never blocks the window or the other tabs
            LOG.info('Agent tab %s left out: %s', view_id, str(exc)[:200])
    return found


async def close(processes, id, keep=frozenset()):
    """Close the tab Browsers of window Browser `id`, except the tabs in `keep`."""
    state = processes.agent_tabs.get(id)
    if not state:
        return
    for tab, child_id in list(state['open'].items()):
        if tab in keep:
            continue
        state['open'].pop(tab, None)
        child = processes.instances.pop(child_id, None)
        if child:
            await child.close()
    if id not in processes.instances:
        processes.agent_tabs.pop(id, None)


def _prune(processes):
    # The state of a window Browser that closed some other way (its window, a sign-out, its lease). Its tab Browsers
    # close with the window or their own lease.
    for key in [key for key in processes.agent_tabs if key not in processes.instances]:
        processes.agent_tabs.pop(key, None)


async def route(processes, id, child, rest, request, user):
    """GET /api/instances/{id}/agent-tabs lists the tabs for the agent the window names now;
    POST /api/instances/{id}/agent-tabs/{tab} opens that tab's Browser, or answers the one already open."""
    from phemacast.core import agent_tabs
    _prune(processes)
    state = processes.agent_tabs.setdefault(id, {'tabs': {}, 'open': {}, 'workspaceId': None})
    if not rest and request.method == 'GET':
        snapshot = await processes.invoke(child, 'GET', '/' + id)
        try:
            declared = agent_tabs.declaration(child.phema)
        except ValueError as exc:
            LOG.info('Agent tabs of a Browser left out: %s', exc)
            declared = None
        found = []
        if declared:
            bind = getattr(processes.network, 'bind_account', None)
            if bind:
                bind(user.get('id'))  # Plaza is asked under the window account's own registration
            agent_id = (snapshot.get('parameterValues') or {}).get(declared['parameter'])
            found = await offered_views(processes.network, agent_id, declared, user.get('token', ''))
        state['tabs'] = {listed['id']: {'listed': listed, 'phema': phema} for listed, phema in found}
        state['workspaceId'] = snapshot.get('workspaceId')
        # A tab whose view is gone, or whose Phema changed (another agent, a new release), closes.
        keep = {tab for tab, child_id in state['open'].items() if tab in state['tabs'] and child_id in processes.instances
                and processes.instances[child_id].phema == state['tabs'][tab]['phema']}
        await close(processes, id, keep)
        return {'tabs': [entry['listed'] for entry in state['tabs'].values()]}
    if len(rest) == 1 and request.method == 'POST':
        entry = state['tabs'].get(rest[0])
        if not entry:
            raise HTTPException(404, 'This tab is not offered now. Reload the tabs.')
        body = await request.json()
        if not isinstance(body, dict):
            raise HTTPException(422, 'Send the tab\'s page values.')
        values = body.get('parameterValues') or {}
        if not isinstance(values, dict):
            raise HTTPException(422, 'Send the tab\'s page values.')
        tab, opening = rest[0], state.setdefault('opening', {})
        if tab in opening:  # chosen again while it opens: the same Browser answers both
            return await asyncio.shield(opening[tab])
        task = asyncio.ensure_future(_open(processes, id, state, tab, entry, values, body.get('uiLanguage'), user))
        opening[tab] = task
        try:
            return await asyncio.shield(task)
        finally:
            if task.done():
                opening.pop(tab, None)
            else:
                task.add_done_callback(lambda _: opening.pop(tab, None))
    raise HTTPException(404)


async def _open(processes, id, state, tab, entry, values, language, user):
    """The tab's Browser: the one open from this Phema, or a new one (replacing one opened from an older Phema)."""
    open_id = state['open'].get(tab)
    current = processes.instances.get(open_id) if open_id else None
    if current and processes.belongs(current, user) and current.phema == entry['phema']:
        current.user.update(user)
        current.lease_until = time.time() + 90
        return await processes.invoke(current, 'GET', '/' + open_id)
    if current:
        state['open'].pop(tab, None)
        processes.instances.pop(open_id, None)
        await current.close()
    from ..phema_transfer import accept
    body = {'phema': entry['phema'], 'workspaceId': state['workspaceId'], 'parameterValues': values,
            'uiLanguage': language, 'sourceMode': 'parameters', 'range': '1M'}
    body['phema'], body['entry'] = await accept(body)
    started = await processes.start(body, user, processes.epochs.setdefault(processes.window_key(user), 0))
    if id not in processes.instances:  # the window closed while its tab opened
        child = processes.instances.pop(started['id'], None)
        if child:
            await child.close()
        raise HTTPException(409, 'This Browser closed while its tab opened.')
    state['open'][tab] = started['id']
    return started
