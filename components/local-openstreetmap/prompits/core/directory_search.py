"""Plaza directory search: narrowed, capped, and answered in views.

No caller ever gets Plaza's whole directory or an agent's full record (AGENTS.md, Plaza directory search). A search
names at least one narrowing parameter, returns at most 50 agents with no next page, and answers in one named view:
a fixed group of fields. Callers ask for what they need when they need it, by exact id for one agent or by type,
pulse, owner or text for candidates. The contract is docs/spec/plaza-directory-search.md.
"""
import re
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple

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
# Private fields no view returns, the definition of a registry record included.
PRIVATE_FIELDS = frozenset({"owner_email", "ownerEmail", "login_history", "loginHistory"})
# Meta sections the meta view never returns: pulses have their own views, and private fields never leave Plaza.
CLOSED_META_KEYS = frozenset({"supported_pulses", "owner_email", "ownerEmail", "login_history", "loginHistory"})
PULSE_SUMMARY_FIELDS = ("pulse_id", "name", "pulse_name", "title", "description", "mode", "category",
                        "cost", "cost_points", "costPoints", "points", "price_points", "price")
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


def _card(row: Dict[str, Any]) -> Dict[str, Any]:
    return row.get("card") if isinstance(row.get("card"), dict) else {}


def _meta(row: Dict[str, Any]) -> Dict[str, Any]:
    card_meta = _card(row).get("meta")
    if isinstance(card_meta, dict):
        return card_meta
    return row.get("meta") if isinstance(row.get("meta"), dict) else {}


def pulse_names(record: Dict[str, Any]) -> set:
    """The names a pulse record answers to: its pulse name, name and pulse id."""
    return {str(record.get(key)) for key in ("pulse_name", "name", "pulse_id") if record.get(key)}


def pulse_text_matches(record: Dict[str, Any], text: str) -> bool:
    """Whether a pulse record holds this text (case-insensitive) in its pulse name, name, pulse id, title or
    description: what `pulse_q` narrows by."""
    return any(text in str(record.get(key) or "").lower()
               for key in ("pulse_name", "name", "pulse_id", "title", "description"))


def supported_pulses(row: Dict[str, Any]) -> List[Dict[str, Any]]:
    card = _card(row)
    found: List[Dict[str, Any]] = []
    seen = set()
    for source in (_meta(row).get("supported_pulses"), card.get("supported_pulses")):
        for record in source if isinstance(source, list) else []:
            if not isinstance(record, dict):
                continue
            name = record.get("pulse_name") or record.get("name") or record.get("pulse_id")
            if name and name not in seen:
                seen.add(name)
                found.append(record)
    return found


def owner_ids(row: Dict[str, Any]) -> set:
    found = set()
    for source in (row, _card(row), row.get("meta"), _meta(row)):
        if isinstance(source, dict):
            for key in ("owner_user_id", "ownerUserId"):
                value = str(source.get(key) or "").strip()
                if value:
                    found.add(value)
    return found


def practices(row: Dict[str, Any]) -> List[Dict[str, Any]]:
    """The practices a row's card lists: id, name and path only, never their parameters or schemas."""
    listed = _card(row).get("practices")
    return [{key: item[key] for key in ("id", "name", "path") if item.get(key) is not None}
            for item in listed if isinstance(item, dict) and item.get("id")] if isinstance(listed, list) else []


