"""Local Graph as a Retis MAS Manager component on the person's own computer (Alvin, 2026-12-11: "Local component").

It listens on 127.0.0.1 only and Bonjour announces it, so that computer's Terminal uses it at once, with no Plaza,
sign-in, pairing or token (docs/spec/local-resource-connections.md). It never registers with a Plaza. It serves Graph
View's release under /local/v2/views/ and ships the Graph View Phema bound to this component (`local-<resource id>`).
Its state folder holds only its identity and its captured view release: it keeps no user data.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Mapping, Optional, Tuple

from . import contracts

PHEMA_REVISION = 1
FILE_NAME = 'graph.json'
PULSES = (contracts.PULSE,)


def chosen_name(state: Path, default: str) -> str:
    """The name chosen in Retis MAS Manager (component-settings.json), else `default`."""
    from prompits.components import settings as component_settings
    name = component_settings.read(state).get('name')
    name = ' '.join(name.split())[:60] if isinstance(name, str) else ''
    return name if name and name.isprintable() else default


def prepare(state: Path, port: Optional[int]) -> Path:
    """The component's local-network file in its state folder (outside any checkout), with its name and port: the port
    given, else its last one while it stays free, else any free port."""
    from phemacast.network.configure import configure, upgrade, use_port, write
    from .agent import NAME
    state = Path(state).expanduser().resolve()
    state.mkdir(parents=True, exist_ok=True, mode=0o700)
    path = state / FILE_NAME
    if not path.exists():
        configure(path, port=port, name=NAME, kind='pulser', execute=True, pulses=list(PULSES))
    document = json.loads(path.read_text())
    use_port(document['local_network'], port)
    network = upgrade(document['local_network'])
    network['name'] = chosen_name(state, NAME)
    network['pulses'] = sorted({*network.get('pulses', []), *PULSES})
    write(path, document)
    return path


def shipped(release, publisher: str) -> Dict[str, Any]:
    """The Phemas this component ships, as install_pulser_local takes them, with the chooser's picture when there is one."""
    from phemacast.core import phema_picture
    from .release import TITLE, phema
    entry = {'name': TITLE, 'revision': PHEMA_REVISION, 'phema': phema(release, publisher)}
    picture = phema_picture.beside(__file__, contracts.VIEW_ID)
    if picture:
        entry['picture'] = picture
    return {contracts.VIEW_ID: entry}


def build(network: Mapping[str, Any], state: Path) -> Tuple[Any, Any]:
    """Local Graph for this computer and its local resource, serving Graph View's release and Phema."""
    from phemacast.network.pulser import install_pulser_local
    from phemacast.network.service import endpoint
    from .agent import DESCRIPTION, NAME, LocalGraph
    from .release import release
    state = Path(state)
    pulser = LocalGraph({'name': network.get('name') or NAME, 'host': '127.0.0.1', 'port': network['port'],
                         'plaza_url': '', 'description': DESCRIPTION, 'local_network': dict(network)})
    publisher = 'local-' + str(network['resourceId'])
    view = release()
    directory, manifest = view.capture(publisher, endpoint(network)['url'].rstrip('/'), state / 'view-releases',
                                       dependencies=None)
    view.advertise(pulser.agent_card, manifest)
    return pulser, install_pulser_local(pulser, views={manifest['release']: directory}, phemas=shipped(view, publisher))


__all__ = ['FILE_NAME', 'PHEMA_REVISION', 'PULSES', 'build', 'chosen_name', 'prepare', 'shipped']
