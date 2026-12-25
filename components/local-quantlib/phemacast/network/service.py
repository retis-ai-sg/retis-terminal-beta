"""A local resource: a program on this computer that this computer's Terminal uses with no sign-in or pairing.

It listens on 127.0.0.1 only, so nothing on another computer can reach it, and writes itself down in this user's folder
of local resources so the Terminal finds it at once (`records.py`, `discovery.py`); it announces itself with Bonjour
too only while this computer is on the LAN for a paired device or computer, so Windows asks nothing about the network
until then. There is no account, token, pairing or certificate: being on this computer is the trust. A web page can't reach it either: a request that carries an `Origin` header (every browser
fetch from a page does) or names any `Host` but `127.0.0.1:<port>` (DNS rebinding) is refused, and bodies are JSON.

**Who asked** (Alvin, 2026-12-05, Office LLM plan). A call from a program on this computer is this computer's
(`CALLER`). A call Retis MAS Manager forwards for a paired device or a Plaza account carries who asked in
`X-Retis-Caller`: the device's or the account's name and id, signed with the key the Manager gave this component in
`RETIS_CALLER_KEY` when it started it, bound to the call's body and its time. A component reads who asked only from
there: a header that doesn't check out is refused, and one this component has no key for (it was started by a Manager
from before the rule) says only that a Manager forwarded the call (`manager-unverified`).

The note also carries, when known, the device and the account together (`device`, `account`: each `{id, name}`; a
paired device through Plaza is both; Alvin, 2026-12-06). `kind`, `id` and `name` stay the device's when there is one,
else the account's. A paired device's note also says its `platform` as the computer's owner approved it ('Retis MAS
Manager' for the owner's other computer's Manager, 'ios' for a phone), and its name is the one the owner approved or
gave it, never one the device reported since (P4 security review, finding 6, 2026-12-13).

**Who may manage it** (Alvin, 2026-12-13, coding consultant plan section 7). The note says `manage: true` when the
Manager let this caller use the component's owner-only operations (`admin_operations`): the computer owner's own Plaza
account (Plaza's `same_owner` grant), or, with roles on, roles that reach them. A component that shows more to the ones
who manage it (its Operators) than to the others (its Viewers) reads that mark; a note without it is a Viewer's.

A Plaza agent that calls a component as itself (Alvin, 2026-12-11, B1: a hosted agent reaching a component through the
Manager's Plaza link, under a role its owner gave it) is also named, in an optional `agent` party (`{id, name}`, its
name as Plaza lists it). `kind`, `id` and `name` stay as they were for such a call (the account, by the calling agent's
id), so a component from before reads the note as before and simply leaves `agent` unread.

**The account behind this computer's Terminal** (Office LLM phase 5, Alvin, 2026-12-09: "Manager gives Terminal a
key"). A call from this computer's Terminal may say which Plaza account is signed in to the window that asked, in
`X-Retis-Local-Caller`: the account's id and name, whether it owns that Terminal, the program it is for and the call's
body, valid 60 seconds, signed with a key made for this component alone (`component_terminal_key`). Retis MAS Manager
gives the component that key when it starts it (`RETIS_TERMINAL_KEY`, with its component id in `RETIS_COMPONENT`) and
keeps the Terminal key it is made from in a file only this computer's user reads, which the Terminal asks it for. The
descriptor names the component and the key's mark, so the Terminal signs only for a component whose key it has. The
call stays this computer's (`this-computer`, with the same rights), now naming the account; a component without the key
leaves the note unread, and a call with no note is this computer's as before. A note that doesn't check out is refused.
"""
import asyncio
import base64
from contextlib import nullcontext
import hashlib
import hmac
import ipaddress
import json
import logging
import os
from pathlib import Path
import re
import time

import anyio
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse

from . import records
from .discovery import RESOURCE_ID, Advertisement, PROTOCOL, label_text

