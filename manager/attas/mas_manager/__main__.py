"""Run Retis MAS Manager in the background, with its state outside the checkout.

    python3 -m attas.mas_manager --state ~/Library/Application\\ Support/Retis/mas-manager \\
        --parts-list-url https://.../parts-list.json --parts-list-key retis-2026=<base64 key>

A desktop app that ships components passes --included-components (a folder of components, each with its
component.json `offer`) and --pip-folder (the folder holding the pip package it keeps outside its Python's import
path): its components install from that folder, their libraries from the package index, with no parts list.

The first run writes `manager.json`: a local resource on 127.0.0.1, used by this computer's Terminal with no pairing.
Later runs reuse it; the parts list options update it.

It has no fixed port: each start keeps its last port while that stays free, else takes one the system has free.
The Terminal finds it from its record in this user's folder of local resources (phemacast/network/records.py; by
Bonjour too while this computer is on the LAN, `lan.py`) and the desktop app through its private channel
(`control.json`), so nothing needs the number. One manager runs per state folder (`manager.lock`); a second one started for the same folder stops.

Several managers may run on one computer, each with its own state folder and components, and each belongs to one
Terminal (Alvin, 2026-12-13: "it should be bound to the terminal, no other terminal should open other terminal's mas
manager"; phemacast/network/binding.py). That Terminal is told this state folder and reads the manager's id and its
Terminal key from it; only it sees the manager and the components it runs (each is told the manager's resource id,
`RETIS_MAS_MANAGER_ID`, which its advert names), and only calls carrying its note manage the manager. `--name` gives
the manager a name of its own for its page, such as `--name "Test kit"`; the owner's own name on its page wins over it.
"""
import argparse
import asyncio
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
NAME = 'Retis MAS Manager'


def hold(state):
    """Take this state folder for one manager, for the life of the process; a second manager for it stops here.

    A port no longer stops a second copy (none is fixed), so this lock does: two managers on one folder would both
    run the components it records."""
    from prompits.core.file_lease import try_exclusive
    state = Path(state).expanduser().resolve()
    if state.is_relative_to(ROOT):
        raise ValueError('Keep runtime state outside the source checkout.')
    state.mkdir(parents=True, exist_ok=True, mode=0o700)
    handle = os.open(state / 'manager.lock', os.O_RDWR | os.O_CREAT, 0o600)
    try:
        try_exclusive(handle)
    except BlockingIOError:
        os.close(handle)
        raise SystemExit(f'{NAME} already runs for {state}.') from None
    return handle


def prepare(state, port=None, *, parts_url=None, parts_file=None, keys=(), package_folder=None, included=None,
            pip_folder=None, name=None):
    from phemacast.network.configure import configure, upgrade, use_port, write
    from .contracts import NAME as PULSE
    state = Path(state).expanduser().resolve()
    if state.is_relative_to(ROOT):
        raise ValueError('Keep runtime state outside the source checkout.')
    state.mkdir(parents=True, exist_ok=True, mode=0o700)
    path = state / 'manager.json'
    if not path.exists():
        configure(path, port=port, name=NAME, kind='manager', execute=True, pulses=[PULSE])
    document = json.loads(path.read_text(encoding='utf-8'))
    use_port(document['local_network'], port)  # the port given, else its last while free, else any
    named(document['local_network'], name)
    # Where its Terminal key is (door.py `terminal_key`): only its own Terminal, told this folder, reads it (binding.py).
    from .door import TERMINAL_KEY
    document['local_network']['terminalKeyFile'] = str(state / 'devices' / TERMINAL_KEY)
    # A manager set up before local resources dropped pairing keeps its id; its TLS and pairing settings go.
    upgrade(document['local_network'])
    document.setdefault('name', NAME)
    document['components_root'] = str(state / 'components')
    document['view_releases'] = str(state / 'view-releases')
    parts = document.setdefault('parts_list', {'keys': {}})
    if parts_url or parts_file:
        parts.pop('url', None), parts.pop('file', None)
        parts.update({'url': parts_url} if parts_url else {'file': str(Path(parts_file).expanduser().resolve())})
    if package_folder:
        parts['package_folder'] = str(Path(package_folder).expanduser().resolve())
    # The app passes these at every start, so a moved or updated app is followed.
    if included:
        document['included_components'] = str(Path(included).expanduser().resolve())
    if pip_folder:
        folder = Path(pip_folder).expanduser().resolve()
        if not (folder / 'pip' / '__main__.py').is_file():
            raise ValueError(f'{folder} holds no pip package.')
        document['pip_folder'] = str(folder)
    for item in keys:
        key_id, _, value = item.partition('=')
        if not key_id or not value:
            raise ValueError('Give each parts list key as <key id>=<base64 public key>.')
        parts['keys'][key_id] = value
    write(path, document)
    return path




