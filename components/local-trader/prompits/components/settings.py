"""A component's settings: the fields its parts list entry declares, and the values chosen for it in the manager.

A parts list entry may declare `settings`, a list of fields::

    {"id": "servers", "type": "list", "names": {"en": "Other servers"}, "descriptions": {"en": "One per line."},
     "pattern": "^http://127\\\\.0\\\\.0\\\\.1:[0-9]{1,5}/v1$", "max_items": 8, "default": []}

Types: `text` (`pattern`, `max_length`), `secret` (a key or password: like `text`, but write-only), `list` of texts
(`pattern`, `max_length` of each, `max_items`), `boolean`, `number` (`minimum`, `maximum`, `integer`) and `choice`
(`options`, each `{"value", "names"}`; one option's value may be empty, meaning the component's default), and `folder`
(a folder on this computer, chosen in the manager's folder browser, never typed; its absolute path). A choice may also
list its options from what is on this computer (`options_from`): `{"source": "git_branches", "folder": "<folder field
id>"}`, the branches of the git project that folder field names, `{"source": "components"}`, the other components
installed here, or `{"source": "sites"}`, the sites its manager is linked to now, as the manager's host reads them
from its links (never a list kept in the component); the manager lists them when its form opens and checks the value when it is saved. A field marked
`required` (text, folder, list or choice) must be filled before the component starts: the manager does not start it
until it is, and its page asks for it first (Alvin, 2026-12-14: "it must prompt user about mandatory parameters before
started, also browse the folder no manual input. also all text fields which can be selected"). A secret is never shown again once kept: a manager page sees only whether one
is set, saving without it keeps the stored one, and no error repeats what was typed. Fields that share a
`group` (`{"id", "names"}`) belong to one thing, such as one model server, and show together in one row. A field's
`section` (`{"id", "names"}`) puts it on that tab of the form, in the order the sections first appear; when one field
names a section, every field does. `records` is a list of entries of the same few fields (`fields`: text, boolean,
number, choice or folder), such as a component's projects, at most `max_items`; the form shows them as a list beside
the chosen entry's fields, each listed by its `title` field (under a heading for each option of its `group_by` choice
field, when it names one: a forum session's app), and an entry's choice may list its options from its own
folder field. An entry may hold one `records` of its own, one level deep (a session's forum channels, each with its
mode), which the form shows as a small table in the entry's fields. A `listed` records' entries are the ones the
component lists while it runs (its health `details.records`, by field id: `[{values, name, state, states, locked}]`,
such as the sessions on a consultant's inbox): the owner changes their fields but neither adds nor removes one, the
fields named in an entry's `locked` stay as they are, and what is saved is only the entries the owner changed, which
the component applies at its next start. Its `from` (`{entry field id: older setting id}`) names the single settings it replaces: while it has no
value yet, its first entry is made from what the owner saved in them, so a component that moved from one project to
several keeps the one chosen. A choice listed `{"source": "component"}` offers what the component says while it runs (its health
`details.options`, by field id, `<records id>.<field id>` for an entry's field), such as the models a tool's sign-in
lists; for an entry's own records, `<records id>.<its records id>.<field id>`. With `"by": "<field id>"` the options
follow that field of the same entry: an option the component gives with `when` (`{field id: value}`) is offered only
while the entry holds that value, such as a session listed only for its app. An option it gives with `group` (a
heading) is listed under that heading, one menu in two layers (the place an option comes from first), and a records
field's `filter_by` (one of its entries' choice fields) draws a filter above its entries by those headings, with
`filter_connect` adding Other site…, which connects this computer to one more site. A field of the form (text, secret,
number, boolean or choice) may name the entry of a `listed` records it belongs to with `in_entry` (`{"records": "<its
id>", "when": {entry field id: value}}`, both on the same tab), such as a cloud vendor's key beside that vendor: the form
draws it in that entry's fields, never on its own, and it is saved as every field of the form is (a secret still
write-only). A manager shows them as ordinary form controls, never as JSON. What the component says about them while it runs (its health
answer's `details`: each group's state, each list entry's state, values to suggest, each section's state with
`sections: {id: {"state": "ready" | "attention" | "unavailable", "text", "texts": {language: text}}}`) shows beside
them; a section that is unavailable can't be switched on. The values live beside the component's data, in `component-settings.json` in
its data folder, so they stay through updates, roll backs and a removal that keeps the data. The component reads them
when it starts (`read(state_dir)`), so a change applies at its next start; the manager restarts a running one.
"""
from __future__ import annotations

