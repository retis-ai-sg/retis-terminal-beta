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
made from this door's own `caller-key`). A component's owner-only operations (`devices.py` `admin_operations`, under
`Manager: Configure`) never come from a paired device, and through Plaza only for the computer owner's own account:
Plaza's grant says `same_owner` (Alvin, 2026-12-06, P2). The one exception is what a component declares for the owner's
other computers (`meta.peer_operations`, such as a coding consultant's talk operations): a paired device reaches those
too, so another computer's Manager, paired like any device, calls them for a program there (Alvin, 2026-12-11, "Pair the
Managers"). Any agent may declare them (2026-12-13, "any agent can talk to agents on other computers"), and on this
network the open version has no roles for them: every paired computer and device is alike (D1).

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
from contextlib import nullcontext
from pathlib import Path

import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, Response, StreamingResponse
from starlette.concurrency import run_in_threadpool

from phemacast.network import paired
from phemacast.network.discovery import PROTOCOL as LOCAL_PROTOCOL
from phemacast.network.service import (CALLER_ENV, CALLER_HEADER, COMPONENT_ENV, TERMINAL_ENV, component_terminal_key,
                                       sign_caller)
from prompits.core.approved_access import SAME_OWNER
from . import devices as D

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
WATCH_SECONDS = 30
NEVER_SHARED = frozenset({'terminal'})
# Limits for Plaza callers are kept per account under this prefix; device ids start with `dev-`.
PLAZA_PREFIX = 'plaza:'
RELAY_EXTENSION = 'retis.mas_manager.relay'
CALLER_KEY = 'caller-key'  # the door's own key; each component's is made from it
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
        value = path.read_text(encoding='ascii').strip()
        if len(value) == 64 and all(c in '0123456789abcdef' for c in value):
            return value
    except OSError:
        pass
    value = secrets.token_hex(32)
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descriptor, 'w', encoding='ascii') as handle:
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
        if path.read_text(encoding='ascii').strip() == value and not path.stat().st_mode & 0o077:
            return path
    except OSError:
        pass
    path.unlink(missing_ok=True)
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, 'w', encoding='ascii') as handle:
        handle.write(value + '\n')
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
    pin = hashlib.sha256(ssl.PEM_cert_to_DER_cert(cert_path.read_text())).hexdigest()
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
        self.closers: dict[str | None, set[asyncio.Event]] = {}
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
        if device:
            entry = self.devices.data['devices'].get(device) or {}
            caller['device'] = {'id': device, 'name': str(entry.get('name') or 'Device')}
            caller.update(kind='device', **caller['device'])
        else:
            caller['account'] = caller.get('account') or {'id': 'plaza', 'name': 'Plaza account'}
            caller.update(kind='account', **caller['account'])
        return sign_caller(component_key(self.caller_master, component), caller, body)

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
            return {int(json.loads((self.agent.state_folder / 'control.json').read_text())['port'])}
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
            request.state.via = 'network'
            request.state.key = paired.read_signed(request.headers[paired.HEADER])[1]
            response = await next(request)
            response.headers.update({'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff'})
            return response

        async def relayed(request: Request, next, relay):
            """A request the Manager's Plaza link relayed from Pipeline (plaza_link.py): it came with Plaza's verified
            grant, not over this network, so the LAN checks don't apply. A paired device's signed request is that
            device's (sharing on, as on the LAN); any other is the granted account's, under Plaza's decision."""
            body = await request.body()
            if len(body) > MAX_BODY:
                return JSONResponse({'detail': 'Request too large.'}, 413)
            header = request.headers.get(paired.HEADER, '')
            request.state.plaza, request.state.via = None, 'pipeline'
            request.state.grant = relay.get('claims') or {}
            if header:
                if not self.devices.sharing:
                    return JSONResponse({'detail': 'This computer is not sharing with devices now.'}, 403)
                try:
                    claims = paired.verify_request(
                        header, manager_id=self.devices.manager_id, pin=self.pin, method=request.method,
                        path=request.url.path, query=request.url.query, body=body,
                        key_for=lambda device, key: self.devices.key_for(device, key), nonces=self.nonces,
                        clock=self.clock)
                except PermissionError as error:
                    return JSONResponse({'detail': str(error)}, 401)
                device = key = claims['device']
                if not self.devices.paired(device):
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

        @app.post('/pair')
        async def pair(request: Request):
            if getattr(request.state, 'plaza', None) is not None:
                raise HTTPException(403, 'Pairing happens on this computer\'s network only.')
            value = json_body(request)
            try:
                answer = self.devices.request(request.state.key, value.get('name'), value.get('platform'), value.get('commitment'),
                                              {key: value.get(key) for key in D.DETAILS})
            except D.DeviceError as error:
                refuse(error)
            return {**answer, 'manager': {'id': self.devices.manager_id, 'name': self.computer()}}

        @app.post('/pair/reveal')
        async def reveal(request: Request):
            if getattr(request.state, 'plaza', None) is not None:
                raise HTTPException(403, 'Pairing happens on this computer\'s network only.')
            value = json_body(request)
            try:
                return self.devices.reveal(request.state.device, paired.unb64(str(value.get('nonce') or ''), 32), self.pin)
            except (D.DeviceError, ValueError) as error:
                refuse(error)

        @app.post('/pair/status')
        async def status(request: Request):
            if getattr(request.state, 'plaza', None) is not None:
                raise HTTPException(403, 'Pairing happens on this computer\'s network only.')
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
                             # What a program on the owner's other computer may call here through its Manager.
                             **({'peers': peers} if (peers := D.peer_operations(descriptor)) else {})})
            manager = self.agent.resource
            answer = {'manager': {'resourceId': manager.config['resourceId'], 'name': manager.config['name'],
                                  'kind': manager.config.get('kind', 'manager'), 'origin': manager.endpoint['url'],
                                  'computer': self.computer(),
                                  # The name the owner gave this computer (Sharing tab), when set.
                                  **({'location': place} if (place := (getattr(self.agent, 'plaza_link', None) and
                                                                       self.agent.plaza_link.location())) else {})},
                      'components': rows, 'role': self.devices.role_label(device)}
            return answer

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
            async with self._slot(self.limits[request.state.limit]):
                return await run_in_threadpool(self.agent.device_dispatch, request.state.device, value['parameters'], self)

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
            async with self._slot(self.limits[request.state.limit]):
                return await self._forward(port, 'POST', '/local/v2/call', request.state.body,
                                           caller=self.caller_header(request, component, request.state.body))

        @app.post('/components/{component}/local/v2/stream')
        async def component_stream(component: str, request: Request):
            value = json_body(request)
            operation, parameters = value.get('operation'), value.get('parameters')
            if not isinstance(operation, str) or not isinstance(parameters, dict):
                raise HTTPException(422, 'Invalid stream request.')
            port, _ = await self._allowed(request, component, None, operation=operation, parameters=parameters)
            return await self._stream(request.state.limit, port, request.state.body,
                                      caller=self.caller_header(request, component, request.state.body))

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
        refusal = self.devices.refusal(device, component, card, levels, names)
        if refusal:
            raise HTTPException(403, refusal)
        return port, card

    @staticmethod
    def _owner_only(descriptor) -> list[str]:
        """A component's owner-only operations that aren't also open to the owner's other computers."""
        peers = set(D.peer_operations(descriptor))
        return [name for name in D.admin_operations(descriptor) if name not in peers]

    async def _plaza_allowed(self, request, grant, component, names, *, operation=None, parameters=None) -> tuple[int, dict]:
        """Plaza's decision for an account (the grant: who may use this component, at which level) and this Manager's:
        the owner switched the component on for Plaza, and the call needs no more than the granted level. Starting,
        stopping and configuring never come through Plaza. A component's owner-only operations come only for the
        computer owner's own account (the grant's basis is `same_owner`)."""
        from phemacast.network.relay import parse_operation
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
            raise HTTPException(403, "Only this computer's owner may do that through Plaza.")
        if need is None:
            raise HTTPException(403, 'That is not shared on Plaza.')
        if need == 'write' and level != 'write':
            raise HTTPException(403, "Plaza's grant allows reading this component only.")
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

    @staticmethod
    def _slot(limits: Limits):
        """One of the device's call slots: a call waits its turn (up to QUEUE_SECONDS, at most MAX_WAITING waiting) rather
        than being turned away, so a page that asks for several panels at once gets them all, two at a time."""
        class Slot:
            async def __aenter__(self):
                if limits.waiting >= MAX_WAITING:
                    raise HTTPException(429, 'Too many requests from this device are waiting here; try again.')
                limits.waiting += 1
                try:
                    await asyncio.wait_for(limits.calls.acquire(), timeout=QUEUE_SECONDS)
                except asyncio.TimeoutError:
                    raise HTTPException(429, "This device's requests waited too long here; try again.") from None
                finally:
                    limits.waiting -= 1

            async def __aexit__(self, *exc):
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

    async def _stream(self, device: str, port: int, body: bytes, *, caller: str | None = None):
        limits = self.limits[device]
        try:
            await asyncio.wait_for(limits.streams.acquire(), timeout=0.05)
        except asyncio.TimeoutError:
            raise HTTPException(429, 'This device already has a stream open here.') from None
        closed = asyncio.Event()
        self.closers.setdefault(device, set()).add(closed)
        client = httpx.AsyncClient(trust_env=False, follow_redirects=False, timeout=httpx.Timeout(30, read=None))  # tls: loopback (a component on 127.0.0.1)
        try:
            request = client.build_request('POST', f'http://127.0.0.1:{port}/local/v2/stream', content=body,
                                           headers={'host': f'127.0.0.1:{port}', 'content-type': 'application/json',
                                                    **({CALLER_HEADER: caller} if caller else {})})
            answer = await client.send(request, stream=True)
        except httpx.TransportError as error:
            await client.aclose()
            self.closers[device].discard(closed)
            limits.streams.release()
            raise HTTPException(503, 'That program is not answering on this computer.') from error

        async def events():
            chunks = answer.aiter_raw()
            waiter = asyncio.create_task(closed.wait())
            try:
                while True:
                    piece = asyncio.create_task(anext(chunks))
                    done, _ = await asyncio.wait({piece, waiter}, return_when=asyncio.FIRST_COMPLETED)
                    if waiter in done:
                        piece.cancel()
                        await asyncio.gather(piece, return_exceptions=True)
                        yield b'data: {"status":"unavailable","error":"This device\'s access changed."}\n\n'
                        return
                    try:
                        yield piece.result()
                    except StopAsyncIteration:
                        return
            finally:
                waiter.cancel()
                await answer.aclose()
                await client.aclose()
                self.closers.get(device, set()).discard(closed)
                limits.streams.release()
        return StreamingResponse(events(), status_code=answer.status_code, media_type='text/event-stream',
                                 headers={'X-Accel-Buffering': 'no'})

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
