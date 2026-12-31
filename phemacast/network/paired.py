"""Paired devices: another device uses a computer's local resources through that computer's Retis MAS Manager.

A computer's local resources listen on 127.0.0.1 and serve only that computer (`service.py`). When its owner turns on
sharing, the computer's Retis MAS Manager opens one door on the LAN, announced by Bonjour as `_retis-manager._tcp`
with its id, the computer's name and its certificate's SHA-256 (`pin`). A device pairs with it:

1. The device makes its own Ed25519 key once and keeps it. It pins the certificate it found and asks to pair with its
   key, name and platform, and its model, system and app version where it knows them (`device_details`), committing to
   a random value (`commitment`); the Manager answers with its own random value, and the device reveals its value.
2. Both screens show the same six-digit code (`pairing_code`) made from both values, both keys and the pin. Each side
   committed to its value before seeing the other's, so someone else on the network can't choose a code that matches.
3. The request waits until the owner approves it in the Manager's page.

Every request the device sends is signed by its key (`sign_request`): method, path, query, the digest of the exact
body bytes, a nonce, the time, and the Manager's id and pin, so a signature is good for one request to one Manager,
once. TLS pins the Manager; the signature pins the device. The Manager decides every call by the components the owner
switched on for paired devices; the components themselves still serve only 127.0.0.1.

This module is the protocol both sides share, the Manager's advert, and the device's side: finding Managers on the
LAN, pairing, and the rows a Terminal lists for a paired computer's resources.

Pushes (Plaza's device push, prompits/core/device_push.py): the phone app writes its push token to PUSH_FILE. When a
window signs in to its Plaza, the device asks that Plaza for a grant for its token with the window's own session, and
hands the token and grant to each computer it paired with (`mas_device_push`). The computer's Manager then has Plaza
send a fixed push when a program there notifies, and the phone reads the details from the computer.

Pushes from Retis's servers (release 0.3.5, the second Terminal change; Alvin, 2026-12-26: "Approve the change"): when
the person also turned on "Also from Retis's servers" (`servers` in PUSH_FILE; a file without it reads as off), the same
sign-in hands the token and that same grant to the site's Retis Notify, as the signed-in person (`notify_phone`, through
the `notify` the Terminal gives). Otherwise it tells Notify, once, to forget the phone. It hands them again only when the
token, the account or the grant changes, or the switch moves, and keeps only a hash of what it handed. Notify's refusal
is told once in the Terminal's notices (`refused`) and not asked again until one of those changes. A tap on a push only
opens the app.

A phone that changes hands (release 0.3.5, the third Terminal change; Alvin, 2026-12-26: "Approve the change"): when a
window signs out, the Terminal first tells Notify to forget the phone, as the person still signed in (`push_off`), then
ends the session. It waits at most PUSH_OFF_WAIT for Notify, and a failure doesn't stop the sign-out.
"""
from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import time
from collections import OrderedDict

SERVICE = '_retis-manager._tcp.local.'
PROTOCOL = 'retis.manager/1'
HEADER = 'X-Retis-Device'
REQUEST_SCHEMA = 'retis.device-request/1'
# A signed request is good for this long either side of the Manager's clock, and its nonce is remembered twice as long.
SKEW_SECONDS = 60
DEVICE_ID = re.compile(r'^dev-[0-9a-f]{24}$')
PIN = re.compile(r'^[0-9a-f]{64}$')
MANAGER_ID = re.compile(r'^[A-Za-z0-9_-]{8,80}$')


# ----- keys -------------------------------------------------------------------------------------------------------
def new_key():
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    return Ed25519PrivateKey.generate()


def key_bytes(private_key) -> bytes:
    """The private key's 32 raw bytes, for the store that keeps it."""
    from cryptography.hazmat.primitives import serialization
    return private_key.private_bytes(serialization.Encoding.Raw, serialization.PrivateFormat.Raw, serialization.NoEncryption())


def key_from_bytes(raw: bytes):
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    return Ed25519PrivateKey.from_private_bytes(bytes(raw))


def public_raw(private_key) -> bytes:
    from cryptography.hazmat.primitives import serialization
    return private_key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)


def b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode().rstrip('=')


def unb64(text: str, size: int | None = None) -> bytes:
    if not isinstance(text, str) or len(text) > 200 or not re.fullmatch(r'[A-Za-z0-9_-]*', text):
        raise ValueError('Not base64url text.')
    data = base64.urlsafe_b64decode(text + '=' * (-len(text) % 4))
    if size is not None and len(data) != size:
        raise ValueError(f'Expected {size} bytes.')
    return data


def device_id(public: bytes) -> str:
    """A device's id: from its public key, so it can't be claimed by another key."""
    return 'dev-' + hashlib.sha256(b'retis-device/1' + bytes(public)).hexdigest()[:24]


# ----- pairing ----------------------------------------------------------------------------------------------------
def commitment(nonce: bytes) -> str:
    return hashlib.sha256(b'retis-pair-commit/1' + bytes(nonce)).hexdigest()


def pairing_code(*, pin: str, manager_id: str, device_key: bytes, device_nonce: bytes, manager_nonce: bytes) -> str:
    """The six digits both screens show; they match only when both sides saw the same keys, pin and values."""
    digest = hashlib.sha256(b'\x00'.join([b'retis-pair-code/1', pin.encode(), manager_id.encode(), bytes(device_key),
                                          bytes(device_nonce), bytes(manager_nonce)])).digest()
    return f'{int.from_bytes(digest[:8], "big") % 1_000_000:06d}'


