"""The devices the owner paired with this computer, and what each may do (Alvin, 2026-11-27).

A device (an iPhone, or another computer's Terminal) asks to pair through the Manager's LAN door (`door.py`); its
request waits here until the owner approves it in the Manager's page, with one fixed role: Viewer, Operator or Admin.
What a role may do is Plaza's role-based permission control, reused as it is (`prompits.core.access_roles`): this
Manager keeps its own `AccessRoles` store, whose owner is this computer, whose members are device ids, and whose
"agents" are this computer's components (plus `manager` for the Manager's own installs).

Each component's permission groups are the ones it declares in its descriptor (`meta.permission_groups`, as Plaza
agents declare theirs), and for anything it leaves out, two defaults: `Default: Read` (its data reads, Phemas, views
and streams) and `Default: Write` (every other operation, and any call that carries `supplied_data`, which a component
keeps). The Manager adds `Manager: Control` (start, stop, restart, logs) and `Manager: Configure` (settings, keys,
update, roll back, remove) to every component. A declared group may say `"level": "read"`; otherwise it counts as
write. Switching a component on for devices attaches the roles by level (Viewer: read; Operator: read, write and
control; Admin: everything); switching it off detaches them all, and the owner can change attachments in between.
An operation no group covers is refused: a device gets only what was attached for it.
"""
from __future__ import annotations

import json
import os
import secrets
import threading
import time
from pathlib import Path
from typing import Callable

from phemacast.network import paired
from prompits.core.access_roles import OWNER, ROLE, AccessRoles, decide_card, normalize_groups, requirements

THIS_COMPUTER = 'this-computer'
ROLES = ('Viewer', 'Operator', 'Admin')
MANAGER = 'manager'
PENDING_LIMIT = 20
PENDING_SECONDS = 86400
# When a device was last seen is written to disk at most once a minute a device (a request comes every few seconds while
# its Terminal is open), so it survives the Manager's restarts. How it came (this network, or Pipeline through Plaza) is
# written at once when it changes.
SEEN_SAVE_SECONDS = 60
# What a device may tell about itself when it asks to pair, beside its name and platform: its model ("iPhone 15 Pro"),
# its system ("iOS 18.1") and its Retis Terminal version. Each is optional, and one that isn't a short line is left out.
DETAILS = ('model', 'system', 'app_version')
# How a paired device's requests reach this computer.
VIA = ('network', 'pipeline')
# Pseudo-operations: the descriptor, a shipped Phema, a view file, and data a call supplies for the component to keep.
RESOURCE, PHEMAS, VIEWS, SUPPLIED = 'local/v2/resource', 'local/v2/phemas', 'local/v2/views', 'supplied_data'
DEFAULT_READS = ('data_spec', 'data_availability', 'data_fetch', 'schema_query')
READ, WRITE = 'Default: Read', 'Default: Write'
CONTROL, CONFIGURE, INSTALL = 'Manager: Control', 'Manager: Configure', 'Manager: Install'
CONTROL_OPERATIONS = ('mas_start', 'mas_stop', 'mas_restart', 'mas_logs', 'mas_download_data', 'mas_stop_download')
CONFIGURE_OPERATIONS = ('mas_settings', 'mas_update', 'mas_rollback', 'mas_remove')
INSTALL_OPERATIONS = ('mas_install', 'mas_check_updates')
LEVELS = ('read', 'write', 'control', 'configure')
# Which levels each role gets when a component is switched on for devices.
DEFAULT_LEVELS = {'Viewer': {'read'}, 'Operator': {'read', 'write', 'control'}, 'Admin': set(LEVELS)}
MANAGER_CARD = {'meta': {'permission_groups': [{'name': INSTALL, 'description': 'Install components and check for updates.',
                                                'operations': list(INSTALL_OPERATIONS)}]}}


class DeviceError(ValueError):
    """A pairing or device decision that can't be made (unknown device, a full queue, a wrong value)."""


