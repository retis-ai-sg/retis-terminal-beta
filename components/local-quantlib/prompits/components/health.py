"""The one request every component answers about itself, and the manager's probe for it.

A component serves `GET <health_path>` (default `/health`) on 127.0.0.1 at its port and answers with
`health_payload(...)`::

    {"schema": "prompits.component-health/1", "up": true, "ready": false, "version": "1.2.0",
     "reason": "downloading data", "needs": ["data"]}

`needs` lists what the user still has to provide before the component is ready, using short codes the
manager understands: `data` (a download the component offers) and `server` (another program the component works
through, which the user runs on this computer and which isn't running or answering; `reason` names it). Other codes
are shown as reasons. A component that needs something is not unhealthy: the manager says what it needs.

`reasons` (optional) gives the reason in other languages, `{language: text}` (such as `{"zh-Hant": "..."}`), the way a
parts list names a component: the manager shows the one in the viewer's language, else `reason`.

`details` (optional, an object of at most 32 KB) is what the component tells its settings form now:
`{"groups": {group id: {"state", "count"}}, "items": {field id: {value: {"state", "count"}}},
"suggestions": {field id: [values]}}`, such as which model servers it found (prompits.components.settings).

A row a component lists on its settings form (a `listed` records field's `records`) may name one thing the owner can
have it fix (`fix`: {"id", "key", "text", "texts", "action", "actions", "asked"}: `key` names the row to the component,
`asked` when it was last asked, 0 if never). The form asks the owner whether to fix the rows never asked now, and the
manager asks the component with `POST <health_path>/fix` and a JSON body {"field", "fix", "rows": [keys], "language"}
(`ask_fix`), which a component that serves `fix` answers with {"said": [lines]} (Alvin, 2026-12-19: "it should popup a
dialog to ask user if want to solve now, not just display it").

Its answer may name what the owner has here (a consultant's sessions and forums, the models found), so a web page may
not read it: every request to this port, a read too, is refused with 403 when it carries an `Origin` header or any
`Host` but `127.0.0.1:<port>` (a name that resolves here, DNS rebinding), as on a local resource's own port. `probe`
and `ask_fix` send that `Host` and no `Origin`.
"""
from __future__ import annotations

import asyncio
import json
import re
import socket
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Callable, Iterable

SCHEMA = "prompits.component-health/1"


# A component's details for its settings form (its choices' names, its tabs' rows), counted as JSON with every
# non-ASCII character escaped. 32 KB was too little for a coding consultant listing 24 Codex chats and its Inbox
# rows in two languages (Alvin, 2026-12-20: "Fix it and raise the 32k limit"). Every status row carries them.
MAX_DETAILS = 128 * 1024
MAX_BODY = MAX_DETAILS + 64 * 1024  # a health answer is read whole when its details fit, never cut mid-JSON
REFRESH_SECONDS = 20.0  # how long a component may take to read again what its settings form lists
FIX_SECONDS = 20.0  # how long a component may take to fix what the owner asked of its settings form
MAX_FIX_BODY = 16 * 1024
MAX_REASONS = 8
MAX_REASON = 600
LANGUAGE = re.compile(r"[a-z]{2,3}(-[A-Za-z0-9]{2,8})?")


def _reasons(value) -> dict:
    """The reason in other languages, when it is a small {language: text} object; anything else is left out."""
    if not isinstance(value, dict):
        return {}
    return {key: text[:MAX_REASON] for key, text in list(value.items())[:MAX_REASONS]
            if isinstance(key, str) and LANGUAGE.fullmatch(key) and isinstance(text, str) and text}


def health_payload(*, ready: bool, version: str, up: bool = True, reason: str = "",
                   needs: Iterable[str] = (), details: dict | None = None, reasons: dict | None = None) -> dict:
    payload = {"schema": SCHEMA, "up": bool(up), "ready": bool(ready), "version": str(version),
               "reason": str(reason), "needs": [str(item) for item in needs]}
    if _reasons(reasons):
        payload["reasons"] = _reasons(reasons)
    if details:
        payload["details"] = details
    return payload


