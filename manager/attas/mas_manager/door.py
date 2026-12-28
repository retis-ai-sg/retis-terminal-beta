"""The Manager's LAN door for paired devices (Alvin, 2026-11-27): the only way another device reaches this computer's
components, and only while the owner has sharing on.

It listens with HTTPS on this computer's private LAN addresses, with a certificate kept in the Manager's state for ten
years, and Bonjour announces it with that certificate's SHA-256 (`phemacast.network.paired`). It has no fixed port:
it keeps its last one (`door.json`) while that is free on every address, else takes one the system has free, and
paired devices follow the port Bonjour announces. Every
request is signed by a device's key; pairing requests wait for the owner (`devices.py`), and everything else needs an
approved device and a component the owner switched on for devices. Every paired device may use all of a shared
component, and only this computer manages it (start, stop, logs, settings, installs; `devices.py`). The components
themselves still serve only 127.0.0.1: the
door forwards an allowed request there exactly as it was signed, with `Host: 127.0.0.1:<port>` and no `Origin`, and
never to the Manager itself, its private channel or the owner's Terminal. Each device has its own limits (two calls at
a time, one stream, 300 calls a minute), below each component's own, so devices never crowd out this computer's
Terminal; a device's open streams close when its access changes. A call that finds the device's two slots taken waits
its turn (up to 30 s, at most 16 waiting) instead of being turned away, since a page asks for several panels at once.
Each request a device makes is one line of the door's own log (`door.log` beside the device records, about 3 MB at
most): the device, what it asked for, the answer and how long it took; never what it sent or got.

Every call and stream it forwards to a component says who asked (Alvin, 2026-12-05, Office LLM plan): the paired
device and the Plaza account, each with its id and name, whichever are known, and how it came, signed with the key
this Manager gives that component when it starts it (`phemacast.network.service` `X-Retis-Caller`; one key a component,
made from this door's own `caller-key`). A Plaza agent that calls through Plaza as itself (its
grant names no account and it signs as no paired device; Alvin, 2026-12-11, B1) is also named as the agent, by the
name Plaza lists it under (`PlazaLink.agent_name`); the note's account stays the grant's caller id, as before. A
component's owner-only operations (`devices.py` `admin_operations`, under
`Manager: Configure`) never come from a paired device, and through Plaza only for the computer owner's own account:
Plaza's grant says `same_owner` (Alvin, 2026-12-06, P2). The one exception is what a component declares for the owner's
other computers (`meta.peer_operations`, such as a coding consultant's talk operations): a paired device reaches those
too, so another computer's Manager, paired like any device, calls them for a program there (Alvin, 2026-12-11, "Pair the
Managers"). Any agent may declare them (2026-12-13, "any agent can talk to agents on other computers"), and on this
network the open version has no roles for them: every paired computer and device is alike (D1).

Through Pipeline (docs/plans/agents-across-computers.md, P3; Alvin, 2026-12-13, "Build Pipeline P3", D6 "Through
Pipeline, own account") every call is role-based, in either edition. A paired device's signed request the Plaza link
relays passes only on Plaza's grant for an account whose basis is `same_owner` (the computer owner's own account) or
`access_role` (an account the owner gave a role on one of the link's groups). On `same_owner` the rules of the network
apply: the owner holds everything, so the owner's other computers' Managers, which call on the owner's own account,
work as on the network. On `access_role` the grant decides as it does for a Plaza account's call (`_pipeline_allowed`, as `_plaza_allowed`;
P4 security review, finding 1, Alvin, 2026-12-13, "Build all fixes"): the component switched on for Plaza, the grant's
level for what the call does, no operation declared for peers opens by itself, and owner-only operations stay the
owner's own account's. The owner's other computer, which can't reach this one on the network, also pairs through
Pipeline: `GET /pair/hello` tells it this Manager's id, the computer's name and this door's pin, then `/pair`,
`/pair/reveal` and `/pair/status` run as on the network, signed. Each only on a `same_owner` grant naming an account,
and while sharing is on; device keys (`/pair/key`) stay on this network.

Its own limits (P4 security review, findings 5 and 13): paired devices and Plaza callers together hold at most all but
one of each component's slots (`COMPONENT_CALLS`, `COMPONENT_STREAMS`), so this computer's own Terminal and programs
always find one; and on this network one address asks to pair at most PAIRS_PER_MINUTE times a minute, with at most
`devices.WAITING_PER_SOURCE` of its requests waiting and a wait after the owner denies one.

This computer's own Terminal calls components directly, not through the door. It says which Plaza account is signed
in to the window that asked with the Terminal key this Manager keeps (Office LLM phase 5, Alvin, 2026-12-09, "Manager
gives Terminal a key"): made from the door's `caller-key`, kept in `terminal-key` (readable by this computer's user
only), which only this Manager's own Terminal reads, from this Manager's folder (`manager.json` names the file;
phemacast/network/binding.py, 2026-12-13); `mas_terminal_key` no longer says where it is. Each component gets the key
made from it for that component alone when it starts (`phemacast.network.service` `RETIS_TERMINAL_KEY`,
`X-Retis-Local-Caller`), and this Manager checks its own Terminal's notes with the one made for it (`mas-manager`).
"""
from __future__ import annotations

import asyncio
import datetime
import hashlib
import hmac
import ipaddress
import json
import logging
from logging.handlers import RotatingFileHandler
import os
import platform
import secrets
import socket
import ssl
import time
from contextlib import asynccontextmanager, nullcontext
from pathlib import Path

import anyio
import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, Response, StreamingResponse
from starlette.concurrency import run_in_threadpool

from phemacast.network import paired
from phemacast.network.discovery import PROTOCOL as LOCAL_PROTOCOL
from phemacast.network.service import CALLER_ENV, CALLER_HEADER, COMPONENT_ENV, TERMINAL_ENV, component_terminal_key
from phemacast.network.caller_notes import sign_caller
from phemacast.network.service import CALLS_AT_ONCE as LOCAL_CALLS, STREAM_CLOSE_SECONDS, STREAMS_AT_ONCE as LOCAL_STREAMS
from prompits.core.approved_access import SAME_OWNER
from . import devices as D, files as F

LOG = logging.getLogger(__name__)
PORT_FILE = 'door.json'  # the port the door used last, kept while it stays free
MAX_BODY = 1_000_000
MAX_ANSWER = 16_000_000
CALLS_AT_ONCE = 2
STREAMS_AT_ONCE = 1
CALLS_PER_MINUTE = 300
# A call waits this long for one of its device's slots, with at most this many of the device's calls waiting.
QUEUE_SECONDS = 30
MAX_WAITING = 16
DESCRIBE_EVERY = 60
# What every caller through this door together holds of one component's own slots (phemacast.network.service): all but
# one, kept for this computer's own callers.
COMPONENT_CALLS = LOCAL_CALLS - 1
COMPONENT_STREAMS = LOCAL_STREAMS - 1
# New pairing requests (`POST /pair`) one address on this network may make in a minute.
PAIRS_PER_MINUTE = 6
WATCH_SECONDS = 30
NEVER_SHARED = frozenset({'terminal'})
# Limits for Plaza callers are kept per account under this prefix; device ids start with `dev-`.
PLAZA_PREFIX = 'plaza:'
RELAY_EXTENSION = 'retis.mas_manager.relay'
# The bases of Plaza's connection grants on which a paired device's call through Pipeline passes (P3, D1): the computer
# owner's own account, and an account the owner gave a role on one of the link's groups (Plaza's `access_role` basis,
# prompits/core/pipeline_plaza.py ACCESS_ROLE, which never ships).
ROLE_BASIS = 'access_role'
PIPELINE_BASES = frozenset({SAME_OWNER, ROLE_BASIS})
THROUGH_PIPELINE = ("Through Pipeline, a paired device reaches this computer only on Plaza's grant for an account: its "
                    "owner's own, or one its owner gave a role.")
