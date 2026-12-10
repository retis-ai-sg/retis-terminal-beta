"""The one place that builds TLS for links between our own parts.

Every link between our own parts (a Terminal or MAS Manager to Plaza, to an agent, to a paired computer,
through Pipeline) takes its TLS context from here. This copy makes each one at the `classical` level:
X25519 key exchange only. `LEVELS` are the level names of the protocol: a site's answer may set a floor
above classical (`Link.from_answer`), and a link held to it is refused ("this computer needs a newer
app"). The link of the work in hand is the window's in a Terminal (`window_link`, set for each request
by the Terminal's window sign-in) and the process's elsewhere (`set_process_link`).

Vendor and LLM-provider links never come here: they keep their library's default, and the inventory check
wants them marked `# tls: third-party (<who>)`.

Each request through the helper says which level its client used (`X-Prompits-Link`), and a service with a
floor above classical refuses the others with 426 (`LinkFloor`).

`client_context()` also keeps the certificate trust it had before: the public roots (certifi) plus the authorities
SSL_CERT_FILE and SSL_CERT_DIR name, so a client made with `trust_env=False` trusts a public site and a local
development site at once, and still ignores proxies.

Design and limits: docs/spec/signing.md, "O1 and 4d: one TLS helper and each link's level".
"""
from __future__ import annotations

import contextvars
import functools
import logging
import os
import ssl
from dataclasses import dataclass
from typing import Optional

LOG = logging.getLogger(__name__)

NONE = 'none'
CLASSICAL = 'classical'
HYBRID = 'hybrid'
LEVELS = (NONE, CLASSICAL, HYBRID)  # weakest first: a service's level, a user's choice or a floor
TLS_LEVELS = (CLASSICAL, HYBRID)  # the levels a TLS context can be made at
HEADER = 'X-Prompits-Link'
FLOOR_HEADER = 'X-Prompits-Link-Floor'
NEWER_APP = "This computer can't make the connection this service needs; it needs a newer app."
NEEDS_HYBRID = 'This service takes only connections above the classical level.'
CANT_SERVE = "This computer can't serve the connections this service needs; it needs a newer app."


def hybrid_capable() -> bool:
    """Always False: this copy makes classical links only."""
    return False


class LinkUnavailable(PermissionError):
    """A link's floor asks for a level this computer can't make."""


def level_id(value) -> str:
    if value not in LEVELS:
        raise ValueError(f'unknown link level {value!r}')
    return value


def tls_level_id(value) -> str:
    """A level a TLS context can be made at; `none` has no TLS."""
    if level_id(value) not in TLS_LEVELS:
        raise ValueError("the 'none' level has no TLS context")
    return value


def stricter(*values) -> str:
    """The strictest of the levels given (None is passed over; nothing given is classical)."""
    return max((level_id(v) for v in values if v is not None), key=LEVELS.index, default=CLASSICAL)


def service_levels(enterprise: bool) -> tuple:
    """The levels a screen may offer for a service's level or a user's choice: classical only."""
    return (CLASSICAL,)


def service_level(service: Optional[str] = None, *, site: Optional[str] = None, user: Optional[str] = None,
                  enterprise: bool = False) -> str:
    """The level a service runs at for one caller: classical, once the levels given are known ones."""
    for value in (service, site, user):
        if value is not None:
            level_id(value)
    return CLASSICAL


@dataclass(frozen=True)
class Link:
    """A link's choice: the floor that applies to it. `enterprise` is a field of the protocol and always
    False here."""
    enterprise: bool = False
    floor: str = CLASSICAL

    def __post_init__(self):
        level_id(self.floor)
        object.__setattr__(self, 'enterprise', False)  # whatever a Plaza answer or a grant says

    def level(self, floor: Optional[str] = None) -> str:
        """The TLS level a link gets: classical. Raises LinkUnavailable when a floor (this link's, or the
        one given) asks for more. A floor of `none` asks for nothing more than classical."""
        if stricter(self.floor, floor) == HYBRID:
            raise LinkUnavailable(NEWER_APP)
        return CLASSICAL

    @classmethod
    def from_answer(cls, answer) -> 'Link':
        """What Plaza's account answer (`/api/ui_auth/me`) says: its `linkFloor`."""
        answer = answer if isinstance(answer, dict) else {}
        floor = answer.get('linkFloor')
        return cls(floor=floor if floor in LEVELS else CLASSICAL)

    def to_json(self) -> dict:
        return {'enterprise': self.enterprise, 'linkFloor': self.floor}