def narrow(rows: List[Dict[str, Any]], search: Dict[str, Any], *,
           visible: Optional[Callable[[Dict[str, Any]], bool]] = None) -> List[Dict[str, Any]]:
    """The rows this search names. Narrowing describes; it never authorizes (trust is Plaza's decision)."""
    ids = set(search.get("ids") or [])
    text = str(search.get("q") or "").lower()
    pulse = str(search.get("pulse") or "")
    pulse_text = str(search.get("pulse_q") or "").lower()
    owner = str(search.get("owner") or "")
    address = str(search.get("address") or "")
    role = str(search.get("role") or "")
    practice = str(search.get("practice") or "")
    party = str(search.get("party") or "")
    has = str(search.get("has") or "")
    kept = []
    for row in rows:
        identity = str(row.get("agent_id") or "")
        if not identity:
            continue
        if not search.get("pit_type") and not ids and str(row.get("pit_type") or row.get("type") or "") in REGISTRY_TYPES:
            continue
        if ids and identity not in ids:
            continue
        if text and text not in identity.lower() and text not in str(row.get("name") or "").lower():
            continue
        if pulse and not any(pulse in pulse_names(record) for record in supported_pulses(row)):
            continue
        if pulse_text and not any(pulse_text_matches(record, pulse_text) for record in supported_pulses(row)):
            continue
        if owner and owner not in owner_ids(row):
            continue
        if address and str(_card(row).get("address") or "").rstrip("/") != address:
            continue
        if role and str(_card(row).get("role") or "") != role:
            continue
        if practice and not any(item["id"] == practice for item in practices(row)):
            continue
        if party and str(_card(row).get("party") or "") != party:
            continue
        if has and _meta(row).get(has) in (None, "", [], {}):
            continue
        if search.get("live_only") and visible is not None and not visible(row):
            continue
        kept.append(row)
    kept.sort(key=lambda row: (str(row.get("name") or "").lower(), str(row.get("agent_id"))))
    return kept


def project(row: Dict[str, Any], search: Dict[str, Any]) -> Dict[str, Any]:
    """One row in the search's view. No view returns the card, its meta or any other whole record."""
    card = _card(row)
    view = search["view"]
    out = {"agent_id": row.get("agent_id"), "name": row.get("name") or card.get("name"),
           "pit_type": row.get("pit_type") or row.get("type")}
    if view == "default":
        return out
    # The name people read, when the card gives one besides its own (a source's name without its class suffix).
    shown = card.get("display_name")
    if isinstance(shown, str) and shown.strip():
        out["display_name"] = shown.strip()[:120]
    out["availability"] = row.get("availability")
    if view in ("trust", "pulse", "endpoints", "practices"):
        out["address"] = str(card.get("address") or "").rstrip("/") or None
    if view == "trust":
        for key in TRUST_FIELDS:
            out[key] = row.get(key)
    elif view == "pulses":
        # Searched by pulse text, an agent lists only the pulses that hold it.
        text = str(search.get("pulse_q") or "").lower()
        out["pulses"] = [{key: record[key] for key in PULSE_SUMMARY_FIELDS if key in record}
                         for record in supported_pulses(row) if not text or pulse_text_matches(record, text)]
    elif view == "pulse":
        out["pulse"] = next((record for record in supported_pulses(row) if search["pulse"] in pulse_names(record)), None)
    elif view == "endpoints":
        meta = _meta(row)
        out["network_endpoints"] = meta.get("network_endpoints") or card.get("network_endpoints") or []
        out["connectivity_mode"] = row.get("connectivity_mode")
        out["accepts_direct_call"] = row.get("accepts_direct_call")
        inbound = card.get("accepts_inbound_from_plaza", meta.get("accepts_inbound_from_plaza", row.get("accepts_inbound_from_plaza")))
        out["accepts_inbound_from_plaza"] = None if inbound is None else bool(inbound)
        # Pipeline endpoints only: kind, node and url, the route a caller needs (prompits/core/peer_transport.py).
        out["endpoints"] = [{key: item[key] for key in ("kind", "node", "url") if key in item}
                            for item in meta.get("endpoints") or [] if isinstance(item, dict) and item.get("kind") == "pipeline"]
    elif view == "meta":
        out["meta"] = {search["key"]: _meta(row).get(search["key"])}
    elif view == "practices":
        out["role"] = card.get("role")
        out["party"] = card.get("party")
        out["practices"] = practices(row)
    elif view == "definition":
        # A registry record (a Pulse, Schema, Phema or AgentConfig) is its definition; never an agent's card, which
        # parse() refuses this view for.
        out["definition"] = {key: value for key, value in card.items() if key not in PRIVATE_FIELDS}
    return out


def answer(rows: List[Dict[str, Any]], search: Dict[str, Any], *, matched: Optional[int] = None,
           trust_evaluated: bool = False) -> Dict[str, Any]:
    """The search's answer: at most `limit` agents in its view, and whether more matched. No next page."""
    shown = rows[:search["limit"]]
    total = len(rows) if matched is None else matched
    return {"status": "success", "view": search["view"], "limit": search["limit"], "matched": total,
            "truncated": total > len(shown), "trust_evaluated": bool(trust_evaluated),
            "agents": [project(row, search) for row in shown]}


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
