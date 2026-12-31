"""Retis MAS Manager: installs, updates, runs and watches Retis components on the user's computer.

It runs in the background from login as a local resource on this computer: it listens on 127.0.0.1, Bonjour
announces it, and this computer's Terminal uses it at once, with no sign-in or pairing. It manages this computer
only. It keeps only its own records: installed versions, running processes and a few days of events. It never sees
the user's Terminal data, vendor keys or Plaza sign-in.
"""
from __future__ import annotations

import base64
import functools
import json
import logging
import platform
import re
import sys
import threading
import time
from pathlib import Path

import httpx
from fastapi import HTTPException
from phemacast.agents.pulser import Pulser
from phemacast.core.notices import DEFAULT_STYLE, DESTINATION_ID, OFF_COMPUTER, chosen
from phemacast.network import paired
from prompits.components.installer import https_opener
from prompits.components.manager import ComponentManager, ManagerError
from prompits.components.notify import show as show_notification
from . import child_agents
from . import devices as D
from .contracts import DEVICE_OPERATIONS, ENVELOPE, LOCAL_OPERATIONS, NAME, OWNER_OPERATIONS, RELAY_OPERATIONS, SCHEMAS, check, definition
from .computers import NOT_REACHED
from .control import expect_key, terminal_report

LOG = logging.getLogger(__name__)
# A Terminal other than this MAS Manager's own asked to manage it (or for its key).
OTHER_TERMINAL = 'This Retis MAS Manager belongs to another Terminal on this computer.'

TICK_SECONDS = 3.0
CHECK_EVERY_SECONDS = 86400.0
PARTS_LIST_LIMIT = 2 * 1024 * 1024
# Operations that change what runs; they take turns with the supervisor's own checks.
RUN_OPERATIONS = {'mas_start', 'mas_stop', 'mas_restart', 'mas_rollback', 'mas_remove'}
# A row's background jobs (its status says Install · Pending or Update · Pending), as a refusal of another one names them.
JOB_DONE = {'install': 'installed', 'update': 'updated'}
# A view takes at most 300,000 characters of JSON in one value and one drawing request (phemacast/agent_view/confined),
# and Local yfinance's notices are about 650 KB, so they go to the page in parts of at most this many JSON characters.
NOTICES_PAGE = 100_000
NOTIFY_LIMIT = 20  # desktop notifications a minute, from every program on this computer together
# Calls to the owner's other computers running at once, for every program here together (`mas_remote_components`,
# `mas_remote_call`): beyond them a call is refused as busy, so they never hold all of this Manager's own slots (four,
# phemacast.network.service) and its page keeps answering while another computer stalls (P4 security review, finding 5).
REMOTE_AT_ONCE = 2
REMOTE_BUSY = 'This Manager is busy with calls to your other computers; try again in a moment.'


# This MAS Manager's own version, which its page shows beside its name (Alvin, 2026-12-15: "Label
# plus version"). Its package (`manager/`, the folder holding `attas/`) sits in the folder its build laid out, beside
# that build's record: the kit's and the desktop app's sealed package-manifest.json (build_user_terminal_package
# and build_desktop_app seal), or build.json of one laid out from a checkout (scripts/run_local_mas_manager.py). Run
# straight from a checkout, it has none and shows none.
PACKAGE = Path(__file__).resolve().parents[2]
BUILD_RECORDS = ('package-manifest.json', 'build.json')
VERSION_TEXT = re.compile(r'[A-Za-z0-9][A-Za-z0-9.+_-]{0,79}')


@functools.cache
def own_version(package: Path = PACKAGE) -> str:
    """The version of the build this MAS Manager's package came with, such as 0.2.3-beta; '' when none says."""
    package = Path(package)
    if package.name != 'manager':
        return ''
    for name in BUILD_RECORDS:
        try:
            value = json.loads((package.parent / name).read_text(encoding='utf-8')).get('version')
        except (OSError, ValueError, AttributeError):
            continue
        if isinstance(value, str) and VERSION_TEXT.fullmatch(value.strip()):
            return value.strip()
    return ''


def notices_page(component: str, text: str, offset: int = 0) -> dict:
    """One part of a component's notices from character `offset`, cut at a line end, its JSON at most NOTICES_PAGE
    characters (a single longer line is cut inside). `next` is where the next part starts, None after the last."""
    offset = min(max(int(offset), 0), len(text))
    end, used = offset, 0
    while end < len(text):
        stop = text.find('\n', end)
        stop = len(text) if stop < 0 else stop + 1
        cost = len(json.dumps(text[end:stop], ensure_ascii=False)) - 2
        if used + cost > NOTICES_PAGE:
            if end == offset:
                end = offset + NOTICES_PAGE // 6  # a character is at most six in JSON (\uXXXX)
            break
        used += cost
        end = stop
    return {'component': component, 'text': text[offset:end], 'offset': offset,
            'next': end if end < len(text) else None, 'size': len(text)}


def pip_command(folder) -> list[str]:
    """Run the pip a host app keeps in `folder` (its `pip` package) with this Python, isolated from the environment.

    `-B`: no bytecode is written beside pip. The folder is inside the signed app, and `-I` ignores
    PYTHONDONTWRITEBYTECODE; a file added there breaks the app's signature."""
    return [sys.executable, '-I', '-B', str(Path(folder).expanduser() / 'pip')]


