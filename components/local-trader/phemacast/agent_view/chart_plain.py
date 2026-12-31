"""The chart kit for agent views whose release ships hand-written scripts, without a bundler (chart catch-up P2, 2026-12-03).

A view bundled by `ViewRelease` imports kit/chart.mjs. A view whose release ships plain scripts (the Semiconductor Watch, the
Options View) puts `plain_script()` before its own and reads the kit from `globalThis.phemacastChart`, which holds what
kit/chart.mjs exports, and adds `STYLE` before its own styles. This module only rewrites the kit's own import and export
lines; the kit's files stay as they are, and a test checks that the global holds exactly chart.mjs's exports.
"""
from pathlib import Path
import re

KIT = Path(__file__).resolve().parent / 'kit'
# Each named in full, so a package that ships this module ships these files with it
# (scripts/build_user_terminal_package.py missing_references), in the order they depend on each other.
MODULES = (KIT / 'chart-dom.mjs', KIT / 'chart-math.mjs', KIT / 'chart-edit.mjs', KIT / 'chart-drawings.mjs', KIT / 'chart-series.mjs',
           KIT / 'chart-bar.mjs', KIT / 'chart-canvas.mjs', KIT / 'chart-panel.mjs', KIT / 'chart-replay.mjs',
           KIT / 'chart-grid.mjs', KIT / 'chart.mjs')
STYLE = KIT / 'chart.css'
GLOBAL = 'phemacastChart'
IMPORT = re.compile(r"^import\s*\{([^}]*)\}\s*from\s*'\./([\w-]+)\.mjs';[ \t]*\n?", re.M)
REEXPORT = re.compile(r"^export\s*\{([^}]*)\}\s*from\s*'\./([\w-]+)\.mjs';[ \t]*\n?", re.M)
DECLARED = re.compile(r'^export (?=(?:async )?(?:function|const|let|class) )', re.M)
NAMED = re.compile(r'^export (async )?(function|class) ([A-Za-z_$][\w$]*)', re.M)
CONSTANT = re.compile(r'^export (?:const|let) ', re.M)
IDENTIFIER = re.compile(r'\s*([A-Za-z_$][\w$]*)\s*=')


def _names(listed):
    """`a, b as c` -> [(a, a), (b, c)]: what the other module calls it, and what this one does."""
    pairs = []
    for part in listed.split(','):
        words = part.split()
        if words:
            pairs.append((words[0], words[2] if len(words) == 3 and words[1] == 'as' else words[0]))
    return pairs


def _declarators(text, start):
    """The names an `export const a=..., b=...;` statement declares, read up to its `;` at depth 0."""
    names, depth, piece, i = [], 0, start, start
    while i < len(text):
        char = text[i]
        if char in '([{':
            depth += 1
        elif char in ')]}':
            depth -= 1
        elif char in '\'"`':
            i = text.index(char, i + 1)
        elif depth == 0 and char in ',;':
            found = IDENTIFIER.match(text, piece)
            if found:
                names.append(found.group(1))
            piece = i + 1
            if char == ';':
                return names
        i += 1
    raise ValueError('An exported constant in the chart kit ends without a semicolon.')


def _module(path):
    text = path.read_text(encoding='utf-8')
    head = ['const {' + ','.join(f'{theirs}:{ours}' if theirs != ours else ours for theirs, ours in _names(listed))
            + '}=kit[' + repr(name) + '];' for listed, name in IMPORT.findall(text)]
    passed = [(theirs, ours, name) for listed, name in REEXPORT.findall(text) for theirs, ours in _names(listed)]
    own = [found.group(3) for found in NAMED.finditer(text)]
    own += [name for found in CONSTANT.finditer(text) for name in _declarators(text, found.end())]
    body = DECLARED.sub('', REEXPORT.sub('', IMPORT.sub('', text)))
    if re.search(r'^\s*(?:import|export)\b', body, re.M) or re.search(r'\bimport\s*\(', body):
        raise ValueError(path.name + ' has an import or export this packer does not read.')
    shown = [*own, *(f'{ours}:kit[{name!r}].{theirs}' for theirs, ours, name in passed)]
    return ('kit[' + repr(path.stem) + ']=(()=>{\n' + '\n'.join(head) + '\n' + body
            + '\nreturn Object.freeze({' + ','.join(shown) + '});\n})();\n')


def plain_script():
    """The chart kit as one plain script: kit/chart.mjs's exports become the frozen `globalThis.phemacastChart`."""
    return ('(()=>{\nconst kit={};\n' + ''.join(_module(path) for path in MODULES)
            + 'globalThis.' + GLOBAL + "=kit['chart'];\n})();\n")