LOOPBACK = '127.0.0.1'
CALLER = {'authentication': 'this-computer'}
# Who asked, as a manager on this computer tells the component it forwards a call to (see the module's notes).
CALLER_ENV = 'RETIS_CALLER_KEY'
CALLER_HEADER = 'x-retis-caller'
CALLER_SECONDS = 60
CALLER_KINDS = ('device', 'account')
# The parties a note may name beside its kind: the paired device, the Plaza account, and an agent calling as itself.
CALLER_PARTIES = ('device', 'account', 'agent')
CALLER_VIA = ('network', 'pipeline')
# The longest platform a note names (a paired device's, as the computer's owner approved it).
PLATFORM_MOST = 80
UNVERIFIED = {'authentication': 'manager-unverified'}
_KEY = re.compile(r'^[0-9a-f]{64}$')
# The account behind this computer's Terminal (see the module's notes).
TERMINAL_ENV = 'RETIS_TERMINAL_KEY'
COMPONENT_ENV = 'RETIS_COMPONENT'
# The resource id of the Retis MAS Manager that started this program, which its advert and descriptor name (`runBy`),
# so a Terminal tells the components of several MAS Managers on one computer apart (discovery.mas_manager_fields).
# The id of the MAS Manager that started this program. Not `RETIS_MAS_MANAGER`, the flag ('1') that tells the desktop
# app's Terminal a MAS Manager runs it.
MAS_MANAGER_ENV = 'RETIS_MAS_MANAGER_ID'
LOCAL_CALLER_HEADER = 'x-retis-local-caller'
_COMPONENT = re.compile(r'^[a-z0-9][a-z0-9-]{0,62}$')
UNCHECKED = 'Who asked could not be checked.'


def caller_key(value):
    """The key a manager gave this component (64 hex digits), or None."""
    return value if isinstance(value, str) and _KEY.fullmatch(value) else None


def _caller_text(value, most):
    text = ' '.join(str(value or '').split())
    return text[:most] if text and not any(ord(c) < 32 for c in text) else ''


def _party(value):
    """A device, an account or an agent in a note: {id, name}, or None."""
    if not isinstance(value, dict):
        return None
    identity = _caller_text(value.get('id'), 128)
    return {'id': identity, 'name': _caller_text(value.get('name'), 80)} if identity else None




def read_caller(header, body, key, *, clock=time.time):
    """Who asked, from a manager's signed header; PermissionError when it isn't one, for this body, now."""
    payload, _, mac = str(header or '').partition('.')
    if not payload or len(header) > 2000 or not hmac.compare_digest(
            mac, hmac.new(bytes.fromhex(key), payload.encode(), hashlib.sha256).hexdigest()):
        raise PermissionError('Who asked could not be checked.')
    try:
        claims = json.loads(base64.urlsafe_b64decode(payload + '=' * (-len(payload) % 4)))
        caller, at = claims['caller'], int(claims['at'])
    except (ValueError, KeyError, TypeError):
        raise PermissionError('Who asked could not be checked.') from None
    if abs(clock() - at) > CALLER_SECONDS or claims.get('body') != hashlib.sha256(body or b'').hexdigest():
        raise PermissionError('Who asked could not be checked.')
    identity, name = _caller_text(caller.get('id'), 128), _caller_text(caller.get('name'), 80)
    if caller.get('kind') not in CALLER_KINDS or not identity or caller.get('via') not in CALLER_VIA:
        raise PermissionError('Who asked could not be checked.')
    found = {'authentication': 'manager', 'kind': caller['kind'], 'id': identity, 'name': name, 'via': caller['via']}
    for party in CALLER_PARTIES:
        if _party(caller.get(party)):
            found[party] = _party(caller.get(party))
    if caller.get('manage') is True:
        found['manage'] = True
    if _caller_text(caller.get('platform'), PLATFORM_MOST):
        found['platform'] = _caller_text(caller.get('platform'), PLATFORM_MOST)
    return found


def component_id(value):
    """A component's id as Retis MAS Manager names it (`local-llm`), or None."""
    return value if isinstance(value, str) and _COMPONENT.fullmatch(value) else None


def component_terminal_key(terminal_key, component):
    """The key one component checks the Terminal's notes with, made from the Terminal key the Manager keeps and the
    component's id: the Terminal makes it for each component it calls, and no component can make another's."""
    return hmac.new(bytes.fromhex(terminal_key), b'retis-terminal/' + component.encode(), hashlib.sha256).hexdigest()


def key_mark(key):
    """What a component's descriptor says of its key: enough to see a Terminal has the same one, never to sign with."""
    return hashlib.sha256(b'retis-terminal-mark/' + bytes.fromhex(key)).hexdigest()[:16]


