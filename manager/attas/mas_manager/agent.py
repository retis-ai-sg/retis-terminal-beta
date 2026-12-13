"""Retis MAS Manager: installs, updates, runs and watches Retis components on the user's computer.

It runs in the background from login as a local resource on this computer: it listens on 127.0.0.1, Bonjour
announces it, and this computer's Terminal uses it at once, with no sign-in or pairing. It manages this computer
only. It keeps only its own records: installed versions, running processes and a few days of events. It never sees
the user's Terminal data, vendor keys or Plaza sign-in.
"""
from __future__ import annotations

import base64
import json
import logging
import platform
import sys
import threading
import time
from pathlib import Path

from fastapi import HTTPException
from phemacast.agents.pulser import Pulser
from prompits.components.installer import https_opener
from prompits.components.manager import ComponentManager, ManagerError
from prompits.components.notify import show as show_notification
from . import devices as D
from .contracts import DEVICE_OPERATIONS, ENVELOPE, LOCAL_OPERATIONS, NAME, OWNER_OPERATIONS, RELAY_OPERATIONS, SCHEMAS, check, definition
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
        # The owner's other computers this Manager pairs with on this network (computers.py), once it runs.
        self.computers = None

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
            job = self.jobs[component_id] = {'kind': kind, 'state': 'running', 'started_at': time.time(), 'error': ''}

        def run():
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
    def device_dispatch(self, device: str, input_data, door) -> dict:
        """One call of the Manager's page from a paired device (through the door): only DEVICE_OPERATIONS, and only for
        components the owner switched on for devices. A device sees them; managing them (start, stop, logs, settings,
        updates, installs) is this computer's (Alvin, 2026-12-06, P2)."""
        operation, parameters, receipt = self._envelope(input_data)
        if operation not in DEVICE_OPERATIONS:
            return {'operation': operation, 'error': 'Only the owner can do that, on this computer.', **receipt}
        return self._answer(operation, receipt, lambda: self._device_operation(device, operation, parameters, door))

    def _device_operation(self, device, operation, parameters, door):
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
                devices.approve(parameters['device'])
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
                        link.disconnect(parameters.get('site'))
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
        owner's decisions about them. Plaza decides and keeps them (docs/spec/pipeline-access.md); the Manager asks as
        the owner, through the site's link, and answers Plaza's list as it is after each decision."""
        link = self.plaza_link
        if link is None:
            raise ManagerError('Plaza is not available in this Manager.')
        site = parameters['site']
        try:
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
            components.append({'component': cid, 'shared': devices.shared(cid),
                               'on_plaza': bool(self.plaza_link and self.plaza_link.is_shared(cid))})
        plaza = self.plaza_link.status() if self.plaza_link else None
        view = {**devices.listing(), 'door': door.summary(), 'components': components, 'plaza': plaza}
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
        if operation in ('mas_computers', 'mas_computer_pair', 'mas_computer_forget'):
            return self.other_computers(operation, parameters)
        if operation == 'mas_manager_name':
            return self.rename(parameters['name'])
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
                with self.lock:
                    self.manager.install(component, accept_terms=terms)
                    # Installing is asking for it: a program the manager runs starts at once.
                    if self.manager.supervisor.component(component).run is not None:
                        self.manager.start(component)
            return self._job(component, 'install', install)
        if operation == 'mas_update':
            def update():
                self.manager.download(component, accept_terms=terms)
                with self.lock:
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
            return self.notify(parameters['title'], parameters.get('body', ''), sender=parameters['sender'])
        if operation == 'mas_terminal_key':
            # Its key goes only to its own Terminal, which reads it from this MAS Manager's folder (binding.py); a
            # Terminal from before that asked here.
            raise ManagerError(OTHER_TERMINAL)
        if operation == 'mas_device_push':
            raise ManagerError('A paired device turns its own pushes on or off.')
        if operation == 'mas_read_plaza':
            return self.read_plaza(parameters['read'], parameters.get('refs') or [], parameters.get('request'),
                                   sender=parameters['sender'])
        if operation in ('mas_remote_components', 'mas_remote_call'):
            return self.remote(operation, parameters)
        if operation in RUN_OPERATIONS:
            kind = operation.removeprefix('mas_')
            if component in self.operations:
                raise ManagerError(f'{component} is already being changed.')
            self.operations[component] = {'kind': kind, 'started_at': time.time()}
            try:
                with self.lock:
                    if operation == 'mas_remove':
                        return self.manager.remove(component, keep_data=parameters.get('keep_data', True))
                    return getattr(self.manager, kind)(component)
            finally:
                self.operations.pop(component, None)
        raise ManagerError('Unknown operation ' + operation)

    def notify(self, title: str, body: str, *, sender: str = '') -> dict:
        """A desktop notification for a program on this computer (`mas_notify`), at most NOTIFY_LIMIT a minute from
        every program together. Nothing of it is kept.

        Each paired phone that turned pushes on and sees the sender also gets Plaza's fixed push, through this
        computer's Plaza link: nothing of the title or body goes with it; the phone reads them from this computer."""
        with self.notify_lock:
            now = time.time()
            self.notified = [at for at in self.notified if now - at < 60]
            if len(self.notified) >= NOTIFY_LIMIT:
                raise ManagerError('Too many notifications this minute; try again shortly.')
            if not self.show_notification(title, body, 'Retis MAS Manager'):
                raise ManagerError('This computer has no notifier the Manager can use.')
            self.notified.append(now)
        pushed = self.push_devices(sender) if sender else 0
        return {'status': 'shown', **({'pushed': pushed} if pushed else {})}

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
        (`mas_remote_call`, computers.py), whichever agent it is (docs/plans/agents-across-computers.md, P1). That
        computer's door decides again (D1: no roles on the same network in the open version, its roles in enterprise);
        nothing is kept here."""
        computers = self.computers
        if computers is None:
            raise ManagerError('This Manager pairs with no other computers.')
        try:
            if operation == 'mas_remote_components':
                return {'components': computers.components(parameters.get('components') or [])}
            LOG.info('%s calls %s on another computer: %s', parameters['sender'], parameters['component'], parameters['operation'])
            return computers.call(parameters['computer'], parameters['component'], parameters['operation'],
                                  parameters.get('parameters') or {})
        except TimeoutError:
            raise ManagerError("That computer didn't answer in time.") from None
        except (ValueError, RuntimeError) as error:
            raise ManagerError(str(error)) from error

    def other_computers(self, operation: str, parameters: dict) -> dict:
        """The owner's page: the Managers on this network and the computers asked or paired (`mas_computers`), asking
        one to pair (`mas_computer_pair`; its owner approves the code there) and forgetting one."""
        computers = self.computers
        if computers is None:
            raise ManagerError('This Manager pairs with no other computers.')
        try:
            if operation == 'mas_computers':
                return computers.listing()
            if operation == 'mas_computer_pair':
                return computers.pair(parameters['manager'])
            return computers.forget(parameters['manager'])
        except TimeoutError:
            raise ManagerError("That computer didn't answer in time.") from None
        except (ValueError, RuntimeError) as error:
            raise ManagerError(str(error)) from error

    def status(self, language: str = 'en') -> dict:
        parts = self.manager.state.read().get('parts_list') or {}
        overview = self.manager.overview(language=language)
        rows = overview['components']
        for row in rows:
            job = self.jobs.get(row['id'])
            if job:
                row['job'] = dict(job)
            changing = self.operations.get(row['id'])
            if changing:
                row['operation'] = dict(changing)
        return {
            # The name the owner gave this computer (Sharing tab), else its host name.
            'host': {'name': (getattr(getattr(self, 'plaza_link', None), 'computer', None) or platform.node)(),
                     'platform': self.manager.platform},
            # This MAS Manager's own name, when it has one (`rename`).
            'manager': self.manager_name(),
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