def named(network, name):
    """This start's name for the manager (`--name`, or none): the owner's own name on its page wins over it."""
    from phemacast.network.discovery import LABEL_CHARS, label_text
    given = str(name or '').strip()
    if len(given) > LABEL_CHARS or any(ord(c) < 32 for c in given):
        raise ValueError(f'Give the manager a name of up to {LABEL_CHARS} characters.')
    if given:
        network['labelDefault'] = given
    else:
        network.pop('labelDefault', None)
    if network.get('labelByOwner') is not True:
        network['label'] = given
    elif not label_text(network.get('label')):
        network['labelByOwner'] = False
        network['label'] = given


def build(path):
    from phemacast.network.pulser import install_pulser_local
    from phemacast.network.service import endpoint
    from .agent import MasManager
    from .release import PHEMA_VERSION, TITLE, advertise, capture, phema
    document = json.loads(Path(path).read_text(encoding='utf-8'))
    network = document['local_network']
    agent = MasManager({**document, 'host': '127.0.0.1', 'port': network['port']})
    # The Terminal lists a local resource as `local-<resource id>`; the view release and the Phema name that publisher.
    publisher = 'local-' + network['resourceId']
    directory, manifest = capture(publisher, endpoint(network)['url'], document['view_releases'])
    # The manager ships its own Phema; the Terminal keeps it in its library, so it opens with no Plaza or catalog.
    # With the picture of what it shows, which the Terminal's Phema chooser draws before it is opened.
    from phemacast.core import phema_picture
    from . import release
    phemas = {'mas-manager': {'name': TITLE, 'revision': PHEMA_VERSION, 'phema': phema(publisher),
                              'picture': phema_picture.beside(release.__file__, 'mas-manager')}}
    resource = install_pulser_local(agent, views=advertise(agent, directory, manifest), phemas=phemas)
    agent.resource = resource
    return agent, resource


def runner_env(component, resource_id, state):
    """What each component this MAS Manager starts is told about it: which MAS Manager runs it, so only that MAS
    Manager's Terminal sees it (phemacast/network/binding.py); the folder of local resources this MAS Manager reads and
    writes, so the component writes its record where the Terminal reads (phemacast/network/records.py: a component
    inherits only some of the environment, which may not say where the folder is); and the Terminal it starts (the
    desktop app's), this MAS Manager's folder, which binds that Terminal here."""
    from phemacast.network import records
    from phemacast.network.binding import STATE_ENV
    from phemacast.network.service import MAS_MANAGER_ENV
    from .control import TERMINAL
    return {MAS_MANAGER_ENV: resource_id, records.ENV: str(records.folder()),
            **({STATE_ENV: str(state)} if component == TERMINAL else {})}


def bind_to_terminal(agent, resource, caller_master):
    """This MAS Manager belongs to one Terminal: its local resource checks that Terminal's notes with the key made for
    it from the Terminal key, and a call from this computer manages it only with one (agent.py `local_pulse_data`)."""
    from phemacast.network.binding import MANAGER_COMPONENT
    from phemacast.network.service import component_terminal_key
    from .door import terminal_master
    resource.component = MANAGER_COMPONENT
    resource.terminal_key = component_terminal_key(terminal_master(caller_master), MANAGER_COMPONENT)
    agent.bound = True


