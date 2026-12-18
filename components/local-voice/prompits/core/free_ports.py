"""A port this computer has free, for a program that must not insist on a particular one.

No program assumes another listens on a predefined port, and none refuses to start because its usual port is
taken: each takes a port the system has free, keeping its last one while that stays free, and whoever needs it
finds the port it took (its records, a control file, Bonjour or Plaza).
"""
from __future__ import annotations

import socket
from typing import Iterable

LOOPBACK = "127.0.0.1"
LOWEST = 1024  # no privileged port


def usable(port, host: str = LOOPBACK) -> bool:
    """Whether a program could listen on `host:port` now, as uvicorn binds it.

    Address reuse is on, as uvicorn sets it, so a port that only a closed connection of an earlier run still holds
    counts as free; a live listener is refused. On Windows, where address reuse would let a second listener in, the
    port must be free outright."""
    try:
        port = int(port)
    except (TypeError, ValueError):
        return False
    if not LOWEST <= port <= 65535:
        return False
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as check:
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            check.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        else:
            check.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            check.bind((host, port))
        except OSError:
            return False
    if host == LOOPBACK:
        # macOS lets a loopback bind through beside a listener on every address; a connection finds that listener.
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
            probe.settimeout(0.2)
            if probe.connect_ex((host, port)) == 0:
                return False
    return True


def system_port(host: str = LOOPBACK) -> int:
    """A port the system picks as free on `host` right now."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind((host, 0))
        return int(sock.getsockname()[1])


def free_port(*preferred, host: str = LOOPBACK, avoid: Iterable[int] = ()) -> int:
    """The first of `preferred` (None and 0 skipped) that is free and not in `avoid`, else a port the system has free.

    A program passes the port it used last, so it keeps one address while that stays free; it never needs one."""
    avoid = {int(port) for port in avoid if port}
    for port in preferred:
        if port and int(port) not in avoid and usable(port, host):
            return int(port)
    for _ in range(32):
        port = system_port(host)
        if port not in avoid and port >= LOWEST:
            return port
    raise OSError("This computer has no free port.")