def declared_groups(descriptor: dict):
    """What a component's descriptor declares: its `meta.permission_groups` (or its card's), or None."""
    for holder in (descriptor, descriptor.get('resource') if isinstance(descriptor.get('resource'), dict) else None):
        meta = holder.get('meta') if isinstance(holder, dict) and isinstance(holder.get('meta'), dict) else None
        if meta is not None and 'permission_groups' in meta:
            return meta['permission_groups']
    return None


def component_card(descriptor: dict) -> tuple[dict, dict]:
    """(card, {group: level}) for one component as its descriptor describes it: its declared groups, the defaults for
    what they leave out, and the Manager's own groups. A declaration that isn't valid makes a card that denies every
    device everything (access_roles fails closed), with the Manager's groups left out too."""
    operations = [str(name) for name in descriptor.get('operations') or [] if isinstance(name, str)]
    streams = [str(name) for name in descriptor.get('streams') or [] if isinstance(name, str)]
    raw = declared_groups(descriptor)
    try:
        declared = normalize_groups(raw)
    except ValueError:
        return {'meta': {'permission_groups': raw}}, {}
    levels = {}
    for item, group in zip(raw or [], declared):
        levels[group['name']] = 'read' if isinstance(item, dict) and item.get('level') == 'read' else 'write'
    covered = {operation for group in declared for operation in group['operations']}
    reads = [*(name for name in DEFAULT_READS if name in operations), *streams, RESOURCE, PHEMAS, VIEWS]
    reads = [name for name in dict.fromkeys(reads) if name not in covered]
    writes = [name for name in dict.fromkeys([*operations, SUPPLIED]) if name not in covered and name not in reads]
    groups = [{k: v for k, v in group.items() if k != 'open'} for group in declared]
    if reads:
        groups.append({'name': READ, 'description': 'Read its data, Phemas and views.', 'operations': reads})
        levels[READ] = 'read'
    if writes:
        groups.append({'name': WRITE, 'description': 'Change what it keeps.', 'operations': list(dict.fromkeys(writes))})
        levels[WRITE] = 'write'
    groups.append({'name': CONTROL, 'description': 'Start, stop, restart and read logs.', 'operations': list(CONTROL_OPERATIONS)})
    groups.append({'name': CONFIGURE, 'description': 'Settings and keys (write-only), update, roll back and remove.',
                   'operations': list(CONFIGURE_OPERATIONS)})
    levels.update({CONTROL: 'control', CONFIGURE: 'configure'})
    card = {'meta': {'supported_pulses': [{'name': name} for name in dict.fromkeys([*operations, *streams])],
                     'permission_groups': normalize_groups(groups)}}
    return card, levels


def call_names(card: dict, operation: str, parameters) -> list[str]:
    """The names one call is checked under: a pulse that runs one of several actions (its parameters name an
    `operation`) as `<pulse>:<action>` when a group covers that, else as the pulse; and `supplied_data` when the call
    hands the component data to keep."""
    parameters = parameters if isinstance(parameters, dict) else {}
    inner = parameters.get('operation')
    name = operation
    if isinstance(inner, str) and inner and requirements(card, f'{operation}:{inner}'):
        name = f'{operation}:{inner}'
    names = [name]
    if SUPPLIED in parameters:
        names.append(SUPPLIED)
    return names


