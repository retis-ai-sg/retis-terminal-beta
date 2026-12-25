"""A data source's mandatory identifier declaration (`source-symbology/1`): which identifier types it accepts and
returns, kept apart from the source's conversion pulses.

This module only checks a declaration and shapes the one a source advertises. Which declaration a source makes is the
source's own: its configuration, or the default its own package carries (`configured`'s `default`).
"""
from __future__ import annotations

import copy
import json
from pathlib import Path

from jsonschema import Draft202012Validator

CONTRACT = "source-symbology/1"
TYPE = {"type": "string", "pattern": r"^(?:[A-Z][A-Z0-9_]*|[a-z][a-z0-9_.-]*:[a-zA-Z0-9_.-]+)$"}
SCHEMA = json.loads(Path(__file__).with_name("symbology.schema.json").read_text())
PUBLIC_SCHEMA = {
    **copy.deepcopy(SCHEMA),
    "properties": {
        **copy.deepcopy(SCHEMA["properties"]),
        "supported_types": {"type": "array", "items": TYPE, "uniqueItems": True},
        "verification": {"const": "declared"},
    },
    "required": [*SCHEMA["required"], "supported_types", "verification"],
}


def validate(value):
    if not isinstance(value, dict) or list(Draft202012Validator(SCHEMA).iter_errors(value)):
        raise ValueError("Configure source_profile.symbology with supported input/output types and evidence.")
    result = copy.deepcopy(value)
    types = result["input_types"] + result["output_types"]
    if (result["status"] == "supported") != bool(types):
        raise ValueError("Supported symbology needs identifiers; non-applicable/delegated declarations must be empty.")
    return result


def configured(source_id, profile, *, default=None):
    """The source's declaration: its profile's own, else `default` (the reviewed declaration its package carries).
    An absent declaration never means that every identifier is accepted."""
    value = profile.get("symbology") if "symbology" in profile else default
    if value is None:
        raise ValueError("Source " + source_id + " must configure source_profile.symbology.")
    return validate(value)


def advertised(value):
    return {**copy.deepcopy(value), "supported_types": sorted(set(value["input_types"] + value["output_types"])),
            "verification": "declared"}
