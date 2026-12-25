"""The reviewed identifier declarations of the data sources in this package (`source_symbology.json`).

Checking and advertising a declaration is generic (`phemacast.data_source.symbology`); this module only adds the
catalog of the sources' own declarations, used when a source's configuration names none.
"""
from __future__ import annotations

import json
from pathlib import Path

from phemacast.data_source.symbology import CONTRACT, PUBLIC_SCHEMA, SCHEMA, TYPE, advertised, validate  # noqa: F401
from phemacast.data_source.symbology import configured as _configured

CATALOG = Path(__file__).with_name("source_symbology.json")


def declarations():
    return json.loads(CATALOG.read_text())


def configured(source_id, profile, *, default=None):
    # Built-in defaults are explicit, reviewed package configuration. An absent
    # custom declaration never means that every identifier is accepted.
    if "symbology" in profile:
        return _configured(source_id, profile)
    return _configured(source_id, profile, default=declarations().get(source_id, default))
