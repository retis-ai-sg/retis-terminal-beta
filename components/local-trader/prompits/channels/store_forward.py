"""What an agent reads from another agent's card about store-and-forward delivery.

Agents need only this; Plaza's and Notify's delivery engine (`prompits.channels.notifications`, which sends through
email, SMS, chat apps and webhooks) imports it from here and never ships with an agent that doesn't deliver."""
from __future__ import annotations

import copy
from typing import Any, Mapping, Sequence


def _coerce_dict(value: Any) -> dict[str, Any]:
    return dict(value) if isinstance(value, Mapping) else {}


def _coerce_list(value: Any) -> list[Any]:
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray, Mapping)):
        return list(value)
    return []


def _first_text(*values: Any) -> str:
    for value in values:
        text = str(value or "").strip()
        if text:
            return text
    return ""


def _coerce_bool(value: Any, *, default: bool = False) -> bool:
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {"1", "true", "yes", "on", "enabled"}


def _coerce_float(value: Any, *, default: float = 0.0) -> float:
    try:
        if value in (None, ""):
            return default
        return float(value)
    except (TypeError, ValueError):
        return default


def store_forward_summary_from_card(card: Any) -> dict[str, Any]:
    """Return normalized store-forward capability metadata from an agent card."""
    card_mapping = _coerce_dict(card)
    meta = _coerce_dict(card_mapping.get("meta"))
    delivery = _coerce_dict(card_mapping.get("delivery") or meta.get("delivery"))
    candidates = [
        ("card.store_forward", card_mapping.get("store_forward")),
        ("meta.store_forward", meta.get("store_forward")),
        ("delivery.store_forward", delivery.get("store_forward")),
    ]
    explicit_enabled = None
    configured = False
    raw_config: dict[str, Any] = {}

    for source, value in candidates:
        if value is None:
            continue
        configured = True
        if isinstance(value, Mapping):
            raw_config = copy.deepcopy(dict(value))
            if "enabled" in value:
                explicit_enabled = _coerce_bool(value.get("enabled"), default=False)
            elif "poll_enabled" in value:
                explicit_enabled = _coerce_bool(value.get("poll_enabled"), default=False)
            else:
                explicit_enabled = True
            raw_config.setdefault("source", source)
            break
        explicit_enabled = _coerce_bool(value, default=False)
        raw_config = {"enabled": explicit_enabled, "source": source}
        break

    configured_hint = None
    for source in (card_mapping, meta, delivery):
        if "store_forward_configured" in source:
            configured_hint = _coerce_bool(source.get("store_forward_configured"), default=False)
            configured = bool(configured or configured_hint)
            raw_config.setdefault("store_forward_configured", source.get("store_forward_configured"))
            break

    if explicit_enabled is None:
        for key in ("store_forward_enabled", "accepts_store_forward", "accepts_store_forward_practice"):
            for source in (card_mapping, meta, delivery):
                if key not in source:
                    continue
                flag_enabled = _coerce_bool(source.get(key), default=False)
                if key != "store_forward_enabled" or flag_enabled or configured_hint:
                    configured = True
                    explicit_enabled = flag_enabled
                    raw_config.setdefault(key, source.get(key))
                    break
            if explicit_enabled is not None:
                break

    poll_enabled = _coerce_bool(raw_config.get("poll_enabled"), default=bool(explicit_enabled))
    poll_interval = int(max(_coerce_float(raw_config.get("poll_interval_sec") or raw_config.get("poll_interval_seconds"), default=30), 0))
    payload_transport = _first_text(raw_config.get("payload_transport"), delivery.get("payload_transport"), "plaza")
    notify_routes = delivery.get("notify") or delivery.get("notifications") or delivery.get("notification_routes")
    notify_route_count = len(_coerce_list(notify_routes))
    enabled = bool(explicit_enabled) if explicit_enabled is not None else False
    return {
        "configured": bool(configured),
        "enabled": enabled,
        "poll_enabled": poll_enabled,
        "poll_interval_sec": poll_interval,
        "payload_transport": payload_transport or "plaza",
        "notify_route_count": notify_route_count,
        "config": raw_config,
    }
