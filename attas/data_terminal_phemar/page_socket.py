"""One WebSocket per Terminal page for what the page would otherwise hold open over HTTP.

A browser opens at most six HTTP/1.1 connections to one host, for all its tabs together. Each Terminal page held some
of them for good: its AI-command long poll (`/api/mcp/commands/next`, mcp_access.py) and one
`/api/instances/<id>/live` for each Phema window with live rows (browser/live.py). With three tabs open those took all
six, and every other read of every tab waited in the browser until it gave up after 15 s. A WebSocket is not one of the
six, so a page takes both over one socket here, and the six stay free for its ordinary reads. The HTTP routes stay
as they are, for a page whose socket can't open (docs/plans/terminal-multi-tab-connections.md, step 1; Alvin,
2026-12-17: "Approve step 1").

The socket is transport only. An AI command is the same object `commands/next` returns, answered with the same
`POST /api/mcp/commands/<id>`; a live line is the same line `/live` sends. A Phema window whose views subscribe to a
site agent's entries (phemacast:subscribe/1, browser/notify_wait.py; release 0.3.5, Alvin, 2026-12-26: "Approve the
change") also gets each of their lines here, as a `subscribed` event beside `live`; no other connection is opened.

- The handshake comes from the Terminal's own page: its `Origin` is this Terminal's own, and on this computer its Host
  is the Terminal's loopback address and port, as for every request (runtime.py `boundary`). The window is named in
  the address (`terminalWindow`, as Plaza selection reads it), never a credential.
- A socket can't carry the browser key's header, so the page's first message, within HELLO_SECONDS, gives the window,
  its browser key and its page name. The window's login cookie and the key are checked exactly as an HTTP request's
  are (the Terminal's `principal`), and again every CHECK_SECONDS. A window whose sign-in ended closes with
  SIGNED_OUT, and the page does what it does for a 401.
- Page to Terminal: follow or stop following a Phema window's live rows and subscribed lines, visible or hidden, ping.
  Terminal to page: an AI command, a live line, a subscribed line, a heartbeat every HEARTBEAT seconds.
"""
from __future__ import annotations

import asyncio
import contextlib
import json
import os
import re
import time

from fastapi import HTTPException, WebSocket
from starlette.requests import Request
from starlette.websockets import WebSocketDisconnect, WebSocketState

from .browser.live import HEARTBEAT
from .contracts import identifier
from .window_sessions import BROWSER_HEADER, BROWSER_KEY, WINDOW

PATH = '/api/page-socket'
HELLO_SECONDS = 5      # the page's first message must come within this
CHECK_SECONDS = 30     # the window's sign-in is checked again this often (Plaza's answer is reused for 30 s)
SEND_SECONDS = 30      # a page that takes no message for this long is gone
MAX_FOLLOWS = 64       # Phema windows one socket follows at once
MAX_MESSAGE = 4096     # what a page may send in one message
PAGE = re.compile(r'^[A-Za-z0-9_-]{8,64}$')  # a page's own name (ai-commands.js newPageName; mcp_access.page_of)
# Close codes: the page falls back to HTTP for REFUSED and BAD, signs out for SIGNED_OUT, and tries again for AGAIN.
BAD, SIGNED_OUT, REFUSED, AGAIN = 4400, 4401, 4403, 1013
LOOPBACK = ('127.0.0.1', 'localhost', '::1')


def own_origins(websocket):
    """The origins this Terminal's own pages have: the address this socket came to, and the printed public one."""
    url = websocket.url
    origins = {('https' if url.scheme == 'wss' else 'http') + '://' + url.netloc}
    public = os.environ.get('ATTAS_PUBLIC_ORIGIN', '').rstrip('/')
    if public:
        origins.add(public)
    return origins


def handshake_refusal(websocket, *, port, loopback):
    """Why this handshake is refused, or None: a page of another origin, or another host than this Terminal's."""
    url = websocket.url
    if loopback and (url.hostname not in LOOPBACK or url.port != port):
        return 'Invalid local Terminal host.'
    origin = websocket.headers.get('origin')
    if not origin or origin not in own_origins(websocket):
        return 'Only this Terminal\'s own page may open its socket.'
    return None


def as_request(websocket, window, key):
    """The socket's handshake as the HTTP request `principal` checks: its cookies and address, with the window and
    browser key the page sent in its first message in their usual headers."""
    scope = dict(websocket.scope)
    drop = {b'x-terminal-window', BROWSER_HEADER.lower().encode()}
    scope.update(type='http', method='GET', scheme='https' if scope.get('scheme') == 'wss' else 'http',
                 headers=[(k, v) for k, v in scope.get('headers', []) if k.lower() not in drop]
                 + [(b'x-terminal-window', window.encode()), (BROWSER_HEADER.lower().encode(), key.encode())],
                 state=dict(scope.get('state') or {}))
    return Request(scope)


def close_code(error):
    """How a failed sign-in check closes the socket."""
    status = getattr(error, 'status_code', 0)
    return SIGNED_OUT if status == 401 else REFUSED if status in (403, 404, 422) else AGAIN


