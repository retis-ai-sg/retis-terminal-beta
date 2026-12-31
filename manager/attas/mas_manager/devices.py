"""The devices the owner paired with this computer, and what each may do.

A device (an iPhone, or another computer's Terminal) asks to pair through the Manager's LAN door (`door.py`); its
request waits here until the owner approves or denies it in the Manager's page.

**The open version** (Alvin, 2026-12-06, P1, P2, P7): a device is paired or it isn't, with no role. One switch per
component says whether paired devices may use it, and every paired device may then use all of it: its reads, writes,
streams, views and Phemas. Managing the computer (start, stop, logs, data downloads, settings, keys, updates, removal,
installs and pairing) happens only on this computer. A component's owner-only operations (`admin_operations`) work
only here, and through Plaza for the computer owner's own account (`door.py`). A device paired before keeps the role it
had then (`former_role`); the page shows a note about the change once (`notice`).

A component's groups are the ones it declares in its descriptor (`meta.permission_groups`, each at the `read`, `write`
or `audit` level, else write), `Default: Read` and `Default: Write` for what they leave out, and the Manager's own
`Manager: Control` (start, stop, restart, logs, data downloads) and `Manager: Configure` (settings, keys, update, roll
back, remove, and the component's `admin_operations`). A declaration that isn't valid shares nothing. A stream is a read
unless the component declares it a write (`meta.write_streams`): Local LLM's `llm_chat_stream` asks a question.

**Both ways, and files** (Alvin, 2026-12-15: "the pairing should let the second device choose one way or both ways",
then "Build, both ways preset, and make file transfer allowed"; docs/plans/agents-across-computers.md, "Both ways and
files"). Another computer's Manager that asks to pair says how its own door is reached (`computer`: its Manager's id and
its door's pin), signed with the key the code the owner compares is made from. Approving it both ways (`approve(...,
both=True)`) keeps that, and this computer's Manager then pairs with that one (agent.py); its answer to `/pair/status`
gives this computer's own pairing key (`back_key`), over the connection the code vouched for. That computer approves the
request signed with that key by itself (`expect`), only once its owner confirmed the first pairing there. Each pairing
also says whether this computer takes files from that device (`files`), into the AssetStorage the owner chose here
(`files_to`): asked at approval (on by default for another computer's Manager), changed on its row.
"""
from __future__ import annotations

import json
import os
import re
import secrets
import sqlite3
import threading
import time
from pathlib import Path
from typing import Callable

from phemacast.network import paired
from prompits.core.access_roles import normalize_groups, requirements

THIS_COMPUTER = 'this-computer'
# What a paired device is called where the Manager used to send its role (P8): the Terminal shows "Paired as Member".
MEMBER = 'Member'
# The roles devices had before the open version, kept with each device (`former_role`).
FORMER_ROLES = ('Viewer', 'Operator', 'Admin')
NOTICE = 'open-version'
PENDING_LIMIT = 20
PENDING_SECONDS = 86400
# One address on this network (or Pipeline) keeps at most this many requests waiting, and after the owner denies a
# request from an address on this network, that address and the denied device wait this long before asking again (P4
# security review, finding 13: an unpaired host could keep every waiting place full with a fresh key each time).
WAITING_PER_SOURCE = 3
DENIED_WAIT_SECONDS = 900
# When a device was last seen is written to disk at most once a minute a device (a request comes every few seconds while
# its Terminal is open), so it survives the Manager's restarts. How it came (this network, or Pipeline through Plaza) is
# written at once when it changes.
SEEN_SAVE_SECONDS = 60
# What a device may tell about itself when it asks to pair, beside its name and platform: its model ("iPhone 15 Pro"),
# its system ("iOS 18.1") and its Retis Terminal version. Each is optional, and one that isn't a short line is left out.
DETAILS = ('model', 'system', 'app_version')
# An operation a program names, as `mas_remote_call` takes it (contracts.py).
OPERATION_NAME = re.compile(r'^[a-z][a-z0-9_]{0,63}$')
# How a paired device's requests reach this computer.
VIA = ('network', 'pipeline')
# Another computer's Retis MAS Manager, as it names itself when it asks to pair (computers.PLATFORM).
MANAGER_PLATFORM = 'Retis MAS Manager'
MANAGER_ID = re.compile(r'^[A-Za-z0-9_-]{8,80}$')
COMPONENT_ID = re.compile(r'^[a-z0-9][a-z0-9-]{0,62}$')
STORE_ID = re.compile(r'^[A-Za-z0-9_-]{1,64}$')
# Pseudo-operations: the descriptor, a shipped Phema, a view file, and data a call supplies for the component to keep.
RESOURCE, PHEMAS, VIEWS, SUPPLIED = 'local/v2/resource', 'local/v2/phemas', 'local/v2/views', 'supplied_data'
DEFAULT_READS = ('data_spec', 'data_availability', 'data_fetch', 'schema_query')
READ, WRITE = 'Default: Read', 'Default: Write'
CONTROL, CONFIGURE = 'Manager: Control', 'Manager: Configure'
CONTROL_OPERATIONS = ('mas_start', 'mas_stop', 'mas_restart', 'mas_logs', 'mas_download_data', 'mas_stop_download')
CONFIGURE_OPERATIONS = ('mas_settings', 'mas_update', 'mas_rollback', 'mas_remove')
INSTALL_OPERATIONS = ('mas_install', 'mas_check_updates')
# What every paired device may use in the open version: a shared component's own groups. Control and Configure (and so
# the component's owner-only operations) are this computer's.
OPEN_LEVELS = ('read', 'write', 'audit')