def offer_included(manager: ComponentManager, folder) -> list[str]:
    """Offer every component the host app ships in `folder` (each subfolder's component.json `offer`)."""
    offered = []
    if not folder:
        return offered
    root = Path(folder).expanduser()
    for item in sorted(root.iterdir()) if root.is_dir() else ():
        description = item / 'component.json'
        if not description.is_file():
            continue
        try:
            entry = json.loads(description.read_text(encoding='utf-8'))['offer']
            manager.offer_included(entry, item)
            offered.append(entry['id'])
        except (OSError, ValueError, KeyError, TypeError, ManagerError) as error:
            manager.state.record_event('included_refused', None, folder=item.name, reason=str(error)[:300])
    return offered


class MasManager(Pulser):
    PIT_TYPE = 'Agent'

    def __init__(self, config, *, manager: ComponentManager | None = None, **kwargs):
        config = dict(config)
        kwargs.setdefault('name', config.get('name') or 'Retis MAS Manager')
        kwargs.setdefault('supported_pulses', [definition()])
        super().__init__(config={**config, 'plaza_url': ''}, auto_register=False, **kwargs)
        self.raw_config = {**self.raw_config, **config}
        parts = config.get('parts_list') or {}
        self.parts_source = {key: parts[key] for key in ('url', 'file') if parts.get(key)}
        keys = {key_id: base64.b64decode(value) for key_id, value in (parts.get('keys') or {}).items()}
        # `package_folder` (tests, offline installs): packages come from a folder; signature and checksums still hold.
        from prompits.components.installer import folder_opener
        options = {'opener': folder_opener(Path(parts['package_folder']))} if parts.get('package_folder') else {}
        # A desktop app keeps pip outside its Python's import path (`pip_folder`): only the manager runs it.
        if config.get('pip_folder'):
            options['pip'] = pip_command(config['pip_folder'])
        self.manager = manager or ComponentManager(Path(config['components_root']).expanduser(), keys, **options)
        self.included = offer_included(self.manager, config.get('included_components'))
        self.lock = threading.RLock()
        self.jobs: dict[str, dict] = {}
        self.jobs_lock = threading.Lock()   # one request at a time decides whether a component's job starts
        # Start, stop, restart, remove and roll back answer when they are done, which can take a while (a program
        # gets time to stop; removing deletes its libraries): until then its row says what is happening.
        self.operations: dict[str, dict] = {}
        self.parts_check = {'checked_at': None, 'error': ''}
        # Desktop notifications programs here ask for (`mas_notify`): when the latest were shown, for the limit.
        self.show_notification = show_notification
        self.notified: list[float] = []
        self.notify_lock = threading.Lock()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self.resource = None   # this manager's local-resource listener, once it runs
        # Paired devices (devices.py) and the LAN door they use (door.py), once `__main__.serve` sets them up.
        self.devices: D.Devices | None = None
        self.door = None
        # This computer on a Plaza (plaza_link.py), once `__main__.serve` sets it up.
        self.plaza_link = None
        # A component's setting that chooses one of the sites this computer is linked to lists them from its links now
        # (`options_from: sites`), never from a list of its own.
        try:
            self.manager.site_options = self.linked_sites
        except AttributeError:  # a stand-in manager without the hook
            pass
        # The owner's other computers this Manager pairs with, on this network or through Plaza (computers.py), once it runs.
        self.computers = None
        self.remote_slots = threading.BoundedSemaphore(REMOTE_AT_ONCE)

    # ----- background work
    def run_background(self):
        """Adopt or start components, then check them every few seconds and the parts list once a day."""
        with self.lock:
            expect_key(self.manager)
            self.manager.resume()
        self._thread = threading.Thread(target=self._loop, name='mas-manager', daemon=True)
        self._thread.start()

    def stop_background(self):
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=10)

    def _loop(self):
        last_check = 0.0
        while not self._stop.is_set():
            if self.parts_source and time.time() - last_check >= CHECK_EVERY_SECONDS:
                last_check = time.time()
                self.check_updates()
            with self.lock:
                try:
                    self.manager.tick()
                except Exception as error:  # one bad tick never stops the supervisor
                    self.manager.state.record_event('tick_failed', None, reason=str(error)[:300])
            self._stop.wait(TICK_SECONDS)

    def linked_sites(self) -> list[dict]:
        """The sites this computer is linked to now, in its links' order, each by its address and named by its host: what
        a component's site setting offers (Alvin, 2026-12-17: "the site list should come from plaza, not predefined")."""
        from urllib.parse import urlsplit
        links = self.plaza_link
        if links is None:
            return []
        with links.lock:
            sites = [str(site) for site in links.state.get('sites') or [] if site]
        return [{'value': site, 'name': urlsplit(site).netloc or site} for site in sites]

    def check_updates(self) -> dict:
        if not self.parts_source:
            # The desktop app ships its components: their updates come with new app versions, not from a parts list.
            return {'configured': False}
        try:
            if 'file' in self.parts_source:
                envelope = json.loads(Path(self.parts_source['file']).expanduser().read_text(encoding='utf-8'))
            else:
                with https_opener(self.parts_source['url']) as response:
                    data = response.read(PARTS_LIST_LIMIT + 1)
                if len(data) > PARTS_LIST_LIMIT:
                    raise ManagerError('The parts list is larger than allowed.')
                envelope = json.loads(data)
            result = self.manager.accept_parts_list(envelope, level=self.parts_list_level())
            self.parts_check = {'checked_at': time.time(), 'error': ''}
            return result
        except Exception as error:
            self.parts_check = {'checked_at': time.time(), 'error': str(error)[:300]}
            return {'error': self.parts_check['error']}

    def parts_list_level(self) -> str:
        """The signatures a parts list needs here: standard, Ed25519 (components/parts_list.py)."""
        return 'standard'

    def _job(self, component_id: str, kind: str, work):
        """Downloads run beside everything else; only the switch takes the run lock."""
        with self.jobs_lock:
            running = self.jobs.get(component_id) or {}
            if running.get('state') == 'running':
                if running['kind'] == kind:
                    # Asked again while it runs (a second press, another page): nothing to do, and not an error.
                    # The answer names the job that runs; this request started nothing.
                    return {'accepted': True, 'already_running': True, 'component': component_id, 'job': dict(running)}
                return {'error': f"{component_id} is already being {JOB_DONE[running['kind']]}."}
            # `step` says what it does now (download, waiting for another task, install, start), so the page says more
            # than Pending for the minute and a half one can take (#730, #904).
            job = self.jobs[component_id] = {'kind': kind, 'state': 'running', 'started_at': time.time(), 'error': '',
                                             'step': 'download'}

        def run():
            work.step = lambda name: job.update(step=name)
            # Its start is an event too (install_started, update_started), so Recent events shows when it began as well as
            # when it ended (before, Recent events showed only 安裝完成).
            self.manager.state.record_event(f'{kind}_started', component_id)
            try:
                work()
                job['state'] = 'done'
            except Exception as error:
                job.update(state='failed', error=str(error)[:300])
            job['ended_at'] = time.time()
            # Recorded too, so a problem report shows when the row stopped saying Pending (install_done, update_failed).
            detail = {'seconds': round(job['ended_at'] - job['started_at'], 1), **({'error': job['error']} if job['error'] else {})}
            self.manager.state.record_event(f"{kind}_{job['state']}", component_id, **detail)
        threading.Thread(target=run, name=f'mas-{kind}-{component_id}', daemon=True).start()
        return {'accepted': True, 'component': component_id, 'job': dict(job)}

    # ----- the pulse
    @staticmethod
    def _envelope(input_data):
        """(operation, parameters, receipt) of one call, each checked against its own schema."""
        if not isinstance(input_data, dict):
            raise HTTPException(422, 'Choose the manager operation with object input.')
        try:
            value = check(ENVELOPE, {key: item for key, item in input_data.items() if key != '_caller'})
            operation = value['operation']
            if operation not in SCHEMAS:
                raise ValueError('Unknown operation ' + operation)
            parameters = check(SCHEMAS[operation], value['parameters'])
        except ValueError as error:
            raise HTTPException(422, str(error))
        parameters.pop('host', None)
        # The Terminal's view channel matches each answer to its call by `channel_receipt`.
        return operation, parameters, {'request_key': value['request_key'], 'channel_receipt': value['request_key']}

    @staticmethod
    def _answer(operation, receipt, work):
        try:
            return {'operation': operation, 'response': work(), **receipt}
        except ManagerError as error:
            return {'operation': operation, 'error': str(error), **receipt}
        except HTTPException as error:
            return {'operation': operation, 'error': str(error.detail), **receipt}

    # A MAS Manager belongs to one Terminal (phemacast/network/binding.py; Alvin, 2026-12-13: "it should be bound to the
    # terminal, no other terminal should open other terminal's mas manager"). Once its local resource checks that
    # Terminal's notes (`serve` sets `bound`), a call from this computer manages it only with that note; the operations
    # its components use (LOCAL_OPERATIONS) stay open to this computer's programs.
    bound = False

    def local_pulse_data(self, input_data, pulse_name, caller):
        """One call from this computer through the local resource, with who asked (`service.py`)."""
        operation = input_data.get('operation') if isinstance(input_data, dict) else None
        if self.bound and operation not in LOCAL_OPERATIONS and not (caller or {}).get('account'):
            raise HTTPException(403, OTHER_TERMINAL)
        return self.get_pulse_data(input_data=input_data, pulse_name=pulse_name)

    def get_pulse_data(self, input_data=None, pulse_name=None, pulse_address=None, output_schema=None):
        name = pulse_name or (pulse_address.removeprefix('attas:') if pulse_address else NAME)
        if name != NAME:
            raise HTTPException(422, 'Choose the manager operation with object input.')
        operation, parameters, receipt = self._envelope(input_data)
        return self._answer(operation, receipt, lambda: self.dispatch(operation, parameters))

    # ----- paired devices
    def device_dispatch(self, device: str, input_data, door,
                        ) -> dict:
        """One call of the Manager's page from a paired device (through the door): only DEVICE_OPERATIONS, and only for
        components the owner switched on for devices. A device sees them; managing them (start, stop, logs, settings,
        updates, installs) is this computer's (Alvin, 2026-12-06, P2)."""
        operation, parameters, receipt = self._envelope(input_data)
        if operation not in DEVICE_OPERATIONS:
            return {'operation': operation, 'error': 'Only the owner can do that, on this computer.', **receipt}
        extra = {}
        return self._answer(operation, receipt,
                            lambda: self._device_operation(device, operation, parameters, door, **extra))

    def _device_operation(self, device, operation, parameters, door,
                          ):
        devices, component = self.devices, parameters.get('component')
        if operation == 'mas_device_push':
            on = parameters['on'] and parameters.get('token') and parameters.get('grant')
            if parameters['on'] and not on:
                raise ManagerError('Send the push token and its grant to turn pushes on.')
            return devices.set_push(device, parameters.get('token') if on else None, parameters.get('grant') if on else None)
        if operation == 'mas_status':
            status = self.status(parameters.get('language', 'en'))
            visible = {cid for cid in door._installed() if devices.visible(device, cid)}
            status['components'] = [row for row in status['components'] if row['id'] in visible]
            status['events'] = [event for event in status['events'] if event.get('component') in visible]
            status['alerts'], status['disk'] = [], {}
            status['device'] = {'role': devices.role_label(device), 'install': False}
            return status
        if operation in D.INSTALL_OPERATIONS:
            raise ManagerError('Installs happen only on this computer.')
        if not component or component in door.never_shared() or not devices.visible(device, component):
            raise ManagerError('That component is not shared with this device.')
        if operation != 'mas_notices':
            raise ManagerError('Only this computer manages its components.')
        return self.dispatch(operation, parameters)

    def owner_devices(self, operation: str, parameters: dict) -> dict:
        """The owner's decisions about paired devices, from the Manager's page on this computer."""
        devices, door = self.devices, self.door
        if devices is None or door is None:
            raise ManagerError('Paired devices are not available in this Manager.')
        try:
            if operation == 'mas_device_approve':
                both = parameters.get('both') is True
                own = (paired.b64(paired.public_raw(self.computers.pairings.key()))
                       if both and self.computers is not None else None)
                devices.approve(parameters['device'], both=both, files=parameters.get('files') is True, own_key=own)
                if both:
                    self.pair_back(parameters['device'])
            elif operation == 'mas_device_pair_back':
                if devices.back(parameters['device']) is None:
                    raise ManagerError('That device is not paired both ways.')
                self.pair_back(parameters['device'])
            elif operation == 'mas_device_files':
                devices.set_files(parameters['device'], parameters['on'])
            elif operation == 'mas_files_to':
                component = parameters['component']
                if component is not None:
                    door.describe_now(component)
                    if component not in door.asset_storages():
                        raise ManagerError('Choose an AssetStorage that runs on this computer.')
                devices.set_files_to(component)
            elif operation == 'mas_device_deny':
                devices.deny(parameters['device'])
            elif operation == 'mas_notice_seen':
                devices.notice_seen()
            elif operation == 'mas_device_revoke':
                devices.revoke(parameters['device'])
            elif operation == 'mas_device_rename':
                devices.rename(parameters['device'], parameters['name'])
            elif operation == 'mas_sharing':
                devices.set_sharing(parameters['on'])
                door.follow_sharing()
                # This computer on the LAN at once, or off it (lan.py).
                from . import lan
                lan.follow(self, self.devices.manager_id)
            elif operation == 'mas_component_share':
                component = parameters['component']
                if component in door.never_shared() or component not in door._installed():
                    raise ManagerError('That program is not shared with devices.')
                # A component that never ran yet has the defaults' levels; one whose declaration is unreadable has none.
                devices.share(component, parameters['on'], door.describe_now(component)[1] if parameters['on'] else None)
            elif operation.startswith('mas_plaza_'):
                link = self.plaza_link
                if link is None:
                    raise ManagerError('Plaza is not available in this Manager.')
                try:
                    if operation == 'mas_plaza_connect':
                        link.connect(parameters['site'])
                    elif operation == 'mas_plaza_disconnect':
                        link.disconnect(parameters.get('site'), by_owner=True)
                    elif operation == 'mas_plaza_location':
                        link.set_location(parameters['location'])
                        self.tell_computer()
                    else:
                        link.share(parameters['component'], parameters['on'])
                except (ValueError, RuntimeError) as error:
                    raise ManagerError(str(error)) from error
        except D.DeviceError as error:
            raise ManagerError(str(error)) from error
        return self.devices_view()

    def relay_devices(self, operation: str, parameters: dict) -> dict:
        """The Sharing tab's devices on Plaza: those that use this computer through the relay on one site, and the
        owner's decisions about them; and the Plaza agents the owner lets use a component (B1). Plaza decides and keeps them (docs/spec/pipeline-access.md); the Manager asks as
        the owner, through the site's link, and answers Plaza's list as it is after each decision."""
        link = self.plaza_link
        if link is None:
            raise ManagerError('Plaza is not available in this Manager.')
        site = parameters['site']
        try:
            if operation == 'mas_relay_agent_find':
                return link.owner_step(site, lambda plaza: plaza.find_agents(parameters['text']))
            if operation == 'mas_relay_agent':
                return link.owner_step(site, lambda plaza: plaza.let_agent_use(parameters['component'], parameters['agent'],
                                                                                parameters['on']))
            if operation == 'mas_relay_agents':
                return link.owner_step(site, lambda plaza: plaza.agents_let_in())
            if operation == 'mas_relay_limit':
                return link.relay_devices(site, 'PUT', body={'limit': parameters['limit']})
            if operation == 'mas_relay_device':
                if parameters.get('remove'):
                    return link.relay_devices(site, 'DELETE', handle=parameters['device'])
                return link.relay_devices(site, 'PUT', handle=parameters['device'], body={'state': parameters['state']})
            return link.relay_devices(site)
        except (ValueError, RuntimeError) as error:
            raise ManagerError(str(error)) from error

    def devices_view(self) -> dict:
        """Everything the page's Devices tab shows: sharing, the door, waiting requests with their codes, paired
        devices, and whether each component is shared with devices and on Plaza."""
        devices, door = self.devices, self.door
        components = []
        for cid in door._installed():
            on_plaza = bool(self.plaza_link and self.plaza_link.is_shared(cid))
            components.append({'component': cid, 'shared': devices.shared(cid), 'on_plaza': on_plaza,
                               # What it runs for itself that this computer's Plazas know as its child agents.
                               'children': child_agents.names(self.plaza_link, cid) if on_plaza else []})
        plaza = self.plaza_link.status() if self.plaza_link else None
        # The AssetStorages here that can keep the files your other computers send (files.py), as each said last.
        stores = [{'component': cid, 'name': door.component_name(cid)} for cid in getattr(door, 'asset_storages', list)()]
        view = {**devices.listing(), 'door': door.summary(), 'components': components, 'plaza': plaza,
                'fileStores': stores,
                # Where Windows may ask about its firewall once sharing opens the door.
                **({'firewall': 'windows'} if sys.platform == 'win32' else {})}
        return view


    def tell_computer(self, component: str | None = None):
        """Tell each installed component (or one) this computer's name as its owner gave it (the Sharing tab), else its
        host name: `retis-computer.json` in its state folder (prompits/components/computer.py), so Local Chat names its
        models' place as this page does. Written at each start and whenever the owner renames the computer."""
        from prompits.components import computer
        from .plaza_link import computer_name
        link = self.plaza_link
        name = (link.computer() if link is not None and hasattr(link, 'computer') else '') or computer_name()
        records = self.manager.state.read().get('components') or {}
        for cid in [component] if component else sorted(records):
            try:
                computer.write(self.manager.layout.data_dir(cid), name)
            except Exception as error:  # one component's folder never stops the others
                LOG.warning("Could not tell %s this computer's name: %s", cid, error)

    def dispatch(self, operation: str, parameters: dict):
        component = parameters.get('component')
        if operation in RELAY_OPERATIONS:
            return self.relay_devices(operation, parameters)
        if operation in ('mas_computers', 'mas_computer_pair', 'mas_computer_forget', 'mas_computer_confirm',
                         'mas_computer_send_file'):
            return self.other_computers(operation, parameters)
        if operation == 'mas_manager_name':
            return self.rename(parameters['name'])
        if operation == 'mas_folders':
            # The owner's settings form browses this computer's folders; it never types a path (Alvin, 2026-12-14).
            return self.manager.folders(parameters.get('path'), files=parameters.get('files') is True,
                                        hidden=parameters.get('hidden') is True)
        if operation == 'mas_setting_options':
            return self.manager.setting_options(component, parameters['field'], parameters.get('values') or {},
                                                language=parameters.get('language', 'en'), item=parameters.get('item'),
                                                refresh=parameters.get('refresh') is True)
        if operation == 'mas_setting_fix':
            return self.manager.setting_fix(component, parameters['field'], parameters['fix'], parameters['rows'],
                                            language=parameters.get('language', 'en'))
        if operation in OWNER_OPERATIONS:
            return self.devices_view() if operation == 'mas_devices' and self.devices and self.door else \
                self.owner_devices(operation, parameters)
        if operation == 'mas_status':
            status = self.status(parameters.get('language', 'en'))
            # The owner's page shows the one-time note about the open version until the owner closes it (P7).
            if self.devices is not None and self.devices.notice:
                status['notice'] = self.devices.notice
            return status
        if operation == 'mas_check_updates':
            result = self.check_updates()
            if result.get('error'):
                raise ManagerError(result['error'])
            return result
        if operation == 'mas_logs':
            count = parameters.get('lines', 200)
            return {'component': component, 'lines': self.manager.logs(component, count),
                    'data_lines': self.manager.data_logs(component, count)}
        if operation == 'mas_download_data':
            with self.lock:
                return self.manager.download_data(component, parameters['data'])
        if operation == 'mas_stop_download':
            with self.lock:
                return self.manager.stop_download(component)
        if operation == 'mas_notices':
            return notices_page(component, self.manager.notices_text(component), parameters.get('offset', 0))
        if operation == 'mas_report':
            # The Terminal this manager runs for the desktop app adds its own report: its log is not a component log.
            return self.manager.report(extra={'manager': self.name, 'parts_list': self.parts_check},
                                       attachments=terminal_report(self.manager))
        terms = parameters.get('accept_terms', [])
        if operation == 'mas_install':
            def install():
                self.manager.download(component, accept_terms=terms)
                install.step('waiting')
                with self.lock:
                    install.step('install')
                    self.manager.install(component, accept_terms=terms)
                    # Installing is asking for it: a program the manager runs starts at once.
                    if self.manager.supervisor.component(component).run is not None:
                        install.step('start')
                        self.manager.start(component)
            return self._job(component, 'install', install)
        if operation == 'mas_update':
            def update():
                self.manager.download(component, accept_terms=terms)
                update.step('waiting')
                with self.lock:
                    update.step('install')
                    self.manager.update(component, restart=parameters.get('restart', True), accept_terms=terms)
            return self._job(component, 'update', update)
        if operation == 'mas_settings':
            # Saving restarts a running component, which the page shows as a restart.
            if component in self.operations:
                raise ManagerError(f'{component} is already being changed.')
            self.operations[component] = {'kind': 'restart', 'started_at': time.time()}
            try:
                with self.lock:
                    return self.manager.configure(component, parameters['values'])
            finally:
                self.operations.pop(component, None)
        if operation == 'mas_notify':
            return self.notify(parameters['title'], parameters.get('body', ''), sender=parameters['sender'],
                               destinations=parameters.get('destinations'), style=parameters.get('style', DEFAULT_STYLE),
                               brief=parameters.get('brief'), cap=parameters.get('cap', 'none'),
                               account=parameters.get('account', ''), site=parameters.get('site', ''))
        if operation == 'mas_notify_destinations':
            link = self.plaza_link
            if link is None or not hasattr(link, 'linked_destinations'):
                raise ManagerError('Plaza is not available in this Manager.')
            try:
                rows = link.linked_destinations()
            except ValueError as error:
                raise ManagerError(str(error)) from error
            # How many paired phones take this program's pushes now, so its form ticks Paired phone only when one does.
            # Never which phones.
            devices = self.devices
            return {'destinations': rows, 'phones': len(devices.push_targets(parameters['sender'])) if devices is not None else 0}
        if operation == 'mas_terminal_key':
            # Its key goes only to its own Terminal, which reads it from this MAS Manager's folder (binding.py); a
            # Terminal from before that asked here.
            raise ManagerError(OTHER_TERMINAL)
        if operation == 'mas_device_push':
            raise ManagerError('A paired device turns its own pushes on or off.')
        if operation == 'mas_read_plaza':
            return self.read_plaza(parameters['read'], parameters.get('refs') or [], parameters.get('request'),
                                   sender=parameters['sender'])
        if operation in ('mas_remote_components', 'mas_remote_call', 'mas_file_send'):
            return self.remote(operation, parameters)
        if operation == child_agents.NAME:
            return child_agents.call(self, parameters)
        if operation == child_agents.SITES:
            return child_agents.sites(self, parameters)
        if operation in RUN_OPERATIONS:
            kind = operation.removeprefix('mas_')
            if component in self.operations:
                raise ManagerError(f'{component} is already being changed.')
            self.operations[component] = {'kind': kind, 'started_at': time.time()}
            try:
                with self.lock:
                    if operation == 'mas_remove':
                        removed = self.manager.remove(component, keep_data=parameters.get('keep_data', True))
                        child_agents.removed(self.plaza_link)
                        return removed
                    return getattr(self.manager, kind)(component)
            finally:
                self.operations.pop(component, None)
        raise ManagerError('Unknown operation ' + operation)

    def notify(self, title: str, body: str, *, sender: str = '', destinations=None, style: str = DEFAULT_STYLE,
               brief=None, cap: str = 'none', account: str = '', site: str = '') -> dict:
        """A notification for a program on this computer (`mas_notify`), at most NOTIFY_LIMIT a minute from every
        program together. Nothing of it is kept.

        - `desktop`: shown here with its full text, which stays on this computer.
        - `phone`: each paired phone that turned pushes on and sees the sender gets Plaza's fixed push, through this
          computer's Plaza link: nothing of the title or body goes with it; the phone reads them from this computer.
        - `line`, `email`, or the delivery agent's ids for the owner's linked ones: through the link to the
          site's delivery agent, carrying the lower of `style` and `cap` (phemacast/core/notices.py `chosen`), so text
          the notice's sources keep on the computer never reaches the link.

        Without `destinations`: the desktop and the phones, as before release 0.3. The answer says each destination's
        state when the caller named them."""
        named = destinations is not None
        asked = list(dict.fromkeys(destinations or ('desktop', 'phone')))
        off = [item for item in asked if item in OFF_COMPUTER or DESTINATION_ID.fullmatch(str(item))]
        with self.notify_lock:
            now = time.time()
            self.notified = [at for at in self.notified if now - at < 60]
            if len(self.notified) >= NOTIFY_LIMIT:
                raise ManagerError('Too many notifications this minute; try again shortly.')
            shown = 'desktop' in asked and bool(self.show_notification(title, body, 'Retis MAS Manager'))
            if 'desktop' in asked and not shown and not off:
                raise ManagerError('This computer has no notifier the Manager can use.')
            self.notified.append(now)
        states: dict[str, str] = {}
        if 'desktop' in asked:
            states['desktop'] = 'shown' if shown else 'failed'
        pushed = self.push_devices(sender) if sender and 'phone' in asked else 0
        if 'phone' in asked:
            states['phone'] = 'pushed' if pushed else 'not-linked'
        if off:
            states.update(self.deliver_off(off, sender, style, cap, title, body, brief, account=account, site=site))
        answer = {'status': 'shown' if shown else 'passed on', **({'pushed': pushed} if pushed else {})}
        return {**answer, 'destinations': states} if named else answer

    def deliver_off(self, off, sender, style, cap, title, body, brief, *, account='', site='') -> dict:
        """The off-computer part of `notify`: what may leave, handed to the link. 'offline' without a link."""
        link = self.plaza_link
        if link is None or not hasattr(link, 'deliver'):
            return {key: 'offline' for key in off}
        used, title, body = chosen(style, cap, title, body, brief)
        name = 'Retis Terminal' if sender == 'terminal' else ' '.join(part.capitalize() for part in sender.split('-'))
        message = {'destinations': off, 'style': used, 'from': name[:60]}
        if used != 'none':
            message.update(title=title, body=body)
        return link.deliver(message, account=account, site=site)

    def push_devices(self, sender: str) -> int:
        """Start the fixed push to each paired device that asked for them and sees `sender`; how many were started.
        A token Apple no longer knows is forgotten."""
        devices, link = self.devices, self.plaza_link
        if devices is None or link is None or not hasattr(link, 'push'):
            return 0
        started = 0
        for device, token, grant in devices.push_targets(sender):
            def done(status, device=device, token=token):
                if status == 'gone':
                    devices.push_gone(device, token)
            if link.push(token, grant, done):
                started += 1
        return started

    def read_plaza(self, kind: str, refs: list, request=None, *, sender: str = '') -> dict:
        """A read through this computer's Plaza link for a program here (`mas_read_plaza`): the Data Consultants'
        mappings, model definitions, a plan for a source here, or a calculation over the rows the program sends.
        Nothing of it is kept here."""
        if kind == 'models' and not refs:
            raise ManagerError('Name the models to read.')
        link = self.plaza_link
        if link is None:
            raise ManagerError('Plaza is not available in this Manager.')
        if kind == 'calculate':
            # The rows come with the call, so the Calculator answers from them alone, naming the program that sent them.
            request = {**request, 'result_type': request.get('result_type', 'scalar'),
                       'data_source': {'agent_id': sender, 'pulse_name': 'supplied-rows'}}
        try:
            return link.read(kind, refs, request=request)
        except (ValueError, RuntimeError) as error:
            raise ManagerError(str(error)) from error

    def remote(self, operation: str, parameters: dict) -> dict:
        """For a program on this computer: every agent the owner's other computers, paired with this Manager, share with
        it (`mas_remote_components`), or one operation an agent there lists for its peers, sent through the pairing
        (`mas_remote_call`, computers.py), whichever agent it is (docs/plans/agents-across-computers.md, P1), on this
        network or through Pipeline (P3). That computer's door decides again (D1: no roles on the same network in the
        open version, its roles with roles on; through Pipeline, Plaza's grant by role in either edition); nothing is
        kept here."""
        computers = self.computers
        if computers is None:
            raise ManagerError('This Manager pairs with no other computers.')
        if operation == 'mas_remote_call':
            # Only an operation the sender declares it calls there (`meta.remote_calls`), as `mas_site_call` checks.
            sender = parameters['sender']
            if parameters['operation'] not in D.remote_calls(self._served(sender)):
                raise ManagerError(f"{sender} does not declare {parameters['operation']} among the calls it makes on "
                                   'your other computers.')
        if operation == 'mas_file_send':
            # Files too: only a program that declares it sends them (`meta.sends_files`; files.py).
            sender = parameters['sender']
            if not D.sends_files(self._served(sender)):
                raise ManagerError(f'{sender} does not declare that it sends files to your other computers.')
        if not self.remote_slots.acquire(blocking=False):
            raise ManagerError(REMOTE_BUSY)
        try:
            if operation == 'mas_remote_components':
                # The agents they share, and how each computer is reached now (`computers`; Files' place menu says so).
                return computers.reach(parameters.get('components') or [])
            if operation == 'mas_file_send':
                LOG.info('%s sends a file to another computer', parameters['sender'])
                return computers.send_file(parameters['computer'], parameters['path'], parameters.get('note') or '')
            LOG.info('%s calls %s on another computer: %s', parameters['sender'], parameters['component'], parameters['operation'])
            return computers.call(parameters['computer'], parameters['component'], parameters['operation'],
                                  parameters.get('parameters') or {})
        except TimeoutError:
            raise ManagerError("That computer didn't answer in time.") from None
        except (ValueError, RuntimeError) as error:
            raise ManagerError(str(error)) from error
        finally:
            self.remote_slots.release()

    def _served(self, sender: str) -> dict:
        """The descriptor a program on this computer serves it, read through the door now (`door.describe`)."""
        import asyncio
        door = self.door
        if door is None or door.loop is None or not door.loop.is_running():
            raise ManagerError('The Manager is starting; try again in a moment.')
        try:
            return asyncio.run_coroutine_threadsafe(door.describe(sender), door.loop).result(6)[1]
        except Exception as error:  # not running, or not answering
            raise ManagerError(f'{sender} is not answering on this computer.') from error

    def pair_back(self, device: str):
        """Pair with a computer the owner approved here both ways, in the background: that computer approves it by
        itself once its owner confirms the first pairing there. Why it didn't go shows on the device's row, with Try
        again (`mas_device_pair_back`)."""
        back, computers = self.devices.back(device), self.computers
        if back is None:
            return

        def run():
            try:
                if computers is None:
                    raise ManagerError('This Manager pairs with no other computers.')
                computers.pair_back(back['manager'], back['pin'], at=back.get('at'), name=back['name'])
                self.devices.back_result(device, None)
            except Exception as error:  # the owner's page says why, and offers to try again
                self.devices.back_result(device, str(error) or 'That computer did not answer.')
        threading.Thread(target=run, name='mas-pair-back', daemon=True).start()

    def other_computers(self, operation: str, parameters: dict) -> dict:
        """The owner's page: the Managers on this network or through Plaza, and the computers asked or paired (`mas_computers`), asking
        one to pair (`mas_computer_pair`; its owner approves the code there), confirming it here (`mas_computer_confirm`)
        and forgetting one."""
        computers = self.computers
        if computers is None:
            raise ManagerError('This Manager pairs with no other computers.')
        try:
            if operation == 'mas_computers':
                return computers.listing()
            if operation == 'mas_computer_pair':
                answer = computers.pair(parameters['manager'])
                if self.devices is not None:
                    self.devices.back_asked(parameters['manager'])  # a failed pairing back with it no longer shows
                return answer
            if operation == 'mas_computer_confirm':
                return computers.confirm(parameters['manager'])
            if operation == 'mas_computer_send_file':
                return computers.start_sending(parameters['manager'], parameters['path'])
            return computers.forget(parameters['manager'])
        except TimeoutError:
            raise ManagerError("That computer didn't answer in time.") from None
        except (ValueError, RuntimeError) as error:
            raise ManagerError(str(error)) from error
        except (OSError, httpx.HTTPError):
            # Never the library's own error (#1003): the page says it in the owner's language.
            raise ManagerError(NOT_REACHED) from None

    def status(self, language: str = 'en') -> dict:
        parts = self.manager.state.read().get('parts_list') or {}
        overview = self.manager.overview(language=language)
        rows = overview['components']
        for row in rows:
            job = self.jobs.get(row['id'])
            if job:
                row['job'] = dict(job)
                if job.get('state') == 'running':
                    # How long it has run, counted here so a device whose clock differs shows it right.
                    row['job']['seconds'] = max(0, int(time.time() - job['started_at']))
            changing = self.operations.get(row['id'])
            if changing:
                row['operation'] = dict(changing)
        return {
            # The name the owner gave this computer (Sharing tab), else its host name.
            'host': {'name': (getattr(getattr(self, 'plaza_link', None), 'computer', None) or platform.node)(),
                     'platform': self.manager.platform},
            # This MAS Manager's own name, when it has one (`rename`).
            'manager': self.manager_name(),
            # Its own version, from the build it came with ('' run from a checkout).
            'version': own_version(),
            'parts_list': {'sequence': parts.get('sequence'), 'issued_at': parts.get('issued_at'),
                           'publisher': parts.get('publisher'), 'signed_level': parts.get('signed_level') or '',
                           'required_level': self.parts_list_level(), **self.parts_check,
                           'configured': bool(self.parts_source)},
            'components': rows,
            'disk': overview['disk'],
            'alerts': overview['alerts'],
            'events': self.manager.events(since=time.time() - 3 * 86400)[-30:],
        }

    # ----- this MAS Manager's own name (Alvin, 2026-12-13: "solve the problem to let multiple MAS mangers has their
    # own components"). Several MAS Managers may run on one computer, each with its own components (a folder each);
    # a name tells them apart in this computer's Terminals: "Retis MAS Manager · <name>", and each component under the
    # MAS Manager that runs it. It lives in the local resource settings (manager.json), whose advert says it again
    # within seconds of a change (phemacast.network.service keep_advertised). A MAS Manager with no name shows as before.
    def _manager_settings(self) -> Path:
        folder = getattr(self, 'state_folder', None)
        if folder is None:
            raise ManagerError('This MAS Manager cannot be named here.')
        return Path(folder) / 'manager.json'

    def manager_name(self) -> dict:
        """{name, owner (the owner gave it here), default (the one its launcher gives)}, each '' or False when none."""
        from phemacast.network.discovery import label_text
        try:
            network = json.loads(self._manager_settings().read_text(encoding='utf-8'))['local_network']
        except (ManagerError, OSError, ValueError, KeyError, TypeError):
            return {'name': '', 'owner': False, 'default': ''}
        return {'name': label_text(network.get('label')), 'owner': network.get('labelByOwner') is True,
                'default': label_text(network.get('labelDefault'))}

    def rename(self, name: str) -> dict:
        """Name this MAS Manager (the owner, on its page); empty gives it back the name its launcher gives, if any."""
        from phemacast.network.configure import write
        from phemacast.network.discovery import LABEL_CHARS, label_text
        given = str(name or '').strip()
        if len(given) > LABEL_CHARS or any(ord(c) < 32 for c in given):
            raise ManagerError(f'Give this MAS Manager a name of up to {LABEL_CHARS} characters.')
        path = self._manager_settings()
        with self.lock:
            document = json.loads(path.read_text(encoding='utf-8'))
            network = document['local_network']
            if given:
                network.update(label=given, labelByOwner=True)
            else:
                network['labelByOwner'] = False
                network['label'] = label_text(network.get('labelDefault'))
            write(path, document)
        return self.manager_name()


MasManagerAgent = MasManager
