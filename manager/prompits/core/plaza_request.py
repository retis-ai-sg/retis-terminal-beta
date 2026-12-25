"""An agent's check that a request comes from its Plaza.

Plaza's requests carry an HMAC keyed by the agent's current Plaza token over the agent id, method, path, body digest,
a one-time nonce and a short expiry, so only Plaza can ask and no reusable secret leaves it. The agent base checks
Plaza's calls with it, and an agent's operation ACL (native_authority.py) the ones it answers.
"""
from __future__ import annotations

import hashlib
import hmac
import threading
import time
from typing import Callable, Optional

REQUEST_SCHEMA = "plaza-native-request/1"
# Plaza's request is valid this long; the agent refuses older, later and repeated ones.
REQUEST_SECONDS = 60
HEADER_AGENT, HEADER_NONCE, HEADER_EXPIRES, HEADER_SIGNATURE = (
    "X-Plaza-Agent", "X-Plaza-Nonce", "X-Plaza-Expires", "X-Plaza-Signature")


def request_signature(token: str, agent_id: str, method: str, path: str, body: bytes, nonce: str, expires: int) -> str:
    message = "\n".join((REQUEST_SCHEMA, agent_id, method.upper(), path, hashlib.sha256(body).hexdigest(),
                         nonce, str(expires))).encode()
    return hmac.new(token.encode(), message, hashlib.sha256).hexdigest()


class PlazaRequestCheck:
    """An agent's check that a request comes from its Plaza: an HMAC with its current Plaza token, used once.

    `token()` and `agent_id()` return the agent's current values. A token the agent held until moments ago stays
    accepted for REQUEST_SECONDS, for a request Plaza signed while renewing it.
    """

    def __init__(self, token: Callable[[], Optional[str]], agent_id: Callable[[], Optional[str]], *, clock=time.time):
        self.token, self.agent_id, self.clock = token, agent_id, clock
        self.seen: dict = {}
        self.previous: list = []
        self.current: Optional[str] = None
        self.lock = threading.Lock()

    def _tokens(self, now):
        token = self.token()
        with self.lock:
            if token != self.current:
                if self.current:
                    self.previous.append((self.current, now))
                self.current = token
            self.previous = [(old, at) for old, at in self.previous[-4:] if now - at <= REQUEST_SECONDS]
            return [t for t in [self.current, *[old for old, _ in self.previous]] if t]

    def verify(self, method: str, path: str, headers, body: bytes) -> None:
        now = self.clock()
        agent, nonce = headers.get(HEADER_AGENT, ""), headers.get(HEADER_NONCE, "")
        signature, expires = headers.get(HEADER_SIGNATURE, ""), headers.get(HEADER_EXPIRES, "")
        own = self.agent_id()
        try:
            expires = int(expires)
        except (TypeError, ValueError):
            raise PermissionError("Plaza's request is required.") from None
        if (not own or agent != own or not isinstance(nonce, str) or not 16 <= len(nonce) <= 128
                or not nonce.isascii() or not all(c.isalnum() or c in "-_" for c in nonce)
                or not now < expires <= now + REQUEST_SECONDS + 1):
            raise PermissionError("Plaza's request is required.")
        if not any(hmac.compare_digest(str(signature), request_signature(token, own, method, path, body, nonce, expires))
                   for token in self._tokens(now)):
            raise PermissionError("Plaza's request is required.")
        with self.lock:
            self.seen = {key: until for key, until in self.seen.items() if until > now}
            if nonce in self.seen or len(self.seen) >= 100_000:
                raise PermissionError("Plaza's request was already used.")
            self.seen[nonce] = expires
