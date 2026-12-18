"""
Remote use of a host's MCP endpoint: the host's side of Plaza's front door.

An AI app that is not on the person's computer reaches the host through the site's front door, which Plaza runs
(`prompits/core/remote_mcp.py`, never shipped): Plaza is the app's OAuth server, the person allows the app in the host's
own window, and Plaza relays each call to the host over Pipeline. The host dials out to its Pipeline node; nothing new
listens on its computer.

This module is what the host needs for that, and nothing of Plaza's:

- `verify_token` checks an access token Plaza signed (`remote_mcp.issue_token`), with Plaza's keys from the host's own Plaza connection, for one
  of the host's current addresses (`handle`: one for each account signed in to the host). No round trip to Plaza.
- `remote_only(app, check)` wraps the host's MCP app for its Pipeline attachment. It answers only `PATH`; every other
  path is 404, so relayed calls never reach the host's pages or its API. A call passes only when it came through the
  front door (the connection grant's basis is `BASIS`), its bearer token verifies, and the host's own `check` (the app's
  approval, its remote switch, the host's Revoke list) allows it. The host's loopback tokens never pass here, and
  Plaza's tokens never pass on the host's loopback path, since they are told apart by their prefix.

Tokens are short-lived (an hour); Plaza checks the app again at every refresh, and refuses a revoked app's calls at once.
"""

from __future__ import annotations

import json
import re
import time
from typing import Any, Awaitable, Callable, Collection, Mapping, Optional, Union

from prompits.core import service_tickets

TOKEN_SCHEMA = "prompits.remote-mcp-token/1"
TOKEN_FIELDS = ("tokenId", "handle", "resource", "account", "installation", "agent", "app", "client")
ACCESS_PREFIX = "rmcp-at-"
REFRESH_PREFIX = "rmcp-rt-"
ACCESS_SECONDS = 3600
# The connection grant's basis for a call the front door relays: Plaza issues it to no one else.
BASIS = "remote_mcp"
PATH = "/mcp"
HANDLE = re.compile(r"^[A-Za-z0-9_-]{16,64}$")
# Where a request's verified token claims are kept for the host's tools (scope["extensions"]).
EXTENSION = "prompits.remote_mcp"
GRANT_EXTENSION = "prompits.connection_grant"  # connection_grants.EXTENSION, without importing the relay's parts

Check = Callable[[dict], Union[Optional[str], Awaitable[Optional[str]]]]


def is_remote_token(value: Any) -> bool:
    """Whether a bearer token is one Plaza's front door issued (never one of the host's own loopback tokens)."""
    return isinstance(value, str) and value.startswith(ACCESS_PREFIX)


def peek_token(token: Any) -> dict:
    """A token's claims without checking them, or {} when it isn't one."""
    if not is_remote_token(token):
        return {}
    try:
        return service_tickets.peek(service_tickets.decode(token[len(ACCESS_PREFIX):]))
    except (PermissionError, ValueError):
        return {}


def verify_token(token: Any, *, keys: Mapping[str, bytes], handle: str, clock=time.time) -> dict:
    """The claims of a current token Plaza signed for `handle`; raises PermissionError otherwise.

    `keys` are Plaza's Ed25519 keys by key id, as the host's Plaza connection gives them (its Pipeline offer)."""
    if not is_remote_token(token):
        raise PermissionError("A remote access token is required.")
    claims = service_tickets.verify(service_tickets.decode(token[len(ACCESS_PREFIX):]), schema=TOKEN_SCHEMA,
                                    fields=TOKEN_FIELDS, keys=keys, max_seconds=ACCESS_SECONDS, clock=clock)
    if not handle or claims.get("handle") != handle:
        raise PermissionError("The token is for another address.")
    for name in TOKEN_FIELDS:
        if not isinstance(claims.get(name), str) or not claims[name] or len(claims[name]) > 400:
            raise PermissionError("The token is malformed.")
    if not str(claims["resource"]).rstrip("/").endswith("/mcp/t/" + handle):
        raise PermissionError("The token is for another address.")
    return claims


def relayed_grant(scope: Mapping[str, Any]) -> Optional[dict]:
    """The connection grant of a call the front door relayed, or None for any other call."""
    claims = (scope.get("extensions") or {}).get(GRANT_EXTENSION)
    if isinstance(claims, dict) and claims.get("basis") == BASIS:
        return claims
    return None


def _bearer(scope: Mapping[str, Any]) -> str:
    for key, value in scope.get("headers") or ():
        if key.lower() == b"authorization":
            text = value.decode("latin-1")
            return text[7:].strip() if text[:7].lower() == "bearer " else ""
    return ""


async def _answer(send, status: int, value: dict, extra=()):
    body = json.dumps(value).encode()
    await send({"type": "http.response.start", "status": status,
                "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode()),
                            (b"cache-control", b"no-store"), *extra]})
    await send({"type": "http.response.body", "body": body})


def remote_only(app, *, keys: Callable[[], Mapping[str, bytes]], handles: Callable[[], Collection[str]],
                check: Check, path: str = PATH, clock=time.time):
    """The host's MCP `app` as its Pipeline attachment serves it: `path` only, front-door calls only, Plaza's tokens only.

    `keys` returns Plaza's current keys, `handles` the host's current addresses (one for each account signed in to it
    whose remote use is on; none while it is off), and `check(claims)` returns None to let the call run, or the reason
    it is refused (the app isn't allowed, its remote switch is off, the host revoked it). The verified claims are in
    `scope["extensions"][EXTENSION]` for the tools.
    """
    async def guarded(scope, receive, send):
        if scope["type"] == "lifespan":
            return await app(scope, receive, send)
        if scope["type"] != "http":
            if scope["type"] == "websocket":
                await send({"type": "websocket.close", "code": 1008})
            return
        if scope.get("path") not in (path, path + "/"):
            return await _answer(send, 404, {"detail": "Not found."})
        if relayed_grant(scope) is None:
            return await _answer(send, 403, {"detail": "Only calls through the front door reach this address."})
        token = _bearer(scope)
        named = str(peek_token(token).get("handle") or "")
        current = named if named and named in (handles() or ()) else ""
        challenge = [(b"www-authenticate", b'Bearer error="invalid_token"')]
        try:
            claims = verify_token(token, keys=keys() or {}, handle=current, clock=clock)
        except PermissionError as exc:
            return await _answer(send, 401, {"detail": str(exc) or "Sign in again."}, challenge)
        grant = relayed_grant(scope) or {}
        user = grant.get("user") if isinstance(grant.get("user"), dict) else {}
        if str(user.get("id") or "") != claims["account"]:
            return await _answer(send, 401, {"detail": "The token is for another account."}, challenge)
        reason = check(claims)
        if hasattr(reason, "__await__"):
            reason = await reason
        if reason:
            return await _answer(send, 403, {"detail": str(reason)})
        extensions = {**(scope.get("extensions") or {}), EXTENSION: dict(claims)}
        await app({**scope, "path": path, "extensions": extensions}, receive, send)

    return guarded
