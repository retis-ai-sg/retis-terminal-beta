"""Link removal checks: before a link between two agents is removed, each agent the link touches says whether it agrees.

A link joins two parties (`from` and `to`) within a scope, such as a group of agents that work together. Whoever removes
it first asks every agent linked to either party with the `link_removal_check` pulse; each answers from its own state,
`{"agree": true}` or `{"agree": false, "reason": "..."}`. The caller decides what to do with the answers. An agent that
does not offer the pulse, or does not answer, has not agreed.

This module holds only the generic contract. What makes a removal unsafe is each agent's own knowledge.
"""
from __future__ import annotations

from typing import Any, Mapping

from .record_schema import check, record

NAME = "link_removal_check"
_TEXT = {"type": "string", "maxLength": 200}
_AGENT = {"type": ["string", "null"], "maxLength": 200}
PARTY = record({"agent_id": _AGENT, "role": _TEXT}, ["role"])
SCOPE = record({"kind": _TEXT, "id": _TEXT, "name": _TEXT, "holder": _AGENT}, ["kind", "id"])
INPUT = record(
    {"link": _TEXT, "scope": SCOPE, "from": PARTY, "to": PARTY, "asked_as": _TEXT},
    ["link", "scope", "from", "to", "asked_as"],
)
OUTPUT = record({"agree": {"type": "boolean"}, "reason": {"type": "string", "maxLength": 300}}, ["agree"])
AGREED, REFUSED, NO_ANSWER = "agreed", "refused", "no answer"


def definition(description: str = "") -> dict:
    """The pulse definition an agent lists to answer link removal checks."""
    return {
        "name": NAME, "pulse_name": NAME, "pulse_address": "prompits:" + NAME,
        "description": description or "Say whether a link between two agents that touches this agent may be removed now.",
        "input_schema": INPUT, "output_schema": OUTPUT, "tags": ["links"], "cost": 0, "cost_points": 0,
    }


def question(value: Any) -> dict:
    """A checked check request, without the caller fields a transport adds."""
    data = {key: item for key, item in (value or {}).items() if not str(key).startswith("_")} if isinstance(value, Mapping) else value
    return check(INPUT, data)


def agree(reason: str = "") -> dict:
    return {"agree": True, **({"reason": reason[:300]} if reason else {})}


def refuse(reason: str) -> dict:
    return {"agree": False, "reason": (reason or "This agent does not agree.")[:300]}


def verdict(value: Any) -> tuple[str, str]:
    """What an answer says: (AGREED | REFUSED | NO_ANSWER, reason). Anything but a well-formed answer is no answer."""
    if isinstance(value, Mapping) and isinstance(value.get("payload"), Mapping):
        value = value["payload"]
    if isinstance(value, Mapping) and isinstance(value.get("result"), Mapping) and "agree" not in value:
        value = value["result"]
    if not isinstance(value, Mapping) or not isinstance(value.get("agree"), bool):
        return NO_ANSWER, ""
    reason = value.get("reason") if isinstance(value.get("reason"), str) else ""
    return (AGREED if value["agree"] else REFUSED), reason[:300]


__all__ = ["AGREED", "INPUT", "NAME", "NO_ANSWER", "OUTPUT", "REFUSED", "agree", "definition", "question", "refuse", "verdict"]
