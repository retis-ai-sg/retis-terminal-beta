"""Bounded unit logs: a process's stdout/stderr log that rotates while the process runs.

A launcher that sends a service's output to a file (`stdout=log, stderr=STDOUT`) can only rotate that file when it
starts the service again; a long-running agent then grows its log without bound (a local Plaza's reached 1.6 GB).
Here the process rotates its own log: past `max_bytes` it renames `<name>.log` to `<name>.log.1` (and `.1` to `.2`
and so on, keeping `files` files in all), opens a new `<name>.log` and puts it on file descriptors 1 and 2 with
`dup2`. Every writer (logging handlers, print, uvicorn, C extensions) writes to those descriptors, so all of them
follow at once and no line is lost or split across files.

The launcher opts in by naming the file in PROMPITS_UNIT_LOG (and optionally PROMPITS_UNIT_LOG_MAX_BYTES and
PROMPITS_UNIT_LOG_FILES). A process rotates only while its stdout is still that very file (same device and inode),
so a process started some other way never renames a file it does not write.
"""
from __future__ import annotations

import logging
import os
import sys
import threading
from pathlib import Path
from typing import Optional

ENV_PATH = 'PROMPITS_UNIT_LOG'
ENV_MAX_BYTES = 'PROMPITS_UNIT_LOG_MAX_BYTES'
ENV_FILES = 'PROMPITS_UNIT_LOG_FILES'
MAX_BYTES = 64 * 1024 * 1024
FILES = 3  # the current file and two older ones
CHECK_SECONDS = 15.0

LOGGER = logging.getLogger(__name__)


def numbered(path: Path, index: int) -> Path:
    return path if index == 0 else path.with_name(f'{path.name}.{index}')


def shift(path, files: int = FILES):
    """Move `path` to `path.1`, `path.1` to `path.2` and so on, keeping `files` files in all (the oldest goes)."""
    path = Path(path)
    files = max(1, int(files))
    if files == 1:
        path.unlink(missing_ok=True)
        return
    for index in range(files - 2, -1, -1):
        older = numbered(path, index)
        if older.exists():
            os.replace(older, numbered(path, index + 1))


def open_unit_log(path, max_bytes: int = MAX_BYTES, files: int = FILES):
    """Open a unit's log for appending, first shifting an oversized one (for a launcher, at the unit's start)."""
    path = Path(path)
    try:
        if path.stat().st_size > max_bytes:
            shift(path, files)
    except FileNotFoundError:
        pass
    return path.open('ab')


class StdioRotation:
    """Rotate the file on descriptors 1 and 2 once it passes `max_bytes`; `check()` does one test, `start()` a thread."""

    def __init__(self, path, *, max_bytes: int = MAX_BYTES, files: int = FILES, interval: float = CHECK_SECONDS,
                 fds=(1, 2)):
        self.path = Path(path)
        self.max_bytes, self.files, self.interval, self.fds = int(max_bytes), int(files), float(interval), tuple(fds)
        self.rotations = 0
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None

    def writes_to_path(self) -> bool:
        """Whether descriptor 1 is still the file at `path` (not a pipe, a terminal or a file someone moved)."""
        try:
            held, named = os.fstat(self.fds[0]), os.stat(self.path)
        except OSError:
            return False
        return (held.st_dev, held.st_ino) == (named.st_dev, named.st_ino)

    def check(self) -> bool:
        """Rotate now when the log is past its size; True when it rotated."""
        with self._lock:
            try:
                size = os.fstat(self.fds[0]).st_size
            except OSError:
                return False
            if size <= self.max_bytes or not self.writes_to_path():
                return False
            for stream in (sys.stdout, sys.stderr):
                try:
                    stream.flush()
                except Exception:
                    pass
            shift(self.path, self.files)
            fd = os.open(self.path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o644)
            try:
                for target in self.fds:
                    os.dup2(fd, target)
            finally:
                os.close(fd)
            self.rotations += 1
        LOGGER.info('Log rotated at %d bytes; keeping %d files of at most %d bytes.', size, self.files, self.max_bytes)
        return True

    def _run(self):
        while not self._stop.wait(self.interval):
            try:
                self.check()
            except Exception as exc:  # a failed rotation leaves the current file in use and tries again later
                LOGGER.warning('Log rotation failed: %s', type(exc).__name__)

    def start(self):
        if self._thread is None:
            self._thread = threading.Thread(target=self._run, name='log-rotation', daemon=True)
            self._thread.start()
        return self

    def stop(self):
        self._stop.set()


_active: Optional[StdioRotation] = None
_active_lock = threading.Lock()


def start_from_environment(environ=None) -> Optional[StdioRotation]:
    """Start rotating the log the launcher named in PROMPITS_UNIT_LOG, once per process; None when none is named or
    this process does not write to it."""
    global _active
    environ = os.environ if environ is None else environ
    name = environ.get(ENV_PATH)
    if not name:
        return None
    with _active_lock:
        if _active is not None:
            return _active
        try:
            max_bytes = int(environ.get(ENV_MAX_BYTES) or MAX_BYTES)
            files = int(environ.get(ENV_FILES) or FILES)
        except ValueError:
            max_bytes, files = MAX_BYTES, FILES
        rotation = StdioRotation(name, max_bytes=max(1024 * 1024, max_bytes), files=max(1, min(20, files)))
        if not rotation.writes_to_path():
            return None
        _active = rotation.start()
        return _active