def reason(error):
    detail = getattr(error, 'detail', '') or ''
    return (detail if isinstance(detail, str) else '')[:120]


def hello_of(text, window):
    """The page's first message, checked; None when it isn't one."""
    try:
        value = json.loads(text) if isinstance(text, str) and len(text) <= MAX_MESSAGE else None
    except ValueError:
        return None
    if not isinstance(value, dict) or value.get('type') != 'hello':
        return None
    if value.get('window') != window or not isinstance(value.get('browserKey'), str) \
            or not BROWSER_KEY.fullmatch(value['browserKey']) \
            or not isinstance(value.get('page'), str) or not PAGE.fullmatch(value['page']):
        return None
    return {'window': window, 'key': value['browserKey'], 'page': value['page'],
            'visible': value.get('visible') is not False, 'commands': value.get('commands') is True}


class PageSocket:
    """One page's socket once its sign-in checked out: the Phema windows it follows and the AI commands it takes."""

    def __init__(self, websocket, user, hello, *, engine, principal, request, admitted, commands):
        self.websocket, self.user, self.hello = websocket, user, hello
        self.engine, self.principal, self.request, self.admitted, self.commands = engine, principal, request, admitted, commands
        self.visible = hello['visible']
        self.follows = {}                 # Phema window id -> its task
        self.sending = asyncio.Lock()
        self.closing = None               # (code, reason) once the socket is to close

    async def send(self, value):
        text = json.dumps(value, separators=(',', ':'), default=str)
        async with self.sending:
            if self.websocket.application_state != WebSocketState.CONNECTED:
                raise WebSocketDisconnect(1006)
            await asyncio.wait_for(self.websocket.send_text(text), SEND_SECONDS)

    def close(self, code, why=''):
        if self.closing is None:
            self.closing = (code, why)

    # --- live rows (browser/live.py) -----------------------------------------------------------------------------
    def follow(self, instance_id):
        """Start sending one Phema window's live lines, as `/live` would for this page; its answer says why not."""
        try:
            instance_id = identifier(instance_id)
        except HTTPException:
            return {'status': 422, 'detail': 'Invalid identifier.'}
        old = self.follows.pop(instance_id, None)
        if old is not None:
            old.cancel()
        if len(self.follows) >= MAX_FOLLOWS:
            return {'status': 429, 'detail': 'This page follows too many Phema windows at once.'}
        try:
            self.admitted(self.user)
        except HTTPException as error:
            return {'status': error.status_code, 'detail': reason(error)}
        child = self.engine.instances.get(instance_id)
        if not child or not self.engine.belongs(child, self.user):
            return {'status': 404, 'detail': 'Browser unavailable in this Terminal window.'}
        hub = getattr(getattr(child, 'broker', None), 'live_hub', None)
        if hub is None:
            return {'status': 409, 'detail': 'This Terminal keeps no live rows.'}
        subscribed = getattr(child.broker, 'subscription_hub', None)
        self.follows[instance_id] = asyncio.ensure_future(self.lines(instance_id, child, hub, subscribed))
        return None

    async def lines(self, instance_id, child, hub, subscribed=None):
        def is_open():
            return not child.closed and self.engine.instances.get(instance_id) is child

        async def live():
            async for event in hub.follow(child, is_open):
                child.lease_until = time.time() + 90  # as /live: a followed Browser stays open
                await self.send({'type': 'live', 'id': instance_id,
                                 'line': event if event is not None else {'heartbeat': True}})

        async def entries():
            # Its views' subscribed lines (browser/notify_wait.py), beside the live lines; the live part's heartbeat
            # serves both.
            async for line in subscribed.follow(child, is_open):
                child.lease_until = time.time() + 90
                await self.send({'type': 'subscribed', 'id': instance_id, 'line': line})
        parts = [asyncio.ensure_future(live()), *([asyncio.ensure_future(entries())] if subscribed is not None else [])]
        try:
            # Either part ends only when the Phema window closed (or failed): the other ends with it.
            done, _ = await asyncio.wait(parts, return_when=asyncio.FIRST_COMPLETED)
            for part in done:
                part.result()
            # The Phema window closed: the page's view asks again, as it does when `/live` ends.
            await self.send({'type': 'ended', 'id': instance_id})
        except asyncio.CancelledError:
            raise
        except Exception:
            self.close(AGAIN, 'The page stopped taking its messages.')
        finally:
            for part in parts:
                part.cancel()
            await asyncio.gather(*parts, return_exceptions=True)
            if self.follows.get(instance_id) is asyncio.current_task():
                self.follows.pop(instance_id, None)

    # --- AI commands (mcp_access.py) -----------------------------------------------------------------------------
    async def take_commands(self):
        """This page's AI commands as its long poll would take them: one at a time, each answered by POST."""
        page = self.hello['page']
        while self.closing is None:
            command = await self.commands.take(self.user, page, self.visible)
            if command is None:
                continue
            try:
                await self.send({'type': 'command', 'command': command})
            except BaseException:
                self.commands.give_back(self.user, page, command)  # a reconnect of this page takes it
                raise

    # --- the socket ----------------------------------------------------------------------------------------------
    async def checks(self):
        """A heartbeat while nothing else is sent, and the window's sign-in checked again as a request would be."""
        checked = time.monotonic()
        while self.closing is None:
            await asyncio.sleep(HEARTBEAT)
            if time.monotonic() - checked >= CHECK_SECONDS:
                checked = time.monotonic()
                try:
                    user = await self.principal(self.request)
                except HTTPException as error:
                    if close_code(error) != AGAIN:
                        self.close(close_code(error), reason(error))
                        return
                    user = self.user  # Plaza can't answer now: keep going, as an open /live would
                if (user or {}).get('id') != self.user['id']:
                    self.close(SIGNED_OUT, 'This window signed out. Sign in again.')
                    return
            await self.send({'type': 'heartbeat'})

    async def receive(self):
        while self.closing is None:
            try:
                text = await self.websocket.receive_text()
            except KeyError:  # a binary message
                self.close(BAD, 'The Terminal takes text messages only.')
                return
            try:
                value = json.loads(text) if len(text) <= MAX_MESSAGE else None
            except ValueError:
                value = None
            kind = value.get('type') if isinstance(value, dict) else None
            if kind == 'follow' and isinstance(value.get('id'), str):
                refused = self.follow(value['id'])
                if refused:
                    await self.send({'type': 'refused', 'id': value['id'][:128], **refused})
            elif kind == 'unfollow' and isinstance(value.get('id'), str):
                task = self.follows.pop(value['id'], None)
                if task is not None:
                    task.cancel()
            elif kind == 'visible' and isinstance(value.get('visible'), bool):
                self.visible = value['visible']
                if self.commands is not None:
                    self.commands.seen(self.user, self.hello['page'], self.visible)
            elif kind == 'ping':
                await self.send({'type': 'pong'})
            else:
                self.close(BAD, 'The Terminal does not know that message.')

    async def run(self):
        await self.send({'type': 'ready', 'heartbeat': HEARTBEAT, 'commands': self.commands is not None})
        parts = [asyncio.ensure_future(self.receive()), asyncio.ensure_future(self.checks())]
        if self.commands is not None:
            parts.append(asyncio.ensure_future(self.take_commands()))
        try:
            while self.closing is None:
                done, _ = await asyncio.wait(parts, timeout=1, return_when=asyncio.FIRST_COMPLETED)
                if done:
                    for part in done:
                        if not part.cancelled() and part.exception() is not None \
                                and not isinstance(part.exception(), (WebSocketDisconnect, asyncio.TimeoutError)):
                            self.close(AGAIN, 'The page socket stopped.')
                    break
        finally:
            for task in [*parts, *self.follows.values()]:
                task.cancel()
            await asyncio.gather(*parts, *self.follows.values(), return_exceptions=True)
            self.follows.clear()
        if self.closing is not None and self.websocket.application_state == WebSocketState.CONNECTED:
            with contextlib.suppress(Exception):
                await self.websocket.close(code=self.closing[0], reason=self.closing[1])