OPEN = Link()
_process = OPEN
_window: contextvars.ContextVar[Optional[Link]] = contextvars.ContextVar('prompits_tls_window_link', default=None)


def set_process_link(link: Link) -> None:
    """This process's link, for links no window started (the MAS Manager's, from Plaza's answer)."""
    global _process
    _process = link if isinstance(link, Link) else OPEN


def process_link() -> Link:
    return _process


def window_link(link: Optional[Link]):
    """Make `link` the link of the work that follows in this task (the Terminal sets it for each window's
    request). Returns the token to give `reset_window_link`."""
    return _window.set(link)


def reset_window_link(token) -> None:
    _window.reset(token)


def current_link() -> Link:
    """The link of the work in hand: the window's when a window started it, else the process's."""
    return _window.get() or _process


def current_level(floor: Optional[str] = None) -> str:
    return current_link().level(floor)


# -- contexts ---------------------------------------------------------------------------------------------------------

def _restrict(context: ssl.SSLContext, level: str) -> ssl.SSLContext:
    if tls_level_id(level) == CLASSICAL:
        context.set_ecdh_curve('X25519')
    else:
        raise LinkUnavailable(NEWER_APP)
    return context


def client_context(level: Optional[str] = None) -> ssl.SSLContext:
    """A client context for a link to our own parts at `level` (the current edition's when None), trusting the public
    roots plus the authorities SSL_CERT_FILE and SSL_CERT_DIR name. One context per level and pair of settings."""
    level = current_level() if level is None else tls_level_id(level)
    return _context(level, os.environ.get('SSL_CERT_FILE') or '', os.environ.get('SSL_CERT_DIR') or '')


@functools.lru_cache(maxsize=16)
def _context(level: str, cafile: str, capath: str) -> ssl.SSLContext:
    try:
        import certifi
        context = ssl.create_default_context(cafile=certifi.where())
    except ImportError:  # a Python without certifi: the system's roots
        context = ssl.create_default_context()
    # A setting that names nothing is passed over, as OpenSSL does, so a stale variable can't stop every call.
    if cafile and not os.path.isfile(cafile):
        LOG.warning('SSL_CERT_FILE names no file; only the public certificate authorities are trusted.')
        cafile = ''
    if capath and not os.path.isdir(capath):
        LOG.warning('SSL_CERT_DIR names no folder; only the public certificate authorities are trusted.')
        capath = ''
    if cafile or capath:
        context.load_verify_locations(cafile=cafile or None, capath=capath or None)
    return _restrict(context, level)


def system_context(level: Optional[str] = None) -> ssl.SSLContext:
    """A client context on the system's own roots (or SSL_CERT_FILE / SSL_CERT_DIR, as OpenSSL reads them)."""
    return _restrict(ssl.create_default_context(), current_level() if level is None else level_id(level))


def probe_context(level: Optional[str] = None) -> ssl.SSLContext:
    """A context that checks nothing, to read a peer's certificate before pinning it. Nothing secret crosses it."""
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE
    return _restrict(context, current_level() if level is None else level_id(level))


def pinned_context(certificate_der: bytes, level: Optional[str] = None, *,
                   minimum=ssl.TLSVersion.TLSv1_2) -> ssl.SSLContext:
    """A context that trusts exactly one certificate (a paired computer's, a LAN endpoint's), by its literal address."""
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.check_hostname = False  # a literal address, authenticated by the exact approved leaf
    context.verify_mode = ssl.CERT_REQUIRED
    context.load_verify_locations(cadata=ssl.DER_cert_to_PEM_cert(certificate_der))
    context.verify_flags |= ssl.VERIFY_X509_PARTIAL_CHAIN
    context.minimum_version = minimum
    return _restrict(context, current_level() if level is None else level_id(level))


def unverified_context(level: Optional[str] = None, *, alpn=None, minimum=ssl.TLSVersion.TLSv1_3) -> ssl.SSLContext:
    """A context that trusts no authority, for a handshake whose caller checks the peer's exact key itself (Pipeline's
    inner TLS, `pipeline_tls.connect_pinned`)."""
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE
    context.minimum_version = minimum
    if alpn:
        context.set_alpn_protocols(list(alpn))
    return _restrict(context, current_level() if level is None else level_id(level))