import json
import math
import os
import re
from pathlib import Path
from typing import Any, Iterable, Mapping

SCHEMA = 'prompits.component-settings/1'
FILE = 'component-settings.json'
TYPES = ('text', 'secret', 'list', 'boolean', 'number', 'choice', 'folder', 'records')
# The fields of the form that may show in an entry of a listed records (`in_entry`).
IN_ENTRY_TYPES = ('text', 'secret', 'number', 'boolean', 'choice')
# The fields an entry of `records` may have.
RECORD_TYPES = ('text', 'boolean', 'number', 'choice', 'folder')
# Where a choice's options may come from (`options_from`): the branches of a folder field's git project, the other
# components installed on this computer, the component itself while it runs (its health details), or the sites the
# manager is linked to now (its host's `site_options`).
OPTION_SOURCES = ('git_branches', 'components', 'component', 'sites')
# A folder's path: from the root on macOS and Linux, from a drive on Windows; never a relative one. One kept before
# folders were chosen in the browser may start at the home folder (`~/`), and stays as it was.
_ABSOLUTE = re.compile(r'(/|~/|[A-Za-z]:[\\/])[^\x00]*')
MAX_FIELDS = 64
MAX_TEXT = 500
MAX_ITEMS = 32
MAX_OPTIONS = 32
MAX_RECORDS = 20
MAX_RECORD_FIELDS = 12
_ID = re.compile(r'^[a-z][a-z0-9_]{0,39}$')
_LANGUAGE = re.compile(r'^[a-z]{2,3}(-[A-Za-z]{2,4})?$')


class SettingsError(ValueError):
    """A settings declaration is malformed, or a value does not fit its field."""


def _texts(value: Any, where: str) -> dict[str, str]:
    if value is None:
        return {}
    if not isinstance(value, Mapping) or not all(isinstance(k, str) and _LANGUAGE.match(k) and isinstance(v, str) and len(v) <= 1000
                                                  for k, v in value.items()):
        raise SettingsError(f'{where}: names and descriptions map a language to its text')
    return dict(value)