class DeviceError(ValueError):
    """A pairing or device decision that can't be made (unknown device, a full queue, a wrong value)."""


def _declared(descriptor: dict, key: str):
    """What a component's descriptor says under `meta.<key>` (or its card's `meta.<key>`), or None."""
    for holder in (descriptor, descriptor.get('resource') if isinstance(descriptor.get('resource'), dict) else None):
        meta = holder.get('meta') if isinstance(holder, dict) and isinstance(holder.get('meta'), dict) else None
        if meta is not None and key in meta:
            return meta[key]
    return None


def declared_groups(descriptor: dict):
    """What a component's descriptor declares: its `meta.permission_groups` (or its card's), or None."""
    return _declared(descriptor, 'permission_groups')


def admin_operations(descriptor: dict) -> list[str]:
    """The operations a component declares for its owner (`meta.admin_operations`): each one of its own operations, or
    one action of one (`<operation>:<action>`). Anything else is left out."""
    operations = {name for name in descriptor.get('operations') or [] if isinstance(name, str)}
    raw = _declared(descriptor, 'admin_operations')
    names = [name for name in raw if isinstance(name, str)] if isinstance(raw, list) else []
    return [name for name in dict.fromkeys(names) if 0 < len(name) <= 200 and name.split(':', 1)[0] in operations
            and name not in CONTROL_OPERATIONS + CONFIGURE_OPERATIONS + INSTALL_OPERATIONS][:100]


def peer_operations(descriptor: dict) -> list[str]:
    """The operations a component declares for programs on the owner's other computers (`meta.peer_operations`), which
    their Retis MAS Manager, paired with this one like any device, may call for them (`mas_remote_call`; Alvin,
    2026-12-11, "Pair the Managers"; any agent, 2026-12-13): each one of its own whole operations, never a control,
    configure or install one.
    While the component is shared with devices, every paired device reaches these on this network, even where they are
    its owner's own (`Devices.refusal`), and through Pipeline only on the computer owner's own account (D1; the door's
    `_pipeline_allowed`); its other owner-only operations stay on this computer. A component that declares none can't be
    called that way. The callers are programs, such as AI consultants reading untrusted text, so a component never
    declares one that changes stores, keys, sharing, or trust and approval decisions."""
    operations = {name for name in descriptor.get('operations') or [] if isinstance(name, str)}
    raw = _declared(descriptor, 'peer_operations')
    names = [name for name in raw if isinstance(name, str)] if isinstance(raw, list) else []
    return [name for name in dict.fromkeys(names) if 0 < len(name) <= 64 and name in operations
            and name not in CONTROL_OPERATIONS + CONFIGURE_OPERATIONS + INSTALL_OPERATIONS][:50]


