"""Stable installed implementation identity for local conformance evidence."""
from functools import lru_cache
from pathlib import Path
import hashlib
import re

_given = None

def base_hash():
    """This Terminal's files as one hash: read once per process, or given to a Browser worker by its Terminal."""
    return _given or _base_hash()

def use_base_hash(value):
    """Take the hash the Terminal that started this Browser worker read from the same files, so opening a page doesn't
    read every one of them again. Anything but a hash is ignored, and the files are read."""
    global _given
    if isinstance(value,str) and re.fullmatch('[0-9a-f]{64}',value):_given=value

@lru_cache(maxsize=1)
def _base_hash():
    root=Path(__file__).resolve().parents[2];digest=hashlib.sha256()
    for folder in ['attas/data_terminal_phemar','phemacast/core','phemacast/web','phemacast/schemas/phema']:
        for path in sorted((root/folder).rglob('*')):
            if path.is_file() and path.suffix in {'.py','.js','.css','.html','.json'} and not set(path.relative_to(root).parts)&{'tests','__pycache__'}:
                digest.update(str(path.relative_to(root)).encode());digest.update(path.read_bytes())
    return digest.hexdigest()

def implementation_hash():
    from phemacast.core.renderer_plugins import installed_renderers
    import json
    digest=hashlib.sha256(base_hash().encode())
    for renderer in installed_renderers():
        digest.update(json.dumps({k:renderer[k] for k in ('capability','inputSchema','sha256')},sort_keys=True,separators=(',',':')).encode())
    return digest.hexdigest()