def _whole(value: Any, where: str, low: int, high: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
        raise SettingsError(f'{where} must be a whole number from {low} to {high}')
    return value


def _named(value: Any, where: str, what: str) -> dict[str, Any]:
    if not isinstance(value, Mapping) or not isinstance(value.get('id'), str) or not _ID.match(value['id']):
        raise SettingsError(f'{where}: a {what} needs its own short lowercase id')
    return {'id': value['id'], 'names': _texts(value.get('names'), where)}


def parse_fields(component_id: str, raw: Any, *, entry: bool = False, nested: bool = False) -> tuple[dict[str, Any], ...]:
    """The fields a parts list entry declares, checked; () when it declares none. With `entry`, the fields of one
    entry of a `records` field: no sections, groups, secrets or lists, and at most one records of their own, whose
    entries (`nested`) have none."""
    if raw is None:
        return ()
    most = MAX_RECORD_FIELDS if entry else MAX_FIELDS
    if not isinstance(raw, list) or len(raw) > most:
        raise SettingsError(f'{component_id}: settings must be a list of at most {most} fields')
    fields, seen = [], set()
    for item in raw:
        if not isinstance(item, Mapping) or not isinstance(item.get('id'), str) or not _ID.match(item['id']) or item['id'] in seen:
            raise SettingsError(f'{component_id}: each setting needs its own short lowercase id')
        where = f"{component_id}/{item['id']}"
        kind = item.get('type')
        allowed = (RECORD_TYPES if nested else RECORD_TYPES + ('records',)) if entry else TYPES
        if kind not in allowed:
            raise SettingsError(f'{where}: type must be one of {", ".join(allowed)}')
        field = {'id': item['id'], 'type': kind, 'names': _texts(item.get('names'), where),
                 'descriptions': _texts(item.get('descriptions'), where)}
        for part, what in (('group', 'group'), ('section', 'section')):
            if item.get(part) is not None:
                if entry:
                    raise SettingsError(f'{where}: an entry\'s field has no {what}')
                field[part] = _named(item[part], where, what)
        # An entry's field may name its part: the heading its manager page draws it under, with the entry's other
        # fields of that part (a session's channels, then who may ask it).
        if item.get('part') is not None:
            if not entry:
                raise SettingsError(f'{where}: only an entry\'s field names a part')
            field['part'] = _named(item['part'], where, 'part')
        if item.get('in_entry') is not None:
            shown = item['in_entry']
            if (entry or kind not in IN_ENTRY_TYPES or item.get('group') is not None or not isinstance(shown, Mapping)
                    or set(shown) != {'records', 'when'} or not isinstance(shown['records'], str)
                    or not isinstance(shown['when'], Mapping) or not shown['when']
                    or not all(isinstance(key, str) and isinstance(value, str) for key, value in shown['when'].items())):
                raise SettingsError(f'{where}: in_entry names a listed records of the form and the entry ({{field id: '
                                    f'value}}) a {", ".join(IN_ENTRY_TYPES)} field of the form shows in')
            field['in_entry'] = {'records': shown['records'], 'when': dict(shown['when'])}
        if item.get('required') is not None:
            if item['required'] is not True or kind in ('boolean', 'number', 'secret'):
                raise SettingsError(f'{where}: only a text, folder, list, choice or records may be required')
            field['required'] = True
        if kind == 'records':
            if entry and any(other['type'] == 'records' for other in fields):
                raise SettingsError(f'{where}: an entry holds at most one records of its own')
            field['fields'] = parse_fields(where, item.get('fields'), entry=True, nested=entry)
            if not field['fields']:
                raise SettingsError(f'{where}: records need the fields of an entry')
            field['max_items'] = _whole(item.get('max_items', 10), where + ' max_items', 1, MAX_RECORDS)
            title = item.get('title')
            if not any(sub['id'] == title and sub['type'] in ('text', 'choice', 'folder') for sub in field['fields']):
                raise SettingsError(f'{where}: title names the text, choice or folder field each entry is listed by')
            field['title'] = title
            grouped = item.get('group_by')
            if grouped is not None:
                if not any(sub['id'] == grouped and sub['type'] == 'choice' for sub in field['fields']):
                    raise SettingsError(f'{where}: group_by names the choice field the list is grouped by')
                field['group_by'] = grouped
            # A filter above the entries by the heading (`group`) of one choice's options, such as the place each
            # option comes from; `filter_connect` adds Other site… there, which connects this computer to one more.
            filtered = item.get('filter_by')
            if filtered is not None:
                if not any(sub['id'] == filtered and sub['type'] == 'choice' for sub in field['fields']):
                    raise SettingsError(f'{where}: filter_by names the choice field whose option groups filter the list')
                field['filter_by'] = filtered
            if item.get('filter_connect') is not None:
                if not isinstance(item['filter_connect'], bool) or filtered is None:
                    raise SettingsError(f'{where}: filter_connect is true or false, beside filter_by')
                if item['filter_connect']:
                    field['filter_connect'] = True
            if item.get('listed') is not None:
                if item['listed'] is not True or entry:
                    raise SettingsError(f'{where}: listed is true on a records of the form itself, whose entries the '
                                        'component lists')
                field['listed'] = True
            moved = item.get('from')
            if moved is not None:
                if (not isinstance(moved, Mapping) or not moved
                        or not all(isinstance(key, str) and any(sub['id'] == key for sub in field['fields'])
                                   and isinstance(old, str) and _ID.match(old) for key, old in moved.items())):
                    raise SettingsError(f'{where}: from maps an entry field to the older setting it comes from')
                field['from'] = dict(moved)
        if kind == 'folder':
            field['max_length'] = _whole(item.get('max_length', 400), where + ' max_length', 1, MAX_TEXT)
        if kind in ('text', 'secret', 'list') or kind == 'choice' and item.get('options_from') is not None:
            field['max_length'] = _whole(item.get('max_length', 200), where + ' max_length', 1, MAX_TEXT)
            if item.get('pattern') is not None:
                try:
                    re.compile(item['pattern'])
                except (re.error, TypeError) as error:
                    raise SettingsError(f'{where}: pattern is not a regular expression') from error
                field['pattern'] = item['pattern']
        if kind == 'list':
            field['max_items'] = _whole(item.get('max_items', 8), where + ' max_items', 1, MAX_ITEMS)
        if kind == 'number':
            field['integer'] = item.get('integer') is True
            for bound in ('minimum', 'maximum'):
                value = item.get(bound)
                if value is not None:
                    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
                        raise SettingsError(f'{where}: {bound} must be a number')
                    field[bound] = value
        if kind == 'choice':
            listed = item.get('options_from')
            if listed is not None:
                if (not isinstance(listed, Mapping) or listed.get('source') not in OPTION_SOURCES
                        or set(listed) - {'source', 'folder', 'by'}
                        or (listed['source'] == 'git_branches') != isinstance(listed.get('folder'), str)
                        or 'by' in listed and (listed['source'] != 'component' or not isinstance(listed['by'], str))):
                    raise SettingsError(f'{where}: options_from names a source ({", ".join(OPTION_SOURCES)}) and, for '
                                        'git_branches, the folder field it reads; for component, the field it may follow')
                if not isinstance(item.get('pattern'), str):
                    raise SettingsError(f'{where}: a choice listed from this computer needs a pattern for its values')
                field['options_from'] = dict(listed)
            options = item.get('options', [] if listed is not None else None)
            low = 0 if listed is not None else 1
            if not isinstance(options, list) or not low <= len(options) <= MAX_OPTIONS:
                raise SettingsError(f'{where}: a choice lists {low} to {MAX_OPTIONS} options')
            field['options'] = []
            for option in options:
                if not isinstance(option, Mapping) or not isinstance(option.get('value'), str):
                    raise SettingsError(f'{where}: each option needs a value')
                field['options'].append({'value': option['value'], 'names': _texts(option.get('names'), where)})
            if sum(1 for option in field['options'] if not option['value']) > 1:
                raise SettingsError(f'{where}: only one option may be the empty default')
        if kind == 'secret' and item.get('default') not in (None, ''):
            raise SettingsError(f'{where}: a secret has no default value')
        empty = {'text': '', 'secret': '', 'folder': '', 'list': [], 'records': [], 'boolean': False, 'number': field.get('minimum', 0),
                 'choice': (field['options'][0]['value'] if field['options'] else '') if kind == 'choice' else None}[kind]
        field['default'] = value_of(field, item.get('default', empty))
        seen.add(item['id'])
        fields.append(field)
    folders = {field['id'] for field in fields if field['type'] == 'folder'}
    choices = {field['id'] for field in fields if field['type'] == 'choice'}
    for field in fields:
        named = (field.get('options_from') or {}).get('folder')
        if named is not None and named not in folders:
            raise SettingsError(f"{component_id}/{field['id']}: options_from names {named}, which is not a folder field")
        follows = (field.get('options_from') or {}).get('by')
        if follows is not None and (follows not in choices or follows == field['id']):
            raise SettingsError(f"{component_id}/{field['id']}: options_from follows {follows}, which is not another choice")
    for field in fields:
        shown = field.get('in_entry')
        if shown is None:
            continue
        records = next((other for other in fields if other['id'] == shown['records']), None)
        if (records is None or records['type'] != 'records' or records.get('listed') is not True
                or not set(shown['when']) <= {sub['id'] for sub in records['fields']}
                or (field.get('section') or {}).get('id') != (records.get('section') or {}).get('id')):
            raise SettingsError(f"{component_id}/{field['id']}: in_entry names {shown['records']}, which is not a listed "
                                'records on the same tab with those entry fields')
    if not entry and any('section' in field for field in fields) and not all('section' in field for field in fields):
        raise SettingsError(f'{component_id}: when one setting names a section, every setting does')
    return tuple(fields)


def missing(fields: Iterable[Mapping[str, Any]], values: Mapping[str, Any]) -> list[str]:
    """The required fields still empty in `values`, in their declared order: the component waits until they are set."""
    return [field['id'] for field in fields if field.get('required') and values.get(field['id'], field['default']) in (None, '', [])]


def value_of(field: Mapping[str, Any], value: Any) -> Any:
    """`value` checked against its field; SettingsError says why it does not fit."""
    where, kind = field['id'], field['type']
    if kind in ('text', 'secret'):
        return _text(field, value, where, allow_empty=True)
    if kind == 'folder':
        if not isinstance(value, str):
            raise SettingsError(f'{where}: must be a folder')
        value = value.strip()
        if not value:
            return ''
        if len(value) > field['max_length'] or not _ABSOLUTE.fullmatch(value):
            raise SettingsError(f'{where}: choose a folder on this computer')
        return value
    if kind == 'list':
        if not isinstance(value, list) or len(value) > field['max_items']:
            raise SettingsError(f'{where}: at most {field["max_items"]} entries')
        items = [_text(field, item, where, allow_empty=False) for item in value]
        return list(dict.fromkeys(items))
    if kind == 'boolean':
        if not isinstance(value, bool):
            raise SettingsError(f'{where}: must be on or off')
        return value
    if kind == 'number':
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
            raise SettingsError(f'{where}: must be a number')
        if field.get('integer') and value != int(value):
            raise SettingsError(f'{where}: must be a whole number')
        if 'minimum' in field and value < field['minimum'] or 'maximum' in field and value > field['maximum']:
            raise SettingsError(f'{where}: must be from {field.get("minimum", "any")} to {field.get("maximum", "any")}')
        return int(value) if field.get('integer') else value
    if kind == 'records':
        if not isinstance(value, list) or len(value) > field['max_items']:
            raise SettingsError(f'{where}: at most {field["max_items"]} entries')
        entries = []
        for number, item in enumerate(value, 1):
            if not isinstance(item, Mapping):
                raise SettingsError(f'{where} {number}: must be an entry')
            try:
                checked = check_values(field['fields'], item)
            except SettingsError as error:
                raise SettingsError(f'{where} {number}: {error}') from error
            empty = missing(field['fields'], checked)
            if empty:
                raise SettingsError(f'{where} {number}: fill {", ".join(empty)}')
            entries.append(checked)
        return entries
    if any(option['value'] == value for option in field['options']):
        return value
    if field.get('options_from') and isinstance(value, str):
        # Listed from this computer: its form shape here (empty: none chosen yet); whether this computer offers it
        # now, when it is saved.
        return _text(field, value, where, allow_empty=True)
    raise SettingsError(f'{where}: choose one of the offered values')


def _text(field: Mapping[str, Any], value: Any, where: str, *, allow_empty: bool) -> str:
    if not isinstance(value, str):
        raise SettingsError(f'{where}: must be text')
    value = value.strip()
    if not value and allow_empty:
        return ''
    if not value or len(value) > field['max_length']:
        raise SettingsError(f'{where}: must be 1 to {field["max_length"]} characters')
    if field.get('pattern') and not re.fullmatch(field['pattern'], value):
        if field['type'] == 'secret':
            raise SettingsError(f'{where}: that value is not allowed here')  # Never repeat a key.
        raise SettingsError(f'{where}: {value[:80]!r} is not allowed here')
    return value


def check_values(fields: Iterable[Mapping[str, Any]], values: Mapping[str, Any],
                 saved: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Every field's value: the one given, checked, or its default. A secret that is not given keeps its `saved` value
    (an empty one clears it). A value for no field is refused."""
    fields = list(fields)
    known = {field['id'] for field in fields}
    unknown = sorted(set(values) - known)
    if unknown:
        raise SettingsError('Unknown settings: ' + ', '.join(unknown[:5]))
    saved = saved or {}

    def kept(field):
        if field['id'] in values:
            return value_of(field, values[field['id']])
        if field['type'] == 'secret' and field['id'] in saved:
            return saved[field['id']]
        return field['default']
    return {field['id']: kept(field) for field in fields}


def read(state_dir: str | os.PathLike[str], fields: Iterable[Mapping[str, Any]] | None = None) -> dict[str, Any]:
    """The values saved for a component, as its program reads them at start: {} when none were saved. With `fields`
    (the manager), each one checked and completed with defaults; a value that no longer fits is left at its default."""
    path = Path(state_dir) / FILE
    try:
        document = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        document = {}
    saved = document.get('values') if isinstance(document, dict) and document.get('schema') == SCHEMA else None
    saved = dict(saved) if isinstance(saved, dict) else {}
    if fields is None:
        return saved
    values = {}
    for field in fields:
        try:
            values[field['id']] = value_of(field, saved[field['id']]) if field['id'] in saved else field['default']
        except SettingsError:
            values[field['id']] = field['default']
        moved = field.get('from')
        if moved and field['id'] not in saved and any(saved.get(old) not in (None, '', []) for old in moved.values()):
            # The single settings it replaces, as its first entry, until the owner saves the form.
            try:
                values[field['id']] = value_of(field, [{key: saved[old] for key, old in moved.items() if old in saved}])
            except SettingsError:
                pass
    return values


def write(data_dir: str | os.PathLike[str], fields: Iterable[Mapping[str, Any]], values: Mapping[str, Any]) -> dict[str, Any]:
    """Check `values` and keep them for the component (owner-only file, replaced at once); return what was kept.
    A secret not among `values` keeps the one saved before."""
    fields = list(fields)
    checked = check_values(fields, values, read(data_dir, fields))
    folder = Path(data_dir)
    folder.mkdir(parents=True, exist_ok=True)
    temporary = folder / (FILE + '.tmp')
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descriptor, 'w', encoding='utf-8', newline='\n') as handle:
        json.dump({'schema': SCHEMA, 'values': checked}, handle, ensure_ascii=False, indent=2, sort_keys=True)
    os.replace(temporary, folder / FILE)
    return checked


def rename(data_dir: str | os.PathLike[str], renamed: Mapping[str, str], added: Mapping[str, Any] | None = None) -> bool:
    """Keep what the owner saved when a component renames a setting: each old id's value moves to its new id unless the
    new one is set already, and `added` fills ids not set yet, only when something moved. Run by the component at start,
    before the manager next saves (which keeps only the fields it declares). Returns whether the file changed."""
    path = Path(data_dir) / FILE
    try:
        document = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return False
    if not isinstance(document, dict) or document.get('schema') != SCHEMA or not isinstance(document.get('values'), dict):
        return False
    values, moved = dict(document['values']), False
    for old, new in renamed.items():
        if old in values:
            value = values.pop(old)
            if values.get(new) in (None, '', []):
                values[new] = value
            moved = True
    if not moved:
        return False
    for key, value in (added or {}).items():
        if values.get(key) in (None, '', []) and value not in (None, ''):
            values[key] = value
    temporary = path.with_name(FILE + '.tmp')
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descriptor, 'w', encoding='utf-8', newline='\n') as handle:
        json.dump({**document, 'values': values}, handle, ensure_ascii=False, indent=2, sort_keys=True)
    os.replace(temporary, path)
    return True



def carry(data_dir: str | os.PathLike[str], values: Mapping[str, Any]) -> bool:
    """Carry choices a component kept itself before they moved into its settings: each id in `values` that the owner
    has not saved yet takes its value. Run by the component at start, once (an id saved, by this or by the manager,
    is never carried again). Returns whether the file changed."""
    path = Path(data_dir) / FILE
    try:
        document = json.loads(path.read_text(encoding='utf-8'))
    except FileNotFoundError:
        document = {'schema': SCHEMA, 'values': {}}
    except (OSError, ValueError):
        return False
    if not isinstance(document, dict) or document.get('schema') != SCHEMA or not isinstance(document.get('values'), dict):
        return False
    kept = dict(document['values'])
    added = {key: value for key, value in values.items()
             if isinstance(key, str) and key not in kept and value is not None}
    if not added:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(FILE + '.tmp')
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descriptor, 'w', encoding='utf-8', newline='\n') as handle:
        json.dump({**document, 'values': {**kept, **added}}, handle, ensure_ascii=False, indent=2, sort_keys=True)
    os.replace(temporary, path)
    return True

def shown(fields: Iterable[Mapping[str, Any]], values: Mapping[str, Any], language: str = 'en') -> list[dict[str, Any]]:
    """The fields as a manager page draws them, in `language` (else English), each with its current value; a secret
    shows only whether one is set (`set`), never its value."""
    def say(texts):
        return texts.get(language) or texts.get('en') or ''
    rows = []
    for field in fields:
        row = {'id': field['id'], 'type': field['type'], 'name': say(field['names']) or field['id'],
               'description': say(field['descriptions']), 'value': values.get(field['id'], field['default']),
               'default': field['default']}
        if field['type'] == 'secret':
            row.update(value='', default='', set=bool(values.get(field['id'])))
        for key in ('max_length', 'max_items', 'minimum', 'maximum', 'integer', 'required'):
            if key in field:
                row[key] = field[key]
        if 'options_from' in field:
            row['options_from'] = dict(field['options_from'])
        if 'in_entry' in field:
            row['in_entry'] = {'records': field['in_entry']['records'], 'when': dict(field['in_entry']['when'])}
        for part in ('group', 'section', 'part'):
            if part in field:
                row[part] = {'id': field[part]['id'], 'name': say(field[part]['names']) or field[part]['id']}
        if field['type'] == 'records':
            row.update(fields=shown(field['fields'], {}, language), title=field['title'],
                       **({'group_by': field['group_by']} if field.get('group_by') else {}),
                       **({'filter_by': field['filter_by']} if field.get('filter_by') else {}),
                       **({'filter_connect': True} if field.get('filter_connect') else {}),
                       **({'listed': True} if field.get('listed') else {}))
        if field['type'] == 'choice':
            row['options'] = [{'value': option['value'], 'name': say(option['names']) or option['value']} for option in field['options']]
        rows.append(row)
    return rows
