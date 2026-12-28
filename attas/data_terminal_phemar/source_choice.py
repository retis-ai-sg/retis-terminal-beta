"""A Data Browser's choice of data source for its data panels.

A data panel asks a source for a canonical model (a `data_fetch` Pulse reference with
`inputs.target_model`). The viewer may pick any source this Terminal can use that serves
the same model: one on Plaza, or their own paired local copy. The choice is kept with the
Browser's other per-panel overrides; the layout itself is unchanged, so it needs no new review.
"""
import copy
import re

FIELD = 'sourceAgentId'


def choosable(ref):
    """A data panel whose source the viewer may choose."""
    target = ref.get('target') if isinstance(ref, dict) else None
    model = ((ref.get('inputs') or {}).get('target_model') if isinstance(ref, dict) else None) or {}
    return (ref.get('kind') == 'pulse' and isinstance(target, dict) and target.get('pulse') == 'data_fetch'
            and isinstance(model, dict) and isinstance(model.get('id'), str))


def model_of(entry, target_model):
    """The version of the requested model this source serves (the same version when it has it), or None."""
    support = ((entry.get('meta') or {}).get('data_source') or {}).get('modelSupport') or []
    wanted = (target_model or {}).get('id')
    # A schema is named by its model id, or by the schema name a source card lists beside it (`legacySchema`, the
    # name a page's data requests use, such as market.orderbook.v1).
    rows = [row['modelRef'] for row in support if isinstance(row, dict) and isinstance(row.get('modelRef'), dict)
            and (row['modelRef'].get('id') == wanted or (wanted and row.get('legacySchema') == wanted))]
    return next((row for row in rows if row == target_model), rows[0] if rows else None)


def fetches(entry):
    meta = entry.get('meta') or {}
    names = {p.get('pulse_name') or p.get('name') for p in meta.get('supported_pulses') or [] if isinstance(p, dict)}
    access = ((meta.get('data_source') or {}).get('connectivity') or {}).get('data_access') or {}
    return 'data_fetch' in names and access.get('attempt_ready') is not False


def usable(entry):
    """A source this viewer may call now: trusted on Plaza, or their own paired local copy."""
    return isinstance(entry.get('id'), str) and (entry.get('_plazaTrusted') is True or bool(entry.get('localId')))


def panels(refs):
    return {path: ref['inputs']['target_model'] for path, ref in refs.items() if choosable(ref)}


def candidates(directory, refs):
    """The sources the viewer can choose for this Browser's data panels, those serving the most panels first."""
    wanted = panels(refs)
    rows = []
    for entry in directory if wanted else []:
        if not isinstance(entry, dict) or not usable(entry) or not fetches(entry):
            continue
        served = sum(1 for model in wanted.values() if model_of(entry, model))
        if served:
            rows.append({'id': entry['id'], 'name': str(entry.get('displayName') or entry.get('name') or entry['id'])[:120],
                         # The agent's own name too, when the shown one differs, so a choice made by that name still matches.
                         **({'agentName': str(entry['name'])[:120]} if entry.get('displayName') and entry.get('name') and entry['name'] != entry['displayName'] else {}),
                         'local': bool(entry.get('localId')), 'panels': served})
    rows.sort(key=lambda row: (-row['panels'], row['name'].lower(), row['id']))
    return {'panels': len(wanted), 'sources': rows[:40]}


def by_panel(directory, refs, overrides):
    """Each data panel's own choice, for the source menu in its heading: the sources this viewer can use for that
    panel's model and the one chosen for it (None: automatic)."""
    wanted = panels(refs)
    able = [e for e in directory or [] if isinstance(e, dict) and usable(e) and fetches(e)] if wanted else []
    result = {}
    for path, model in wanted.items():
        rows = [{'id': e['id'], 'name': str(e.get('name') or e['id'])[:120], 'local': bool(e.get('localId'))}
                for e in able if model_of(e, model)]
        rows.sort(key=lambda row: (row['name'].lower(), row['id']))
        result[path] = {'sources': rows[:20], 'chosen': ((overrides or {}).get(path) or {}).get(FIELD)}
    return result


