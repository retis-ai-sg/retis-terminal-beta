"""An installation's own session at a site: the signed-in account approves this computer, then the site trusts it.

A program on someone's computer that registers agents with a site's Plaza from outside (a test harness, a computer's
local services manager) proves itself the same way a Terminal does:

1. **Sign-in.** A device sign-in for the account (`/api/client-auth/device`): the person opens the approval link in a
   browser on this computer, signed in to the site, and approves. The site sends that browser back to a one-page
   listener on this computer's loopback (`ReturnPage`, an RFC 8252 loopback return) with a one-time ticket only this
   process hears.
2. **Agent trust.** The installation's identity asks for the site's trust (`/api/agent-trust/begin`), submitted with
   the sign-in. A site that approves automatically does it at once; otherwise its owner approves it on the site.
3. **Claim.** With the proof kept from step 2, the installation claims a short session (`/api/agent-trust/claim`) and
   renews it before it ends. Agents register through the site's gateway with that session as their bearer.

The proof is kept in `state_file` (mode 600); the sign-in is kept beside it while it lasts. `forget` disconnects the
identity at the site and deletes both. While a step waits for a person, `waiting` says which and where to approve, and
`on_waiting` is told (a program's page shows the link; a script prints it).
"""
from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import logging
import os
import secrets
import time
from pathlib import Path
from typing import Callable, Optional
from urllib.parse import parse_qsl, urlsplit

LOG = logging.getLogger(__name__)
SIGNIN_POLL_SECONDS = 5
TRUST_POLL_SECONDS = 10
RENEW_BEFORE_SECONDS = 90


def challenge(verifier: str) -> str:
    return base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")


def _log_waiting(step: str, url: str) -> None:
    LOG.warning("Waiting for approval (%s): %s", step, url)


class ReturnPage:
    """A one-page listener on this computer's loopback: where the site sends an approval back with its one-time ticket.

    A site that trusts only agents receiving their request back (RFC 8252 loopback return) sends the browser that
    approved here, with `state` and `ticket` in the query; only this process hears it."""

    def __init__(self, title: str = "Approved"):
        self.tickets: dict = {}
        self.server = None
        self.port = 0
        self.title = title

    async def start(self):
        if self.server is None:
            self.server = await asyncio.start_server(self._handle, "127.0.0.1", 0)
            self.port = self.server.sockets[0].getsockname()[1]
        return self

    async def close(self):
        server, self.server = self.server, None
        if server is not None:
            server.close()
            try:
                await asyncio.wait_for(server.wait_closed(), 2)
            except asyncio.TimeoutError:
                pass

    async def _handle(self, reader, writer):
        try:
            request = (await asyncio.wait_for(reader.readline(), 10)).decode("latin-1").split(" ")
            while (await asyncio.wait_for(reader.readline(), 10)) not in (b"\r\n", b"\n", b""):
                pass
            query = dict(parse_qsl(urlsplit(request[1] if len(request) > 1 else "/").query))
            if query.get("state") and query.get("ticket") and len(self.tickets) < 64:
                self.tickets[query["state"]] = query["ticket"]
            title = self.title.replace("&", "&amp;").replace("<", "&lt;")
            body = (f"<!doctype html><meta charset=utf-8><title>{title}</title>"
                    "<p>Approved. You can close this tab.</p>").encode()
            writer.write(b"HTTP/1.1 200 OK\r\nContent-Type: text/html; charset=utf-8\r\nContent-Length: "
                         + str(len(body)).encode() + b"\r\nCache-Control: no-store\r\nConnection: close\r\n\r\n" + body)
            await writer.drain()
        except (asyncio.TimeoutError, ConnectionError, UnicodeError):
            pass
        finally:
            writer.close()

    def url(self, path: str, state: str) -> str:
        return f"http://127.0.0.1:{self.port}{path}?state={state}"