def remote_calls(descriptor: dict) -> list[str]:
    """The operations a program on this computer declares it calls on the owner's other computers (`meta.remote_calls`
    in the descriptor it serves this computer), as it declares `site_calls`: `mas_remote_call` sends only those for it
    (P4 security review, finding 11). One that declares none can't call there at all."""
    raw = _declared(descriptor or {}, 'remote_calls')
    names = [name for name in raw if isinstance(name, str)] if isinstance(raw, list) else []
    return [name for name in dict.fromkeys(names) if OPERATION_NAME.fullmatch(name)][:16]


def sends_files(descriptor: dict) -> bool:
    """Whether a program on this computer declares it sends files of this computer to the owner's other computers
    (`meta.sends_files`, as it declares `remote_calls`): `mas_file_send` sends only for one that does (files.py)."""
    return _declared(descriptor or {}, 'sends_files') is True


def write_streams(descriptor: dict) -> list[str]:
    """The streams a component declares as writes (`meta.write_streams`): a stream that starts work or changes what it
    keeps, such as Local LLM's `llm_chat_stream`, which asks a question (F15, Local Chat walk, 2026-12-08). Each one of
    its own streams; anything else is left out. Every other stream is a read."""
    streams = {name for name in descriptor.get('streams') or [] if isinstance(name, str)}
    raw = _declared(descriptor, 'write_streams')
    names = [name for name in raw if isinstance(name, str)] if isinstance(raw, list) else []
    return [name for name in dict.fromkeys(names) if name in streams]


