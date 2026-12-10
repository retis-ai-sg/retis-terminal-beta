"""SDMX-JSON data messages read as plain rows.

SDMX (Statistical Data and Metadata eXchange, ISO 17369) is the standard reply
format of statistical agencies. Its JSON form keys each observation by
positions ("0:3:1") into the message's dimension lists, which a dotted mapping
path cannot follow. This reader resolves those positions, so each observation
becomes one row the published mapping can project:

    {"REF_AREA": "FRA", "REF_AREA_name": "France", ..., "TIME_PERIOD": "2026-09",
     "OBS_VALUE": 2.1, "<attribute id>": "<attribute value id>"}

Both observation layouts (series with time observations, and every dimension at
the observation) and SDMX-JSON 1.0 and 2.0 messages are read. Nothing here
names an agency, a dataflow or a model.
"""
from __future__ import annotations

ROW_LIMIT = 10_000


def _name(value):
    name = value.get('name')
    if isinstance(name, str):
        return name
    names = value.get('names')
    if isinstance(names, dict) and names:
        return str(names.get('en') or next(iter(names.values())))
    return None


def _coded(row, definitions, positions):
    for definition, position in zip(definitions, positions):
        values = definition.get('values') or []
        if position is None or not isinstance(position, int) or not 0 <= position < len(values):
            continue
        value = values[position]
        if not isinstance(value, dict):
            continue
        ident = definition.get('id')
        if isinstance(ident, str) and value.get('id') is not None:
            row[ident] = value.get('id')
            name = _name(value)
            if name is not None:
                row[ident + '_name'] = name


def _positions(key):
    try:
        return [int(part) for part in str(key).split(':')] if str(key) != '' else []
    except ValueError:
        raise ValueError('An SDMX observation key is not a list of positions.') from None


def rows(message):
    """Every observation of an SDMX-JSON data message as a flat row."""
    if not isinstance(message, dict):
        raise ValueError('The reply is not an SDMX-JSON data message.')
    root = message['data'] if 'dataSets' not in message and isinstance(message.get('data'), dict) else message
    structure = root.get('structure')
    if not isinstance(structure, dict):
        structures = root.get('structures')
        structure = structures[0] if isinstance(structures, list) and structures and isinstance(structures[0], dict) else None
    datasets = root.get('dataSets')
    if structure is None or not isinstance(datasets, list):
        raise ValueError('The reply is not an SDMX-JSON data message.')
    dimensions = structure.get('dimensions') or {}
    attributes = structure.get('attributes') or {}
    series_dims, obs_dims = dimensions.get('series') or [], dimensions.get('observation') or []
    series_attrs, obs_attrs = attributes.get('series') or [], attributes.get('observation') or []
    out = []

    def add(base, obs_key, values):
        if len(out) >= ROW_LIMIT:
            raise ValueError(f'The SDMX reply has more than {ROW_LIMIT:,} observations.')
        if not isinstance(values, list) or not values:
            return
        row = dict(base)
        _coded(row, obs_dims, _positions(obs_key))
        row['OBS_VALUE'] = values[0]
        _coded(row, obs_attrs, values[1:])
        out.append(row)

    for dataset in datasets:
        if not isinstance(dataset, dict):
            continue
        if isinstance(dataset.get('series'), dict):
            for series_key, series in dataset['series'].items():
                if not isinstance(series, dict):
                    continue
                base = {}
                _coded(base, series_dims, _positions(series_key))
                _coded(base, series_attrs, series.get('attributes') or [])
                for obs_key, values in (series.get('observations') or {}).items():
                    add(base, obs_key, values)
        for obs_key, values in (dataset.get('observations') or {}).items() if isinstance(dataset.get('observations'), dict) else ():
            add({}, obs_key, values)
    return out
