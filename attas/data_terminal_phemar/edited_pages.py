"""Pages the person edited here that still do only what the page they came from does.

A page opens without asking when Plaza trusts its owner for this account and every agent it calls. Phema Edit gives
the edited copy an id of its own, so the original's signed owner record no longer names it. When a page that opened
that way is edited in this Terminal, and the edit only moves, resizes, renames or removes blocks, the Terminal
remembers what the copy may do (a digest of it), for this account. The copy then counts as the page it came from:
Plaza is still asked about that page's owner and about each agent, every time.

Nothing here believes what a page says about itself. A copy edited somewhere else, one from a page that asks, or one
that calls, shows or shares anything the page before the edit did not, is not remembered, and asks.
"""
import copy
from collections import Counter

KIND = 'edited-page'
# What an edit may change in a block, a tab strip and the page without changing what the page does.
BLOCK = ('title', 'position', 'tabId')
PAGE = ('id', 'name')
DESIGN = ('id', 'title')
LAYOUT = ('children', 'tabbedView', 'snapToGrid')


def does(phema):
    """Everything a page calls, shows and shares, each part on its own (a Counter of digests): its references with
    what they may do and spend, its blocks without their place and title, its nested Phemas, extensions and inputs.
    Anything not known to be layout counts, so a field added later asks rather than passes."""
    from phemacast.core.composition import composition, walk_compositions
    from phemacast.core.composition_permissions import KEY
    from prompits.core.capabilities import digest
    parts = Counter()

    def add(path, kind, value):
        parts[digest([path, kind, value])] += 1
    for path, current in walk_compositions(phema):
        node = copy.deepcopy(composition(current))
        extensions = dict(node.pop('extensions', None) or {})
        rules = extensions.pop(KEY, None) or {}
        allowed = {rule['id']: rule for rule in rules.get('references', [])}
        for reference in node.pop('references', None) or []:
            add(path, 'reference', [reference, allowed.get(reference['id'])])
        for name in ('dataFlows', 'mediaOrigins', 'localOrigins', 'plugins', 'requirements', 'privateFields'):
            for value in rules.get(name) or []:
                add(path, name, value)
        for component in node.pop('components', None) or []:
            add(path, 'component', {k: v for k, v in component.items() if k != 'phema'})
        for name, value in extensions.items():
            add(path, 'extension', [name, value])
        node.pop('capabilities', None)  # what the page needs to be drawn, derived from its blocks
        document = node['presentation']['document']
        for name in PAGE:
            document.pop(name, None)
        design = document.get('design') or {}
        for name in DESIGN:
            design.pop(name, None)
        layout = design.get('layout') or {}
        for block in layout.get('children') or []:
            add(path, 'block', {k: v for k, v in block.items() if k not in BLOCK})
        for name in LAYOUT:
            layout.pop(name, None)
        add(path, 'rest', [node, current.get('input_schema'), current.get('resolution_mode')])
    return parts


def key(phema):
    from prompits.core.capabilities import digest
    return digest(sorted(does(phema).items()))


def edited_from(store, account, phema):
    """What this account's edits here say about a page: {'origin' (the id of the page it came from), 'shipped' (that page
    came with this Terminal or a program on this computer)}, or None for a page not remembered."""
    from fastapi import HTTPException
    if store is None:
        return None
    try:
        row = store.get(account, KIND, key(phema))
    except HTTPException:
        return None
    return {'origin': row['origin'], 'shipped': row.get('shipped') is True}


def remember(store, account, before, after, shipped=False):
    """Remember an edit made here of a page that opened without asking (`before`), when the edited page (`after`) does
    nothing that page did not. Returns whether it is remembered."""
    earlier = edited_from(store, account, before)
    if not earlier and after.get('id') == before.get('id') or does(after) - does(before):
        return False
    mark = {'origin': (earlier or {}).get('origin') or before['id'], 'shipped': bool(shipped)}
    # The page before the edit as well: Undo puts its blocks back in the copy.
    for page in (before, after):
        if edited_from(store, account, page) != mark:
            store.put(account, KIND, key(page), mark)
    return True