# ----- signed requests --------------------------------------------------------------------------------------------
def binding(method: str, path: str, query: str, body: bytes) -> str:
    """What one request is: its method, path, query and the digest of the exact bytes of its body."""
    text = '\n'.join([method.upper(), path, query or '', hashlib.sha256(bytes(body or b'')).hexdigest()])
    return hashlib.sha256(text.encode()).hexdigest()


def _canonical(claims: dict) -> bytes:
    return json.dumps(claims, sort_keys=True, separators=(',', ':'), ensure_ascii=True).encode()


def sign_request(private_key, *, manager_id: str, pin: str, method: str, path: str, query: str = '', body: bytes = b'',
                 clock=time.time) -> str:
    """The header value (`X-Retis-Device`) that signs one request to one Manager."""
    claims = {'schema': REQUEST_SCHEMA, 'device': device_id(public_raw(private_key)), 'manager': manager_id, 'pin': pin,
              'binding': binding(method, path, query, body), 'nonce': secrets.token_urlsafe(18), 'ts': int(clock())}
    signature = private_key.sign(_canonical(claims))
    return b64(_canonical({'claims': claims, 'key': b64(public_raw(private_key)), 'signature': b64(signature)}))




class NonceCache:
    """Nonces seen in the last 2 x SKEW_SECONDS; a repeat is a replay."""

    def __init__(self, limit=50_000, clock=time.monotonic):
        self.seen: OrderedDict[str, float] = OrderedDict()
        self.limit, self.clock = limit, clock

    def fresh(self, nonce: str) -> bool:
        now = self.clock()
        while self.seen and (next(iter(self.seen.values())) < now - 2 * SKEW_SECONDS or len(self.seen) > self.limit):
            self.seen.popitem(last=False)
        if nonce in self.seen:
            return False
        self.seen[nonce] = now
        return True


def read_signed(header: str) -> tuple[dict, bytes, bytes]:
    """(claims, public key, signature) from a header value, before anything is trusted."""
    if not isinstance(header, str) or not 10 <= len(header) <= 4000:
        raise PermissionError('Sign this request with the device key.')
    try:
        value = json.loads(unb64_long(header))
        claims, key, signature = value['claims'], unb64(value['key'], 32), unb64(value['signature'], 64)
    except (ValueError, KeyError, TypeError) as error:
        raise PermissionError('The device signature is malformed.') from error
    if not isinstance(claims, dict) or set(claims) != {'schema', 'device', 'manager', 'pin', 'binding', 'nonce', 'ts'}:
        raise PermissionError('The device signature is malformed.')
    return claims, key, signature


def unb64_long(text: str) -> bytes:
    if not re.fullmatch(r'[A-Za-z0-9_-]+', text):
        raise ValueError('Not base64url text.')
    return base64.urlsafe_b64decode(text + '=' * (-len(text) % 4))




def verify_request(header: str, *, manager_id: str, pin: str, method: str, path: str, query: str, body: bytes,
                   key_for, nonces: NonceCache, clock=time.time,
                   ) -> dict:
    """The request's claims once its device signed it for this Manager, now, once: `key_for(device_id, key)` returns
    the public key the Manager trusts for that device (the stored one; while pairing, the one the request carries), or
    None. Raises PermissionError otherwise."""
    claims, key, proof = read_signed(header)
    if not isinstance(claims['device'], str) or not DEVICE_ID.match(claims['device']):
        raise PermissionError('The device signature is malformed.')
    if key is not None:  # the device's Ed25519 signature
        from cryptography.exceptions import InvalidSignature
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
        if claims['schema'] != REQUEST_SCHEMA:
            raise PermissionError('The device signature is malformed.')
        if claims['device'] != device_id(key):
            raise PermissionError('The device key does not match its id.')
        trusted = key_for(claims['device'], key)
        if trusted is None or not hmac.compare_digest(bytes(trusted), key):
            raise PermissionError('This device is not paired with this computer.')
        try:
            Ed25519PublicKey.from_public_bytes(key).verify(proof, _canonical(claims))
        except (InvalidSignature, ValueError) as error:
            raise PermissionError('The device signature does not verify.') from error
    if claims['manager'] != manager_id or claims['pin'] != pin:
        raise PermissionError('This request was signed for another computer.')
    if not isinstance(claims['ts'], int) or abs(clock() - claims['ts']) > SKEW_SECONDS:
        raise PermissionError("The device's clock is too far from this computer's. Check both clocks.")
    if claims['binding'] != binding(method, path, query, body):
        raise PermissionError('The signature does not cover this request.')
    if not isinstance(claims['nonce'], str) or not 16 <= len(claims['nonce']) <= 64 or not nonces.fresh(claims['nonce']):
        raise PermissionError('This request was already used.')
    return claims


# ----- the Manager's advert ---------------------------------------------------------------------------------------
def decode_manager(info) -> dict:
    """A Manager's Bonjour advert as a row: {id, name, addresses, port, pin}. Raises ValueError for anything else."""
    properties = {k.decode('utf-8', 'strict'): v.decode('utf-8', 'strict') for k, v in (info.properties or {}).items()
                  if isinstance(k, bytes) and isinstance(v, bytes)}
    return manager_row({**properties, 'addresses': info.parsed_addresses()[:16], 'port': info.port})


