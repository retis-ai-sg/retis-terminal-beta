"""What a manager's folder browser shows, and what a settings field lists from this computer.

A component's `folder` setting is chosen in the manager's folder browser, never typed (Alvin, 2026-12-14: "browse the
folder no manual input"). The browser asks for one folder at a time: its subfolders, where it sits, and the usual
places to start from (home, and on macOS the mounted drives; on Windows each drive). Hidden folders (a name starting
with ".") are left out unless the owner asks for them (Alvin, 2026-12-15: "Add a show-hidden box"), since a project
may sit under one, such as ~/.local. Only the owner on this computer asks (the manager's page there); nothing here
reads a file, only folder names.

A choice listed from this computer (`options_from`, prompits.components.settings) gets its options here: the branches
of a folder's git project (`git_branches`), read by git itself.
"""
from __future__ import annotations

import os
import shutil
import string
import subprocess
import sys
from pathlib import Path
from typing import Any

MAX_FOLDERS = 500
MAX_BRANCHES = 200
GIT_SECONDS = 5


# Under WSL (Windows Subsystem for Linux) Windows' drives are mounted here, one folder for each letter (#915).
WSL_MOUNTS = Path('/mnt')


class FolderError(ValueError):
    """The folder can't be shown: not a folder, gone, or not readable."""


def wsl() -> bool:
    """Whether this Linux runs under WSL, where the owner's files are mostly on Windows' drives."""
    if not sys.platform.startswith('linux'):
        return False
    if os.environ.get('WSL_DISTRO_NAME') or os.path.exists('/proc/sys/fs/binfmt_misc/WSLInterop'):
        return True
    try:
        return 'microsoft' in os.uname().release.lower()
    except AttributeError:
        return False


def places(home: Path | None = None) -> list[dict[str, str]]:
    """Where a browser starts: home, then the drives (mounted volumes on macOS, drive letters on Windows, and under WSL
    Windows' drives as /mnt/<letter> before the root)."""
    home = Path(home or Path.home())
    rows = [{'name': home.name or str(home), 'path': str(home), 'kind': 'home'}]
    if sys.platform == 'darwin':
        volumes = Path('/Volumes')
        try:
            for item in sorted(volumes.iterdir(), key=lambda entry: entry.name.casefold()):
                # The start-up disk shows in /Volumes as a link to the root; home already covers it.
                if item.is_dir() and not item.is_symlink() and not item.name.startswith('.'):
                    rows.append({'name': item.name, 'path': str(item), 'kind': 'drive'})
        except OSError:
            pass
    elif os.name == 'nt':
        for letter in string.ascii_uppercase:
            root = Path(letter + ':\\')
            if root.exists():
                rows.append({'name': letter + ':', 'path': str(root), 'kind': 'drive'})
    else:
        if wsl():
            for letter in string.ascii_lowercase:
                root = WSL_MOUNTS / letter
                try:
                    if root.is_dir():
                        rows.append({'name': letter.upper() + ':', 'path': str(root), 'kind': 'drive'})
                except OSError:
                    pass
        rows.append({'name': '/', 'path': '/', 'kind': 'drive'})
    return rows


def is_project(folder: Path) -> bool:
    """A git project: its folder holds `.git` (a folder, or a file in a linked worktree). One this user may not look into
    (/lost+found on Linux) is not one: `Path.exists` raises there before Python 3.14, `os.path.exists` never does."""
    return os.path.exists(folder / '.git')


def listing(path: str | None = None, *, home: Path | None = None, files: bool = False,
            hidden: bool = False) -> dict[str, Any]:
    """One folder as the browser shows it: its path, its parent (None at a root), its subfolders by name (hidden ones
    left out unless `hidden`, at most MAX_FOLDERS, `more` when there were others), each marked when it is a git
    project, and the places to start from. With no path, home. With `files`, its files too (`files`: name, path and
    size, hidden ones and links always left out, at most MAX_FOLDERS), for choosing one."""
    home = Path(home or Path.home())
    folder = Path(path).expanduser() if path else home
    if not folder.is_absolute():
        raise FolderError('Choose a folder on this computer.')
    try:
        folder = folder.resolve(strict=True)
    except (OSError, RuntimeError) as error:
        raise FolderError('That folder is not on this computer any more.') from error
    if not folder.is_dir():
        raise FolderError('That is not a folder.')
    rows = []
    try:
        entries = sorted(os.scandir(folder), key=lambda entry: entry.name.casefold())
    except OSError as error:
        raise FolderError('This computer does not let the MAS Manager open that folder.') from error
    more, found = False, []
    for entry in entries:
        dotted = entry.name.startswith('.')
        if dotted and not hidden:
            continue
        try:
            if not entry.is_dir():
                if dotted:
                    continue
                if files and len(found) < MAX_FOLDERS and entry.is_file(follow_symlinks=False):
                    found.append({'name': entry.name, 'path': entry.path, 'size': entry.stat(follow_symlinks=False).st_size})
                elif files and entry.is_file(follow_symlinks=False):
                    more = True
                continue
        except OSError:
            continue
        if len(rows) >= MAX_FOLDERS:
            more = True
            break
        child = Path(entry.path)
        rows.append({'name': entry.name, 'path': str(child), 'project': is_project(child)})
    parent = folder.parent if folder.parent != folder else None
    return {'path': str(folder), 'name': folder.name or str(folder), 'parent': str(parent) if parent else None,
            'project': is_project(folder), 'folders': rows, 'more': more, 'places': places(home),
            **({'files': found} if files else {})}


def git_branches(folder: str) -> list[str]:
    """The local branches of the git project in `folder`, by name; [] when it is not one or git can't say."""
    if not folder or not Path(folder).is_dir():
        return []
    git = shutil.which('git')
    if not git:
        return []
    try:
        result = subprocess.run([git, '-C', folder, 'for-each-ref', '--format=%(refname:short)', 'refs/heads'],
                                capture_output=True, text=True, timeout=GIT_SECONDS, stdin=subprocess.DEVNULL,
                                env={**{name: os.environ[name] for name in ('PATH', 'HOME', 'SYSTEMROOT') if name in os.environ},
                                     'GIT_TERMINAL_PROMPT': '0'})
    except (OSError, subprocess.SubprocessError):
        return []
    if result.returncode != 0:
        return []
    names = [line.strip() for line in result.stdout.splitlines() if line.strip()]
    return sorted(dict.fromkeys(names), key=lambda name: (name not in ('main', 'master'), name.casefold()))[:MAX_BRANCHES]


__all__ = ['FolderError', 'MAX_FOLDERS', 'git_branches', 'is_project', 'listing', 'places']
