"""Plaza's proof that a registered agent answers at the address it registered.

The address in a registration is a claim. A loopback address means "this machine" only where Plaza runs, and an
agent registered through a public edge can name any loopback port. So Plaza asks the claimed address for a proof
bound to the agent's current Plaza token and records the answer. Only the process that holds the token and listens
at the address can give it. An edge that routes requests to registered agents routes only to verified addresses.

Agents answer at PATH; prompits.agents.base.BaseAgent does this for every agent built on it.
"""
from __future__ import annotations

import hashlib
import hmac
from typing import Callable, Optional


SCHEMA = "plaza-address-proof/1"
PATH = "/.well-known/prompits-address"


def origin_of(address: str) -> str:
    return str(address or "").strip().rstrip("/")


def proof(token: str, agent_id: str, origin: str, probe: str) -> str:
    """The answer for one probe: an HMAC keyed by the agent's current Plaza token over its id, origin and the probe."""
    message = "\n".join((SCHEMA, agent_id, origin_of(origin), probe)).encode()
    return hmac.new(token.encode(), message, hashlib.sha256).hexdigest()


def valid_probe(value: object) -> bool:
    return (isinstance(value, str) and 16 <= len(value) <= 128 and value.isascii()
            and all(character.isalnum() or character in "-_" for character in value))


def answer(token: Optional[str], own_agent_id: Optional[str], own_origin: str, agent_id: str, probe: str) -> Optional[dict]:
    """An agent's reply to Plaza's probe, or None when it is not the agent asked about or holds no token."""
    if not token or not own_agent_id or agent_id != own_agent_id or not valid_probe(probe):
        return None
    return {"schema": SCHEMA, "agent_id": agent_id, "proof": proof(token, agent_id, own_origin, probe)}


def answer_any(holders, agent_id: str, probe: str) -> Optional[dict]:
    """The reply of whichever registration Plaza asks about, among those one process hosts. Each holder is the
    (current Plaza token, agent id, registered address) of one registration; None when none is the agent asked about."""
    for token, own_agent_id, own_origin in holders:
        reply = answer(token, own_agent_id, own_origin, agent_id, probe)
        if reply is not None:
            return reply
    return None


def mount(app, holders: Callable[[], object]) -> None:
    """Answer Plaza's address check at PATH in a FastAPI app that isn't built on BaseAgent, for every registration the
    process hosts: `holders()` gives their (token, agent id, address), read at each check (answer_any). Without it Plaza
    gets 404, keeps the address unverified and asks again every RECHECK_SEC (local-plaza-slowness notes, 2026-12-14)."""
    from fastapi import HTTPException

    @app.get(PATH)
    async def plaza_address_proof(agent_id: str = "", probe: str = ""):
        reply = answer_any(holders(), agent_id, probe)
        if reply is None:
            raise HTTPException(status_code=404, detail="Not found")
        return reply
