"""Room for an agent's open files, whoever started it.

macOS gives a program launchd starts a soft limit of 256 open files (`launchctl limit maxfiles`), where a shell's is
far higher. An agent serving many calls at once needs more than that: every socket, SQLite connection and WAL file is
one. The local site's Plaza, started by the login item after the 2026-12-22 reboot, ran out within minutes, and its
stores failed with "unable to open database file". A process may raise its own soft limit up to its hard limit, so an
agent does that once at start.
"""
from __future__ import annotations

import logging
import os

LOG = logging.getLogger(__name__)

# Far above what one agent uses, under macOS's per-process ceiling (kern.maxfilesperproc) and Linux's usual hard limit.
WANTED = 8192


def raise_open_file_limit(wanted: int = WANTED, *, resource_module=None):
    """Raise this process's soft open-file limit to `wanted`, or to its hard limit if that is lower. Never lowers it.

    Returns (before, after), or None where the platform has no such limit (Windows)."""
    if resource_module is None:
        try:
            import resource as resource_module
        except ImportError:
            return None
    kind = resource_module.RLIMIT_NOFILE
    soft, hard = resource_module.getrlimit(kind)
    infinite = resource_module.RLIM_INFINITY
    target = wanted if hard == infinite else min(wanted, hard)
    if soft != infinite and soft < target:
        try:
            resource_module.setrlimit(kind, (target, hard))
        except (ValueError, OSError) as error:
            LOG.warning('Open-file limit stays at %s; raising it to %s failed: %s', soft, target, error)
            return soft, soft
        LOG.info('Open-file limit raised from %s to %s.', soft, target)
        return soft, target
    return soft, soft


def open_file_use(*, resource_module=None, fd_folder: str = '/dev/fd'):
    """This process's open files and its soft limit: {'open': n, 'limit': n}, either None where it can't be told
    (no fd folder; no limit). None where the platform has no such limit (Windows).

    For a health answer: macOS tells no other program a process's limit, so whoever checks it asks the process."""
    if resource_module is None:
        try:
            import resource as resource_module
        except ImportError:
            return None
    soft, _ = resource_module.getrlimit(resource_module.RLIMIT_NOFILE)
    try:
        used = len(os.listdir(fd_folder)) - 1  # the listing holds one descriptor itself
    except OSError:
        used = None
    return {'open': used, 'limit': None if soft == resource_module.RLIM_INFINITY else soft}