def manager_row(value: dict) -> dict:
    """A found Manager, checked: from Bonjour, or from the file the iPhone app writes (its own browser)."""
    import ipaddress
    if value.get('protocol') != PROTOCOL or not MANAGER_ID.match(str(value.get('id') or '')):
        raise ValueError('Not a Retis MAS Manager advert.')
    name = str(value.get('name') or '')
    if not 1 <= len(name) <= 80 or any(ord(c) < 32 for c in name):
        raise ValueError('Invalid computer name.')
    pin = str(value.get('pin') or '').lower()
    if not PIN.match(pin):
        raise ValueError('Invalid certificate pin.')
    port = int(value.get('port') or 0)
    if not 1024 <= port <= 65535:
        raise ValueError('Invalid port.')
    addresses = []
    for text in list(value.get('addresses') or [])[:16]:
        try:
            address = ipaddress.ip_address(str(text).split('%')[0])
        except ValueError:
            continue
        if address.is_private and not address.is_loopback and not address.is_link_local:
            addresses.append(str(address))
    if not addresses:
        raise ValueError('The advert names no private LAN address.')
    return {'id': value['id'], 'name': name, 'addresses': addresses, 'port': port, 'pin': pin}


class ManagerAdvert:
    """The Manager's Bonjour advert while sharing is on, on this computer's private LAN addresses."""

    def __init__(self, *, manager_id: str, name: str, port: int, pin: str, addresses):
        self.manager_id, self.name, self.port, self.pin = manager_id, name, int(port), pin
        self.addresses = list(addresses)
        self.zc = self.info = None

    async def start(self):
        from zeroconf.asyncio import AsyncServiceInfo, AsyncZeroconf
        self.zc = AsyncZeroconf(interfaces=self.addresses)
        self.info = AsyncServiceInfo(SERVICE, self.manager_id + '.' + SERVICE, parsed_addresses=self.addresses,
                                     port=self.port, server=self.manager_id + '.local.',
                                     properties={'id': self.manager_id, 'name': self.name[:80], 'pin': self.pin,
                                                 'protocol': PROTOCOL})
        try:
            await self.zc.async_register_service(self.info)
        except BaseException:
            await self.zc.async_close()
            self.zc = None
            raise

    async def close(self):
        zc, self.zc = self.zc, None
        if zc:
            try:
                if self.info:
                    await zc.async_unregister_service(self.info)
            except (OSError, RuntimeError):
                pass
            try:
                await zc.async_close()
            except OSError:
                pass


# ----- the device's side ------------------------------------------------------------------------------------------
# The iPhone app browses for Managers itself (python-zeroconf needs Apple's multicast entitlement there) and writes
# what it finds to this file; a Terminal that runs zeroconf browses on its own.
MANAGERS_FILE = 'PHEMACAST_LAN_MANAGERS_FILE'
# The phone app writes its push token here ({"token", "environment", "on", "servers"}); a Terminal without one never
# pushes.
PUSH_FILE = 'PHEMACAST_PUSH_TOKEN_FILE'
PUSH_TOKEN = re.compile(r'^[0-9a-f]{64,200}$')
GRANT_AGAIN = 30 * 86400   # a grant is asked again this long before it ends
PUSH_LOOK = 600            # seconds between two looks at the token for one signed-in account
PUSH_OFF_WAIT = 5          # seconds a window's sign-out waits for Notify to forget the phone
REFRESH_SECONDS = 30
# After someone asks to look for computers on this network (the Terminal's Discover, the MAS Manager's Computers), the
# device browses for them this long; it keeps browsing while it has asked or paired with a computer it reaches on this
# network (`on_network`). Otherwise it opens no socket on the network, so Windows asks nothing about it ("No prompt
# until sharing").
LOOK_SECONDS = 600
# How long a call waits to connect to a paired computer on this network before it gives up on that route.
CONNECT_SECONDS = 5


def on_network(computer) -> bool:
    """Whether a computer asked or paired is reached on this network: it was found here, so it has an address here. One
    paired only through Pipeline has none, and never needs this device on the LAN."""
    return isinstance(computer, dict) and bool(computer.get('addresses'))


class PairedSession:
    """One paired Manager as this device reaches it: HTTPS pinned to its certificate, every request signed."""

    def __init__(self, key, manager_id: str, pin: str, address: str, port: int):
        self.key, self.manager_id, self.pin = key, manager_id, pin
        self.address = address
        self.base = f'https://{address}:{int(port)}'
        self._contexts = {}


    def _level(self, level=None) -> str:
        from prompits.core import tls
        if level is not None:
            return tls.level_id(level)
        return tls.current_level()


    async def context(self, level=None):
        """The context at `level` (the current link level when None, `prompits.core.tls`), made once per level and
        pinned to the certificate."""
        level = self._level(level)
        if level not in self._contexts:
            from .tls import pinned_context
            self._contexts[level] = await pinned_context({'url': self.base, 'tlsFingerprintSha256': self.pin}, level)
        return self._contexts[level]

    async def client(self, timeout=120, level=None):
        import httpx
        level = self._level(level)
        try:
            context = await self.context(level)
        except OSError as problem:  # not on this network now (asyncio's timeout is an OSError): nothing was sent
            raise httpx.ConnectError(f'{self.base} is not answering on this network.') from problem
        # A computer that left this network is given up on quickly, so its call can go through Plaza instead.
        from prompits.core import tls
        return httpx.AsyncClient(verify=context, trust_env=False, follow_redirects=False, headers={tls.HEADER: level},
                                 timeout=httpx.Timeout(timeout, connect=min(timeout, CONNECT_SECONDS)))

    def sign(self, method: str, path: str, body: bytes = b'', query: str = '') -> dict:
        return {HEADER: sign_request(self.key, manager_id=self.manager_id, pin=self.pin, method=method, path=path,
                                     query=query, body=body)}

    async def send(self, method: str, path: str, body=None, *, timeout=10, level=None) -> dict:
        content = json.dumps(body, separators=(',', ':')).encode() if body is not None else b''
        headers = self.sign(method, path, content)
        if body is not None:
            headers['content-type'] = 'application/json'
        async with await self.client(timeout, level) as client:
            answer = await client.request(method, self.base + path, content=content or None, headers=headers)
        try:
            value = answer.json()
        except ValueError:
            value = {}
        if answer.status_code >= 400:
            raise PairingError(str((value or {}).get('detail') or 'The computer refused this request.'), answer.status_code)
        return value