PAIR_OWNER_ONLY = "Pairing through Plaza is for this computer's owner's own account only."
OWNER_ONLY_PLAZA = "Only this computer's owner may do that through Plaza."
READ_ONLY_GRANT = "Plaza's grant allows reading this component only."
CALLER_KEY = 'caller-key'  # the door's own key; each component's is made from it
WINDOWS = os.name == 'nt'  # file modes there say nothing of who may read
TERMINAL_KEY = 'terminal-key'  # this computer's Terminal's key, made from it, for the file the Terminal reads


def plaza_level(card: dict, levels: dict, names) -> str | None:
    """The level a Plaza caller needs for these names of one call: 'read' when a read (or audit) group covers each of
    them, 'write' when a write group must, None when only control or configuration groups cover one (or none does)."""
    from prompits.core.access_roles import requirements
    need = 'read'
    for name in names:
        needs = requirements(card, name)
        if not needs:
            return None
        for groups in needs:
            kinds = {levels.get(group) for group in groups}
            if kinds & {'read', 'audit'}:
                continue
            if 'write' in kinds:
                need = 'write'
                continue
            return None
    return need
CERTIFICATE, KEY = 'door-certificate.pem', 'door-key.pem'


def caller_master(folder) -> str:
    """The door's own key for saying who asked (made once, owner-only), as 64 hex digits."""
    path = Path(folder) / CALLER_KEY
    try:
        value = path.read_text(encoding='utf-8').strip()
        if len(value) == 64 and all(c in '0123456789abcdef' for c in value):
            return value
    except OSError:
        pass
    value = secrets.token_hex(32)
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descriptor, 'w', encoding='utf-8', newline='\n') as handle:
        handle.write(value + '\n')
    return value


def component_key(master: str, component: str) -> str:
    """One component's key: what it checks who asked with, so no component can say who asked another one."""
    return hmac.new(bytes.fromhex(master), b'retis-caller/' + component.encode(), hashlib.sha256).hexdigest()


def terminal_master(master: str) -> str:
    """This computer's Terminal's key, made from the door's own, so it stays the same across restarts."""
    return hmac.new(bytes.fromhex(master), b'retis-terminal', hashlib.sha256).hexdigest()


def terminal_key(folder, master: str) -> Path:
    """The file holding this computer's Terminal's key, readable by this computer's user only; written again when it
    is missing or differs."""
    path = Path(folder) / TERMINAL_KEY
    value = terminal_master(master)
    try:
        # Windows reports 0o666 or 0o444 whatever the folder's access list says, so only the value decides there: the
        # folder is the user's own. Elsewhere a file others may read is written again.
        if path.read_text(encoding='utf-8').strip() == value and (WINDOWS or not path.stat().st_mode & 0o077):
            return path
    except OSError:
        pass
    # A new file, private from its first byte, swapped in whole: two MAS Managers starting at once each write their
    # own and the last one stays, where deleting and remaking the file let one of them fail with FileExistsError
    # (a Windows start on 2026-12-26).
    temporary = path.with_name(f'{path.name}.{os.getpid()}.{secrets.token_hex(4)}')
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(descriptor, 'w', encoding='utf-8', newline='\n') as handle:
            handle.write(value + '\n')
        os.replace(temporary, path)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise
    return path


def certificate(folder) -> tuple[Path, Path, str]:
    """The door's certificate and key (made once, valid ten years) and the certificate's SHA-256, its pin."""
    folder = Path(folder)
    cert_path, key_path = folder / CERTIFICATE, folder / KEY
    if not cert_path.is_file() or not key_path.is_file():
        from cryptography import x509
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric import ec
        from cryptography.x509.oid import NameOID
        key = ec.generate_private_key(ec.SECP256R1())
        name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, 'Retis MAS Manager')])
        now = datetime.datetime.now(datetime.timezone.utc)
        cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
                .serial_number(x509.random_serial_number()).not_valid_before(now - datetime.timedelta(days=1))
                .not_valid_after(now + datetime.timedelta(days=3650))
                .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
                .sign(key, hashes.SHA256()))
        descriptor = os.open(key_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(descriptor, 'wb') as handle:
            handle.write(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                           serialization.NoEncryption()))
        cert_path.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    pin = hashlib.sha256(ssl.PEM_cert_to_DER_cert(cert_path.read_text(encoding='utf-8'))).hexdigest()
    return cert_path, key_path, pin


def lan_addresses() -> list[str]:
    """This computer's private LAN IPv4 addresses; none when no network is up."""
    from phemacast.network.discovery import advertised_addresses
    return [address for address in advertised_addresses() if not ipaddress.ip_address(address).is_loopback]


def attached_networks():
    from phemacast.network.tls import interface_networks
    return [network for network in interface_networks() if network.version == 4]


def access_log(folder) -> logging.Logger:
    """The door's own request log, `door.log` in `folder`: one line a request, about 3 MB kept in all."""
    path = Path(folder) / 'door.log'
    logger = logging.getLogger('retis.mas_manager.door.' + hashlib.sha256(str(path).encode()).hexdigest()[:12])
    logger.setLevel(logging.INFO)
    logger.propagate = False
    if not logger.handlers:
        handler = RotatingFileHandler(path, maxBytes=1_000_000, backupCount=2, encoding='utf-8')
        handler.setFormatter(logging.Formatter('%(asctime)s %(message)s'))
        logger.addHandler(handler)
    return logger


class Limits:
    """One device's limits: calls at once (and how many wait for a turn), streams at once, calls a minute."""

    def __init__(self):
        self.calls = asyncio.Semaphore(CALLS_AT_ONCE)
        self.streams = asyncio.Semaphore(STREAMS_AT_ONCE)
        self.window = [time.monotonic(), 0]
        self.waiting = 0

    def count(self) -> bool:
        now = time.monotonic()
        if now - self.window[0] >= 60:
            self.window[:] = [now, 0]
        self.window[1] += 1
        return self.window[1] <= CALLS_PER_MINUTE


class MadeWhenSent(Response):
    """An answer made only when it is sent, by `making` (a context manager that gives the answer to send). What it takes
    for that is given back when the sending ends, however it ends: also when the caller left before the first byte."""

    def __init__(self, making):
        super().__init__()
        self.making = making

    async def __call__(self, scope, receive, send):
        async with self.making as answer:
            await answer(scope, receive, send)