def apply_one(overrides, refs, path, entry):
    """Set (or, with no entry, clear) the source of one data panel; returns the changed paths ([path] or [])."""
    wanted = panels(refs)
    if path not in wanted:
        raise ValueError('Choose the source of one of this Browser\'s data panels.')
    if entry is not None and not model_of(entry, wanted[path]):
        raise ValueError('That source does not serve this panel.')
    result = copy.deepcopy(overrides or {})
    current = dict(result.get(path) or {})
    before = current.pop(FIELD, None)
    if entry is not None:
        current[FIELD] = entry['id']
    if current:
        result[path] = current
    else:
        result.pop(path, None)
    return result, ([path] if current.get(FIELD) != before else [])


def chosen(overrides, refs):
    """The source chosen for this Browser's data panels, or None for the automatic choice."""
    picks = {(overrides.get(path) or {}).get(FIELD) for path in panels(refs)}
    picks.discard(None)
    return picks.pop() if len(picks) == 1 else None


def apply(overrides, refs, entry):
    """Set (or, with no entry, clear) the source of every data panel the entry serves; returns the changed paths."""
    result, changed = copy.deepcopy(overrides or {}), []
    for path, model in panels(refs).items():
        current = dict(result.get(path) or {})
        before = current.pop(FIELD, None)
        if entry is not None and model_of(entry, model):
            current[FIELD] = entry['id']
        if current:
            result[path] = current
        else:
            result.pop(path, None)
        if current.get(FIELD) != before:
            changed.append(path)
    return result, changed


def split(ref):
    """The reference as reviewed, and the viewer's source choice carried with it (or None)."""
    choice = ref.get(FIELD)
    for value in (choice, ref.get('sourceDefaultAgentId')):
        if value is not None and (not choosable(ref) or not isinstance(value, str) or not 1 <= len(value) <= 200):
            raise ValueError('A data source applies only to a data panel.')
    return {k: v for k, v in ref.items() if k not in (FIELD, 'sourceDefaultAgentId')}, choice


# One source per schema (AGENTS.md, "One source per schema"). A Phema keeps a default source for each canonical schema
# its blocks read (`DEFAULT_KEY` in the Browser's content overrides: {'sources': {schema: agent}, 'showSource': bool});
# each block keeps its own choice for any of its schemas. A data panel reads one schema and keeps it as `FIELD`, as
# before; a page an agent draws declares the schemas it reads on its reference (`dataModels`) and keeps its choices
# under `SOURCES`. A block left on the Phema default reads from it where the default serves that schema.
DEFAULT_KEY = ':phema'
DEFAULT_FIELD = 'sourceDefaultAgentId'
SOURCES = 'sources'
MAX_SCHEMAS = 16
NAME = re.compile(r'[A-Za-z0-9_.:-]+')


def declared(ref):
    """The schemas a page an agent draws declares it reads ([{id, version?, label?}]), or []."""
    rows = ref.get('dataModels') if isinstance(ref, dict) else None
    if not isinstance(rows, list):
        return []
    found, seen = [], set()
    for row in rows[:MAX_SCHEMAS]:
        if isinstance(row, dict) and isinstance(row.get('id'), str) and 1 <= len(row['id']) <= 120 and row['id'] not in seen:
            seen.add(row['id'])
            found.append({'id': row['id'], **({'version': row['version']} if isinstance(row.get('version'), str) else {}),
                          **({'label': str(row['label'])[:60]} if isinstance(row.get('label'), str) and row['label'].strip() else {})})
    return found


def schemas_of(ref):
    """The schemas one block reads: a data panel's one model, or those its page declares."""
    if choosable(ref):
        model = ref['inputs']['target_model']
        return [{'id': model['id'], **({'version': model['version']} if isinstance(model.get('version'), str) else {})}]
    return declared(ref)