def install(app, *, principal, engine, port, loopback, admitted=lambda user: None):
    """Serve PATH on this Terminal's app (and on each Plaza connection's, which plaza_selection dispatches to)."""

    @app.websocket(PATH)
    async def page_socket(websocket: WebSocket):
        refused = handshake_refusal(websocket, port=port, loopback=loopback)
        window = websocket.query_params.get('terminalWindow') or ''
        if refused is None and not WINDOW.fullmatch(window):
            refused = 'Name the Terminal window this page shows.'
        if refused:
            await websocket.close(code=REFUSED, reason=refused[:120])
            return
        await websocket.accept()
        try:
            hello = hello_of(await asyncio.wait_for(websocket.receive_text(), HELLO_SECONDS), window)
        except (asyncio.TimeoutError, WebSocketDisconnect, KeyError, RuntimeError):
            hello = None
        if hello is None:
            with contextlib.suppress(Exception):
                await websocket.close(code=BAD, reason='Send the page\'s window, browser key and name first.')
            return
        request = as_request(websocket, window, hello['key'])
        try:
            user = await principal(request)
        except HTTPException as error:
            with contextlib.suppress(Exception):
                await websocket.close(code=close_code(error), reason=reason(error))
            return
        if not user or user.get('terminalWindow') != window or user.get('authentication') == 'scoped-call':
            with contextlib.suppress(Exception):
                await websocket.close(code=REFUSED, reason='Only a signed-in Terminal window opens a page socket.')
            return
        # This part's AI commands (mcp_access.py installs them on this app), for the page that runs them: a Retis
        # Window shows a Phema of a window another page holds, and takes no commands.
        pages = getattr(websocket.app.state, 'mcp_pages', None) if hello['commands'] else None
        socket = PageSocket(websocket, user, hello, engine=engine, principal=principal, request=request,
                            admitted=admitted, commands=pages)
        try:
            await socket.run()
        except WebSocketDisconnect:
            pass
    return page_socket
