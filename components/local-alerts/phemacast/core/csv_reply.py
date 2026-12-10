"""CSV replies read as plain rows.

A CSV reply (RFC 4180, first line the column names) becomes one row per line,
keyed by column name. Each row also lists its cells in order as `_columns`, so a
published mapping can name a column by position (`_columns.3`) when its name
differs from one request to the next. A data source passes a non-JSON reply on
as text, either alone or as `{"content": text}`. Nothing here names a provider.
"""
from __future__ import annotations

import csv
import io

ROW_LIMIT = 10_000
POSITIONS = '_columns'


def rows(reply):
    """Every line of a CSV reply as a row of named cells, with the cells in order under `_columns`."""
    text = reply.get('content') if isinstance(reply, dict) else reply
    if not isinstance(text, str) or not text.strip():
        raise ValueError('The reply is not CSV text.')
    reader = csv.reader(io.StringIO(text.lstrip('﻿')))
    try:
        header = next(reader)
    except (StopIteration, csv.Error):
        raise ValueError('The reply is not CSV text.') from None
    names = [name.strip() for name in header]
    if not any(names):
        raise ValueError('The reply is not CSV text.')
    out = []
    try:
        for cells in reader:
            if not any(cell.strip() for cell in cells):
                continue
            if len(out) >= ROW_LIMIT:
                raise ValueError(f'The CSV reply has more than {ROW_LIMIT:,} rows.')
            row = {name: cell for name, cell in zip(names, cells) if name and name != POSITIONS}
            row[POSITIONS] = list(cells)
            out.append(row)
    except csv.Error:
        raise ValueError('The reply is not CSV text.') from None
    return out
