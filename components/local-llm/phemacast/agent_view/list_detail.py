"""The list-detail kit for agent views: where it lives, how a view that isn't bundled loads it, and its AI actions.

AGENTS.md "Lists are list and detail" (Alvin, 2026-11-27): every list of items a view shows is a list beside the chosen
item's detail, with a filter, sorting, a dragged bar kept in the Terminal, and panes that stack in a narrow window. The
kit (kit/list-detail.mjs and kit/list-detail.css) draws it. A view bundled by `ViewRelease` imports the module and adds
`STYLE` to its styles; a view whose release ships one hand-written script puts
`plain_script()` before its own, and reads the kit from `globalThis.phemacastListDetail`.
"""
from copy import deepcopy
from pathlib import Path
import re

# Each named in full beside this module, so a package that ships this module ships these two files with it
# (scripts/build_user_terminal_package.py missing_references), and nothing else of the kit.
SCRIPT = Path(__file__).resolve().parent / 'kit' / 'list-detail.mjs'
STYLE = Path(__file__).resolve().parent / 'kit' / 'list-detail.css'
GLOBAL = 'phemacastListDetail'
EXPORTED = re.compile(r'^export (?=(?:async )?(?:function|const|let|class) )', re.M)
EXPORT_NAME = re.compile(r'^export (?:async )?(?:function|const|let|class) ([A-Za-z_$][\w$]*)', re.M)
NAME = re.compile(r'[a-z][a-z0-9_]{0,40}')


def plain_script():
    """The kit as one plain script: its exports become the frozen `globalThis.phemacastListDetail`."""
    text = SCRIPT.read_text(encoding='utf-8')
    names = EXPORT_NAME.findall(text)
    body = EXPORTED.sub('', text)
    if re.search(r'^\s*(?:import|export)\b', body, re.M):
        raise ValueError('The list-detail kit stays one file without imports or other exports.')
    return ('(()=>{\n' + body + '\nglobalThis.' + GLOBAL + '=Object.freeze({' + ','.join(names) + '});\n})();\n')


def ai_actions(name, items, *, sorts=()):
    """The kit's two AI actions for one list (`phemacast:ai-actions`), which the view registers with the controller's
    `handleActions(phemacastAgentView.actions, {find: 'find_<name>', open: 'open_<name>'})`.

    `name` is the list's short name (lower case), `items` what people call its items ("components"), and `sorts` the
    column keys an AI app may sort by. Both actions only change what the view shows: they are free and need no Undo.
    """
    if not isinstance(name, str) or not NAME.fullmatch(name):
        raise ValueError('Name the list in lower case: letters, digits and underscores.')
    items = str(items).strip()
    if not 1 <= len(items) <= 60 or re.search(r'[\x00-\x1f\x7f]', items):
        raise ValueError('Say what the list holds in 1 to 60 plain characters.')
    sorts = [str(key) for key in sorts]
    find_properties = {'filter': {'type': 'string', 'maxLength': 80,
                                  'description': 'Words every shown item must contain; empty shows them all.'}}
    if sorts:
        find_properties['sort'] = {'type': 'string', 'enum': sorts, 'description': 'The column to sort by.'}
        find_properties['descending'] = {'type': 'boolean', 'description': 'Largest, latest or Z first.'}
    common = {'outputSchema': {'type': 'object'}, 'maxPoints': 0, 'confirm': 'auto', 'sourceModes': ['parameters']}
    return (
        {'id': 'find_' + name, 'title': ('Find ' + items)[:80],
         'description': (f'Filters the {items} list by words and sorts it, as typing in its filter box and choosing a sort '
                         'do. Answers how many are shown, of how many, and the names of the first 50.'),
         'effect': 'view', 'inputSchema': {'type': 'object', 'additionalProperties': False, 'properties': find_properties},
         **deepcopy(common)},
        {'id': 'open_' + name, 'title': ('Open one of the ' + items)[:80],
         'description': (f'Opens one of the {items} in the detail pane, as choosing it in the list does, clearing the '
                         'filter if it hides that one. Names it the way the list does.'),
         'effect': 'view', 'inputSchema': {'type': 'object', 'additionalProperties': False, 'required': ['item'],
                                           'properties': {'item': {'type': 'string', 'minLength': 1, 'maxLength': 200,
                                                                   'description': 'The item as the list names it.'}}},
         **deepcopy(common)},
    )
