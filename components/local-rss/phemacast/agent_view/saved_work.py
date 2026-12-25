"""What a person made in an agent's view and their Terminal keeps (kit/saved.mjs): where it lives, and how a view that isn't
bundled loads it.

A view bundled by `ViewRelease` imports the module; a view whose release ships plain scripts puts `plain_script()` before
its own, and reads it from `globalThis.phemacastSavedWork`.
"""
from pathlib import Path
import re

# Named in full beside this module, so a package that ships this module ships the kit's file with it
# (scripts/build_user_terminal_package.py missing_references).
SCRIPT = Path(__file__).resolve().parent / 'kit' / 'saved.mjs'
GLOBAL = 'phemacastSavedWork'
EXPORTED = re.compile(r'^export (?=(?:async )?(?:function|const) )', re.M)
EXPORT_NAME = re.compile(r'^export (?:async )?(?:function|const) ([A-Za-z_$][\w$]*)', re.M)


def plain_script():
    """The kit as one plain script: its exports become the frozen `globalThis.phemacastSavedWork`."""
    text = SCRIPT.read_text(encoding='utf-8')
    body = EXPORTED.sub('', text)
    if re.search(r'^\s*(?:import|export)\b', body, re.M):
        raise ValueError('The saved-work kit stays one file without imports or other exports.')
    return '(()=>{\n' + body + '\nglobalThis.' + GLOBAL + '=Object.freeze({' + ','.join(EXPORT_NAME.findall(text)) + '});\n})();\n'