def sign_local_caller(key, account, *, to, body=b'', owner=False, clock=time.time):
    """The header this computer's Terminal adds to a call: the account signed in to the window that asked
    (`{id, name}`), whether it owns that Terminal, the program it is for (`to`, its resource id) and the call's body,
    signed with that program's key (`component_terminal_key`)."""
    claims = {'account': {'id': str(account['id'])[:128], 'name': _caller_text(account.get('name'), 80)},
              'owner': owner is True, 'to': str(to)[:128], 'at': int(clock()),
              'body': hashlib.sha256(body or b'').hexdigest()}
    payload = base64.urlsafe_b64encode(json.dumps(claims, separators=(',', ':'), sort_keys=True).encode()).decode().rstrip('=')
    return payload + '.' + hmac.new(bytes.fromhex(key), payload.encode(), hashlib.sha256).hexdigest()


def read_local_caller(header, body, key, *, to, clock=time.time):
    """Who asked, from this computer's Terminal's signed header: this computer, naming the account (and `owner` when
    it owns that Terminal). PermissionError when it isn't one, for this program and body, now."""
    payload, _, mac = str(header or '').partition('.')
    if not payload or len(header) > 2000 or not hmac.compare_digest(
            mac, hmac.new(bytes.fromhex(key), payload.encode(), hashlib.sha256).hexdigest()):
        raise PermissionError(UNCHECKED)
    try:
        claims = json.loads(base64.urlsafe_b64decode(payload + '=' * (-len(payload) % 4)))
        at, account = int(claims['at']), _party(claims['account'])
    except (ValueError, KeyError, TypeError):
        raise PermissionError(UNCHECKED) from None
    if (account is None or claims.get('to') != to or abs(clock() - at) > CALLER_SECONDS
            or claims.get('body') != hashlib.sha256(body or b'').hexdigest()):
        raise PermissionError(UNCHECKED)
    found = {**CALLER, 'account': account}
    if claims.get('owner') is True:
        found['owner'] = True
    return found
LOG = logging.getLogger(__name__)
# How often a running resource checks its settings and this computer's addresses for its Bonjour advert.
ADVERT_CHECK_SECONDS = 5
# How often it checks that this computer still hears its advert (`Advertisement.heard`), and how many unheard checks in
# a row make it announce again on new sockets, as restarting the program did on 2026-11-26. Each announcement that
# doesn't help doubles the wait before the next check, up to HEARD_CHECK_MAX_SECONDS.
HEARD_CHECK_SECONDS = 60
HEARD_CHECK_MAX_SECONDS = 3600
UNHEARD_CHECKS = 2
# Every client is on this computer, so one budget covers them all: generous enough for a Terminal with several
# open views polling their components, small enough to stop a runaway local program.
REQUESTS_PER_MINUTE = 1200
# Calls and streams a resource runs at once, for every caller together; Retis MAS Manager's door keeps one of each for
# this computer's own callers (attas/mas_manager/door.py).
CALLS_AT_ONCE = 4
# How long one call may run, and the most the program may allow one of its own operations (`operation_seconds` in its
# local configuration: {operation: seconds}), such as a model that takes minutes to answer.
CALL_SECONDS, LONGEST_CALL_SECONDS = 120, 240
# Each page with live prices holds one while it is open, so this leaves room for Local Alerts beside a window full of them
# (four such pages once took every place).
STREAMS_AT_ONCE = 12
# A call waits this long for one of those places, with at most this many waiting, before it is told the resource is
# busy: several scheduled runs or panels of one Terminal may ask in the same second.
CALL_WAIT_SECONDS = 5
CALLS_WAITING = 16
# How long an ended stream keeps its slot while what it read from closes; after that the slot is free either way.
STREAM_CLOSE_SECONDS = 5
# The largest call a resource takes, unless the program says its own (`max_request`): one whose calls carry the data it
# asked its Terminal for may need more (Local Download Commander; Alvin, 2026-12-22).
MAX_REQUEST_BYTES = 1_000_000


def endpoint(config):
    """Where this computer's clients reach the resource."""
    port = int(config['port'])
    if not 1024 <= port <= 65535:
        raise ValueError('Select an unprivileged port.')
    return {'url': f'http://{LOOPBACK}:{port}'}