class Door:
    def __init__(self, agent, devices: D.Devices, folder, *, port: int | None = None, addresses=None, advertise=True,
                 clock=time.time):
        self.agent, self.devices, self.folder = agent, devices, Path(folder)
        self.folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.port = int(port) if port else self._last_port()  # 0 until the door first opens
        self.fixed_addresses = list(addresses) if addresses is not None else None  # tests: 127.0.0.1
        self.advertise, self.clock = advertise, clock
        self.cert_path, self.key_path, self.pin = certificate(self.folder)
        self.caller_master = caller_master(self.folder)
        self.terminal_key_file = terminal_key(self.folder, self.caller_master)
        self.nonces = paired.NonceCache()
        self.limits: dict[str, Limits] = {}
        # Each component's slots every caller through the door shares, and each address's new pairing requests.
        self.component_calls: dict[str, asyncio.Semaphore] = {}
        self.component_streams: dict[str, asyncio.Semaphore] = {}
        self.pair_counts: dict[str, list] = {}
        self.closers: dict[str | None, set[asyncio.Event]] = {}
        # Files paired computers are sending here now (files.py): {transfer: its upload in AssetStorage}.
        self.transfers: dict[str, dict] = {}
        self.descriptors: dict[str, tuple[float, int, dict]] = {}
        self.addresses: list[str] = []
        self.networks = []
        self.server = self.task = self.watch = self.advert = None
        self.loop: asyncio.AbstractEventLoop | None = None
        self.state = 'off'
        self.log = access_log(self.folder)
        devices.listeners.append(self._access_changed)
        self.app = FastAPI(docs_url=None, openapi_url=None, redoc_url=None)
        self._install()

    # ----- what the owner's page shows
    def summary(self) -> dict:
        return {'state': self.state, 'addresses': list(self.addresses), 'port': self.port, 'pin': self.pin}

    # ----- components
    def component_env(self, component: str) -> dict:
        """What every start of a component is given (the supervisor's `component_env`): its key for who asked through
        this door, and the one for the account this computer's Terminal names, with its id that key was made for."""
        return {CALLER_ENV: component_key(self.caller_master, component),
                TERMINAL_ENV: component_terminal_key(terminal_master(self.caller_master), component),
                COMPONENT_ENV: component}

    def caller_header(self, request, component: str, body: bytes) -> str:
        """Who asked, for the component, signed: the paired device and the Plaza account together, whichever are known
        (a paired device through Plaza is both), and how it came."""
        grant = getattr(request.state, 'grant', None) or {}
        user = grant.get('user') if isinstance(grant.get('user'), dict) else {}
        relayed = (request.scope.get('extensions') or {}).get(RELAY_EXTENSION) is not None
        caller = {'via': 'pipeline' if relayed else 'network'}
        if getattr(request.state, 'manage', False) is True:
            caller['manage'] = True  # it may use the component's owner-only operations (`_allowed`, `_plaza_allowed`)
        account_id = str(user.get('id') or (grant.get('callerId') if request.state.device is None else '') or '')
        if account_id:
            caller['account'] = {'id': account_id, 'name': str(user.get('display_name') or user.get('username') or 'Plaza account')}
        device = request.state.device
        agent = getattr(request.state, 'agent', None)
        if agent and not device:
            caller['agent'] = dict(agent)  # a Plaza agent calling as itself (`_calling_agent`)
        if device:
            # The name and platform as the owner approved them (or the owner's own name for it), never one the device
            # reported since (`devices.py`, P4 review finding 6): a paired Manager's platform is 'Retis MAS Manager'.
            entry = self.devices.data['devices'].get(device) or {}
            caller['device'] = {'id': device, 'name': str(entry.get('name') or 'Device')}
            caller.update(kind='device', **caller['device'])
            if entry.get('platform'):
                caller['platform'] = str(entry['platform'])
        else:
            caller['account'] = caller.get('account') or {'id': 'plaza', 'name': 'Plaza account'}
            caller.update(kind='account', **caller['account'])
        return sign_caller(component_key(self.caller_master, component), caller, body)

    @staticmethod
    async def _calling_agent(link, grant) -> dict | None:
        """{id, name} of a Plaza agent calling through Plaza as itself: its grant names no account (a Terminal's call
        names the window's account) and no paired device signed it. Named as Plaza lists it, else 'Plaza agent'."""
        caller = str(grant.get('callerId') or '')
        if not caller or (grant.get('user') or {}).get('id'):
            return None
        lookup = getattr(link, 'agent_name', None)
        try:
            name = await lookup(caller) if lookup is not None else ''
        except Exception as error:  # the call goes on; only its name is missing
            LOG.warning('The name of an agent calling through Plaza could not be read: %s', error)
            name = ''
        return {'id': caller, 'name': name or 'Plaza agent'}

    def component_port(self, component: str) -> int:
        """The port a component's own program listens on (its `--port`), from this Manager's records; never the
        Manager's own, its private channel's, the door's, or a component this computer keeps for itself."""
        from prompits.components.supervisor import SupervisorError
        manager = self.agent.manager
        record = (manager.state.read().get('components') or {}).get(component) or {}
        if component in NEVER_SHARED or record.get('bundled'):
            raise HTTPException(403, 'That program is not shared with devices.')
        try:
            entry = manager.supervisor.component(component)
        except SupervisorError as error:
            raise HTTPException(404, 'No such component on this computer.') from error
        # The port this start of the component was given (the manager gives each start a free one), never the run's.
        port = manager.supervisor.ports(component).get('--port') if entry.run else None
        if not port:
            raise HTTPException(404, 'That component has no service to share.')
        own = {self.port, int(self.agent.resource.config['port']), *self._control_port()}
        if not 1024 <= port <= 65535 or port in own:
            raise HTTPException(403, 'That program is not shared with devices.')
        return port

    def _last_port(self) -> int:
        try:
            port = int(json.loads((self.folder / PORT_FILE).read_text(encoding='utf-8'))['port'])
        except (OSError, ValueError, KeyError, TypeError):
            return 0
        return port if 1024 <= port <= 65535 else 0

    def _keep_port(self, port: int):
        if port != self._last_port():
            path = self.folder / PORT_FILE
            temp = path.with_suffix('.tmp')
            temp.write_text(json.dumps({'port': port}) + '\n', encoding='utf-8', newline='\n')
            temp.replace(path)

    def _taken_ports(self) -> set[int]:
        """The Manager's own port, its private channel's and its components': the door takes none of them."""
        taken = set(self._control_port())
        try:
            taken.add(int(self.agent.resource.config['port']))
        except (AttributeError, KeyError, TypeError, ValueError):
            pass
        supervisor = getattr(getattr(self.agent, 'manager', None), 'supervisor', None)
        processes = getattr(getattr(self.agent, 'manager', None), 'state', None)
        try:
            for component in (processes.read().get('processes') or {}) if processes else ():
                taken.update(supervisor.ports(component).values())
        except Exception:  # a record being written: the door's own check below still refuses a clash
            pass
        return taken

    def _bind(self, addresses) -> tuple[int, list]:
        """One socket per address, all on one port: the last port while it is free on every address, else one the
        system gives on the first address, tried on the rest."""
        taken = self._taken_ports()
        tries = [self.port] if self.port and self.port not in taken else []
        tries += [0] * 8
        error = OSError('No port is free on every address.')
        for port in tries:
            sockets = []
            try:
                for address in addresses:
                    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                    try:
                        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                        sock.bind((address, port))
                    except OSError:
                        sock.close()
                        raise
                    port = sock.getsockname()[1]  # what the system gave the first address, for the others
                    sockets.append(sock)
                if port in taken:
                    raise OSError(f'Port {port} belongs to the Manager or a component.')
                return port, sockets
            except OSError as failure:
                error = failure
                for sock in sockets:
                    sock.close()
        raise error

    def _control_port(self):
        try:
            return {int(json.loads((self.agent.state_folder / 'control.json').read_text(encoding='utf-8'))['port'])}
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            return set()

    async def describe(self, component: str, *, force=False) -> tuple[int, dict]:
        """(port, descriptor) of a running component, read again when a minute old; 503 when it isn't answering."""
        port = self.component_port(component)
        cached = self.descriptors.get(component)
        if cached and not force and cached[1] == port and time.monotonic() - cached[0] < DESCRIBE_EVERY:
            return port, cached[2]
        try:
            async with httpx.AsyncClient(trust_env=False, follow_redirects=False, timeout=5) as client:  # tls: loopback (a component on 127.0.0.1)
                answer = await client.get(f'http://127.0.0.1:{port}/local/v2/resource', headers={'host': f'127.0.0.1:{port}'})
            descriptor = answer.json() if answer.status_code == 200 else None
        except (httpx.HTTPError, ValueError):
            descriptor = None
        if not isinstance(descriptor, dict) or descriptor.get('protocol') != LOCAL_PROTOCOL:
            raise HTTPException(503, f'{component} is not answering on this computer.')
        self.descriptors[component] = (time.monotonic(), port, descriptor)
        return port, descriptor

    def card(self, component: str) -> tuple[dict, dict]:
        """The component's card from its last description (or the Manager's own groups alone, while it never ran)."""
        cached = self.descriptors.get(component)
        return D.component_card(cached[2] if cached else {})

    def describe_now(self, component: str) -> tuple[dict, dict]:
        """For the owner's page (a worker thread): describe the component when it runs, and return its card."""
        if self.loop and self.loop.is_running():
            try:
                asyncio.run_coroutine_threadsafe(self.describe(component, force=True), self.loop).result(6)
            except Exception:  # not running: the card it last had, or the Manager's groups alone
                pass
        return self.card(component)

    # ----- access changes close what a device has open
    def _access_changed(self, device):
        if self.loop is None:
            return

        def close():
            targets = [event for key, events in self.closers.items() if device is None or key == device for event in events]
            for event in targets:
                event.set()
        self.loop.call_soon_threadsafe(close)

    # ----- the HTTP surface
    def _install(self):
        app = self.app

        @app.middleware('http')
        async def logged(request: Request, next):
            began, request.state.device = time.monotonic(), None
            request.state.owner_grant = False  # a relayed grant for the computer owner's own account (`relayed`)
            response = await boundary(request, next)
            device = request.state.device
            name = ((self.devices.data['devices'].get(device) or {}).get('name') or '') if device else ''
            self.log.info('%s %s %s %s %d %dms', device or '-', json.dumps(name, ensure_ascii=False), request.method,
                          request.url.path, response.status_code, round((time.monotonic() - began) * 1000))
            return response

        async def boundary(request: Request, next):
            relay = (request.scope.get('extensions') or {}).get(RELAY_EXTENSION)
            if relay is not None:
                return await relayed(request, next, relay)
            if not self.devices.sharing:
                return JSONResponse({'detail': 'This computer is not sharing with devices now.'}, 403)
            if request.headers.get('origin') or request.headers.get('host') not in self._hosts():
                return JSONResponse({'detail': 'Refused.'}, 403)
            if not self._client_allowed(request.client.host if request.client else ''):
                return JSONResponse({'detail': 'Only devices on this network are accepted.'}, 403)
            payload = bytearray()
            async for chunk in request.stream():
                payload.extend(chunk)
                if len(payload) > MAX_BODY:
                    return JSONResponse({'detail': 'Request too large.'}, 413)
            body = bytes(payload)
            pairing = request.url.path.startswith('/pair')
            address = request.client.host if request.client else ''
            if (request.method, request.url.path) == ('POST', '/pair') and not self._pair_counted(address):
                return JSONResponse({'detail': 'Too many pairing requests from this address; wait a minute.'}, 429)
            try:
                claims = paired.verify_request(
                    request.headers.get(paired.HEADER, ''), manager_id=self.devices.manager_id, pin=self.pin,
                    method=request.method, path=request.url.path, query=request.url.query, body=body,
                    key_for=lambda device, key: self.devices.key_for(device, key, pairing=pairing), nonces=self.nonces,
                    clock=self.clock)
            except PermissionError as error:
                return JSONResponse({'detail': str(error)}, 401)
            device = claims['device']
            if device not in self.limits and len(self.limits) >= 1000:  # keys made up by the thousand don't pile up here
                for stale in [key for key in self.limits if not self.devices.paired(key)][:500]:
                    self.limits.pop(stale, None)
            limits = self.limits.setdefault(device, Limits())
            request.state.device = device
            if not limits.count():
                return JSONResponse({'detail': 'Too many requests from this device; wait a minute.'}, 429)
            if not pairing:
                if not self.devices.paired(device):
                    return JSONResponse({'detail': 'This device is not paired with this computer.'}, 401)
                self.devices.seen(device, 'network', request.client.host if request.client else None)
            request.state.device, request.state.body, request.state.limit = device, body, device
            request.state.plaza = request.state.grant = None
            request.state.via, request.state.source = 'network', address
            request.state.key = paired.read_signed(request.headers[paired.HEADER])[1]
            response = await next(request)
            response.headers.update({'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff'})
            return response

        async def relayed(request: Request, next, relay):
            """A request the Manager's Plaza link relayed from Pipeline (plaza_link.py): it came with Plaza's verified
            grant, not over this network, so the LAN checks don't apply. A paired device's signed request is that
            device's (sharing on, as on the LAN), on a grant for an account whose basis is `same_owner` or `access_role`
            (P3: role-based in either edition); any other is the granted account's, under Plaza's decision. A signed
            pairing request (the owner's other computer pairing through Pipeline) needs the owner's own account."""
            body = await request.body()
            if len(body) > MAX_BODY:
                return JSONResponse({'detail': 'Request too large.'}, 413)
            header = request.headers.get(paired.HEADER, '')
            request.state.plaza, request.state.via, request.state.agent = None, 'pipeline', None
            request.state.grant = grant = relay.get('claims') or {}
            account = str((grant.get('user') or {}).get('id') or '') if isinstance(grant.get('user'), dict) else ''
            # The computer owner's own account, through their own site (`same_owner` names whose agents both ends are).
            request.state.owner_grant = bool(account) and grant.get('basis') == SAME_OWNER
            request.state.source = 'pipeline:' + account
            pairing = request.url.path.startswith('/pair')
            if header:
                if not self.devices.sharing:
                    return JSONResponse({'detail': 'This computer is not sharing with devices now.'}, 403)
                if not account or grant.get('basis') not in PIPELINE_BASES:
                    return JSONResponse({'detail': THROUGH_PIPELINE}, 403)
                if pairing and not request.state.owner_grant:
                    return JSONResponse({'detail': PAIR_OWNER_ONLY}, 403)
                try:
                    claims = paired.verify_request(
                        header, manager_id=self.devices.manager_id, pin=self.pin, method=request.method,
                        path=request.url.path, query=request.url.query, body=body,
                        key_for=lambda device, key: self.devices.key_for(device, key, pairing=pairing), nonces=self.nonces,
                        clock=self.clock)
                except PermissionError as error:
                    return JSONResponse({'detail': str(error)}, 401)
                device = key = claims['device']
                if not pairing and not self.devices.paired(device):
                    return JSONResponse({'detail': 'This device is not paired with this computer.'}, 401)
                self.devices.seen(device, 'pipeline')
                request.state.key = paired.read_signed(header)[1]
            else:
                if request.url.path.startswith('/manager/'):
                    return JSONResponse({'detail': 'Only a paired device opens the Manager page through Plaza.'}, 403)
                grant = relay.get('claims') or {}
                device = None
                key = PLAZA_PREFIX + str((grant.get('user') or {}).get('id') or grant.get('callerId') or '')
                request.state.plaza = grant
                request.state.agent = await self._calling_agent(relay.get('link'), grant)
            if key not in self.limits and len(self.limits) >= 1000:
                for stale in [k for k in self.limits if not k.startswith(PLAZA_PREFIX) and not self.devices.paired(k)][:500]:
                    self.limits.pop(stale, None)
            limits = self.limits.setdefault(key, Limits())
            if not limits.count():
                return JSONResponse({'detail': 'Too many requests; wait a minute.'}, 429)
            request.state.device, request.state.limit, request.state.body = device, key, body
            response = await next(request)
            response.headers.update({'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff'})
            return response

        def json_body(request) -> dict:
            try:
                value = json.loads(request.state.body or b'{}')
            except ValueError:
                raise HTTPException(422, 'Expected a JSON object.') from None
            if not isinstance(value, dict):
                raise HTTPException(422, 'Expected a JSON object.')
            return value

        def refuse(error):
            raise HTTPException(409, str(error)) from error

        def pairing_here(request):
            """A pairing request on this network, or through Pipeline signed by a device on the owner's own account
            (P3, D6); an unsigned one through Plaza never."""
            if getattr(request.state, 'plaza', None) is not None:
                raise HTTPException(403, 'Through Plaza, only a request your other computer\'s MAS Manager signed pairs.')
            if getattr(request.state, 'via', None) == 'pipeline' and not getattr(request.state, 'owner_grant', False):
                raise HTTPException(403, PAIR_OWNER_ONLY)

        @app.get('/pair/hello')
        async def hello(request: Request):
            """Through Pipeline, for the computer owner's own account only: what a Manager on the owner's other computer
            needs to pair with this one there (P3): this Manager's id, this computer's name, and this door's pin, which
            every signed request names. The stream's TLS is pinned to this link's Plaza identity, so the answer is this
            computer's."""
            if getattr(request.state, 'via', None) != 'pipeline' or not getattr(request.state, 'owner_grant', False):
                raise HTTPException(403, PAIR_OWNER_ONLY)
            if not self.devices.sharing:
                raise HTTPException(403, 'This computer is not sharing with devices now.')
            return {'manager': {'id': self.devices.manager_id, 'name': self.computer()}, 'pin': self.pin,
                    'protocol': paired.PROTOCOL}

        @app.post('/pair')
        async def pair(request: Request):
            pairing_here(request)
            value = json_body(request)
            try:
                answer = self.devices.request(request.state.key, value.get('name'), value.get('platform'), value.get('commitment'),
                                              {key: value.get(key) for key in D.DETAILS},
                                              via='pipeline' if request.state.via == 'pipeline' else 'network',
                                              source=getattr(request.state, 'source', None), computer=value.get('computer'))
            except D.DeviceError as error:
                refuse(error)
            return {**answer, 'manager': {'id': self.devices.manager_id, 'name': self.computer()}}

        @app.post('/pair/reveal')
        async def reveal(request: Request):
            pairing_here(request)
            value = json_body(request)
            try:
                return self.devices.reveal(request.state.device, paired.unb64(str(value.get('nonce') or ''), 32), self.pin)
            except (D.DeviceError, ValueError) as error:
                refuse(error)

        @app.post('/pair/status')
        async def status(request: Request):
            pairing_here(request)
            return self.devices.status(request.state.device)


        @app.get('/shared')
        async def shared(request: Request):
            """What this device may use here: the Manager's page and each component switched on for devices."""
            if request.state.device is None and not request.url.path.startswith('/pair'):
                raise HTTPException(403, 'Plaza callers find what this computer shares on its Plaza card.')
            device = request.state.device
            rows = []
            installed = self._installed()
            for component in installed:
                if not self.devices.visible(device, component):
                    continue
                try:
                    port, descriptor = await self.describe(component)
                except HTTPException:
                    continue
                rows.append({'component': component, 'resourceId': descriptor.get('id'), 'name': descriptor.get('name'),
                             'kind': descriptor.get('kind') or '', 'origin': f'http://127.0.0.1:{port}',
                             # What a program on the owner's other computer may call here through its Manager; none on
                             # another account's role through Pipeline, where they don't open (`_allowed`).
                             **({'peers': peers} if (peers := D.peer_operations(descriptor)) and
                                self._role_grant(request) is None else {})})
            manager = self.agent.resource
            answer = {'manager': {'resourceId': manager.config['resourceId'], 'name': manager.config['name'],
                                  'kind': manager.config.get('kind', 'manager'), 'origin': manager.endpoint['url'],
                                  'computer': self.computer(),
                                  # The name the owner gave this computer (Sharing tab), when set.
                                  **({'location': place} if (place := (getattr(self.agent, 'plaza_link', None) and
                                                                       self.agent.plaza_link.location())) else {})},
                      'components': rows, 'role': self.devices.role_label(device)}
            return answer

        # Files from the owner's other computers (files.py): a paired computer its owner lets send files here starts one
        # (its name, size, sha256 and kind), then sends its parts, each going straight into the AssetStorage the owner
        # chose here, which checks its type and size. The last part's answer says where it is kept.
        @app.post('/manager/files')
        async def file_begin(request: Request):
            device = self._file_sender(request)
            value = json_body(request)
            try:
                name = F.clean_name(value.get('name'))
            except F.FileError as error:
                raise HTTPException(422, str(error)) from None
            size, sha256 = value.get('size'), value.get('sha256')
            kind = (value.get('asset_type'), value.get('media_type'))
            if type(size) is not int or size <= 0 or not isinstance(sha256, str) or not F.SHA256.fullmatch(sha256):
                raise HTTPException(422, 'Give the file\'s size and sha256.')
            if size > F.MAX_FILE:
                raise HTTPException(413, f'Files of up to {F.MAX_FILE // (1024 * 1024)} MB are taken here.')
            if kind not in F.KIND_VALUES:
                raise HTTPException(415, F.NOT_KEPT)
            note = ' '.join(str(value.get('note') or '').split())[:F.MAX_NOTE]
            component, store = await self._files_place()
            self._expire_transfers()
            if sum(1 for t in self.transfers.values() if t['device'] == device) >= F.OPEN_PER_DEVICE:
                raise HTTPException(429, 'That computer is already sending files here; wait for them to finish.')
            if len(self.transfers) >= F.OPEN_AT_MOST:
                raise HTTPException(429, 'This computer is taking other files now; try again in a minute.')
            sender = str((self.devices.data['devices'].get(device) or {}).get('name') or 'Another computer')
            sender = sender.removeprefix(D.MANAGER_PLATFORM + ' on ')
            started = await self._component_json(request, component, 'asset_put', {
                'asset_type': kind[0], 'media_type': kind[1], 'name': name, 'size': size, 'sha256': sha256,
                'owner': 'local', 'tags': ['received', F.tag_for(sender)],
                'description': (f'From {sender}' + (f': {note}' if note else '.'))[:1000], **({'store': store} if store else {})})
            parts, part_bytes = started.get('parts'), started.get('part_bytes')
            if not isinstance(started.get('upload_id'), str) or type(parts) is not int or type(part_bytes) is not int:
                raise HTTPException(502, 'AssetStorage answered the file in a way this computer does not know.')
            transfer = 'f-' + secrets.token_hex(12)
            self.transfers[transfer] = {'device': device, 'upload': started['upload_id'], 'component': component,
                                        'parts': parts, 'name': name, 'size': size, 'sender': sender,
                                        'started': time.monotonic()}
            return {'transfer': transfer, 'parts': parts, 'part_bytes': part_bytes}

        @app.post('/manager/files/part')
        async def file_part(request: Request):
            device = self._file_sender(request)
            value = json_body(request)
            self._expire_transfers()
            transfer = self.transfers.get(str(value.get('transfer') or ''))
            if transfer is None or transfer['device'] != device:
                raise HTTPException(404, 'That file is no longer being taken here; send it again.')
            index, content = value.get('index'), value.get('content_base64')
            if type(index) is not int or not isinstance(content, str):
                raise HTTPException(422, 'Give the part\'s number and content.')
            try:
                answer = await self._component_json(request, transfer['component'], 'asset_put_part',
                                                    {'upload_id': transfer['upload'], 'index': index,
                                                     'content_base64': content})
            except HTTPException:
                self.transfers.pop(str(value.get('transfer')), None)  # AssetStorage refused it: it ends here too
                raise
            asset = answer.get('asset') if isinstance(answer.get('asset'), dict) else None
            if asset is None:
                return {'received': answer.get('received'), 'parts': transfer['parts']}
            self.transfers.pop(str(value.get('transfer')), None)
            where = self.component_name(transfer['component'])
            self.devices._event('file_received', transfer['component'], device=device, name=transfer['name'],
                                sender=transfer['sender'], size=transfer['size'])
            return {'received': transfer['parts'], 'parts': transfer['parts'],
                    'file': {'name': str(asset.get('name') or transfer['name']), 'size': transfer['size'],
                             'asset': str(asset.get('asset_id') or ''), 'store': str(asset.get('store') or ''),
                             'where': where, 'computer': self.computer()}}

        # The Manager's own page: its descriptor, Phema and view files as this computer serves them; its one pulse runs
        # here for the device, limited to the components shared with it.
        @app.get('/manager/local/v2/{rest:path}')
        async def manager_file(rest: str, request: Request):
            if not rest.startswith(('resource', 'phemas/', 'views/')):
                raise HTTPException(404, 'Not found.')
            return await self._forward(int(self.agent.resource.config['port']), 'GET', '/local/v2/' + rest, b'')

        @app.post('/manager/local/v2/call')
        async def manager_call(request: Request):
            value = json_body(request)
            if value.get('operation') != 'mas_manager_dispatch' or not isinstance(value.get('parameters'), dict):
                raise HTTPException(403, 'Devices may use only the Manager page here.')
            extra = {}
            async with self._slot(self.limits[request.state.limit]):
                return await run_in_threadpool(self.agent.device_dispatch, request.state.device, value['parameters'],
                                               self, **extra)

        @app.get('/components/{component}/local/v2/{rest:path}')
        async def component_file(component: str, rest: str, request: Request):
            if rest == 'resource':
                name = D.RESOURCE
            elif rest.startswith('phemas/'):
                name = D.PHEMAS
            elif rest.startswith('views/'):
                name = D.VIEWS
            else:
                raise HTTPException(404, 'Not found.')
            port, card = await self._allowed(request, component, [name])
            return await self._forward(port, 'GET', '/local/v2/' + rest, b'')

        @app.post('/components/{component}/local/v2/call')
        async def component_call(component: str, request: Request):
            value = json_body(request)
            operation, parameters = value.get('operation'), value.get('parameters')
            if not isinstance(operation, str) or not isinstance(parameters, dict):
                raise HTTPException(422, 'Provide an operation and parameter object.')
            if operation == 'fetch':
                raise HTTPException(403, 'Call the operation by its own name.')
            port, _ = await self._allowed(request, component, None, operation=operation, parameters=parameters)
            async with self._slot(self.limits[request.state.limit], component):
                return await self._forward(port, 'POST', '/local/v2/call', request.state.body,
                                           caller=self.caller_header(request, component, request.state.body))

        @app.post('/components/{component}/local/v2/stream')
        async def component_stream(component: str, request: Request):
            value = json_body(request)
            operation, parameters = value.get('operation'), value.get('parameters')
            if not isinstance(operation, str) or not isinstance(parameters, dict):
                raise HTTPException(422, 'Invalid stream request.')
            port, _ = await self._allowed(request, component, None, operation=operation, parameters=parameters)
            return self._stream(request.state.limit, port, request.state.body, component=component,
                                caller=self.caller_header(request, component, request.state.body))

    # ----- files from the owner's other computers (files.py)
    def _file_sender(self, request) -> str:
        """The paired computer sending a file here: one its owner lets send files here (`devices.files_from`), on this
        network, or through Pipeline on the computer owner's own account (no other account sends files here)."""
        device = getattr(request.state, 'device', None)
        if device is None or not self.devices.paired(device):
            raise HTTPException(403, 'Only your other computers, paired with this one, send files here.')
        if getattr(request.state, 'via', None) == 'pipeline' and not getattr(request.state, 'owner_grant', False):
            raise HTTPException(403, 'Through Plaza, only your own account sends files here.')
        if not self.devices.files_from(device):
            name = str((self.devices.data['devices'].get(device) or {}).get('name') or 'That computer')
            raise HTTPException(403, f"This computer doesn't take files from {name}. Its owner can allow it there: "
                                     'MAS Manager, Local devices, Devices.')
        return device


    def asset_storages(self) -> list[str]:
        """The components on this computer that keep files as AssetStorage does (asset_put and its parts), from what
        each said last; never one this computer keeps for itself."""
        found = []
        for component in self._installed():
            cached = self.descriptors.get(component)
            operations = set((cached[2] if cached else {}).get('operations') or ())
            if {'asset_put', 'asset_put_part'} <= operations:
                found.append(component)
        return found

    async def _files_place(self) -> tuple[str, str | None]:
        """(component, store) that keeps the files sent here: the AssetStorage the owner chose, else the only one on this
        computer. 409 with words for the sender when there is none, or it isn't running."""
        place = self.devices.files_to()
        if place is None:
            for component in self._installed():
                try:
                    await self.describe(component)
                except HTTPException:
                    continue
            found = self.asset_storages()
            if len(found) != 1:
                raise HTTPException(409, "This computer has no AssetStorage chosen for files from your other computers. "
                                         "Choose one there: MAS Manager, Local devices, Devices." if found else
                                    "This computer keeps files from your other computers in AssetStorage, and none runs "
                                    "there. Install Local AssetStorage there first.")
            place = {'component': found[0]}
        try:
            _, descriptor = await self.describe(place['component'])
        except HTTPException:
            raise HTTPException(409, "The AssetStorage that keeps files on this computer isn't running now.") from None
        if not {'asset_put', 'asset_put_part'} <= set(descriptor.get('operations') or ()):
            raise HTTPException(409, "The AssetStorage chosen for files on this computer doesn't keep files.")
        return place['component'], place.get('store')

    def component_name(self, component: str) -> str:
        """A component's own name, as it said last (its id until it has said)."""
        cached = self.descriptors.get(component)
        descriptor = cached[2] if cached else {}
        return str(descriptor.get('name') or (descriptor.get('resource') or {}).get('name') or component)[:80]

    async def _component_json(self, request, component: str, operation: str, parameters: dict) -> dict:
        """One operation of a component on this computer for a paired computer's file, signed as that computer's call
        (an audit trail, where one is kept, names it); its JSON answer, or its refusal in its own words."""
        port = self.component_port(component)
        body = json.dumps({'operation': operation, 'parameters': parameters}, separators=(',', ':')).encode()
        answer = await self._forward(port, 'POST', '/local/v2/call', body, caller=self.caller_header(request, component, body))
        try:
            value = json.loads(answer.body or b'{}')
        except ValueError:
            value = None
        if answer.status_code >= 400:
            detail = value.get('detail') if isinstance(value, dict) else None
            raise HTTPException(answer.status_code if answer.status_code in (409, 413, 415, 422, 429, 503, 507) else 502,
                                str(detail or 'AssetStorage refused the file.')[:300])
        if not isinstance(value, dict):
            raise HTTPException(502, 'AssetStorage answered something other than JSON.')
        return value

    def _expire_transfers(self):
        now = time.monotonic()
        for key, transfer in list(self.transfers.items()):
            if now - transfer['started'] > F.TRANSFER_SECONDS:
                self.transfers.pop(key, None)

    def never_shared(self) -> set[str]:
        """Programs this computer keeps for itself: the owner's Terminal and anything the host app bundles."""
        records = self.agent.manager.state.read().get('components') or {}
        return set(NEVER_SHARED) | {component for component, record in records.items() if (record or {}).get('bundled')}

    def follow_sharing(self):
        """From a worker thread (the owner's page): open or close the door as sharing now says, and wait for it."""
        if self.loop and self.loop.is_running():
            asyncio.run_coroutine_threadsafe(self.set_sharing(self.devices.sharing), self.loop).result(15)

    def _hosts(self) -> set[str]:
        return {f'{address}:{self.port}' for address in self.addresses}

    def _client_allowed(self, host: str) -> bool:
        try:
            client = ipaddress.ip_address(host)
        except ValueError:
            return False
        if self.fixed_addresses is not None:  # tests on loopback
            return True
        return client.is_private and not client.is_loopback and any(client in network for network in self.networks)

    def _pair_counted(self, address: str) -> bool:
        """One more new pairing request from `address` on this network: False past PAIRS_PER_MINUTE in its minute."""
        now = time.monotonic()
        if address not in self.pair_counts and len(self.pair_counts) >= 1000:
            for stale in [key for key, (began, _) in self.pair_counts.items() if now - began >= 60][:500] or \
                    list(self.pair_counts)[:500]:
                self.pair_counts.pop(stale, None)
        window = self.pair_counts.setdefault(address, [now, 0])
        if now - window[0] >= 60:
            window[:] = [now, 0]
        window[1] += 1
        return window[1] <= PAIRS_PER_MINUTE

    def _installed(self) -> list[str]:
        return sorted(component for component, record in (self.agent.manager.state.read().get('components') or {}).items()
                      if component not in NEVER_SHARED and not (record or {}).get('bundled'))


    async def _allowed(self, request, component, names, *, operation=None, parameters=None) -> tuple[int, dict]:
        grant = getattr(request.state, 'plaza', None)
        if grant is not None:
            return await self._plaza_allowed(request, grant, component, names, operation=operation, parameters=parameters)
        device = request.state.device
        if not self.devices.visible(device, component):
            # Not paired, or not shared.
            raise HTTPException(403, self.devices.refusal(device, component, {}, {}, []) or
                                'That component is not shared with this device.')
        port, descriptor = await self.describe(component)
        card, levels = D.component_card(descriptor)
        if names is None:
            names = D.call_names(card, operation, parameters)
        # Through Pipeline the call is also the granted account's (D1): it reaches what its operations list for the
        # owner's other computers only on the owner's own account.
        through = getattr(request.state, 'via', None) == 'pipeline'
        if through:
            self._pipeline_allowed(request, component, descriptor, card, levels, names)
        peers = not through or bool(getattr(request.state, 'owner_grant', False))
        refusal = self.devices.refusal(device, component, card, levels, names, peers=peers)
        if refusal:
            raise HTTPException(403, refusal)
        return port, card

    def _pipeline_allowed(self, request, component, descriptor, card, levels, names):
        """A paired device's call through Pipeline is role-based in either edition (Alvin, 2026-12-13, D1; security
        review finding 1): Plaza's grant for the account decides as for an account's own call (`_plaza_allowed`). The
        call needs no more than the granted level, and a component's owner-only operations, those it lists for the
        owner's other computers included, come only on the computer owner's own account. The device's own check
        (`Devices.refusal`) follows."""
        from phemacast.network.relay_operations import parse_operation
        grant = getattr(request.state, 'grant', None) or {}
        granted, level = parse_operation(grant.get('operation'))
        if granted != component:
            raise HTTPException(403, 'The grant is for another component.')
        admin = set(D.admin_operations(descriptor))
        if not getattr(request.state, 'owner_grant', False):
            # On another account's role, as for that account's own call: the owner still has the component switched on
            # for Plaza, and the call does something it shares there (P4 security review, "Build all fixes").
            link = getattr(self.agent, 'plaza_link', None)
            if link is None or not link.is_shared(component) or component in self.never_shared():
                raise HTTPException(403, 'That component is not shared on Plaza.')
            if plaza_level(card, levels, names) is None and not (names and all(name in admin for name in names)):
                raise HTTPException(403, 'That is not shared on Plaza.')
        if not getattr(request.state, 'owner_grant', False) and any(name in admin for name in names):
            raise HTTPException(403, OWNER_ONLY_PLAZA)
        if plaza_level(card, levels, names) == 'write' and level != 'write':
            raise HTTPException(403, READ_ONLY_GRANT)

    @staticmethod
    def _role_grant(request) -> dict | None:
        """Plaza's grant for a paired device's call through Pipeline on an account the owner gave a role (`access_role`),
        or None: on this network, and on the owner's own account (`same_owner`), the rules of the network apply."""
        grant = getattr(request.state, 'grant', None)
        if getattr(request.state, 'via', None) != 'pipeline' or request.state.device is None or not isinstance(grant, dict):
            return None
        return grant if grant.get('basis') == ROLE_BASIS else None


    async def _plaza_allowed(self, request, grant, component, names, *, operation=None, parameters=None) -> tuple[int, dict]:
        """Plaza's decision for an account (the grant: who may use this component, at which level) and this Manager's:
        the owner switched the component on for Plaza, and the call needs no more than the granted level. Starting,
        stopping and configuring never come through Plaza. A component's owner-only operations come only for the
        computer owner's own account (the grant's basis is `same_owner`)."""
        from phemacast.network.relay_operations import parse_operation
        link = getattr(self.agent, 'plaza_link', None)
        if link is None or not link.is_shared(component) or component in self.never_shared():
            raise HTTPException(403, 'That component is not shared on Plaza.')
        granted, level = parse_operation(grant.get('operation'))
        if granted != component:
            raise HTTPException(403, 'The grant is for another component.')
        port, descriptor = await self.describe(component)
        card, levels = D.component_card(descriptor)
        if names is None:
            names = D.call_names(card, operation, parameters)
        need = plaza_level(card, levels, names)
        admin = set(D.admin_operations(descriptor))
        # Whether this account manages the component (the note's `manage`): the computer owner's own account.
        request.state.manage = grant.get('basis') == SAME_OWNER and bool(str((grant.get('user') or {}).get('id') or ''))
        if need is None and names and all(name in admin for name in names):
            if grant.get('basis') == SAME_OWNER and str((grant.get('user') or {}).get('id') or ''):
                return port, card
            raise HTTPException(403, OWNER_ONLY_PLAZA)
        if need is None:
            raise HTTPException(403, 'That is not shared on Plaza.')
        if need == 'write' and level != 'write':
            raise HTTPException(403, READ_ONLY_GRANT)
        return port, card

    def close_plaza_streams(self):
        """A component switched off for Plaza: what Plaza callers have open closes (they ask again, and are refused)."""
        if self.loop is None:
            return

        def close():
            for key, events in self.closers.items():
                if str(key or '').startswith(PLAZA_PREFIX):
                    for event in events:
                        event.set()
        self.loop.call_soon_threadsafe(close)

    def _slot(self, limits: Limits, component: str | None = None):
        """One of the device's call slots: a call waits its turn (up to QUEUE_SECONDS, at most MAX_WAITING waiting) rather
        than being turned away, so a page that asks for several panels at once gets them all, two at a time. A call to a
        component also takes one of the slots every caller through the door shares for it (COMPONENT_CALLS), within the
        same wait, so one is always left for this computer's own callers."""
        shared = self.component_calls.setdefault(component, asyncio.Semaphore(COMPONENT_CALLS)) if component else None

        class Slot:
            async def __aenter__(self):
                if limits.waiting >= MAX_WAITING:
                    raise HTTPException(429, 'Too many requests from this device are waiting here; try again.')
                limits.waiting += 1
                began = time.monotonic()
                try:
                    try:
                        await asyncio.wait_for(limits.calls.acquire(), timeout=QUEUE_SECONDS)
                    except asyncio.TimeoutError:
                        raise HTTPException(429, "This device's requests waited too long here; try again.") from None
                    if shared is not None:
                        try:
                            await asyncio.wait_for(shared.acquire(), timeout=max(0.05, QUEUE_SECONDS - (time.monotonic() - began)))
                        except asyncio.TimeoutError:
                            limits.calls.release()
                            raise HTTPException(429, 'That component is busy with other devices here; try again.') from None
                        except BaseException:  # the caller left while it waited: give its device slot back
                            limits.calls.release()
                            raise
                finally:
                    limits.waiting -= 1

            async def __aexit__(self, *exc):
                if shared is not None:
                    shared.release()
                limits.calls.release()
        return Slot()

    async def _forward(self, port: int, method: str, path: str, body: bytes, *, caller: str | None = None) -> Response:
        headers = {'host': f'127.0.0.1:{port}'}
        if method == 'POST':
            headers['content-type'] = 'application/json'
        if caller:
            headers[CALLER_HEADER] = caller
        try:
            async with httpx.AsyncClient(trust_env=False, follow_redirects=False, timeout=125) as client:  # tls: loopback (a component on 127.0.0.1)
                async with client.stream(method, f'http://127.0.0.1:{port}{path}', content=body if method == 'POST' else None,
                                         headers=headers) as answer:
                    content = bytearray()
                    async for chunk in answer.aiter_bytes():
                        content.extend(chunk)
                        if len(content) > MAX_ANSWER:
                            raise HTTPException(502, 'The answer is larger than allowed.')
                    media = answer.headers.get('content-type', 'application/json')
                    return Response(bytes(content), status_code=answer.status_code, media_type=media)
        except httpx.TransportError as error:
            raise HTTPException(503, 'That program is not answering on this computer.') from error

    def _stream(self, device: str, port: int, body: bytes, *, component: str = '', caller: str | None = None) -> Response:
        return MadeWhenSent(self._streaming(device, port, body, component=component, caller=caller))

    @asynccontextmanager
    async def _stream_slot(self, device: str, component: str):
        """The device's stream slot and one of those every device shares for the component, until the stream ends."""
        limits = self.limits[device]
        shared = self.component_streams.setdefault(component, asyncio.Semaphore(COMPONENT_STREAMS))
        try:
            await asyncio.wait_for(limits.streams.acquire(), timeout=0.05)
        except asyncio.TimeoutError:
            raise HTTPException(429, 'This device already has a stream open here.') from None
        try:
            try:
                await asyncio.wait_for(shared.acquire(), timeout=0.05)
            except asyncio.TimeoutError:
                raise HTTPException(429, 'That component has as many streams open to devices as it takes here.') from None
            try:
                yield
            finally:
                shared.release()
        finally:
            limits.streams.release()

    @asynccontextmanager
    async def _streaming(self, device: str, port: int, body: bytes, *, component: str, caller: str | None):
        """The component's stream on its way to the device, with its slots and its connection to the component."""
        async with self._stream_slot(device, component):
            closed = asyncio.Event()
            self.closers.setdefault(device, set()).add(closed)
            client = httpx.AsyncClient(trust_env=False, follow_redirects=False, timeout=httpx.Timeout(30, read=None))  # tls: loopback (a component on 127.0.0.1)
            answer = stream = None

            async def events():
                chunks = answer.aiter_raw()
                waiter, piece = asyncio.create_task(closed.wait()), None
                try:
                    while True:
                        piece = asyncio.create_task(anext(chunks))
                        done, _ = await asyncio.wait({piece, waiter}, return_when=asyncio.FIRST_COMPLETED)
                        if waiter in done:
                            yield b'data: {"status":"unavailable","error":"This device\'s access changed."}\n\n'
                            return
                        try:
                            yield piece.result()
                        except StopAsyncIteration:
                            return
                finally:
                    reading = [task for task in (waiter, piece) if task]
                    for task in reading:
                        task.cancel()
                    with anyio.move_on_after(STREAM_CLOSE_SECONDS, shield=True):
                        await asyncio.gather(*reading, return_exceptions=True)
            try:
                request = client.build_request('POST', f'http://127.0.0.1:{port}/local/v2/stream', content=body,
                                               headers={'host': f'127.0.0.1:{port}', 'content-type': 'application/json',
                                                        **({CALLER_HEADER: caller} if caller else {})})
                try:
                    answer = await client.send(request, stream=True)
                except httpx.TransportError as error:
                    raise HTTPException(503, 'That program is not answering on this computer.') from error
                stream = StreamingResponse(events(), status_code=answer.status_code, media_type='text/event-stream',
                                           headers={'X-Accel-Buffering': 'no'})
                yield stream
            finally:
                self.closers.get(device, set()).discard(closed)
                # When the device leaves, this is cancelled again at every await; the component's stream still closes.
                with anyio.move_on_after(STREAM_CLOSE_SECONDS, shield=True):
                    if stream is not None:
                        await stream.body_iterator.aclose()
                    if answer is not None:
                        await answer.aclose()
                    await client.aclose()

    # ----- listening
    async def start(self):
        """Listen while sharing is on, on the LAN addresses of the moment (again whenever they change)."""
        self.loop = asyncio.get_running_loop()
        if self.watch is None:
            self.watch = asyncio.create_task(self._watch())
        if self.devices.sharing:
            await self._open()

    async def _open(self):
        import uvicorn
        addresses = self.fixed_addresses if self.fixed_addresses is not None else lan_addresses()
        if not addresses:
            self.state = 'no-network'
            return
        try:
            port, sockets = self._bind(addresses)
        except OSError as error:
            self.state = 'port-busy'
            LOG.warning('The paired-device door found no port to listen on: %s', error)
            return
        if port != self.port:
            LOG.info('The paired-device door listens on port %s; paired devices find it by Bonjour', port)
        self.port = port
        self._keep_port(port)
        self.addresses = list(addresses)
        self.networks = attached_networks() if self.fixed_addresses is None else []
        config = uvicorn.Config(self.app, log_level='warning', access_log=False, ssl_certfile=str(self.cert_path),
                                ssl_keyfile=str(self.key_path), timeout_graceful_shutdown=2)
        self.server = uvicorn.Server(config)
        self.server.install_signal_handlers = lambda: None
        self.server.capture_signals = nullcontext
        self.task = asyncio.create_task(self.server.serve(sockets=sockets))
        for _ in range(50):
            if self.server.started:
                break
            if self.task.done():
                self.state = 'failed'
                return
            await asyncio.sleep(0.1)
        self.state = 'listening'
        if self.advertise:
            try:
                self.advert = paired.ManagerAdvert(manager_id=self.devices.manager_id, name=self.computer(),
                                                   port=self.port, pin=self.pin, addresses=self.addresses)
                await self.advert.start()
            except Exception as error:  # still reachable by address; Bonjour tries again at the next change
                self.advert = None
                LOG.warning('Bonjour could not announce the paired-device door: %s', error)

    def computer(self) -> str:
        """This computer's name as paired devices see it: the owner's (Sharing tab), else its host name."""
        link = getattr(self.agent, 'plaza_link', None)
        name = link.computer() if link is not None and hasattr(link, 'computer') else ''
        return (name or platform.node() or 'Computer')[:80]

    async def announce_again(self):
        """After the owner renames this computer: Bonjour announces the new name (only while it announces)."""
        advert = self.advert
        if advert is None or self.state != 'listening':
            return
        try:
            await advert.close()
            self.advert = paired.ManagerAdvert(manager_id=self.devices.manager_id, name=self.computer(), port=self.port,
                                               pin=self.pin, addresses=self.addresses)
            await self.advert.start()
        except Exception as error:  # still reachable by address
            self.advert = None
            LOG.warning('Bonjour could not announce the new name: %s', error)

    async def _close(self):
        advert, self.advert = self.advert, None
        if advert:
            await advert.close()
        server, task, self.server, self.task = self.server, self.task, None, None
        if server:
            server.should_exit = True
        if task:
            await asyncio.gather(task, return_exceptions=True)
        self._access_changed(None)
        self.addresses = []
        self.state = 'off'

    async def set_sharing(self, on: bool):
        if on and self.server is None:
            await self._open()
        elif not on and self.server is not None:
            await self._close()

    async def _watch(self):
        while True:
            await asyncio.sleep(WATCH_SECONDS)
            try:
                want = self.devices.sharing
                if not want and self.server is not None:
                    await self._close()
                elif want and (self.server is None or (self.fixed_addresses is None and sorted(lan_addresses()) != sorted(self.addresses))):
                    await self._close()
                    await self._open()
            except Exception as error:  # tried again at the next check
                LOG.warning('The paired-device door could not follow a change: %s', error)

    async def close(self):
        if self.watch:
            self.watch.cancel()
            await asyncio.gather(self.watch, return_exceptions=True)
            self.watch = None
        await self._close()
