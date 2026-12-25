"""Plaza directory search: narrowed, capped, and answered in views.

No caller ever gets Plaza's whole directory or an agent's full record (AGENTS.md, Plaza directory search). A search
names at least one narrowing parameter, returns at most 50 agents with no next page, and answers in one named view:
a fixed group of fields. Callers ask for what they need when they need it, by exact id for one agent or by type,
pulse, owner or text for candidates. The contract is docs/spec/plaza-directory-search.md.
"""
import re
from typing import Any, Dict, Iterable, List, Tuple

PATH = "/api/directory/search"
SUMMARY_PATH = "/api/directory/summary"
LIMIT = 50
# Parameters that narrow a search. At least one is required; flags below only shape the answer.
NARROWING = ("id", "q", "pit_type", "pulse", "pulse_q", "owner", "trusted", "address", "role", "practice", "party", "has")
FLAGS = ("view", "key", "live_only", "limit")
# Every view carries these three fields; the default view carries nothing else.
BASE_FIELDS = ("agent_id", "name", "pit_type")
VIEWS = ("default", "trust", "pulses", "pulse", "endpoints", "meta", "practices", "definition")
# Registry records that are not agents: listed only when a search asks for that type or names them by id.
REGISTRY_TYPES = frozenset({"Pulse", "Schema", "AgentConfig", "Phema"})
# Meta sections the meta view never returns: pulses have their own views, and private fields never leave Plaza.
CLOSED_META_KEYS = frozenset({"supported_pulses", "owner_email", "ownerEmail", "login_history", "loginHistory"})
TRUST_FIELDS = ("connection_decision", "trust_evaluated", "trust_level", "trust_source")
_KEY = re.compile(r"^[A-Za-z][A-Za-z0-9_.-]{0,63}$")
_ID = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9._:@-]{0,126}[A-Za-z0-9])?$")
_TRUE = {"1", "true", "yes", "on"}


class SearchRefused(ValueError):
    """A search Plaza does not answer: no narrowing parameter, an unknown parameter or view, or a bad value."""


def parse(params: Iterable[Tuple[str, str]]) -> Dict[str, Any]:
    """Read query parameters into a search; refuse anything that would widen it past the rule."""
    ids: List[str] = []
    single: Dict[str, str] = {}
    for name, value in params:
        value = str(value or "").strip()
        if name == "id":
            ids.extend(part.strip() for part in value.split(",") if part.strip())
            continue
        if name not in NARROWING and name not in FLAGS:
            raise SearchRefused(f"Unknown directory search parameter: {name}.")
        if name in single:
            raise SearchRefused(f"Give {name} once.")
        single[name] = value
    ids = list(dict.fromkeys(ids))
    if len(ids) > LIMIT:
        raise SearchRefused(f"Look up at most {LIMIT} agents by id at once.")
    if any(not _ID.match(item) for item in ids):
        raise SearchRefused("An agent id may hold only letters, digits and . _ : @ -.")
    narrowing = {key: single[key] for key in NARROWING if key != "id" and single.get(key)}
    if not ids and not narrowing:
        raise SearchRefused("Name at least one of id, q, pit_type, pulse, pulse_q, owner, trusted, address, role, "
                            "practice, party or has; Plaza never lists every agent.")
    if "trusted" in narrowing and narrowing["trusted"].lower() not in _TRUE:
        raise SearchRefused("trusted narrows to the agents Plaza trusts for you; give trusted=1.")
    view = single.get("view") or "default"
    if view not in VIEWS:
        raise SearchRefused(f"Unknown view {view}; views are {', '.join(VIEWS)}.")
    if view == "pulse" and not narrowing.get("pulse"):
        raise SearchRefused("The pulse view needs the pulse it shows.")
    if view == "definition" and narrowing.get("pit_type") not in REGISTRY_TYPES:
        raise SearchRefused("The definition view is for registry records: give pit_type "
                            f"{', '.join(sorted(REGISTRY_TYPES))}.")
    key = single.get("key") or ""
    # The agents whose card carries this open meta section (the agents that publish a workspace entry or views, say):
    # a closed section never narrows, so no search tells which agents hold private fields.
    if "has" in narrowing and (not _KEY.match(narrowing["has"]) or narrowing["has"] in CLOSED_META_KEYS):
        raise SearchRefused("has names one open meta section.")
    if view == "meta":
        if not _KEY.match(key) or key in CLOSED_META_KEYS:
            raise SearchRefused("The meta view needs one open meta section, named by key.")
    elif key:
        raise SearchRefused("key belongs to the meta view only.")
    try:
        limit = int(single.get("limit") or LIMIT)
    except ValueError as exc:
        raise SearchRefused(f"limit is a whole number from 1 to {LIMIT}.") from exc
    if not 1 <= limit <= LIMIT:
        raise SearchRefused(f"limit is a whole number from 1 to {LIMIT}.")
    if "address" in narrowing:
        narrowing["address"] = narrowing["address"].rstrip("/")
        if len(narrowing["address"]) > 256 or not narrowing["address"].startswith(("http://", "https://")):
            raise SearchRefused("address is one registered http(s) address.")
    for name in ("q", "pit_type", "pulse", "pulse_q", "owner", "role", "practice", "party"):
        if len(narrowing.get(name, "")) > 128:
            raise SearchRefused(f"Keep {name} to 128 characters.")
    narrowing["trusted"] = "trusted" in narrowing
    return {"ids": ids, **narrowing, "view": view, "key": key, "limit": limit,
            "live_only": str(single.get("live_only") or "").lower() in _TRUE}


def pulse_names(record: Dict[str, Any]) -> set:
    """The names a pulse record answers to: its pulse name, name and pulse id."""
    return {str(record.get(key)) for key in ("pulse_name", "name", "pulse_id") if record.get(key)}


def pulse_text_matches(record: Dict[str, Any], text: str) -> bool:
    """Whether a pulse record holds this text (case-insensitive) in its pulse name, name, pulse id, title or
    description: what `pulse_q` narrows by."""
    return any(text in str(record.get(key) or "").lower()
               for key in ("pulse_name", "name", "pulse_id", "title", "description"))


def params(*, ids: Iterable[str] = (), view: str = "default", **narrowing: Any) -> List[Tuple[str, str]]:
    """Query parameters for one search, for callers: `params(ids=[a], view="trust")`, `params(pulse="quote")`.

    Values that are None, False or empty are left out; True becomes "1"."""
    out: List[Tuple[str, str]] = [("id", str(identity)) for identity in ids if identity]
    for name, value in narrowing.items():
        if value is None or value is False or value == "":
            continue
        out.append((name, "1" if value is True else str(value)))
    if view and view != "default":
        out.append(("view", view))
    return out
