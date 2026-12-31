"""Names on the local network (``.local``, answered by multicast DNS) are remembered once they resolve.

Windows' multicast DNS sometimes fails a lookup it answered a moment before (``getaddrinfo failed``): 9 of 20 on
2026-12-28, from an agent on the owner's other computer that reaches the site by its ``.local`` name (release 0.3.5).
Each such failure dropped a heartbeat or a call. Once a ``.local`` name has resolved in a process, a lookup of it that
fails is answered with the addresses it last resolved to, so a gap in multicast DNS doesn't drop the call.

- Only ``.local`` names are remembered. Every other name, and every address, is looked up as before, so a check that
  resolves a name to refuse private addresses never sees a kept answer.
- A lookup that succeeds always replaces what was kept, so a computer that moves to another address is followed.
- What is kept lives in the process's memory only, for as long as it runs.
"""

from __future__ import annotations

import socket
import threading

_lock = threading.Lock()
_kept: dict[tuple, list] = {}
_original = None


def _name(host) -> str:
    if isinstance(host, bytes):
        host = host.decode("ascii", "ignore")
    return host.lower().rstrip(".") if isinstance(host, str) else ""


def is_local_name(host) -> bool:
    """Whether `host` is a name multicast DNS answers (``<name>.local``)."""
    name = _name(host)
    return name.endswith(".local") and name != ".local"


def _remembering(host, port, family=0, type=0, proto=0, flags=0):
    key = (_name(host), str(port), family, type, proto, flags)
    try:
        found = _original(host, port, family, type, proto, flags)
    except socket.gaierror:
        if is_local_name(host):
            with _lock:
                kept = _kept.get(key)
            if kept:
                return list(kept)
        raise
    if found and is_local_name(host):
        with _lock:
            _kept[key] = list(found)
    return found


def install() -> None:
    """Answer failed lookups of ``.local`` names from what they last resolved to, in this process. Safe to call twice."""
    global _original
    with _lock:
        if _original is not None or socket.getaddrinfo is _remembering:
            return
        _original = socket.getaddrinfo
        socket.getaddrinfo = _remembering


def forget() -> None:
    """Drop every kept answer (tests)."""
    with _lock:
        _kept.clear()