def component_card(descriptor: dict) -> tuple[dict, dict]:
    """(card, {group: level}) for one component as its descriptor describes it: its declared groups, the defaults for
    what they leave out, and the Manager's own groups. A declaration that isn't valid makes a card whose groups no
    device reaches (access_roles fails closed), and no levels, so nothing of it is shared but the operations it declares
    for the owner's other computers (`meta.peer_operations`), which every card carries."""
    operations = [str(name) for name in descriptor.get('operations') or [] if isinstance(name, str)]
    streams = [str(name) for name in descriptor.get('streams') or [] if isinstance(name, str)]
    peers = {'peer_operations': named} if (named := peer_operations(descriptor)) else {}
    raw = declared_groups(descriptor)
    try:
        declared = normalize_groups(raw)
    except ValueError:
        return {'meta': {'permission_groups': raw, **peers}}, {}
    admin = admin_operations(descriptor)
    if any(operation in admin for group in declared for operation in group['operations']):
        # An owner-only operation in a group devices may get.
        return {'meta': {'permission_groups': raw, **peers}}, {}
    levels = {}
    for item, group in zip(raw or [], declared):
        level = item.get('level') if isinstance(item, dict) else None
        levels[group['name']] = level if level in ('read', 'audit') else 'write'
    covered = {operation for group in declared for operation in group['operations']} | set(admin)
    writing = write_streams(descriptor)
    reads = [*(name for name in DEFAULT_READS if name in operations), *(name for name in streams if name not in writing),
             RESOURCE, PHEMAS, VIEWS]
    reads = [name for name in dict.fromkeys(reads) if name not in covered]
    writes = [name for name in dict.fromkeys([*operations, *writing, SUPPLIED]) if name not in covered and name not in reads]
    groups = [{k: v for k, v in group.items() if k != 'open'} for group in declared]
    if reads:
        groups.append({'name': READ, 'description': 'Read its data, Phemas and views.', 'operations': reads})
        levels[READ] = 'read'
    if writes:
        groups.append({'name': WRITE, 'description': 'Change what it keeps.', 'operations': list(dict.fromkeys(writes))})
        levels[WRITE] = 'write'
    groups.append({'name': CONTROL, 'description': 'Start, stop, restart and read logs.', 'operations': list(CONTROL_OPERATIONS)})
    groups.append({'name': CONFIGURE, 'description': 'Settings and keys (write-only), update, roll back and remove; '
                                                     'its owner\'s own operations.',
                   'operations': [*CONFIGURE_OPERATIONS, *admin]})
    levels.update({CONTROL: 'control', CONFIGURE: 'configure'})
    card = {'meta': {'supported_pulses': [{'name': name} for name in dict.fromkeys([*operations, *streams])],
                     'permission_groups': normalize_groups(groups), **peers}}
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
    """Pairing requests, paired devices and what is shared with them, kept in `folder` (owner-only files)."""

    def __init__(self, folder, manager_id: str, *, record: Callable | None = None, clock=time.time):
        self.folder = Path(folder)
        self.folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.manager_id = manager_id
        self.clock = clock
        self._record = record
        self.lock = threading.RLock()
        self.path = self.folder / 'devices.json'
        # Told what a device (None: every device) has open must close, after its access changed.
        self.listeners: list[Callable[[str | None], None]] = []
        self.saved_seen: dict[str, float] = {}
        self.data = self._read()

    # ----- records
    def _read(self) -> dict:
        try:
            data = json.loads(self.path.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            data = {}
        data = data if isinstance(data, dict) else {}
        for key in ('requests', 'devices', 'denied', 'revoked', 'denied_sources', 'expected'):
            data[key] = data.get(key) if isinstance(data.get(key), dict) else {}
        data['sharing'] = data.get('sharing') is True
        if self._open_version(data):
            self._write(data)
        return data

    def _open_version(self, data: dict) -> bool:
        """Records from before the open version (P7): each device's role is kept as its former role, the components
        that were switched on stay shared, and the page shows its one-time note. True when anything moved."""
        moved = False
        for entry in data['devices'].values():
            if isinstance(entry, dict) and 'role' in entry:
                role = entry.pop('role')
                if role in FORMER_ROLES:
                    entry.setdefault('former_role', role)
                moved = True
        if not isinstance(data.get('shared'), list):
            decided = data.get('decided') if isinstance(data.get('decided'), dict) else {}
            shared = sorted(component for component in decided if isinstance(component, str))
            old = self.folder / 'access-roles.sqlite'
            if shared and old.is_file():
                # Only those the owner still had a role attached to; the old store is read, never changed.
                try:
                    with sqlite3.connect(f'file:{old}?mode=ro', uri=True) as db:
                        attached = {row[0] for row in db.execute('SELECT DISTINCT agent FROM access_attachments')}
                    shared = [component for component in shared if component in attached]
                except sqlite3.Error:
                    pass
            data['shared'] = shared
            moved = moved or bool(shared) or 'decided' in data
        if data.pop('decided', None) is not None:
            moved = True
        if moved and (data['devices'] or data['shared']):
            data.setdefault('notice', NOTICE)
        data['shared'] = sorted({str(c) for c in data['shared'] if isinstance(c, str)})
        return moved

    def _write(self, data: dict | None = None):
        temporary = self.path.with_suffix('.tmp')
        descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(descriptor, 'w', encoding='utf-8', newline='\n') as handle:
            json.dump(self.data if data is None else data, handle, indent=2, sort_keys=True)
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

    def _expire(self):
        now = self.clock()
        for device, request in list(self.data['requests'].items()):
            if now - float(request.get('created') or 0) > PENDING_SECONDS:
                del self.data['requests'][device]
        for source, when in list(self.data['denied_sources'].items()):
            if not isinstance(when, (int, float)) or now - when > DENIED_WAIT_SECONDS:
                del self.data['denied_sources'][source]
        for device, expected in list(self.data['expected'].items()):
            if not isinstance(expected, dict) or now > float(expected.get('until') or 0):
                del self.data['expected'][device]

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

    # ----- the one-time note about the open version (P7)
    @property
    def notice(self) -> str | None:
        return self.data.get('notice') if self.data.get('notice') == NOTICE else None

    def notice_seen(self):
        with self.lock:
            if self.data.pop('notice', None) is not None:
                self._write()

    # ----- pairing (the door)
    def request(self, key: bytes, name: str, platform: str, commitment: str, details: dict | None = None, *,
                via: str = 'network', source: str | None = None, computer=None) -> dict:
        """A device asks to pair: kept until the owner decides (at most PENDING_LIMIT waiting, each for a day). `via`
        'pipeline': the owner's other computer asked through Plaza (docs/plans/agents-across-computers.md, P3), which the
        owner's page says beside the request. `source` is where it asked from (the door gives the address on this
        network, or Pipeline and the account): at most WAITING_PER_SOURCE wait from one, and after a denial on this
        network the address and the device wait DENIED_WAIT_SECONDS."""
        device = paired.device_id(key)
        platform = _label(platform or 'unknown', 'platform')
        told = _details(details)
        # Another computer's Manager says how its own door is reached, for pairing both ways (`approve`), and on this
        # network the address it asked from is kept with it: pairing back tries there when this network's Bonjour
        # doesn't find that computer (`back`).
        offer = _offer(computer) if platform == MANAGER_PLATFORM else None
        if offer is not None and via == 'network' and (address := _lan_address(source)):
            offer['address'] = address
        if not isinstance(commitment, str) or len(commitment) != 64 or any(c not in '0123456789abcdef' for c in commitment):
            raise DeviceError('The pairing request needs a commitment.')
        source = str(source)[:200] if source else None
        reported, known = None, None
        with self.lock:
            self._expire()
            if device in self.data['devices']:
                known = self.data['devices'][device]['name']
                reported = self._reported_by_device(self.data['devices'][device], name)
            else:
                name = _device_name(name)
                now = self.clock()
                denied = self.data['denied'].get(device)
                if isinstance(denied, (int, float)) and now - denied < DENIED_WAIT_SECONDS:
                    raise DeviceError('The owner denied this device here a short while ago. Ask again later.')
                if source and now - self.data['denied_sources'].get(source, float('-inf')) < DENIED_WAIT_SECONDS:
                    raise DeviceError('The owner denied a device at this address a short while ago. Ask again later.')
                if device not in self.data['requests']:
                    if len(self.data['requests']) >= PENDING_LIMIT:
                        raise DeviceError('Too many devices are waiting for approval on this computer. Try again later.')
                    if source and sum(1 for r in self.data['requests'].values() if r.get('source') == source) >= WAITING_PER_SOURCE:
                        raise DeviceError('Too many devices at this address are waiting for approval on this computer. '
                                          'Ask its owner to approve or deny them first.')
                manager_nonce = secrets.token_bytes(32)
                self.data['requests'][device] = {'key': paired.b64(key), 'name': name, 'platform': platform, **told,
                                                 'commitment': commitment, 'manager_nonce': paired.b64(manager_nonce),
                                                 'created': now, **({'via': 'pipeline'} if via == 'pipeline' else {}),
                                                 **({'source': source} if source else {}),
                                                 **({'computer': offer} if offer else {})}
                self.data['denied'].pop(device, None)
                self.data['revoked'].pop(device, None)
                self._write()
        if known is not None:
            if reported:
                self._event('device_reported_name', device=device, name=known, reported=reported)
            return {'device': device, 'state': 'approved'}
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
            self._expire()
            expected = self.data['expected'].get(device)
            if isinstance(expected, dict) and request['platform'] == MANAGER_PLATFORM:
                # The owner's other computer pairs back, as its owner chose there and confirmed here (`expect`).
                return self._approve_expected(device, expected)
        return {'device': device, 'state': 'pending'}

    def status(self, device: str) -> dict:
        with self.lock:
            self._expire()
            if device in self.data['devices']:
                entry = self.data['devices'][device]
                both = entry.get('both') if isinstance(entry.get('both'), dict) else {}
                return {'device': device, 'state': 'approved', 'role': self.role_label(device),
                        **({'files': True} if entry.get('files') is True else {}),
                        # Approved both ways here: this computer's own key, which pairs back with that one.
                        **({'both': True, 'back_key': both['key']} if both.get('key') else {})}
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
            return offered  # a new request, or one refused before: it may ask again, and may read that it was refused



    def paired(self, device: str | None) -> bool:
        with self.lock:
            return bool(device) and device in self.data['devices']

    def role_label(self, device: str) -> str | None:
        """What the door says a paired device is (P8): Member. None for a device that isn't paired."""
        if not self.paired(device):
            return None
        return MEMBER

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
                        'code': r.get('code'), **_details(r), **({'via': 'pipeline'} if r.get('via') == 'pipeline' else {}),
                        # Another computer's Manager that can be paired both ways; one this computer waits for (`expect`).
                        **({'both': True} if r.get('computer') else {}),
                        **({'expected': True} if device in self.data['expected'] else {})}
                       for device, r in self.data['requests'].items()]
            devices = [{'device': device, 'name': d['name'], 'platform': d['platform'], 'approved': d['approved'],
                        'last_seen': d.get('last_seen'), **_details(d), 'files': d.get('files') is True,
                        **({'both': True} if isinstance(d.get('both'), dict) else {}),
                        **({'back_error': d['both']['error']} if isinstance(d.get('both'), dict) and d['both'].get('error') else {}),
                        **{key: d[key] for key in ('last_via', 'last_address', 'former_role') if d.get(key)},
                        'push': bool(d.get('push')),
                        **({'reported_name': d['reported_name']} if d.get('reported_name', d['name']) != d['name'] else {})}
                       for device, d in self.data['devices'].items()]
        answer = {'sharing': self.sharing, 'shared': list(self.data['shared']), 'notice': self.notice,
                  'filesTo': self.files_to()}
        return {**answer, 'requests': sorted(waiting, key=lambda r: r['created']),
                'devices': sorted(devices, key=lambda d: d['name'].lower())}

    def approve(self, device: str, role: str | None = None, *, both: bool = False, files: bool = False,
                own_key: str | None = None) -> dict:
        """The owner lets a device in. It gets no role (`role`, from a page before the open version, is ignored).

        Another computer's Manager may be approved `both` ways: this computer's Manager then pairs with that one
        (agent.py, `back`), and its answer to `/pair/status` gives that computer `own_key`, the key this one pairs
        with, so it approves that request by itself (`expect`). `files`: whether this computer takes files from it."""
        with self.lock:
            request = self.data['requests'].get(device)
            if request is None:
                raise DeviceError('No pairing request is waiting for this device.')
            if not request.get('code'):
                raise DeviceError('This device has not finished asking yet; its code shows once it has.')
            offer = request.get('computer') if isinstance(request.get('computer'), dict) else None
            if both and (offer is None or not own_key):
                raise DeviceError('Only another computer\'s Retis MAS Manager pairs both ways.')
            del self.data['requests'][device]
            self.data['devices'][device] = {'key': request['key'], 'name': request['name'], 'platform': request['platform'],
                                            **_details(request), 'approved': self.clock(),
                                            'files': bool(files) and request['platform'] == MANAGER_PLATFORM,
                                            **({'both': {**offer, 'key': own_key}} if both else {})}
            self.data['expected'].pop(device, None)
            self._write()
        self._event('device_approved', device=device, name=request['name'])
        return self.status(device)

    def back(self, device: str) -> dict | None:
        """For a device approved both ways: its Manager's id and its door's pin, which this computer pairs back with, and
        where its door may answer on this network (`at`): the address it last called from, else the one it asked from,
        with the port it offered."""
        with self.lock:
            entry = self.data['devices'].get(device) or {}
            both = entry.get('both') if isinstance(entry.get('both'), dict) else None
            if not both:
                return None
            address = _lan_address(entry.get('last_address')) or _lan_address(both.get('address'))
            port = both.get('port')
            at = {'address': address, 'port': port} if address and isinstance(port, int) else None
            return {'manager': both['manager'], 'pin': both['pin'], 'name': entry['name'], **({'at': at} if at else {})}

    def back_result(self, device: str, error: str | None):
        """How pairing back with that computer went: None when it asked, else why it didn't, for the owner's page."""
        with self.lock:
            both = (self.data['devices'].get(device) or {}).get('both')
            if not isinstance(both, dict):
                return
            if error:
                both['error'] = str(error)[:300]
            else:
                both.pop('error', None)
            self._write()

    def back_asked(self, manager: str):
        """The owner asked `manager` to pair from the Computers tab: that is pairing back too, so a device approved both
        ways from it stops saying why pairing back failed before (its pairing shows there now, 2026-12-29)."""
        with self.lock:
            cleared = False
            for entry in self.data['devices'].values():
                both = entry.get('both') if isinstance(entry, dict) else None
                if isinstance(both, dict) and both.get('manager') == manager and both.pop('error', None) is not None:
                    cleared = True
            if cleared:
                self._write()

    def expect(self, key: str, name: str, *, files: bool, manager: str):
        """The owner confirmed here a pairing that computer approved both ways: the request signed with `key` (its
        Manager's own, which its `/pair/status` answer gave over the pairing the code vouched for) is approved by
        itself, now if it waits with its code, else when it has one, within PENDING_SECONDS."""
        try:
            device = paired.device_id(paired.unb64(str(key), 32))
        except ValueError:
            return None
        with self.lock:
            self._expire()
            if device in self.data['devices']:
                return self.status(device)
            expected = {'name': _label(name or 'Another computer', 'computer name'), 'files': files is True,
                        'manager': str(manager)[:80], 'until': self.clock() + PENDING_SECONDS}
            self.data['expected'][device] = expected
            self._write()
            request = self.data['requests'].get(device)
            if request is not None and request.get('code') and request['platform'] == MANAGER_PLATFORM:
                return self._approve_expected(device, self.data['expected'][device])
        return {'device': device, 'state': 'pending'}

    def _approve_expected(self, device: str, expected: dict) -> dict:
        """Approve the request `expect` waits for, as the owner chose on that computer; never both ways again."""
        with self.lock:
            request = self.data['requests'].pop(device)
            self.data['expected'].pop(device, None)
            self.data['devices'][device] = {'key': request['key'], 'name': request['name'], 'platform': request['platform'],
                                            **_details(request), 'approved': self.clock(), 'files': expected.get('files') is True,
                                            'both': {'manager': expected['manager'], 'back': True}}
            self._write()
        self._event('device_approved', device=device, name=request['name'], both=True)
        return self.status(device)

    def files_from(self, device: str | None) -> bool:
        """Whether this computer takes files from that paired device."""
        with self.lock:
            entry = self.data['devices'].get(device) if isinstance(device, str) else None
            return isinstance(entry, dict) and entry.get('files') is True

    def set_files(self, device: str, on: bool) -> dict:
        with self.lock:
            entry = self.data['devices'].get(device)
            if entry is None:
                raise DeviceError('That device is not paired with this computer.')
            if on and entry.get('platform') != MANAGER_PLATFORM:
                raise DeviceError('Only another computer\'s Retis MAS Manager sends files here.')
            entry['files'] = bool(on)
            self._write()
        return {'device': device, 'files': bool(on)}

    def files_to(self) -> dict | None:
        """The AssetStorage on this computer that keeps the files paired computers send ({component, store}), as the
        owner chose it; None until chosen (the door then takes the only one installed)."""
        with self.lock:
            place = self.data.get('files_to')
            return dict(place) if isinstance(place, dict) and COMPONENT_ID.fullmatch(str(place.get('component') or '')) else None

    def set_files_to(self, component: str | None, store: str | None = None) -> dict | None:
        with self.lock:
            if component is None:
                self.data.pop('files_to', None)
            else:
                if not COMPONENT_ID.fullmatch(str(component)) or (store is not None and not STORE_ID.fullmatch(str(store))):
                    raise DeviceError('Choose an AssetStorage on this computer.')
                self.data['files_to'] = {'component': component, **({'store': store} if store else {})}
            self._write()
        return self.files_to()

    def deny(self, device: str) -> dict:
        """The owner turns a request away. The device, and the address on this network it asked from, wait
        DENIED_WAIT_SECONDS before they ask again (Pipeline is the owner's own account: no wait)."""
        with self.lock:
            request = self.data['requests'].pop(device, None)
            if request is None:
                raise DeviceError('No pairing request is waiting for this device.')
            self.data['denied'][device] = self.clock()
            source = request.get('source')
            if isinstance(source, str) and source and request.get('via') != 'pipeline':
                self.data['denied_sources'][source] = self.clock()
            self._write()
        self._event('device_denied', device=device, name=request['name'])
        return self.status(device)

    def _reported_by_device(self, entry: dict, name) -> str | None:
        """A paired device that asks again gives its name again. It never renames itself (P4 security review, finding
        6: a phone could call itself "Retis MAS Manager on Office"): the record keeps the name the owner approved, or
        the owner's own name for it, which every caller note carries, and a new name it reports is kept beside it as
        `reported_name` for the owner's page. The new name, when it is one; a missing or unchanged name changes nothing."""
        try:
            given = _device_name(name)
        except DeviceError:
            return None
        if entry.get('reported_name', entry['name']) == given:
            return None
        entry['reported_name'] = given
        self._write()
        return given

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
            self.data['revoked'][device] = self.clock()
            self._write()
        self._event('device_revoked', device=device, name=entry['name'])
        self._changed(device)
        return self.status(device)

    # ----- what is shared with paired devices: one switch a component (P1)
    def shared(self, component: str) -> bool:
        with self.lock:
            return component in self.data['shared']

    def share(self, component: str, on: bool, levels: dict | None = None) -> dict:
        """Switch a component on for paired devices (all of it, for every one) or off. A component whose permission
        groups this computer can't read (`levels` empty) can't be switched on."""
        with self.lock:
            if on and levels is not None and not levels:
                raise DeviceError(f'{component} declares permission groups this computer cannot read, so it cannot be shared.')
            shared = set(self.data['shared'])
            (shared.add if on else shared.discard)(component)
            self.data['shared'] = sorted(shared)
            self._write()
        self._event('component_shared' if on else 'component_unshared', component)
        if not on:
            self._changed(None)
        return {'component': component, 'shared': self.shared(component)}


    # ----- decisions (the door)
    def refusal(self, device: str | None, component: str, card: dict, levels: dict, names, *,
    peers: bool = True) -> str | None:
        """None when every one of these names of one call is allowed; else why not, in words for the device.

        `device` is a paired device (None for a Plaza account's call, whose grant already decided it may use the
        component). A shared component's own groups are allowed, never Control or Configure. `peers` False: the
        operations it lists for the owner's other computers are not open to the device either (its call came through
        Pipeline for an account other than the computer owner's own; D1, security review finding 1)."""
        if device is not None:
            if not self.sharing or not self.paired(device):
                return 'This device is not paired with this computer.'
            if not self.shared(component):
                return 'That component is not shared with this device.'
        # A paired device also reaches the operations the component declares for the owner's other computers (Alvin,
        # 2026-12-11, "Pair the Managers": another computer's Manager, paired like any device, calls them for a program
        # there), even where they are its owner's own. Any agent may declare them, and in the open version every paired
        # computer and device reaches them alike, with no roles (Alvin, 2026-12-13, D1); with roles on,
        # and through Pipeline, the roles above decide.
        listed = set(card.get('meta', {}).get('peer_operations') or ()) if device is not None and peers else set()
        for name in names:
            if name in listed:
                continue
            needs = requirements(card, name)
            if not needs or not levels:
                return 'That is not something this component shares.'
            for need in needs:
                if not any(levels.get(group) in OPEN_LEVELS for group in need):
                    return 'Only this computer can do that.'
        return None


    def visible(self, device: str, component: str) -> bool:
        """A component shows to a paired device while it is shared with devices."""
        if not self.sharing or not self.paired(device) or not self.shared(component):
            return False
        return True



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


def _offer(value) -> dict | None:
    """How the asking computer's own door is reached ({manager, pin}, and its port when it says it), when it says so
    well formed; else None. Never an address: only the connection says where it asked from (`request`)."""
    if not isinstance(value, dict):
        return None
    manager, pin = value.get('manager'), value.get('pin')
    if not isinstance(manager, str) or not MANAGER_ID.fullmatch(manager) or not isinstance(pin, str) or not paired.PIN.fullmatch(pin):
        return None
    port = value.get('port')
    port = port if isinstance(port, int) and not isinstance(port, bool) and 1024 <= port <= 65535 else None
    return {'manager': manager, 'pin': pin, **({'port': port} if port else {})}


def _lan_address(value) -> str | None:
    """`value` when it is a private address on this network (as a door's Bonjour advert must give, paired.manager_row),
    else None."""
    import ipaddress
    try:
        address = ipaddress.ip_address(str(value or '').split('%')[0])
    except ValueError:
        return None
    return str(address) if address.is_private and not address.is_loopback and not address.is_link_local else None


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