def host_addresses():
    """This computer's own interface addresses: a Bonjour advert naming one of them comes from this computer."""
    import socket
    import psutil
    found = set()
    for values in psutil.net_if_addrs().values():
        for value in values:
            if value.family in (socket.AF_INET, socket.AF_INET6):
                try:found.add(ipaddress.ip_address(value.address.split('%')[0]))
                except ValueError:pass
    return found


# The files an agent view release may serve; anything else is refused.
VIEW_FILE = re.compile(r'^[A-Za-z0-9_-]{1,64}\.(js|css|json)$')
VIEW_RELEASE = re.compile(r'^[0-9a-f]{64}$')
PHEMA_ID = re.compile(r'^[a-z0-9][a-z0-9-]{0,79}$')


def phema_summary(phema_id, value):
    """What the descriptor says about one Phema the resource ships: enough for a Terminal to keep a current copy."""
    from prompits.core.capabilities import digest
    return {'id': phema_id, 'name': str(value.get('name') or phema_id)[:120], 'revision': int(value.get('revision') or 1),
            'digest': digest(value['phema'])}


class SlotStream(StreamingResponse):
    """A stream that holds one of the resource's slots only while it is sent, so the slot comes back however the
    request ends: read to its end, dropped partway, or gone before the first byte, when `content` never begins. With no
    slot free it answers 429 instead."""
    def __init__(self, content, slots, **options):
        super().__init__(content, **options)
        self.slots = slots

    async def __call__(self, scope, receive, send):
        try:await asyncio.wait_for(self.slots.acquire(), timeout=.05)
        except asyncio.TimeoutError:
            return await JSONResponse({'detail': 'Stream capacity reached.'}, 429)(scope, receive, send)
        try:await super().__call__(scope, receive, send)
        finally:
            try:await self.body_iterator.aclose()  # dropped while an event was being sent: it is still open
            finally:self.slots.release()