def _details(value) -> dict:
    """A component's details for its settings form, when they are an object of a bounded size; else none."""
    if not isinstance(value, dict):
        return {}
    try:
        return value if len(json.dumps(value)) <= MAX_DETAILS else {}
    except (TypeError, ValueError):
        return {}


@dataclass(frozen=True)
class HealthReport:
    reachable: bool
    up: bool = False
    ready: bool = False
    version: str = ""
    reason: str = ""
    needs: tuple[str, ...] = field(default_factory=tuple)
    details: dict = field(default_factory=dict, compare=False)
    reasons: dict = field(default_factory=dict, compare=False)

    def as_dict(self) -> dict:
        return {"reachable": self.reachable, "up": self.up, "ready": self.ready, "version": self.version,
                "reason": self.reason, "needs": list(self.needs), **({"reasons": self.reasons} if self.reasons else {}),
                **({"details": self.details} if self.details else {})}

    def reason_in(self, language: str) -> str:
        """The reason in `language` when the component gave it, else as given."""
        return self.reasons.get(language) or self.reason


def port_open(port: int, *, host: str = "127.0.0.1", timeout: float = 0.5) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


_LOCAL = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def probe(port: int, path: str = "/health", *, timeout: float = 2.0, refresh: bool = False) -> HealthReport:
    """Ask the component on 127.0.0.1:`port` how it is. A closed port or a bad answer is a report, not an error.
    `refresh` asks it to read again now what its settings form lists (`?refresh=1`), such as a forum's channels just
    added, which may take it a while."""
    if not port_open(port, timeout=min(timeout, 0.5)):
        return HealthReport(reachable=False, reason="port closed")
    if refresh:
        path, timeout = path + "?refresh=1", max(timeout, REFRESH_SECONDS)
    try:
        with _LOCAL.open(f"http://127.0.0.1:{port}{path}", timeout=timeout) as response:
            body = json.loads(response.read(MAX_BODY).decode("utf-8"))
    except Exception as error:  # an unanswered or malformed check is reported, never raised
        return HealthReport(reachable=True, reason=f"health check failed: {type(error).__name__}")
    if not isinstance(body, dict) or body.get("schema") != SCHEMA:
        return HealthReport(reachable=True, reason="health check answered in an unknown format")
    needs = body.get("needs") if isinstance(body.get("needs"), list) else []
    return HealthReport(reachable=True, up=bool(body.get("up")), ready=bool(body.get("ready")),
                        version=str(body.get("version") or ""), reason=str(body.get("reason") or ""),
                        needs=tuple(str(item) for item in needs), details=_details(body.get("details")),
                        reasons=_reasons(body.get("reasons")))


class FixError(Exception):
    """A component that couldn't be asked to fix something, or refused it."""


def ask_fix(port: int, path: str, body: dict, *, timeout: float = FIX_SECONDS) -> dict:
    """Ask the component on 127.0.0.1:`port` to fix what the owner chose on its settings form (`POST <path>/fix`):
    `body` is {"field", "fix", "rows", "language"}. Answers its {"said": [lines]}; raises FixError when it can't be
    asked or refuses."""
    if not port_open(port, timeout=0.5):
        raise FixError("It isn't running.")
    data = json.dumps(body).encode("utf-8")
    if len(data) > MAX_FIX_BODY:
        raise FixError("Too many rows at once.")
    request = urllib.request.Request(f"http://127.0.0.1:{port}{path}/fix", data=data, method="POST",
                                     headers={"Content-Type": "application/json"})
    try:
        with _LOCAL.open(request, timeout=timeout) as response:
            answer = json.loads(response.read(MAX_BODY).decode("utf-8"))
    except urllib.error.HTTPError as error:
        try:
            said = json.loads(error.read(4096).decode("utf-8")).get("error")
        except Exception:  # noqa: BLE001 - an answer that says nothing is refused as it is
            said = None
        raise FixError(str(said) if isinstance(said, str) and said else "It can't fix that.") from error
    except Exception as error:  # noqa: BLE001 - one that doesn't answer in time is said as such
        raise FixError(f"It didn't answer: {type(error).__name__}") from error
    said = answer.get("said") if isinstance(answer, dict) else None
    return {"said": [str(line)[:600] for line in (said if isinstance(said, list) else [])][:50]}