class PairingError(RuntimeError):
    def __init__(self, message, status=None):
        super().__init__(message)
        self.status = status


# What a system calls a device that has no name of its own (iOS gives every app "localhost"): never a device's name.
PLACEHOLDER_NAMES = frozenset({'localhost', 'localhost.localdomain', 'unknown'})
NAME_NEEDED = 'Name this device before pairing.'


class Signer:
    """This device's signature for one paired computer when its requests go another way (through Pipeline). Read from
    this device's records at each call, so a forgotten computer's is no longer offered. The address is never used, only
    the Manager's id and certificate pin."""

    def __init__(self, pairings: 'Pairings', computer_id: str):
        self.pairings, self.computer_id = pairings, computer_id

    def _session(self) -> PairedSession:
        computer = self.pairings.state()['computers'].get(self.computer_id)
        if not isinstance(computer, dict) or not computer.get('pin'):
            raise PairingError('This device is no longer paired with that computer.')
        return PairedSession(self.pairings.key(), computer['id'], computer['pin'], '127.0.0.1', 1)


    def sign(self, method: str, path: str, body: bytes = b'', query: str = '') -> dict:
        return self._session().sign(method, path, body, query)





def device_name(value) -> str:
    """The name the person gives this device when it pairs; the computer's owner sees it. Without one there is no
    pairing (Alvin, 2026-12-02): 1 to 80 characters, no control characters, never a system's placeholder."""
    text = ' '.join(str(value or '').split())
    if (not 1 <= len(text) <= 80 or any(ord(c) < 32 or 0x200b <= ord(c) <= 0x206f for c in text)
            or text.casefold() in PLACEHOLDER_NAMES):
        raise PairingError(NAME_NEEDED, 422)
    return text


# What a device tells a computer's Manager about itself when it asks to pair, beside its name and platform: its model,
# its system and its app's version. Each is one short line the Manager keeps (at most 80 characters, no control or
# invisible formatting characters), never an address or an identifier.
DETAILS = ('model', 'system', 'app_version')
DETAIL_LIMIT = 80


def detail_line(value) -> str | None:
    """`value` as one line the Manager keeps, or None when it is no text or nothing is left."""
    if not isinstance(value, str):
        return None
    text = ''.join(' ' if ord(c) < 32 or 0x7f <= ord(c) <= 0x9f or 0x200b <= ord(c) <= 0x206f else c for c in value)
    return ' '.join(text.split())[:DETAIL_LIMIT].strip() or None


def this_system() -> str | None:
    """This device's system and its version as Python's platform module tells them ("macOS 15.1", "Windows 11
    (10.0.26100)", "Ubuntu 24.04.1 LTS", "iOS 18.1"); None when it tells nothing."""
    import platform
    import sys
    try:
        if sys.platform == 'ios' and hasattr(platform, 'ios_ver'):
            info = platform.ios_ver()
            return ' '.join(part for part in (info.system, info.release) if part) or None
        if sys.platform == 'darwin':
            return ' '.join(part for part in ('macOS', platform.mac_ver()[0]) if part)
        if sys.platform == 'win32':
            release, version = platform.win32_ver()[:2]
            return ' '.join(part for part in ('Windows', release, f'({version})' if version else '') if part)
        if sys.platform.startswith('linux'):
            try:
                pretty = platform.freedesktop_os_release().get('PRETTY_NAME')
            except OSError:
                pretty = None
            return pretty or ' '.join(part for part in ('Linux', platform.release()) if part)
        return ' '.join(part for part in (platform.system(), platform.release()) if part) or None
    except Exception:  # a platform that answers oddly tells nothing
        return None


def this_model() -> str | None:
    """This device's model where Python reads it cheaply: a Mac's model ("Mac14,2"), the firmware's product name on
    Windows and Linux, an iPhone's or iPad's model; None anywhere else or when it can't be read."""
    import platform
    import sys
    try:
        if sys.platform == 'ios' and hasattr(platform, 'ios_ver'):
            return platform.ios_ver().model or None
        if sys.platform == 'darwin':
            import subprocess
            found = subprocess.run(['/usr/sbin/sysctl', '-n', 'hw.model'], capture_output=True, text=True, timeout=2)
            return found.stdout.strip() or None if found.returncode == 0 else None
        if sys.platform == 'win32':
            import winreg
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r'HARDWARE\DESCRIPTION\System\BIOS') as key:
                return str(winreg.QueryValueEx(key, 'SystemProductName')[0]).strip() or None
        if sys.platform.startswith('linux'):
            for path in ('/sys/devices/virtual/dmi/id/product_name', '/sys/firmware/devicetree/base/model'):
                try:
                    with open(path, encoding='utf-8', errors='replace') as stream:
                        text = stream.read(200).replace('\x00', ' ').strip()
                except OSError:
                    continue
                if text:
                    return text
    except Exception:  # no model is better than no pairing
        return None
    return None