class LocalResource:
    def __init__(self, config, describe, handlers, *, streams=None, views=None, phemas=None, max_request=MAX_REQUEST_BYTES):
        """`views` maps an agent-view release digest to the folder holding its files (`/local/v2/views/<release>/<file>`).
        `phemas` maps a Phema id to `{'name', 'revision', 'phema'}`: Phemas this resource ships, which the Terminal
        keeps in its own library (`/local/v2/phemas/<id>`), each with the `picture` of what it shows when it has one
        (phemacast.core.phema_picture), which the Terminal's Phema chooser draws and never keeps."""
        self.config, self.describe, self.handlers, self.max_request = config, describe, handlers, int(max_request)
        self.streams = streams or {}
        self.views = views if views is not None else {}
        self.phemas = {key: value for key, value in (phemas or {}).items() if PHEMA_ID.fullmatch(key)}
        self.endpoint = endpoint(config)
        # The key the manager that started this program gave it, to check who asked on the calls it forwards.
        self.caller_key = caller_key(os.environ.get(CALLER_ENV))
        # And the one it checks this computer's Terminal's notes with, beside the component id it was made for.
        self.component = component_id(os.environ.get(COMPONENT_ENV))
        self.terminal_key = caller_key(os.environ.get(TERMINAL_ENV)) if self.component else None
        # The MAS Manager that started this program, if one did (a MAS Manager names itself in its own `label`).
        runner = os.environ.get(MAS_MANAGER_ENV) or ''
        if RESOURCE_ID.fullmatch(runner) and runner != config.get('resourceId'):
            config['runBy'] = runner
        self.app = FastAPI(docs_url=None, openapi_url=None, redoc_url=None)
        self.advertisement = Advertisement(config) if config.get('advertiseBonjour') else None
        self.server = self.task = self.settings_task = None
        self.unheard, self.heard_every = 0, HEARD_CHECK_SECONDS
        self.next_heard_check = time.monotonic() + HEARD_CHECK_SECONDS
        self._install()

    def settings(self):
        path = self.config.get('configurationFile')
        if path:
            try:
                saved = json.loads(Path(path).read_text(encoding='utf-8'))['local_network']
                if saved['resourceId'] != self.config['resourceId']:raise ValueError('Changed local identity')
                for key in ('acceptLocalConnections', 'advertiseBonjour'):
                    self.config[key] = saved.get(key) is True
                # A MAS Manager's own name, which its owner may change while it runs: announced again at once.
                self.config['label'] = label_text(saved.get('label'))
            except (OSError, ValueError, KeyError):
                self.config['acceptLocalConnections'] = False
        return self.config

    def seconds_for(self, operation):
        declared = self.config.get('operation_seconds')
        asked = declared.get(operation) if isinstance(declared, dict) else None
        return min(asked, LONGEST_CALL_SECONDS) if type(asked) in (int, float) and asked > CALL_SECONDS else CALL_SECONDS

    def descriptor(self):
        label, runner = label_text(self.config.get('label')), self.config.get('runBy')
        return {'protocol': PROTOCOL, 'id': self.config['resourceId'], 'name': self.config['name'], 'kind': self.config['kind'],
                # A MAS Manager's own name; the MAS Manager that runs this program (discovery.mas_manager_fields).
                **({'label': label} if label else {}), **({'runBy': runner} if runner else {}),
                'operations': sorted(self.handlers), 'streams': sorted(self.streams), 'resource': self.describe(),
                'phemas': [phema_summary(key, value) for key, value in sorted(self.phemas.items())],
                # Which key this program checks the Terminal's notes with: the Terminal signs only when it has it.
                **({'caller': {'component': self.component, 'mark': key_mark(self.terminal_key)}} if self.terminal_key else {})}

    def _install(self):
        counts, inflight, waiting = [time.monotonic(), 0], asyncio.Semaphore(CALLS_AT_ONCE), 0
        host = f"{LOOPBACK}:{int(self.config['port'])}"

        @self.app.middleware('http')
        async def boundary(request, next):
            if not self.settings().get('acceptLocalConnections'):
                return JSONResponse({'detail': 'Local connections are disabled.'}, 403)
            try:client = ipaddress.ip_address(request.client.host if request.client else '')
            except ValueError:client = None
            # Bound to 127.0.0.1, so only this computer connects; a browser page can't call it, and a name that
            # resolves here (DNS rebinding) is refused by its Host.
            if client is None or not client.is_loopback or request.headers.get('origin') or request.headers.get('host') != host:
                return JSONResponse({'detail': 'Only programs on this computer are accepted.'}, 403)
            now = time.monotonic()
            if now - counts[0] >= 60:counts[:] = [now, 0]
            counts[1] += 1
            if counts[1] > REQUESTS_PER_MINUTE:return JSONResponse({'detail': 'Local request limit reached.'}, 429)
            payload = bytearray()
            async for chunk in request.stream():
                payload.extend(chunk)
                if len(payload) > self.max_request:return JSONResponse({'detail': 'Request too large.'}, 413)
            request._body = bytes(payload)
            # Who asked: this computer, unless a manager forwarded the call and says who (see the module's notes).
            header, request.state.caller = request.headers.get(CALLER_HEADER), None
            if header is not None:
                if not self.caller_key:
                    request.state.caller = dict(UNVERIFIED)
                else:
                    try:request.state.caller = read_caller(header, request._body, self.caller_key)
                    except PermissionError as error:return JSONResponse({'detail': str(error)}, 403)
            # Or this computer's Terminal says which account is signed in to the window that asked. A program without
            # the key leaves the note unread, as one from before the note did; a call carries one note at most.
            local = request.headers.get(LOCAL_CALLER_HEADER)
            if local is not None and self.terminal_key:
                if header is not None:return JSONResponse({'detail': UNCHECKED}, 403)
                try:request.state.caller = read_local_caller(local, request._body, self.terminal_key, to=self.config['resourceId'])
                except PermissionError as error:return JSONResponse({'detail': str(error)}, 403)
            response = await next(request)
            response.headers.update({'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff', 'Referrer-Policy': 'no-referrer'})
            return response

        async def body(request):
            if request.headers.get('content-type', '').split(';')[0].strip() != 'application/json':
                raise HTTPException(415, 'Send JSON.')
            try:
                value = await request.json()
                if not isinstance(value, dict):raise ValueError()
                return value
            except ValueError:raise HTTPException(422, 'Expected a JSON object.')

        @self.app.get('/local/v2/resource')
        async def resource():
            return self.descriptor()

        @self.app.get('/local/v2/phemas/{phema_id}')
        async def phema(phema_id: str):
            value = self.phemas.get(phema_id) if PHEMA_ID.fullmatch(phema_id) else None
            if value is None:raise HTTPException(404, 'Phema unavailable.')
            return {**phema_summary(phema_id, value), 'phema': value['phema'],
                    **({'picture': value['picture']} if isinstance(value.get('picture'), dict) else {})}

        @self.app.get('/local/v2/views/{release}/{name}')
        async def view_file(release: str, name: str):
            # Immutable, digest-checked view code; it carries no data.
            folder = self.views.get(release) if VIEW_RELEASE.fullmatch(release) else None
            if folder is None or not VIEW_FILE.fullmatch(name) or not (Path(folder) / name).is_file():
                raise HTTPException(404, 'View file unavailable.')
            return FileResponse(Path(folder) / name)

        stream_limit = asyncio.Semaphore(STREAMS_AT_ONCE)
        @self.app.post('/local/v2/stream')
        async def stream(request: Request):
            value = await body(request)
            if set(value) != {'operation', 'parameters'} or not isinstance(value['parameters'], dict):raise HTTPException(422, 'Invalid stream request.')
            handler = self.streams.get(value['operation'])
            if handler is None:raise HTTPException(403, 'This resource has no such stream.')
            asked = dict(getattr(request.state, 'caller', None) or CALLER)
            async def events():
                iterator = handler(value['parameters'], asked)
                pending = None
                try:
                    while True:
                        if pending is None:pending = asyncio.create_task(anext(iterator))
                        done, _ = await asyncio.wait([pending], timeout=10)
                        if not done:
                            yield ': heartbeat\n\n'; continue
                        try:event = pending.result()
                        except StopAsyncIteration:return
                        pending = None
                        encoded = json.dumps(event, allow_nan=False)
                        if len(encoded) > 500_000:raise ValueError('Stream event is too large.')
                        yield 'data: ' + encoded + '\n\n'
                except (HTTPException, ValueError):
                    yield 'data: {"status":"unavailable","error":"Local stream ended. Check the provider connection."}\n\n'
                finally:
                    # When the caller leaves, this is cancelled again at every await; what it reads from still closes.
                    with anyio.move_on_after(STREAM_CLOSE_SECONDS, shield=True):
                        if pending:
                            pending.cancel(); await asyncio.gather(pending, return_exceptions=True)
                        await iterator.aclose()
            return SlotStream(events(), stream_limit, media_type='text/event-stream', headers={'X-Accel-Buffering':'no'})

        @self.app.post('/local/v2/call')
        async def call(request: Request):
            nonlocal waiting
            value = await body(request)
            if set(value) != {'operation', 'parameters'} or not isinstance(value['parameters'], dict):
                raise HTTPException(422, 'Provide an operation and parameter object.')
            handler = self.handlers.get(value['operation'])
            if handler is None:raise HTTPException(403, 'This resource has no such operation.')
            if waiting >= CALLS_WAITING:raise HTTPException(429, 'Resource is busy.')
            waiting += 1
            try:await asyncio.wait_for(inflight.acquire(), timeout=CALL_WAIT_SECONDS)
            except asyncio.TimeoutError:raise HTTPException(429, 'Resource is busy.')
            finally:waiting -= 1
            try:
                asked = dict(getattr(request.state, 'caller', None) or CALLER)
                result = await asyncio.wait_for(handler(value['parameters'], asked), self.seconds_for(value['operation']))
                if len(json.dumps(result, default=str)) > 16_000_000:raise HTTPException(413, 'Result too large.')
                return result
            except asyncio.TimeoutError:raise HTTPException(504, 'Local operation timed out; it was not replayed.')
            finally:inflight.release()

    async def start(self):
        import uvicorn
        self.server = uvicorn.Server(uvicorn.Config(self.app, host=LOOPBACK, port=int(self.config['port']),
            log_level='warning', access_log=False))
        self.server.install_signal_handlers = lambda: None
        self.server.capture_signals = nullcontext
        self.task = asyncio.create_task(self.server.serve())
        for _ in range(50):
            if self.server.started:
                await self.keep_advertised()
                async def monitor():
                    while True:
                        began = time.time()
                        await asyncio.sleep(ADVERT_CHECK_SECONDS)
                        # A check that took a minute longer by the wall clock: the computer slept in between.
                        slept = time.time() - began > ADVERT_CHECK_SECONDS + 60
                        try:await self.keep_advertised(reannounce=slept)
                        except Exception as exc:  # in the middle of a network change: tried again at the next check
                            LOG.warning('Bonjour announcement failed; trying again: %s', exc)
                self.settings_task = asyncio.create_task(monitor())
                return
            if self.task.done():self.task.result();raise RuntimeError('Local resource listener failed.')
            await asyncio.sleep(.1)
        await self.close()
        raise RuntimeError('Local resource listener startup timed out.')

    async def keep_advertised(self, reannounce=False):
        """Keep this program's record while the settings allow it (`records.py`), and announce it by Bonjour too while
        this computer is also on the LAN (`records.lan_on`): only then does it open a socket on the network.

        It announces again on this computer's new addresses after a network change: a Terminal keeps only adverts that
        name its own computer's addresses. After the computer slept (`reannounce`) it announces again too: sockets
        opened before the sleep may no longer be heard. So does an advert this computer no longer hears (`unheard`).
        Each new announcement is logged."""
        desired = self.settings().get('acceptLocalConnections') and self.config.get('advertiseBonjour')
        await asyncio.to_thread(self.keep_record, desired)
        desired = desired and await asyncio.to_thread(records.lan_on)
        current = self.advertisement if self.advertisement and self.advertisement.zc else None
        if desired and current:
            if reannounce:
                LOG.warning('Bonjour: %s announces itself again after the computer slept.', self.config['name'])
                await current.close(goodbye=False)
            elif current.moved():
                LOG.warning('Bonjour: %s announces itself again on this computer\'s new addresses.', self.config['name'])
                await current.close()
            elif current.label != label_text(self.config.get('label')):
                LOG.warning('Bonjour: %s announces its new name.', self.config['name'])
                await current.close(goodbye=False)
            elif await self.unheard_too_long(current):
                LOG.warning('Bonjour: this computer has not heard %s for %d checks; it announces itself again on new '
                            'sockets.', self.config['name'], UNHEARD_CHECKS)
                await current.close(goodbye=False)
        if desired and (not self.advertisement or not self.advertisement.zc):
            self.advertisement = Advertisement(self.config)
            await self.advertisement.start()
        elif not desired and self.advertisement:await self.advertisement.close()

    def keep_record(self, on):
        """This program's record in this user's folder of local resources, while it may be found; removed otherwise."""
        if not on:
            records.drop(self.config['resourceId'])
            return
        records.keep({'id': self.config['resourceId'], 'name': self.config['name'], 'kind': self.config['kind'],
                      'port': int(self.config['port']), 'protocol': PROTOCOL,
                      'label': label_text(self.config.get('label')), 'runby': self.config.get('runBy') or ''})

    async def unheard_too_long(self, advertisement):
        """Whether the advert has gone unheard for UNHEARD_CHECKS checks in a row (checked every `heard_every` seconds).
        A check that can't tell counts neither way."""
        now = time.monotonic()
        if now < self.next_heard_check:
            return False
        try:
            heard = await advertisement.heard()
        except Exception as exc:  # the check itself must never stop the advert
            LOG.warning('Bonjour: could not check that this computer hears %s: %s', self.config['name'], exc)
            heard = None
        self.next_heard_check = time.monotonic() + self.heard_every
        if heard is None:
            return False
        if heard:
            if self.heard_every != HEARD_CHECK_SECONDS:
                LOG.warning('Bonjour: this computer hears %s again.', self.config['name'])
            self.unheard, self.heard_every = 0, HEARD_CHECK_SECONDS
            return False
        self.unheard += 1
        if self.unheard < UNHEARD_CHECKS:
            return False
        # Announcing again didn't help last time either (Bonjour on this computer may be off): wait longer each time.
        self.unheard, self.heard_every = 0, min(self.heard_every * 2, HEARD_CHECK_MAX_SECONDS)
        self.next_heard_check = time.monotonic() + self.heard_every
        return True

    async def close(self):
        if self.settings_task:
            self.settings_task.cancel(); await asyncio.gather(self.settings_task, return_exceptions=True)
        await asyncio.to_thread(records.drop, self.config['resourceId'])
        if self.advertisement:await self.advertisement.close()
        if self.server:self.server.should_exit = True
        if self.task:await self.task