async def serve_health(port: int, report: Callable[[], dict], *, path: str = "/health", host: str = "127.0.0.1",
                       fix: Callable[[dict], dict] | None = None):
    """Answer `GET <path>` on 127.0.0.1:`port` with `report()` (a `health_payload`); return the asyncio server.

    It reads one request line and its headers, runs `report` off the event loop, answers and closes.
    `<path>?refresh=1` calls `report(refresh=True)` when `report` takes it: the manager asks the component to read again
    now what its settings form lists. With `fix`, `POST <path>/fix` and a JSON body calls `fix(body)` off the event loop
    and answers what it returns (a ValueError's text is a refusal): the owner asked to fix a row of its settings form.
    Anything else gets 404. It listens on loopback only, for the manager on this computer, and keeps the browser guards
    on every request, reads too: no `Origin`, `Host: 127.0.0.1:<port>`; `fix` also takes only a JSON body.
    """
    import inspect
    try:
        takes_refresh = "refresh" in inspect.signature(report).parameters
    except (TypeError, ValueError):
        takes_refresh = False

    def answered(status: str, body: bytes) -> bytes:
        return (f"HTTP/1.1 {status}\r\nContent-Type: application/json\r\nContent-Length: {len(body)}\r\n"
                f"Cache-Control: no-store\r\nConnection: close\r\n\r\n").encode() + body

    refused = answered("403 Forbidden", b'{"error": "Only programs on this computer are accepted."}')

    async def fixed(reader: asyncio.StreamReader, headers: dict) -> bytes:
        if headers.get("content-type", "").split(";")[0].strip().lower() != "application/json":
            return refused
        try:
            length = int(headers.get("content-length", ""))
        except ValueError:
            return answered("411 Length Required", b"{}")
        if not 0 < length <= MAX_FIX_BODY:
            return answered("413 Payload Too Large", b"{}")
        try:
            body = json.loads((await asyncio.wait_for(reader.readexactly(length), 5)).decode("utf-8"))
        except (ValueError, UnicodeDecodeError, asyncio.IncompleteReadError):
            return answered("400 Bad Request", b"{}")
        if not isinstance(body, dict):
            return answered("400 Bad Request", b"{}")
        try:
            return answered("200 OK", json.dumps(await asyncio.to_thread(fix, body)).encode())
        except ValueError as error:  # what it refuses, said as it said it
            return answered("400 Bad Request", json.dumps({"error": str(error)[:600]}).encode())
        except Exception as error:  # noqa: BLE001 - a fix that failed is said, never left unanswered
            return answered("500 Internal Server Error", json.dumps({"error": type(error).__name__}).encode())

    async def handle(reader: asyncio.StreamReader, writer: asyncio.StreamWriter):
        try:
            line = await asyncio.wait_for(reader.readline(), 5)
            headers: dict = {}
            for _ in range(100):
                header = await asyncio.wait_for(reader.readline(), 5)
                if header in (b"\r\n", b"\n", b""):
                    break
                name, _, value = header.decode("latin-1").partition(":")
                headers[name.strip().lower()] = value.strip()
            parts = line.decode("latin-1").split()
            target = parts[1] if len(parts) >= 2 else ""
            if "origin" in headers or headers.get("host") != f"127.0.0.1:{port}":
                reply = refused  # a web page, or a name that resolves here: before the report or a fix runs
            elif len(parts) >= 2 and parts[0] == "GET" and target in (path, path + "?refresh=1"):
                again = target != path and takes_refresh
                try:
                    answer = await (asyncio.to_thread(report, refresh=True) if again else asyncio.to_thread(report))
                    reply = answered("200 OK", json.dumps(answer).encode())
                except Exception as error:  # a failing report is itself the health answer
                    reply = answered("200 OK", json.dumps(health_payload(ready=False, version="", up=False, reason=type(error).__name__)).encode())
            elif fix is not None and len(parts) >= 2 and parts[0] == "POST" and target == path + "/fix":
                reply = await fixed(reader, headers)
            else:
                reply = answered("404 Not Found", b"{}")
            writer.write(reply)
            await writer.drain()
        except (asyncio.TimeoutError, ConnectionError):
            pass
        finally:
            writer.close()

    return await asyncio.start_server(handle, host, port)