def blocks(refs):
    """{path: schemas} for every block whose sources the viewer may choose."""
    return {path: found for path, ref in refs.items() if (found := schemas_of(ref))}


def place(entry):
    """The place a source runs, for the picker's headings (AGENTS.md, "Pickers choose the place first")."""
    if entry.get('localId'):
        return 'This computer'
    if entry.get('paired') or entry.get('relay'):
        return str(entry.get('location') or entry.get('computer') or 'Another computer')[:80]
    return 'This Plaza'


def serving(directory, schema):
    """The sources this viewer can use now that serve one schema, by place then name."""
    rows = [{'id': e['id'], 'name': str(e.get('displayName') or e.get('name') or e['id'])[:120], 'local': bool(e.get('localId')),
             'place': place(e)}
            for e in directory or [] if isinstance(e, dict) and usable(e) and fetches(e) and model_of(e, schema)]
    rows.sort(key=lambda row: (row['place'] != 'This Plaza', row['place'].lower(), row['name'].lower(), row['id']))
    return rows[:20]


def phema_defaults(overrides):
    kept = (overrides or {}).get(DEFAULT_KEY) or {}
    sources = kept.get(SOURCES) if isinstance(kept.get(SOURCES), dict) else {}
    return {k: v for k, v in sources.items() if isinstance(k, str) and isinstance(v, str)}, kept.get('showSource') is True


def block_choices(overrides, path, ref):
    """{schema: agent} this block chose itself."""
    kept = (overrides or {}).get(path) or {}
    if choosable(ref):
        return {ref['inputs']['target_model']['id']: kept[FIELD]} if isinstance(kept.get(FIELD), str) else {}
    sources = kept.get(SOURCES) if isinstance(kept.get(SOURCES), dict) else {}
    wanted = {row['id'] for row in declared(ref)}
    return {k: v for k, v in sources.items() if k in wanted and isinstance(v, str)}


def schema_rows(directory, refs, overrides):
    """Every schema this Phema's blocks read, each with the sources serving it and its Phema default."""
    defaults, show = phema_defaults(overrides)
    seen = {}
    for found in blocks(refs).values():
        for schema in found:
            seen.setdefault(schema['id'], schema)
    rows = []
    for schema_id, schema in list(seen.items())[:32]:
        rows.append({'id': schema_id, 'label': schema.get('label') or label_of(schema_id), 'sources': serving(directory, schema),
                     'chosen': defaults.get(schema_id)})
    return {'schemas': rows, 'showSource': show}


# Short English words a schema name may hold that are not abbreviations.
PLAIN_WORDS = frozenset({'a', 'an', 'and', 'at', 'by', 'for', 'in', 'of', 'on', 'or', 'per', 'the', 'to'})
# A last part too general to name its schema alone: the part before it names whose (release 0.3.1, P6, #1053:
# company.profile.v1 read "Profile", which a Chinese window shows as 個人資料, a person's profile).
GENERIC = frozenset({'profile'})


def label_of(schema_id):
    """A readable name for a schema id such as market.order_book.v1 ("Order book"); a short name reads in capitals,
    as company.esg.v1 ("ESG") and market.fx-forwards.v1 ("FX forwards") do, and a general last part takes the part before
    it, as company.profile.v1 ("Company profile") does."""
    parts = [p for p in str(schema_id).split('.') if p and not (p[0] == 'v' and p[1:].isdigit())]
    name = parts[-1] if parts else str(schema_id)
    if len(parts) > 1 and name.lower() in GENERIC:
        name = parts[-2] + ' ' + name
    words = name.replace('_', ' ').replace('-', ' ').split(' ')
    text = ' '.join(w.upper() if w.isalpha() and len(w) <= 3 and w.lower() not in PLAIN_WORDS else w for w in words)
    return text[:1].upper() + text[1:]