def server_context(certfile: str, keyfile: str, *, alpn=None, minimum=ssl.TLSVersion.TLSv1_2) -> ssl.SSLContext:
    """A server context. Servers keep the library's default groups and agree to what a client offers."""
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = minimum
    if alpn:
        context.set_alpn_protocols(list(alpn))
    context.load_cert_chain(certfile, keyfile)
    return context


# -- device keys -----------------------------------------------------------------------------------------------

def psk_capable() -> bool:
    """Always False: this copy pairs devices the old way, with no device key."""
    return False


def psk_client_context(identity: str, key: bytes, level: Optional[str] = None, *, alpn=None) -> ssl.SSLContext:
    """A client context on a device key: this copy makes none."""
    raise LinkUnavailable(NEWER_APP)


def psk_server_context(certfile: str, keyfile: str, lookup, *, alpn=None,
                       minimum=ssl.TLSVersion.TLSv1_2) -> ssl.SSLContext:
    """A server context that takes device keys: this copy makes none."""
    raise LinkUnavailable(CANT_SERVE)


# -- httpx ------------------------------------------------------------------------------------------------------------

class LinkTransport:
    """An httpx transport for links to our own parts: each request goes out at the level of the work that sends it
    (its window's in a Terminal), through one pool per level, and says that level in `X-Prompits-Link`.

    `pin` (DER) trusts exactly that certificate instead of the public roots. `trust_env` routes through the proxies
    the environment names, as httpx does for a client with no transport of its own; the TLS to our part inside the
    proxy's tunnel still has the level. Other keyword arguments go to each level's `httpx.AsyncHTTPTransport`."""

    def __init__(self, *, pin: Optional[bytes] = None, level: Optional[str] = None, trust_env: bool = False,
                 **options):
        import httpx
        self._httpx = httpx
        self._pin, self._fixed, self._options = pin, (tls_level_id(level) if level else None), options
        options.pop('verify', None)
        self._proxies = _environment_proxies() if trust_env else {}
        self._pools: dict = {}

    def level(self) -> str:
        return self._fixed or current_level()

    def _pool(self, level: str, proxy: Optional[str] = None):
        pool = self._pools.get((level, proxy))
        if pool is None:
            verify = pinned_context(self._pin, level) if self._pin else client_context(level)
            options = dict(self._options, proxy=proxy) if proxy else self._options
            pool = self._pools[(level, proxy)] = self._httpx.AsyncHTTPTransport(verify=verify, **options)
        return pool

    def _proxy(self, url) -> Optional[str]:
        if not self._proxies:
            return None
        import urllib.request
        if self._proxies.get('no') and urllib.request.proxy_bypass_environment(url.host, self._proxies):
            return None
        proxy = self._proxies.get(url.scheme) or self._proxies.get('all')
        return (proxy if '://' in proxy else 'http://' + proxy) if proxy else None

    async def handle_async_request(self, request):
        proxy = self._proxy(request.url)
        if request.url.scheme != 'https':  # plain HTTP (a component on this computer): no handshake, no level
            return await self._pool(CLASSICAL, proxy).handle_async_request(request)
        try:
            level = self.level()
        except LinkUnavailable as error:
            raise self._httpx.ConnectError(str(error), request=request) from error
        request.headers[HEADER] = level
        return await self._pool(level, proxy).handle_async_request(request)

    async def aclose(self) -> None:
        pools, self._pools = list(self._pools.values()), {}
        for pool in pools:
            await pool.aclose()

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        await self.aclose()


def async_client(*, pin: Optional[bytes] = None, level: Optional[str] = None, transport_options=None, **options):
    """An `httpx.AsyncClient` on a `LinkTransport`, which ignores proxies (`trust_env=False`) unless told otherwise."""
    import httpx
    options.setdefault('trust_env', False)
    options.pop('verify', None)
    transport = LinkTransport(pin=pin, level=level, trust_env=options['trust_env'], **(transport_options or {}))
    return httpx.AsyncClient(transport=transport, **options)


def _environment_proxies() -> dict:
    """The proxies the environment names ({scheme or 'all' or 'no': value}), read as httpx reads them."""
    import urllib.request
    return {key: value for key, value in urllib.request.getproxies().items() if value}


def link_headers(level: Optional[str] = None) -> dict:
    """The header that says a link's level, for a client that takes `verify=client_context()` itself."""
    return {HEADER: current_level() if level is None else tls_level_id(level)}


