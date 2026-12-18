"""The list-detail kit (`list_detail`) as one plain script, for a view whose release ships one hand-written script: it
puts `plain_script()` before its own and reads the kit from `globalThis.phemacastListDetail`. The Terminal serves the
kit's module itself and never joins it into a script.
"""
import re

from .list_detail import SCRIPT

GLOBAL = 'phemacastListDetail'
EXPORTED = re.compile(r'^export (?=(?:async )?(?:function|const|let|class) )', re.M)
EXPORT_NAME = re.compile(r'^export (?:async )?(?:function|const|let|class) ([A-Za-z_$][\w$]*)', re.M)


def plain_script():
    """The kit as one plain script: its exports become the frozen `globalThis.phemacastListDetail`."""
    text = SCRIPT.read_text(encoding='utf-8')
    names = EXPORT_NAME.findall(text)
    body = EXPORTED.sub('', text)
    if re.search(r'^\s*(?:import|export)\b', body, re.M):
        raise ValueError('The list-detail kit stays one file without imports or other exports.')
    return ('(()=>{\n' + body + '\nglobalThis.' + GLOBAL + '=Object.freeze({' + ','.join(names) + '});\n})();\n')
