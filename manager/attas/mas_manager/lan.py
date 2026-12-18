"""This computer on the LAN only while the MAS Manager needs it, and records for the components it runs.

Alvin, 2026-12-13: "No prompt until sharing". On a new Windows install, Windows Defender Firewall asked about the
app's Python a few seconds after its first launch, because Bonjour opened sockets on the network though every program
here listens on 127.0.0.1. Programs on this computer now find each other from their records in
this user's folder of local resources (phemacast/network/records.py), and Bonjour is used only while this MAS Manager
needs the LAN: while it shares with paired devices (devices.py), or keeps paired computers it reaches on this network
(computers.py; one paired only through Pipeline needs no LAN). It says so with a mark in that folder (`follow`), every
few seconds and at once when the owner switches sharing; the programs here announce and browse by Bonjour while a mark
is there. Windows may then ask once, which the Local devices tab says.

A component from before records announces only by Bonjour. So that this computer's Terminal still finds it while the
LAN is off, the MAS Manager writes its record for it, from the port it gave the component and the component's own
descriptor, naming the component's process, so the record leaves when that process ends (`keep_component_records`).
"""
from __future__ import annotations

import asyncio
import logging

import httpx

from phemacast.network import records
from phemacast.network import lan_records
from phemacast.network.discovery import PROTOCOL, RESOURCE_ID, label_text

LOG = logging.getLogger(__name__)
# How often the mark and the components' records are checked.
KEEP_SECONDS = 5


def needs_lan(agent) -> list[str]:
    """Why this MAS Manager needs this computer on the LAN now: `sharing` (with paired devices), `computers` (it keeps
    paired computers it reaches on this network); [] when it doesn't."""
    why = []
    devices = getattr(agent, 'devices', None)
    if devices is not None and devices.sharing:
        why.append('sharing')
    computers = getattr(agent, 'computers', None)
    if computers is not None and computers.keeps():
        why.append('computers')
    return why


def follow(agent, manager_id: str) -> list[str]:
    """Leave this MAS Manager's mark while it needs the LAN, and remove it when it doesn't."""
    why = needs_lan(agent)
    lan_records.set_lan(manager_id, bool(why), why)
    return why


async def describe(port: int) -> dict | None:
    """A component's descriptor from its own port on this computer, or None."""
    try:
        async with httpx.AsyncClient(trust_env=False, follow_redirects=False, timeout=3) as client:  # tls: loopback (a component on 127.0.0.1)
            answer = await client.get(f'http://127.0.0.1:{port}/local/v2/resource', headers={'host': f'127.0.0.1:{port}'})
        value = answer.json() if answer.status_code == 200 else None
    except (httpx.HTTPError, ValueError):
        return None
    if not isinstance(value, dict) or value.get('protocol') != PROTOCOL or not isinstance(value.get('id'), str) \
            or not RESOURCE_ID.fullmatch(value['id']):
        return None
    return value


async def keep_component_records(manager, known: dict):
    """A record for each running component that keeps none itself. `known` ({component: (port, pid, resource id)})
    keeps what was described, so a component is asked again only when it started again."""
    present = {value['id'] for value in await asyncio.to_thread(records.read)}
    components = (manager.state.read().get('components') or {}) if manager is not None else {}
    for component in list(known):
        if component not in components:
            known.pop(component, None)
    for component in components:
        try:
            port = manager.supervisor.ports(component).get('--port')
            pid = manager.supervisor.pid(component)
        except Exception:  # not one the supervisor runs
            continue
        if not port or not pid:
            known.pop(component, None)
            continue
        seen = known.get(component)
        if seen and seen[:2] == (port, pid) and seen[2] in present:
            continue
        descriptor = await describe(port)
        if descriptor is None:
            continue
        known[component] = (port, pid, descriptor['id'])
        if descriptor['id'] in present:
            continue
        process = lan_records.process_of(pid)
        if process is None:
            continue
        row = {'id': descriptor['id'], 'name': str(descriptor.get('name') or component)[:80],
               'kind': str(descriptor.get('kind') or '')[:48], 'port': int(port), 'protocol': PROTOCOL,
               'label': label_text(descriptor.get('label')),
               'runby': descriptor.get('runBy') if isinstance(descriptor.get('runBy'), str) else ''}
        if await asyncio.to_thread(records.keep, row, process):
            LOG.info('%s keeps no record of its own; the MAS Manager wrote one for it.', component)


async def keep(agent, manager_id: str):
    """Every KEEP_SECONDS: the LAN mark and the components' records. Runs until cancelled; the mark goes with it."""
    known: dict = {}
    try:
        while True:
            try:
                await asyncio.to_thread(follow, agent, manager_id)
                await keep_component_records(getattr(agent, 'manager', None), known)
            except Exception as error:  # tried again at the next check
                LOG.warning('The local resources\' records could not be kept: %s', error)
            await asyncio.sleep(KEEP_SECONDS)
    finally:
        lan_records.set_lan(manager_id, False)