def sync_client(level: Optional[str] = None, **options):
    """An `httpx.Client` for one link to our own parts, at `level` (the current edition's when None)."""
    import httpx
    level = current_level() if level is None else tls_level_id(level)
    options.setdefault('trust_env', False)
    headers = dict(options.pop('headers', None) or {})
    headers[HEADER] = level
    return httpx.Client(verify=client_context(level), headers=headers, **options)


def requests_session(level: Optional[str] = None):
    """A `requests.Session` whose HTTPS links to our own parts use `client_context(level)`."""
    import requests
    from requests.adapters import HTTPAdapter
    level = current_level() if level is None else tls_level_id(level)
    context = client_context(level)

    class _Adapter(HTTPAdapter):
        def init_poolmanager(self, *args, **kwargs):
            kwargs['ssl_context'] = context
            return super().init_poolmanager(*args, **kwargs)

        def proxy_manager_for(self, *args, **kwargs):
            kwargs['ssl_context'] = context
            return super().proxy_manager_for(*args, **kwargs)

    session = requests.Session()
    session.mount('https://', _Adapter())
    session.headers[HEADER] = level
    return session


# -- servers ----------------------------------------------------------------------------------------------------------

def refusal(headers, floor: Optional[str], *, terminates_tls: bool = False, over_tls: bool = True,
            browser: bool = False) -> Optional[str]:
    """Why a request must be refused under `floor`, or None. `headers` is any mapping with case-insensitive `get`.

    `terminates_tls`: this process makes the handshake itself, so it can't serve a floor above classical.
    `over_tls`: the request came over TLS (here, or at the web server in front); plain HTTP on this computer carries
    no link to hold to a floor. `browser`: a browser sent it, whose TLS is the browser's own; the app check is for
    our apps, which say their level in `X-Prompits-Link`."""
    if stricter(floor) != HYBRID or not over_tls:
        return None
    if terminates_tls and not hybrid_capable():
        return CANT_SERVE
    if browser:
        return None
    said = headers.get(HEADER) if headers is not None else None
    return None if said == HYBRID else NEEDS_HYBRID


class LinkFloor:
    """ASGI middleware: refuse requests below the service's floor (a callable, read for each request) with 426 and
    `X-Prompits-Link-Floor`, before the service sees them. WebSocket traffic is checked as HTTP requests are.

    Only requests that came over TLS are held to the floor: `https`/`wss` here, or `X-Forwarded-Proto: https` from the
    web server in front (Caddy sets it and replaces a client's own). A browser's request (`Sec-Fetch-Mode`) passes the
    app check, since the browser makes its own handshake, but not a server here that can't meet the floor."""

    def __init__(self, app, *, floor, terminates_tls: bool = False):
        self.app, self.floor, self.terminates_tls = app, floor, terminates_tls

    async def __call__(self, scope, receive, send):
        if scope.get('type') not in ('http', 'websocket'):
            return await self.app(scope, receive, send)
        floor = self.floor() if callable(self.floor) else self.floor
        if stricter(floor) != HYBRID:
            return await self.app(scope, receive, send)
        headers = _Lower({k.decode('latin-1').lower(): v.decode('latin-1') for k, v in scope.get('headers') or ()})
        forwarded = (headers.get('x-forwarded-proto') or '').split(',')[0].strip().lower()
        over_tls = scope.get('scheme') in ('https', 'wss') or forwarded in ('https', 'wss')
        reason = refusal(headers, floor, terminates_tls=self.terminates_tls, over_tls=over_tls,
                         browser=headers.get('sec-fetch-mode') is not None)
        if reason is None:
            return await self.app(scope, receive, send)
        if scope['type'] == 'websocket':
            return await send({'type': 'websocket.close', 'code': 1008, 'reason': reason[:120]})
        import json
        body = json.dumps({'detail': reason}).encode()
        await send({'type': 'http.response.start', 'status': 426 if reason == NEEDS_HYBRID else 503,
                    'headers': [(b'content-type', b'application/json'), (b'content-length', str(len(body)).encode()),
                                (FLOOR_HEADER.lower().encode(), HYBRID.encode()), (b'cache-control', b'no-store')]})
        await send({'type': 'http.response.body', 'body': body})


class _Lower(dict):
    def get(self, key, default=None):
        return super().get(key.lower(), default)
