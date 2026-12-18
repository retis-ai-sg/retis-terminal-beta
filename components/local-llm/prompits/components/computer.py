"""This computer's name as its owner gave it in the component manager, told to each component it runs (2026-12-08), so
a component names the place it runs the way the manager does ("Office Mac · Ollama") rather than by the host name.

The manager writes `retis-computer.json` in each component's state folder (the folder its `--state` names, beside
`component-settings.json`), owner-only, at each start and again whenever the owner renames the computer:
``{"schema": "retis.computer/1", "name": "<the name>"}``. A component reads it with `name(state_dir)`, which reads the
file again only when it changed (its time, size or inode), so a rename applies while the component runs.
A missing or unreadable file gives '': the component then uses the host name.
"""
from __future__ import annotations

import json
import os
import threading
from pathlib import Path

SCHEMA = 'retis.computer/1'
FILE = 'retis-computer.json'
MOST = 80
_cache: dict[str, tuple[tuple[int, int, int], str]] = {}
_lock = threading.Lock()


def _clean(value) -> str:
    return ' '.join(value.split())[:MOST] if isinstance(value, str) else ''


def write(state_dir, name: str) -> bool:
    """Tell one component (its state folder) this computer's name; True when the file changed."""
    folder = Path(state_dir)
    path = folder / FILE
    value = {'schema': SCHEMA, 'name': _clean(name)}
    try:
        if json.loads(path.read_text(encoding='utf-8')) == value:
            return False
    except (OSError, ValueError):
        pass
    folder.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix('.tmp')
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descriptor, 'w', encoding='utf-8', newline='\n') as handle:
        json.dump(value, handle, ensure_ascii=False)
    os.replace(temporary, path)
    return True


def name(state_dir) -> str:
    """This computer's name as the manager last told the component whose state folder this is, or ''."""
    path = Path(state_dir) / FILE
    try:
        status = path.stat()
    except OSError:
        return ''
    changed = (status.st_mtime_ns, status.st_size, status.st_ino)
    key = str(path)
    with _lock:
        kept = _cache.get(key)
        if kept and kept[0] == changed:
            return kept[1]
    try:
        value = json.loads(path.read_text(encoding='utf-8'))
        result = _clean(value.get('name')) if isinstance(value, dict) and value.get('schema') == SCHEMA else ''
    except (OSError, ValueError):
        result = ''
    with _lock:
        _cache[key] = (changed, result)
    return result