class Devices:
    """Pairing requests, paired devices and their roles, kept in `folder` (owner-only files)."""

    def __init__(self, folder, manager_id: str, *, record: Callable | None = None, clock=time.time):
        self.folder = Path(folder)
        self.folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.manager_id = manager_id
        self.clock = clock
        self._record = record
        self.lock = threading.RLock()
        self.path = self.folder / 'devices.json'
        self.roles_store = AccessRoles(self.folder / 'access-roles.sqlite')
        self.listeners: list[Callable[[str | None], None]] = []
        self.saved_seen: dict[str, float] = {}
        self.data = self._read()
        self.role_ids = self._ensure_roles()

    # ----- records
    def _read(self) -> dict:
        try:
            data = json.loads(self.path.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            data = {}
        data = data if isinstance(data, dict) else {}
        for key in ('requests', 'devices', 'denied', 'revoked', 'decided'):
            data[key] = data.get(key) if isinstance(data.get(key), dict) else {}
        data['sharing'] = data.get('sharing') is True
        return data

    def _write(self):
        temporary = self.path.with_suffix('.tmp')
        descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(descriptor, 'w', encoding='utf-8') as handle:
            json.dump(self.data, handle, indent=2, sort_keys=True)
        os.replace(temporary, self.path)

    def _event(self, kind: str, component=None, **data):
        if self._record:
            try:
                self._record(kind, component, **data)
            except Exception:  # an event that can't be written never stops a decision
                pass

    def _changed(self, device: str | None):
        """Tell the door to close what a device (None: every device) has open, after its access changed."""
        for listener in list(self.listeners):
            try:
                listener(device)
            except Exception:
                pass

    def _ensure_roles(self) -> dict[str, str]:
        found = {role['name']: role['id'] for role in self.roles_store.roles_of(THIS_COMPUTER)}
        for name in ROLES:
            if name not in found:
                found[name] = self.roles_store.create_role(THIS_COMPUTER, name, f'Paired devices with the {name} role.')['id']
                if name == 'Admin':  # installs on this computer: Admin devices, until the owner detaches it
                    self.roles_store.attach(THIS_COMPUTER, MANAGER, INSTALL, found[name])
        return {name: found[name] for name in ROLES}

    def _expire(self):
        now = self.clock()
        for device, request in list(self.data['requests'].items()):
            if now - float(request.get('created') or 0) > PENDING_SECONDS:
                del self.data['requests'][device]

    # ----- sharing
    @property
    def sharing(self) -> bool:
        return self.data['sharing']

    def set_sharing(self, on: bool) -> bool:
        with self.lock:
            self.data['sharing'] = bool(on)
            self._write()
        self._event('sharing_on' if on else 'sharing_off')
        if not on:
            self._changed(None)
        return self.sharing

    # ----- pairing (the door)
    def request(self, key: bytes, name: str, platform: str, commitment: str, details: dict | None = None) -> dict:
        """A device asks to pair: kept until the owner decides (at most PENDING_LIMIT waiting, each for a day)."""
        device = paired.device_id(key)
        platform = _label(platform or 'unknown', 'platform')
        told = _details(details)
        if not isinstance(commitment, str) or len(commitment) != 64 or any(c not in '0123456789abcdef' for c in commitment):
            raise DeviceError('The pairing request needs a commitment.')
        with self.lock:
            self._expire()
            if device in self.data['devices']:
                self._renamed_by_device(self.data['devices'][device], name)
                return {'device': device, 'state': 'approved'}
            name = _device_name(name)
            if device not in self.data['requests'] and len(self.data['requests']) >= PENDING_LIMIT:
                raise DeviceError('Too many devices are waiting for approval on this computer. Try again later.')
            manager_nonce = secrets.token_bytes(32)
            self.data['requests'][device] = {'key': paired.b64(key), 'name': name, 'platform': platform, **told,
                                             'commitment': commitment, 'manager_nonce': paired.b64(manager_nonce),
                                             'created': self.clock()}
            self.data['denied'].pop(device, None)
            self.data['revoked'].pop(device, None)
            self._write()
        self._event('device_requested', device=device, name=name, platform=platform)
        return {'device': device, 'state': 'pending', 'manager_nonce': paired.b64(manager_nonce)}

    def reveal(self, device: str, nonce: bytes, pin: str) -> dict:
        """The device reveals the value it committed to; the request now shows its code to the owner."""
        with self.lock:
            request = self.data['requests'].get(device)
            if request is None:
                raise DeviceError('No pairing request is waiting for this device.')
            if paired.commitment(nonce) != request['commitment']:
                raise DeviceError('That value does not match the pairing request.')
            request['code'] = paired.pairing_code(pin=pin, manager_id=self.manager_id,
                                                  device_key=paired.unb64(request['key'], 32), device_nonce=nonce,
                                                  manager_nonce=paired.unb64(request['manager_nonce'], 32))
            self._write()
        return {'device': device, 'state': 'pending'}

    def status(self, device: str) -> dict:
        with self.lock:
            self._expire()
            if device in self.data['devices']:
                return {'device': device, 'state': 'approved', 'role': self.data['devices'][device]['role']}
            if device in self.data['requests']:
                return {'device': device, 'state': 'pending'}
            for state in ('denied', 'revoked'):
                if device in self.data[state]:
                    return {'device': device, 'state': state}
        return {'device': device, 'state': 'unknown'}

    def key_for(self, device: str, offered: bytes | None = None, *, pairing=False) -> bytes | None:
        """The key a request from `device` must be signed with: a paired device's stored key; while pairing, the key
        its request carries (a new request) or the one its request was made with."""
        with self.lock:
            if device in self.data['devices']:
                return paired.unb64(self.data['devices'][device]['key'], 32)
            if not pairing:
                return None
            if device in self.data['requests']:
                return paired.unb64(self.data['requests'][device]['key'], 32)
            if device in self.data['denied'] or device in self.data['revoked']:
                return offered  # it may ask again, and may read that it was refused
            return offered

    def role_of(self, device: str) -> str | None:
        with self.lock:
            entry = self.data['devices'].get(device)
            return entry['role'] if entry else None

    def seen(self, device: str, via: str = 'network', address: str | None = None):
        """A paired device's request came, through this network (from `address`) or through Pipeline."""
        with self.lock:
            entry = self.data['devices'].get(device)
            if entry is None:
                return
            now, via = self.clock(), via if via in VIA else 'network'
            address = address if via == 'network' and isinstance(address, str) and 0 < len(address) <= 64 else None
            moved = entry.get('last_via') != via or (address is not None and entry.get('last_address') != address)
            entry['last_seen'], entry['last_via'] = now, via
            if address is not None:
                entry['last_address'] = address
            if moved or now - self.saved_seen.get(device, float('-inf')) >= SEEN_SAVE_SECONDS:
                self.saved_seen[device] = now
                self._write()

    # ----- a device's push token (Plaza's device push): kept here only, with the grant its Plaza signed for it
    def set_push(self, device: str, token: str | None, grant: str | None) -> dict:
        """A paired device turns pushes on (its token and grant) or off (none). Only this record keeps them; the
        device's page never shows them back."""
        with self.lock:
            entry = self.data['devices'].get(device)
            if entry is None:
                raise DeviceError('That device is not paired with this computer.')
            if token and grant:
                entry['push'] = {'token': token, 'grant': grant, 'since': self.clock()}
            else:
                entry.pop('push', None)
            self._write()
        return {'push': bool(token and grant)}

    def push_targets(self, component: str) -> list[tuple[str, str, str]]:
        """(device, token, grant) of each paired device that turned pushes on and sees `component`."""
        with self.lock:
            entries = [(device, dict(d['push'])) for device, d in self.data['devices'].items() if isinstance(d.get('push'), dict)]
        return [(device, push['token'], push['grant']) for device, push in entries if self.visible(device, component)]

    def push_gone(self, device: str, token: str):
        """Apple says this token no longer reaches the device: forget it until the device sends a new one."""
        with self.lock:
            entry = self.data['devices'].get(device)
            if entry and (entry.get('push') or {}).get('token') == token:
                entry.pop('push', None)
                self._write()

    # ----- the owner's decisions (the Manager's page on this computer)
    def listing(self) -> dict:
        with self.lock:
            self._expire()
            waiting = [{'device': device, 'name': r['name'], 'platform': r['platform'], 'created': r['created'],
                        'code': r.get('code'), **_details(r)} for device, r in self.data['requests'].items()]
            devices = [{'device': device, 'name': d['name'], 'platform': d['platform'], 'role': d['role'],
                        'approved': d['approved'], 'last_seen': d.get('last_seen'), **_details(d),
                        **{key: d[key] for key in ('last_via', 'last_address') if d.get(key)}, 'push': bool(d.get('push')),
                        **({'reported_name': d['reported_name']} if d.get('reported_name', d['name']) != d['name'] else {})}
                       for device, d in self.data['devices'].items()]
        return {'sharing': self.sharing, 'roles': list(ROLES), 'requests': sorted(waiting, key=lambda r: r['created']),
                'devices': sorted(devices, key=lambda d: d['name'].lower())}

    def approve(self, device: str, role: str) -> dict:
        if role not in ROLES:
            raise DeviceError('Choose Viewer, Operator or Admin.')
        with self.lock:
            request = self.data['requests'].get(device)
            if request is None:
                raise DeviceError('No pairing request is waiting for this device.')
            if not request.get('code'):
                raise DeviceError('This device has not finished asking yet; its code shows once it has.')
            del self.data['requests'][device]
            self.data['devices'][device] = {'key': request['key'], 'name': request['name'], 'platform': request['platform'],
                                            **_details(request), 'role': role, 'approved': self.clock()}
            self._set_member(device, role)
            self._write()
        self._event('device_approved', device=device, name=request['name'], role=role)
        return self.status(device)

    def deny(self, device: str) -> dict:
        with self.lock:
            request = self.data['requests'].pop(device, None)
            if request is None:
                raise DeviceError('No pairing request is waiting for this device.')
            self.data['denied'][device] = self.clock()
            self._write()
        self._event('device_denied', device=device, name=request['name'])
        return self.status(device)

    def set_role(self, device: str, role: str) -> dict:
        if role not in ROLES:
            raise DeviceError('Choose Viewer, Operator or Admin.')
        with self.lock:
            entry = self.data['devices'].get(device)
            if entry is None:
                raise DeviceError('That device is not paired with this computer.')
            entry['role'] = role
            self._set_member(device, role)
            self._write()
        self._event('device_role_changed', device=device, role=role)
        self._changed(device)
        return self.status(device)

    def _renamed_by_device(self, entry: dict, name):
        """A paired device that asks again gives its name again: it becomes the device's own name, unless the owner
        named the device here, whose name stays and keeps the device's beside it. A missing name changes nothing."""
        try:
            given = _device_name(name)
        except DeviceError:
            return
        if 'reported_name' in entry:
            if entry['reported_name'] != given:
                entry['reported_name'] = given
                self._write()
        elif entry['name'] != given:
            entry['name'] = given
            self._write()

    def rename(self, device: str, name: str) -> dict:
        """The owner names a paired device; the name it gave when it paired stays beside it."""
        name = _label(name, 'device name')
        with self.lock:
            entry = self.data['devices'].get(device)
            if entry is None:
                raise DeviceError('That device is not paired with this computer.')
            entry.setdefault('reported_name', entry['name'])
            entry['name'] = name
            self._write()
        self._event('device_renamed', device=device, name=name)
        return self.status(device)

    def revoke(self, device: str) -> dict:
        with self.lock:
            entry = self.data['devices'].pop(device, None)
            if entry is None:
                raise DeviceError('That device is not paired with this computer.')
            for name in ROLES:
                self.roles_store.remove_member(THIS_COMPUTER, self.role_ids[name], device)
            self.data['revoked'][device] = self.clock()
            self._write()
        self._event('device_revoked', device=device, name=entry['name'])
        self._changed(device)
        return self.status(device)

    def _set_member(self, device: str, role: str):
        for name in ROLES:
            if name != role:
                self.roles_store.remove_member(THIS_COMPUTER, self.role_ids[name], device)
        self.roles_store.add_member(THIS_COMPUTER, self.role_ids[role], device)

    # ----- what is shared, and with which roles
    def attachments(self, agent: str) -> dict[str, list[str]]:
        """{group: [role name]} attached for `agent` (a component id, or `manager`)."""
        return {group: [role['name'] for role in roles] for group, roles in self.roles_store.attachments(agent, THIS_COMPUTER).items()}

    def shared(self, component: str) -> bool:
        return bool(self.roles_store.attachments(component, THIS_COMPUTER))

    def share(self, component: str, card: dict, levels: dict, on: bool) -> dict:
        """Switch a component on for devices (attach the roles by level) or off (detach every role)."""
        with self.lock:
            if on:
                groups = [group['name'] for group in card['meta'].get('permission_groups') or [] if isinstance(group, dict)]
                if not levels:
                    raise DeviceError(f'{component} declares permission groups this computer cannot read, so it cannot be shared.')
                self._attach_defaults(component, groups, levels)
                self.data['decided'][component] = sorted(groups)
            else:
                self._detach_all(component)
                self.data['decided'].pop(component, None)
            self._write()
        self._event('component_shared' if on else 'component_unshared', component)
        if not on:
            self._changed(None)
        return {'component': component, 'shared': self.shared(component), 'attachments': self.attachments(component)}

    def _attach_defaults(self, component: str, groups, levels: dict):
        for role, allowed in DEFAULT_LEVELS.items():
            for group in groups:
                if levels.get(group, 'write') in allowed:
                    self.roles_store.attach(THIS_COMPUTER, component, group, self.role_ids[role])

    def sync_groups(self, component: str, card: dict, levels: dict):
        """A shared component that now declares groups it didn't when it was switched on (it was stopped then, or an
        update added them): the roles are attached to those by level, once; groups the owner changed stay as they are."""
        if not levels:
            return
        with self.lock:
            decided = self.data['decided'].get(component)
            if decided is None:
                return
            new = [group['name'] for group in card['meta'].get('permission_groups') or []
                   if isinstance(group, dict) and group['name'] not in decided]
            if not new:
                return
            self._attach_defaults(component, new, levels)
            self.data['decided'][component] = sorted({*decided, *new})
            self._write()

    def _detach_all(self, agent: str):
        for group, roles in self.roles_store.attachments(agent, THIS_COMPUTER).items():
            for role in roles:
                self.roles_store.detach(THIS_COMPUTER, agent, group, role['id'])

    def attach(self, agent: str, group: str, role: str, on: bool) -> dict:
        if role not in ROLES:
            raise DeviceError('Choose Viewer, Operator or Admin.')
        with self.lock:
            (self.roles_store.attach if on else self.roles_store.detach)(THIS_COMPUTER, agent, group, self.role_ids[role])
        self._event('permission_attached' if on else 'permission_detached', None if agent == MANAGER else agent,
                    group=group, role=role)
        if not on:
            self._changed(None)
        return {'agent': agent, 'attachments': self.attachments(agent)}

    # ----- decisions (the door)
    def allows(self, device: str, agent: str, card: dict, names) -> bool:
        """Whether every one of these names of one call is allowed to this device; anything no group covers is not."""
        if not self.sharing or self.role_of(device) is None:
            return False
        for name in names:
            decided = decide_card(self.roles_store, card, agent, name, user_id=device, owner=lambda: THIS_COMPUTER,
                                  honor_open=False)
            if decided not in (OWNER, ROLE):
                return False
        return True

    def visible(self, device: str, component: str) -> bool:
        """A component shows to a device when the owner attached the device's role to any of its groups."""
        role = self.role_of(device)
        return bool(self.sharing and role and any(role in roles for roles in self.attachments(component).values()))


def _details(value) -> dict:
    """The DETAILS a device told (or a record keeps), each a short line; anything else is left out."""
    value, found = value if isinstance(value, dict) else {}, {}
    for key in DETAILS:
        try:
            if isinstance(value.get(key), str):
                found[key] = _label(value[key], key)
        except DeviceError:
            pass
    return found


def _device_name(value) -> str:
    """The name the person gave the device when it asked to pair (Alvin, 2026-12-02: entered at pairing, else no
    pairing); a system's placeholder such as "localhost" is no name."""
    text = ' '.join(str(value or '').split())
    if not text or text.casefold() in paired.PLACEHOLDER_NAMES:
        raise DeviceError(paired.NAME_NEEDED + " Update Retis Terminal on it if it doesn't ask for one.")
    return _label(text, 'device name')


def _label(value, what: str) -> str:
    text = str(value or '').strip()
    if not 1 <= len(text) <= 80 or any(ord(c) < 32 or 0x200b <= ord(c) <= 0x206f for c in text):
        raise DeviceError(f'Give a {what} of 1 to 80 characters.')
    return text
