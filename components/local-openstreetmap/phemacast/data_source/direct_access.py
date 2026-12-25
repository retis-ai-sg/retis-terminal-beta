"""What a source publishes so a user's Terminal can call its vendor with the user's own key.

Users' keys never reach a source agent. A source only describes its vendor's
API: each endpoint's base URL, key slot and parameters, a stream protocol for
WebSocket channels, and declarative mappings. The card summary below names the
vendor hosts a Terminal pins when its user saves a key.
"""
from __future__ import annotations

from typing import Any, Iterable, Mapping
from urllib.parse import urlsplit

PROTOCOL = "phemacast:direct-vendor/1"
STREAM = "phemacast:stream"
PROJECTIONS = "phemacast:model-projections"
# An endpoint marked {"phemacast:fetch-from": "device"} is fetched by the user's own Terminal,
# from the user's device, even though it takes no key (a vendor that refuses server clients).
FETCH_FROM = "phemacast:fetch-from"


def device_fetched(extensions: Mapping[str, Any]) -> bool:
    return isinstance(extensions, Mapping) and extensions.get(FETCH_FROM) == "device"


def declares_key(authentication: Mapping[str, Any] | None) -> bool:
    auth = authentication if isinstance(authentication, Mapping) else {}
    return bool(auth.get("header") or auth.get("parameter") or auth.get("query")
                or "bearer" in (auth.get("provider_scheme"), auth.get("scheme")) or auth.get("scheme") == "optional_bearer")


def target(transport: str, extensions: Mapping[str, Any], party: str) -> str:
    if transport == "websocket":
        protocol = extensions.get(STREAM)
        return str(protocol.get("url") or "") if isinstance(protocol, Mapping) else ""
    return str(extensions.get(f"{party}.base_url") or "")


def summary(endpoints: Iterable[tuple[str, Mapping[str, Any] | None, Mapping[str, Any]]], party: str) -> dict[str, Any]:
    """Summarize (transport, authentication, extensions) rows for the source card. An endpoint of its own address names it
    in the extension `<party>.base_url`."""
    hosts, required, optional, streams, device = set(), False, False, False, False
    for transport, authentication, extensions in endpoints:
        keyed = declares_key(authentication)
        if not keyed and not device_fetched(extensions):
            continue
        url = urlsplit(target(transport, extensions, party))
        if url.scheme != ("wss" if transport == "websocket" else "https") or not url.hostname:
            continue
        hosts.add(url.hostname.lower())
        streams = streams or transport == "websocket"
        if not keyed:
            device = True
        elif (authentication or {}).get("required") is False:
            optional = True
        else:
            required = True
    credential = "required" if required else "optional" if optional else "none"
    summary = {"protocol": PROTOCOL, "hosts": sorted(hosts), "credential": credential, "streams": streams}
    # Only a keyless source is fetched from the device; a key always goes the own-key way.
    if device and credential == "none":
        summary["device"] = True
    return summary
