"""What one finished `llm_chat` data request cost the person, read from its answer and its billing.

Apart from llm_pricing (the site's rates by tokens), so that a program that only reads what a call cost, such as Local
RSS, ships this and not the site's pricing (scripts/shipped_code.py: each package carries only the functions it runs).
"""
from __future__ import annotations

from typing import Any, Mapping


def charged(entry: Any, unbilled: int = 0) -> int:
    """What one finished `llm_chat` data request cost the person: what its answer says its tokens came to, never more
    than its quote, which is all its billing names while the Terminal holds the run; `unbilled` when nothing says."""
    entry = entry if isinstance(entry, Mapping) else {}
    provenance, payload = entry.get("provenance"), entry.get("payload")
    billing = provenance.get("billing") if isinstance(provenance, Mapping) else None
    quoted = billing.get("points") if isinstance(billing, Mapping) else None
    quoted = quoted if type(quoted) is int else unbilled
    used = payload.get("points") if isinstance(payload, Mapping) else None
    return min(quoted, used) if type(used) is int and used >= 0 else quoted


__all__ = ["charged"]