def device_details(*, model=None, system=None, app_version=None) -> dict:
    """What this device tells a Manager about itself when it asks to pair (DETAILS). The values given win: a host that
    knows them (the iPhone app) gives its device's model and system, and a Terminal its version. Without them, the
    model and system this device reports. Each is one line of at most 80 characters; one with nothing in it is left out."""
    told = {'model': detail_line(model) or detail_line(this_model()),
            'system': detail_line(system) or detail_line(this_system()),
            'app_version': detail_line(app_version)}
    return {key: value for key, value in told.items() if value}


class PushRefused(Exception):
    """The site's Retis Notify refused this phone, in its own words."""


class Pairings:
    """This device's pairings: its key, the computers it asked or paired with (kept by its Terminal through `load` and
    `save`), the Managers it finds on the LAN, and the resources each paired computer shares with it now (`rows`).

    `details` is what this device tells about itself when it asks to pair (`device_details`' model, system and
    app_version), or a function that answers it then; without it, the model and system this device reports."""

    def __init__(self, load, save, *, platform_name=None, details=None, browse=True, managers_file=None, push_file=None,
                 grant=None, notify=None, refused=None, clock=time.time):
        import sys
        self._load, self._save = load, save
        self.platform = (platform_name or sys.platform)[:80]
        self.details = details
        self.browse, self.managers_file = browse, managers_file
        self.clock = clock
        self.browsed: dict[str, dict] = {}
        self.sessions: dict[str, PairedSession] = {}
        self.current: list[dict] = []
        self.online: dict[str, bool] = {}
        # Called when what paired computers share with this device, or whether they answer, changes (a computer
        # approved this device, was forgotten, came back or went away), so whatever lists them can look again.
        self.on_change = None
        self.task = self.zc = self.browser = None
        self.looked = None  # when someone last asked to look for computers on this network (`look`)
        # Pushes: the file the phone app writes, and `grant(token, environment, access_token)`, which asks this
        # Terminal's Plaza for a grant with a signed-in window's session.
        self.push_file, self.grant = push_file, grant
        self.push_looked: dict[str, float] = {}
        self.push_task = None
        self.push_seen = None  # the push file as last looked at (its time and size), so a moved switch is seen at once
        # Pushes from Retis's servers: `notify(parameters, access_token)` hands this phone to the site's Retis Notify as
        # the signed-in person (None: no Notify on this site; PushRefused: Notify said no), and `refused(account,
        # words)` tells the person in the Terminal's notices.
        self.notify, self.refused = notify, refused

    # ----- records
    def state(self) -> dict:
        state = self._load() or {}
        state.setdefault('computers', {})
        return state

    def key(self):
        state = self.state()
        if not state.get('key'):
            state['key'] = b64(key_bytes(new_key()))
            self._save(state)
        return key_from_bytes(unb64(state['key'], 32))

    def device(self) -> str:
        return device_id(public_raw(self.key()))

    # ----- finding Managers
    def found(self) -> list[dict]:
        rows = dict(self.browsed)
        if self.managers_file:
            try:
                listed = json.loads(open(self.managers_file, encoding='utf-8').read()).get('managers') or []
            except (OSError, ValueError, AttributeError):
                listed = []
            for item in listed[:32]:
                try:
                    row = manager_row({**item, 'protocol': item.get('protocol', PROTOCOL)})
                except (ValueError, TypeError):
                    continue
                rows.setdefault(row['id'], row)
        return sorted(rows.values(), key=lambda row: row['name'].lower())

    def listing(self) -> dict:
        """What the Terminal's settings show: Managers found on this network, the computers asked or paired, and the
        name this device gave when it last paired (offered again when it pairs next)."""
        state = self.state()
        computers = state['computers']
        found = [{'id': row['id'], 'name': row['name'], 'state': (computers.get(row['id']) or {}).get('state', 'new')}
                 for row in self.found()]
        paired = [{'id': c['id'], 'name': c['name'], 'state': c['state'], 'role': c.get('role'), 'code': c.get('code'),
                   'online': self.online.get(c['id'])} for c in computers.values()]
        return {'found': found, 'computers': sorted(paired, key=lambda c: c['name'].lower()),
                'name': str(state.get('name') or ''), 'looking': self.looking_now()}

    async def _session(self, computer: dict) -> PairedSession:
        known = self.sessions.get(computer['id'])
        same = known is not None and known.pin == computer['pin']
        if same:
            return known
        key, error = self.key(), None
        for address in computer['addresses']:
            session = PairedSession(key, computer['id'], computer['pin'], address, computer['port'])
            try:
                await session.context()
            except Exception as problem:  # another address may answer; a wrong certificate fails every one
                error = problem
                continue
            self.sessions[computer['id']] = session
            return session
        raise PairingError(f"{computer['name']} isn't answering on this network." if not isinstance(error, ValueError)
                           else f"{computer['name']} answers with another certificate. Pair with it again.")

    def signer(self, computer: dict) -> 'Signer':
        """What signs this device's requests to `computer` when they go another way (through Pipeline; Signer)."""
        return Signer(self, computer['id'])


    # ----- pairing
    async def ask(self, manager_id: str, name) -> dict:
        """Ask a Manager found on this network to pair, under the name the person gave this device; its owner approves
        it there. Returns the code both screens show."""
        name = device_name(name)
        row = next((row for row in self.found() if row['id'] == manager_id), None)
        if row is None:
            raise PairingError('That computer is not on this network now.', 404)
        key, nonce = self.key(), secrets.token_bytes(32)
        self.sessions.pop(manager_id, None)
        kept = {}
        session = await self._session({**row, **kept})
        answer = await session.send('POST', '/pair', {'name': name, 'platform': self.platform,
                                                      'commitment': commitment(nonce), **self.told()})
        state = self.state()
        state['name'] = name
        computer = {'id': row['id'], 'name': row['name'], 'pin': row['pin'], 'addresses': row['addresses'],
                    'port': row['port'], 'state': answer.get('state', 'pending'), 'asked': self.clock(), **kept}
        if computer['state'] == 'pending':
            manager_nonce = unb64(str(answer.get('manager_nonce') or ''), 32)
            await session.send('POST', '/pair/reveal', {'nonce': b64(nonce)})
            computer['code'] = pairing_code(pin=row['pin'], manager_id=row['id'], device_key=public_raw(key),
                                            device_nonce=nonce, manager_nonce=manager_nonce)
        state['computers'][row['id']] = computer
        self._save(state)
        return {'id': row['id'], 'state': computer['state'], 'code': computer.get('code')}

    def told(self) -> dict:
        """The model, system and app version this device sends when it asks to pair; none when they can't be read."""
        try:
            given = self.details() if callable(self.details) else self.details
            given = given if isinstance(given, dict) else {}
            return device_details(**{key: given.get(key) for key in DETAILS})
        except Exception:  # a pairing goes ahead without them
            return {}

    async def check(self, manager_id: str) -> dict:
        """Ask the computer whether its owner decided; an approved computer's resources list at the next refresh."""
        state = self.state()
        computer = state['computers'].get(manager_id)
        if computer is None:
            raise PairingError('This device has not asked that computer to pair.', 404)
        session = await self._session(computer)
        answer = await session.send('POST', '/pair/status', {})
        computer['state'] = answer.get('state') if answer.get('state') in ('pending', 'approved', 'denied', 'revoked') else 'unknown'
        computer['role'] = answer.get('role')
        if computer['state'] != 'pending':
            computer.pop('code', None)
        self._save(state)
        return {'id': manager_id, 'state': computer['state'], 'role': computer.get('role')}

    def forget(self, manager_id: str):
        state = self.state()
        state['computers'].pop(manager_id, None)
        self._save(state)
        self.sessions.pop(manager_id, None)
        self.online.pop(manager_id, None)
        self._set_current([row for row in self.current if row.get('paired') != manager_id], dict(self.online))

    # ----- telling what lists them
    @staticmethod
    def _shape(rows) -> list:
        return sorted((str(row.get('paired')), str(row.get('id')), str(row.get('url'))) for row in rows)

    def _set_current(self, rows: list[dict], online_before: dict):
        changed = self._shape(rows) != self._shape(self.current) or self.online != online_before
        self.current = rows
        if changed and callable(self.on_change):
            try:
                self.on_change()
            except Exception:  # a listener's trouble never stops pairing
                pass

    # ----- pushes
    def push_token(self) -> dict | None:
        """What the phone app wrote: {token, environment, on, servers}; None without a file or a valid token. A file
        without `servers` ("Also from Retis's servers") reads as off."""
        if not self.push_file:
            return None
        try:
            told = json.loads(open(self.push_file, encoding='utf-8').read())
        except (OSError, ValueError):
            return None
        token = told.get('token') if isinstance(told, dict) else None
        if not isinstance(token, str) or not PUSH_TOKEN.fullmatch(token):
            return None
        return {'token': token, 'environment': 'sandbox' if told.get('environment') == 'sandbox' else 'production',
                'on': told.get('on') is not False, 'servers': told.get('servers') is True}

    def signed_in(self, account: str, access_token: str):
        """A window signed in to its Plaza as `account`: get a grant for the push token, if one is needed, and hand
        it to the paired computers and the site's Notify, in the background, at most once in PUSH_LOOK for an account,
        or at once when the phone app wrote its file again (a switch moved)."""
        if not self.push_file or self.grant is None or not account or not access_token:
            return
        now, seen = time.monotonic(), self._push_file_seen()
        if (now - self.push_looked.get(account, float('-inf')) < PUSH_LOOK and seen == self.push_seen) \
                or (self.push_task and not self.push_task.done()):
            return
        self.push_looked[account], self.push_seen = now, seen
        self.push_task = asyncio.ensure_future(self._push(account, access_token))

    def _push_file_seen(self):
        try:
            found = os.stat(self.push_file)
        except (OSError, TypeError):
            return None
        return (found.st_mtime_ns, found.st_size)

    async def _push(self, account, access_token):
        try:
            await self.push_grant(account, access_token)
            await self.push_send()
        except Exception:  # tried again when a window next signs in, or at the next refresh
            pass
        try:
            await self.push_notify(account, access_token)
        except Exception:  # not refused, only not reached: tried again when a window next signs in
            pass

    async def push_off(self, account: str, access_token: str):
        """A window signs out: before its session ends, tell the site's Notify, as the person still signed in, to forget
        this phone (`{pushes: false, token}`). It waits at most PUSH_OFF_WAIT, and nothing it meets stops the sign-out.
        A sign-in's hand-over still on its way is stopped first, so it can't land after this; the next sign-in looks
        again at once and hands what the switch says."""
        told = self.push_token() if self.push_file else None
        if told is None or self.notify is None or not account or not access_token:
            return
        if self.push_task is not None and not self.push_task.done():
            self.push_task.cancel()
        self.push_looked.clear()
        parameters = {'pushes': False, 'token': told['token']}
        try:
            answer = await asyncio.wait_for(self.notify(parameters, access_token), PUSH_OFF_WAIT)
        except PushRefused:
            answer = True
        except Exception:  # Notify didn't answer in time, or wasn't reached: the sign-out goes on
            answer = None
        try:
            state = self.state()
            # Not told: no mark, so the next sign-in hands what the switch says again.
            state['push_notify'] = None if answer is None else _hash(json.dumps({**parameters, 'account': account}, sort_keys=True))
            self._save(state)
        except Exception:
            pass

    async def push_notify(self, account: str, access_token: str):
        """Hand this phone to the site's Retis Notify as the signed-in person: its token and the grant Plaza gave it,
        when the person turned on pushes and "Also from Retis's servers", else pushes off, once. Handed again only when
        the token, the account, the grant or the switch changes; only a hash of what was handed is kept."""
        told = self.push_token()
        if told is None or self.notify is None or not account or not access_token:
            return
        state = self.state()
        kept = state.get('push') if isinstance(state.get('push'), dict) else {}
        servers = told['on'] and told['servers']
        grant = kept.get('grant') if (kept.get('token_hash') == _hash(told['token']) and kept.get('account') == account
                                      and isinstance(kept.get('grant'), str)) else None
        if servers and grant is None:
            return  # no grant for this token and account yet: it comes when a window signs in
        parameters = {'pushes': True, 'token': told['token'], 'grant': grant} if servers else {'pushes': False, 'token': told['token']}
        mark = _hash(json.dumps({**parameters, 'account': account}, sort_keys=True))
        if state.get('push_notify') == mark:
            return
        try:
            answer, words = await self.notify(parameters, access_token), None
        except PushRefused as refusal:
            answer, words = True, str(refusal) or 'Retis Notify refused this phone.'
        if answer is None:
            return  # no Notify on this site: looked for again when a window next signs in
        state = self.state()
        state['push_notify'] = mark
        self._save(state)
        if words and self.refused is not None:
            self.refused(account, words)

    async def push_grant(self, account: str, access_token: str):
        """Ask Plaza for a grant when the token, the account or the environment changed, or the grant ends soon."""
        told = self.push_token()
        if told is None or not told['on']:
            return
        state = self.state()
        kept = state.get('push') if isinstance(state.get('push'), dict) else {}
        same = (kept.get('token_hash') == _hash(told['token']) and kept.get('account') == account
                and kept.get('environment') == told['environment'])
        if same and float(kept.get('expires_at') or 0) - self.clock() > GRANT_AGAIN:
            return
        answer = await self.grant(told['token'], told['environment'], access_token)
        grant = answer.get('grant') if isinstance(answer, dict) else None
        if not isinstance(grant, str):
            return
        state['push'] = {'token_hash': _hash(told['token']), 'grant': grant, 'account': account,
                         'environment': told['environment'], 'expires_at': float(answer.get('expires_at') or 0)}
        self._save(state)

    async def push_send(self):
        """Hand the token and grant to each approved computer that does not have them yet (or turn pushes off there
        when the person did)."""
        told = self.push_token()
        if told is None:
            return
        state = self.state()
        kept = state.get('push') if isinstance(state.get('push'), dict) else {}
        on = told['on'] and kept.get('token_hash') == _hash(told['token']) and isinstance(kept.get('grant'), str)
        if told['on'] and not on:
            return  # no grant for this token yet: it comes when a window signs in
        parameters = {'on': True, 'token': told['token'], 'grant': kept['grant']} if on else {'on': False}
        mark = _hash(json.dumps(parameters, sort_keys=True))
        changed = False
        for computer in list(state['computers'].values()):
            if computer.get('state') != 'approved' or computer.get('push_sent') == mark:
                continue
            try:
                session = await self._session(computer)
                answer = await session.send('POST', '/manager/local/v2/call', {
                    'operation': 'mas_manager_dispatch', 'parameters': {
                        'operation': 'mas_device_push', 'parameters': parameters,
                        'request_key': 'push-' + secrets.token_hex(8)}})
            except Exception:
                continue  # not on this network now: tried at the next refresh
            if isinstance(answer, dict) and not answer.get('error'):
                computer['push_sent'] = mark
                changed = True
        if changed:
            self._save(state)

    # ----- what paired computers share
    def rows(self) -> list[dict]:
        return list(self.current)

    async def refresh(self) -> list[dict]:
        """Ask each paired computer what it shares with this device now (and each waiting one whether it decided)."""
        state = self.state()
        online_before = dict(self.online)
        moved = False
        for computer in state['computers'].values():
            seen = next((row for row in self.found() if row['id'] == computer['id'] and row['pin'] == computer['pin']), None)
            if seen and (seen['addresses'] != computer['addresses'] or seen['port'] != computer['port']):
                computer.update(addresses=seen['addresses'], port=seen['port'])  # a new address on this network
                self.sessions.pop(computer['id'], None)
                moved = True
        if moved:
            self._save(state)
        rows = []
        for computer in list(state['computers'].values()):
            try:
                if computer['state'] == 'pending':
                    computer = {**computer, **await self.check(computer['id'])}
                if computer['state'] != 'approved':
                    continue
                session = await self._session(computer)
                shared = await session.send('GET', '/shared')
            except Exception:
                self.online[computer['id']] = False
                continue
            self.online[computer['id']] = True
            rows.extend(shared_rows(computer, session, shared))
        self._set_current(rows, online_before)
        if self.push_file:
            try:
                await self.push_send()  # a computer approved since, or back on this network
            except Exception:
                pass
        return rows

    # ----- looking on this network
    def wants_network(self) -> bool:
        """Whether this device browses for computers now: it has asked or paired with one it reaches on this network
        (`on_network`), or someone asked it to look in the last LOOK_SECONDS."""
        if not self.browse:
            return False
        if self.looked is not None and self.clock() - self.looked < LOOK_SECONDS:
            return True
        try:
            return any(on_network(computer) for computer in self.state()['computers'].values())
        except Exception:  # records that can't be read now: looked at again next round
            return False

    def looking_now(self) -> bool:
        """Whether computers on this network can be listed now: this device browses, or the phone app does it."""
        return bool(self.managers_file) or self.zc is not None

    async def look(self):
        """Someone asked to look for computers on this network: browse for LOOK_SECONDS from now."""
        self.looked = self.clock()
        await self.follow()

    async def follow(self):
        """Browse while this device wants the network (`wants_network`), and close Bonjour's sockets when it no longer
        does."""
        if self.wants_network():
            if self.zc is None:
                try:
                    await self._browse()
                except (ImportError, OSError):
                    await self._stop_browsing()
        elif self.zc is not None:
            await self._stop_browsing()

    async def _stop_browsing(self):
        browser, zc, self.browser, self.zc = self.browser, self.zc, None, None
        self.browsed.clear()
        try:
            if browser:
                await browser.async_cancel()
            if zc:
                await zc.async_close()
        except OSError:
            pass

    async def start(self):
        await self.follow()

        async def loop():
            while True:
                try:
                    await self.follow()
                    await self.refresh()
                except Exception:  # tried again at the next round
                    pass
                await asyncio.sleep(REFRESH_SECONDS)
        import asyncio
        self.task = asyncio.create_task(loop())

    async def _browse(self):
        import asyncio
        from zeroconf import ServiceStateChange
        from zeroconf.asyncio import AsyncServiceBrowser, AsyncZeroconf
        self.zc = AsyncZeroconf()

        async def resolve(name):
            try:
                info = await self.zc.async_get_service_info(SERVICE, name, timeout=2000)
                if info:
                    row = decode_manager(info)
                    self.browsed[row['id']] = row
            except (ValueError, UnicodeError, OSError):
                pass

        def change(zeroconf, service_type, name, state_change):
            if state_change == ServiceStateChange.Removed:
                manager = name.removesuffix('.' + SERVICE)
                self.browsed.pop(manager, None)
            elif len(self.browsed) < 64:
                asyncio.ensure_future(resolve(name))
        self.browser = AsyncServiceBrowser(self.zc.zeroconf, SERVICE, handlers=[change])

    async def close(self):
        import asyncio
        if self.task:
            self.task.cancel()
            await asyncio.gather(self.task, return_exceptions=True)
        self.task = None
        await self._stop_browsing()