class SiteAccess:
    """The installation's session at a site: device sign-in, agent trust, then the claimed installation session."""

    def __init__(self, site: str, identity: str, name: str, *, state_dir: Path, state_file: Optional[Path] = None,
                 on_waiting: Optional[Callable[[str, str], None]] = None, title: str = "Approved"):
        self.site = site.rstrip("/")
        self.plaza = self.site + "/_network/plaza"
        self.identity, self.name = identity, name
        host = urlsplit(self.site).hostname
        state_dir = Path(state_dir)
        # One proof per agent identity: each identity has its own trust request and claimed session.
        self.state_file = state_file or state_dir / f"{host}-{identity}.json"
        # This computer's sign-in, kept while it lasts so every role started here asks for it once.
        self.signin_file = state_dir / f"{host}-signin.json"
        self.session: dict = {}
        self.returns = ReturnPage(title)
        self.on_waiting = on_waiting or _log_waiting
        self.waiting: dict = {}

    def _wait(self, step: str, url: str) -> None:
        self.waiting = {"step": step, "url": url}
        self.on_waiting(step, url)

    def saved(self) -> dict:
        try:
            value = json.loads(self.state_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return value if isinstance(value, dict) and value.get("identity") == self.identity else {}

    def save(self, value: dict, path: Optional[Path] = None) -> None:
        path = path or self.state_file
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        temporary = path.with_suffix(".tmp")
        descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as stream:
            json.dump(value, stream)
        temporary.replace(path)

    async def post(self, client, path, data, token=None):
        response = await client.post(self.plaza + path, json=data,
                                     headers={"Authorization": "Bearer " + token} if token else {})
        if not response.is_success:
            detail = response.text[:200]
            try:
                detail = str(response.json().get("detail") or detail)[:200]
            except (ValueError, AttributeError):
                pass
            raise RuntimeError(f"{path} failed: {response.status_code} {detail}")
        return response.json()

    async def sign_in(self, client) -> str:
        """A device sign-in for this account; returns its access token once someone approves the link.
        A sign-in this computer made earlier is reused while it has more than five minutes left."""
        try:
            kept = json.loads(self.signin_file.read_text(encoding="utf-8"))
            if float(kept.get("expires_at") or 0) - time.time() > 300 and kept.get("access_token"):
                return kept["access_token"]
        except (OSError, ValueError, AttributeError):
            pass
        verifier, state = secrets.token_urlsafe(48), secrets.token_urlsafe(16)
        await self.returns.start()
        grant = await self.post(client, "/api/client-auth/device", {"client_name": self.name[:80],
                                                                    "code_challenge": challenge(verifier),
                                                                    "return_to": self.returns.url("/signin", state)})
        self._wait("signin", f"{self.site}/client-signin?request={grant['user_code']}")
        deadline = time.monotonic() + float(grant.get("expires_in") or 600)
        try:
            while time.monotonic() < deadline:
                await asyncio.sleep(max(SIGNIN_POLL_SECONDS, int(grant.get("interval") or 5)))
                ticket = self.returns.tickets.get(state)
                result = await self.post(client, "/api/client-auth/token", {"device_code": grant["device_code"],
                                                                            "code_verifier": verifier,
                                                                            **({"ticket": ticket} if ticket else {})})
                if result.get("session"):
                    session = result["session"]
                    self.save({"access_token": session["access_token"],
                               "expires_at": session.get("expires_at") or time.time() + 3000}, self.signin_file)
                    return session["access_token"]
                if result.get("error") == "access_denied":
                    raise RuntimeError("The sign-in was declined.")
            raise RuntimeError("The sign-in was not approved in time.")
        finally:
            self.waiting = {}

    async def ensure(self, client) -> str:
        """The installation's access token: asks for sign-in and trust the first time, then claims with the proof."""
        await self.approved(client)
        return await self.claim(client)

    async def approved(self, client) -> dict:
        """Sign in and have this identity's agent trust approved, once; later runs find the saved proof approved."""
        saved = self.saved()
        if not saved:
            verifier = secrets.token_urlsafe(48)
            await self.returns.start()
            state = await self.post(client, "/api/agent-trust/begin", {"agentIdentity": self.identity, "agentName": self.name[:80],
                                                                       "code_challenge": challenge(verifier),
                                                                       "return_to": self.returns.url("/trust", secrets.token_urlsafe(16))})
            saved = {"identity": self.identity, "id": state["id"], "verifier": verifier, "submitted": False}
            self.save(saved)
        proof = {"id": saved["id"], "code_verifier": saved["verifier"]}
        state = await self.post(client, "/api/agent-trust/status", proof)
        if state.get("status") in ("draft", "new") or (state.get("status") == "pending" and not saved.get("submitted")):
            access = await self.sign_in(client)
            state = await self.post(client, "/api/agent-trust/session-submit", proof, token=access)
            saved["submitted"] = True
            self.save(saved)
        try:
            while state.get("status") == "pending":
                self._wait("trust", f"{self.site}/connect-terminal?request={saved['id']}")
                await asyncio.sleep(TRUST_POLL_SECONDS)
                state = await self.post(client, "/api/agent-trust/status", proof)
        finally:
            self.waiting = {}
        if state.get("status") != "approved":
            raise RuntimeError(f"Agent trust is {state.get('status')!r}; disconnect and start again.")
        return state

    async def claim(self, client) -> str:
        saved = self.saved()
        if not saved:
            raise RuntimeError("This installation has no approval at the site yet.")
        result = await self.post(client, "/api/agent-trust/claim", {"id": saved["id"], "code_verifier": saved["verifier"]})
        if result.get("status") != "approved":
            raise RuntimeError(f"Agent trust is {result.get('status')!r}.")
        self.session = result["session"]
        return self.session["access_token"]

    def token(self) -> str:
        return self.session.get("access_token", "")

    def account(self) -> dict:
        """The account the claimed session acts for, as the site named it (empty when it named none)."""
        value = self.session.get("user") or self.session.get("account") or {}
        return value if isinstance(value, dict) else {}

    async def keep_fresh(self, client, on_error: Optional[Callable[[Exception], None]] = None) -> None:
        while True:
            left = float(self.session.get("expires_at") or 0) - time.time()
            await asyncio.sleep(max(5.0, left - RENEW_BEFORE_SECONDS))
            try:
                await self.claim(client)
            except Exception as exc:  # retried on the next round; the old token lasts until it expires
                (on_error or (lambda error: LOG.warning("Renewing the site session failed: %s", error)))(exc)

    async def forget(self, client) -> None:
        saved = self.saved()
        if saved:
            try:
                await self.post(client, "/api/agent-trust/disconnect", {"id": saved["id"], "code_verifier": saved["verifier"]})
            except RuntimeError as exc:
                LOG.warning("Disconnecting at the site failed (the owner can revoke it there): %s", exc)
        self.state_file.unlink(missing_ok=True)
        self.signin_file.unlink(missing_ok=True)
        self.session = {}
