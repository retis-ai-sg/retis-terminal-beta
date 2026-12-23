"""One plain script from a view's ES modules, for a release built where no bundler runs (a component on the user's own
computer, which ships no esbuild).

The modules may use only named imports of relative files (`import {a, b as c} from './x.mjs';`) and exported
declarations (`export const`, `export function`, `export async function`, `export let`, `export class`). Each module
runs once, in its own function scope, in dependency order; its exports reach the modules that import them, and nothing
reaches `globalThis` unless a module puts it there itself. Any other module form is refused rather than guessed at.
"""
from pathlib import Path
import re

IMPORT = re.compile(r'^import\s*\{([^}]*)\}\s*from\s*([\'"])([^\'"]+)\2\s*;?[ \t]*$', re.M)
EXPORTED = re.compile(r'^export (?=(?:async )?(?:function|const|let|class) )', re.M)
EXPORT_NAME = re.compile(r'^export (?:async )?(?:function\*?|const|let|class)\s+([A-Za-z_$][\w$]*)', re.M)
NAME = re.compile(r'[A-Za-z_$][\w$]*')
LEFTOVER = re.compile(r'^\s*(?:import|export)\b|\bimport\s*\(|\bimport\.meta\b', re.M)
MAX_MODULES = 32


def _specifiers(text):
    """(start, end, names, path) for each import statement, names as (imported, local)."""
    found = []
    for match in IMPORT.finditer(text):
        names = []
        for part in match.group(1).split(','):
            part = part.strip()
            if not part:
                continue
            pieces = part.split()
            if len(pieces) == 1 and NAME.fullmatch(pieces[0]):
                names.append((pieces[0], pieces[0]))
            elif len(pieces) == 3 and pieces[1] == 'as' and NAME.fullmatch(pieces[0]) and NAME.fullmatch(pieces[2]):
                names.append((pieces[0], pieces[2]))
            else:
                raise ValueError('Only named imports are joined: ' + part)
        found.append((match.start(), match.end(), names, match.group(3)))
    return found


def _order(entry):
    """Every module the entry reaches, dependencies first."""
    order, state = [], {}

    def visit(path, trail):
        if state.get(path) == 'done':
            return
        if state.get(path) == 'open':
            raise ValueError('Modules import each other in a cycle: ' + ' -> '.join(p.name for p in (*trail, path)))
        if not path.is_file():
            raise ValueError('A module the view imports is missing: ' + path.name)
        state[path] = 'open'
        for _, _, _, spec in _specifiers(path.read_text(encoding='utf-8')):
            if not spec.startswith('.'):
                raise ValueError('Only relative imports are joined: ' + spec)
            visit((path.parent / spec).resolve(), (*trail, path))
        state[path] = 'done'
        order.append(path)
        if len(order) > MAX_MODULES:
            raise ValueError('A view joins at most %d modules.' % MAX_MODULES)

    visit(Path(entry).resolve(), ())
    return order


def join(entry):
    """(script, files): the entry module and everything it imports as one plain script, and the files it read."""
    order = _order(entry)
    index = {path: number for number, path in enumerate(order)}
    parts = []
    for number, path in enumerate(order):
        text = path.read_text(encoding='utf-8')
        names = EXPORT_NAME.findall(text)
        pieces, last = [], 0
        for start, end, imported, spec in _specifiers(text):
            source = index[(path.parent / spec).resolve()]
            exported = set(EXPORT_NAME.findall(order[source].read_text(encoding='utf-8')))
            missing = [name for name, _ in imported if name not in exported]
            if missing:
                raise ValueError('%s imports what %s does not export: %s' % (path.name, order[source].name, ', '.join(missing)))
            binding = ','.join(name if name == local else name + ':' + local for name, local in imported)
            pieces.append(text[last:start] + 'const {' + binding + '}=__modules[' + str(source) + '];')
            last = end
        body = EXPORTED.sub('', ''.join(pieces) + text[last:])
        if LEFTOVER.search(body):
            raise ValueError(path.name + ' uses a module form that is not joined (default, re-export or dynamic import).')
        parts.append('// ' + path.name + '\n__modules[' + str(number) + ']=(()=>{\n' + body
                     + '\nreturn Object.freeze({' + ','.join(names) + '});\n})();\n')
    return ('(()=>{\n\'use strict\';\nconst __modules=[];\n' + ''.join(parts) + '})();\n'), order