def block_rows(directory, refs, overrides):
    """Each block's schemas, the sources serving each, the block's own choice and the Phema default."""
    defaults, _ = phema_defaults(overrides)
    result = {}
    for path, found in blocks(refs).items():
        ref = refs[path]
        own = block_choices(overrides, path, ref)
        result[path] = {'schemas': [{'id': s['id'], 'label': s.get('label') or label_of(s['id']), 'sources': serving(directory, s),
                                     'chosen': own.get(s['id']), 'default': defaults.get(s['id'])} for s in found]}
    return result


def choose_default(overrides, refs, schema_id, entry):
    """Set (or, with no entry, clear) the Phema's default source for one schema; returns (overrides, changed paths)."""
    wanted = {s['id']: s for found in blocks(refs).values() for s in found}
    if schema_id not in wanted:
        raise ValueError('Choose a schema this Phema reads.')
    if entry is not None and not model_of(entry, wanted[schema_id]):
        raise ValueError('That source does not serve this schema.')
    result = copy.deepcopy(overrides or {})
    kept = dict(result.get(DEFAULT_KEY) or {})
    sources = dict(kept.get(SOURCES) or {})
    before = sources.pop(schema_id, None)
    if entry is not None:
        sources[schema_id] = entry['id']
    kept[SOURCES] = sources
    if not sources:
        kept.pop(SOURCES)
    if kept:
        result[DEFAULT_KEY] = kept
    else:
        result.pop(DEFAULT_KEY, None)
    following = [path for path, found in blocks(refs).items()
                 if any(s['id'] == schema_id for s in found) and schema_id not in block_choices(result, path, refs[path])]
    return result, (following if sources.get(schema_id) != before else [])


def choose_for_block(overrides, refs, path, schema_id, entry):
    """Set (or, with no entry, return to the Phema default) one block's source for one of its schemas."""
    found = blocks(refs).get(path)
    schema = next((s for s in found or [] if s['id'] == schema_id), None)
    if schema is None:
        raise ValueError('Choose one of this block\'s schemas.')
    if entry is not None and not model_of(entry, schema):
        raise ValueError('That source does not serve this schema.')
    ref = refs[path]
    if choosable(ref):
        return apply_one(overrides, refs, path, entry)
    result = copy.deepcopy(overrides or {})
    current = dict(result.get(path) or {})
    sources = dict(current.get(SOURCES) or {})
    before = sources.pop(schema_id, None)
    if entry is not None:
        sources[schema_id] = entry['id']
    current[SOURCES] = sources
    if not sources:
        current.pop(SOURCES)
    if current:
        result[path] = current
    else:
        result.pop(path, None)
    return result, ([path] if sources.get(schema_id) != before else [])


def show_source(overrides, show):
    result = copy.deepcopy(overrides or {})
    kept = dict(result.get(DEFAULT_KEY) or {})
    if show:
        kept['showSource'] = True
    else:
        kept.pop('showSource', None)
    if kept:
        result[DEFAULT_KEY] = kept
    else:
        result.pop(DEFAULT_KEY, None)
    return result


def clean_default(value):
    """The kept Phema default as saved: {'sources': {schema: agent}, 'showSource': True}; anything else dropped."""
    if not isinstance(value, dict):
        return {}
    sources = value.get(SOURCES) if isinstance(value.get(SOURCES), dict) else {}
    ok = {k: v for k, v in list(sources.items())[:32] if isinstance(k, str) and NAME.fullmatch(k) and len(k) <= 120
          and isinstance(v, str) and NAME.fullmatch(v) and len(v) <= 200}
    return {**({SOURCES: ok} if ok else {}), **({'showSource': True} if value.get('showSource') is True else {})}


def clean_block(ref, value):
    """A page block's kept per-schema choices, only for schemas it declares."""
    sources = value.get(SOURCES) if isinstance(value, dict) and isinstance(value.get(SOURCES), dict) else {}
    wanted = {row['id'] for row in declared(ref)}
    return {k: v for k, v in sources.items() if k in wanted and isinstance(v, str) and NAME.fullmatch(v) and len(v) <= 200}