def _hash(text: str) -> str:
    return hashlib.sha256(('push:' + text).encode()).hexdigest()[:24]


def shared_rows(computer: dict, session: PairedSession, shared: dict) -> list[dict]:
    """The rows a Terminal lists for one paired computer: its Manager's page and each component it shares, each with
    its usual local id, reached through the Manager's door, its identity still its origin on that computer."""
    from .discovery import PROTOCOL as LOCAL_PROTOCOL
    rows = []
    manager = shared.get('manager') if isinstance(shared.get('manager'), dict) else None
    items = ([{**manager, 'path': '/manager'}] if manager else []) + [
        {**item, 'path': '/components/' + str(item.get('component') or '')} for item in shared.get('components') or []
        if isinstance(item, dict)]
    for item in items:
        identity, origin = str(item.get('resourceId') or ''), str(item.get('origin') or '')
        if not re.fullmatch(r'[a-zA-Z0-9_-]{8,80}', identity) or not re.fullmatch(r'http://127\.0\.0\.1:\d{4,5}', origin):
            continue
        name = str(item.get('name') or identity)[:80]
        rows.append({'id': identity, 'name': name, 'kind': str(item.get('kind') or '')[:48], 'protocol': LOCAL_PROTOCOL,
                     'url': session.base + item['path'], 'origin': origin, 'session': session,
                     'computer': computer['name'], 'paired': computer['id'],
                     # Where its owner says the computer is (Retis MAS Manager's location label), when set.
                     **({'location': where} if (where := _place(manager)) else {})})
    return rows


def _place(manager) -> str:
    text = str((manager or {}).get('location') or '').strip()
    return '' if len(text) > 40 or any(ord(c) < 32 for c in text) else text


class PairedDiscovery:
    """This computer's own local resources (Bonjour) and then those paired computers share with this device. Own rows
    come first and win an id clash, so a program on this computer is never replaced by another computer's."""

    def __init__(self, own, pairings: Pairings):
        self.own, self.pairings = own, pairings

    @property
    def status(self):
        own = getattr(self.own, 'status', 'stopped')
        return 'discovering' if own == 'unavailable' and self.pairings.rows() else own

    async def start(self):
        await self.own.start()
        await self.pairings.start()

    async def close(self):
        await self.pairings.close()
        await self.own.close()

    def resources(self):
        own = self.own.resources()
        ids = {row['id'] for row in own}
        return [*own, *(row for row in self.pairings.rows() if row['id'] not in ids)]

    def routes(self, id):
        """Every row for one resource, in the order to try them: on this computer, then from a paired computer."""
        return [*(row for row in self.own.resources() if row['id'] == id), *(row for row in self.pairings.rows() if row['id'] == id)]

    async def rescan(self):
        await self.own.rescan()
        await self.pairings.refresh()
        return self.resources()