async def serve(path, runtime=None):
    from .control import Control
    from .devices import Devices
    from .door import Door
    agent, resource = build(path)
    state = Path(path).parent
    # Paired devices (another device uses this computer's components through this Manager's LAN door, only while the
    # owner has sharing on, and only as the owner allowed each device).
    agent.state_folder = state
    agent.devices = Devices(state / 'devices', resource.config['resourceId'], record=agent.manager.state.record_event)
    agent.door = door = Door(agent, agent.devices, state / 'devices')
    # Ports the Manager keeps for itself (its own, its LAN door's, its private channel's) are never given to a component.
    agent.manager.supervisor.reserved_ports = lambda: {int(resource.config['port']), door.port, *door._control_port()} - {0}
    # Each component's key for who asked (door.py): the door signs every call it forwards with it. Each start also
    # tells the component this computer's name (prompits/components/computer.py), which a rename tells every component
    # again.
    def component_env(component):
        agent.tell_computer(component=component)
        return {**door.component_env(component), **runner_env(component, resource.config['resourceId'], state)}
    agent.manager.supervisor.component_env = component_env
    bind_to_terminal(agent, resource, door.caller_master)
    # This computer on its Plazas: the components the owner switches on, used through Pipeline (plaza_link.py).
    from .plaza_link import PlazaLinks
    agent.plaza_link = link = PlazaLinks(agent, door, state / 'plaza')
    # The owner's other computers this Manager pairs with, on this network or through Pipeline by the sites it is
    # connected to (P3), for programs here (computers.py).
    from .computers import OtherComputers
    # Both ways (devices.py): it offers this door's pin and port when it asks, and a computer that paired both ways is
    # approved here by itself once the owner confirms the first pairing.
    agent.computers = computers = OtherComputers(state / 'computers', agent.devices.manager_id, door.computer, relays=link,
                                                 door_pin=lambda: door.pin, door_port=lambda: door.port,
                                                 expect=agent.devices.expect)
    agent.run_background()
    def stop():  # the channel's shutdown ends the listener, and with it this process
        if resource.server:
            resource.server.should_exit = True
    # The desktop app's private channel: it hands over the Terminal's key when the user opens the app.
    control = Control(agent, Path(path).parent, runtime, on_shutdown=stop)
    await control.start()
    await resource.start()
    await door.start()
    await link.start()
    await computers.start()
    # This computer on the LAN only while this Manager shares or keeps computers paired on this network, and records for
    # the components it runs that keep none of their own (lan.py).
    from . import lan
    keeping = asyncio.create_task(lan.keep(agent, resource.config['resourceId']))
    try:
        await resource.task
    finally:
        keeping.cancel()
        await asyncio.gather(keeping, return_exceptions=True)
        await computers.close()
        await link.close()
        await door.close()
        control.close()
        agent.stop_background()
        await resource.close()


def main(argv=None):
    parser = argparse.ArgumentParser(description=NAME)
    parser.add_argument('--state', type=Path, required=True, help='Folder for the manager\'s records and components.')
    parser.add_argument('--port', type=int, help='Listen on this port (127.0.0.1). Default: the last port while it is '
                        'free, else one this computer has free; the Terminal finds it from its record.')
    source = parser.add_mutually_exclusive_group()
    source.add_argument('--parts-list-url', help='HTTPS address of the signed parts list.')
    source.add_argument('--parts-list-file', help='A signed parts list file (development).')
    parser.add_argument('--parts-list-key', action='append', default=[], help='<key id>=<base64 Ed25519 public key>; repeatable.')
    parser.add_argument('--terminal-runtime', type=Path, help='The Terminal the desktop app bundles (its runtime folder).')
    parser.add_argument('--package-folder', type=Path, help='Tests and offline installs: take packages from this folder.')
    parser.add_argument('--included-components', type=Path,
                        help='Components the app ships (each a folder with its component.json), offered with no parts list.')
    parser.add_argument('--pip-folder', type=Path, help='The folder holding the pip package the app keeps for the manager.')
    parser.add_argument('--name', help='A name of its own, such as "Test kit", for this computer\'s Terminals to tell it '
                        'from another manager here; the owner\'s own name on its page wins over it.')
    args = parser.parse_args(argv)
    hold(args.state)  # kept until the process ends
    path = prepare(args.state, args.port, parts_url=args.parts_list_url, parts_file=args.parts_list_file,
                   keys=args.parts_list_key,
                   package_folder=args.package_folder, included=args.included_components, pip_folder=args.pip_folder,
                   name=args.name)
    asyncio.run(serve(path, args.terminal_runtime.resolve() if args.terminal_runtime else None))


if __name__ == '__main__':
    main()
