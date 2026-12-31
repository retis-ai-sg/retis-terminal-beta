"""JSON Schema building blocks any agent may use: closed object records, plain identifiers, and a checked copy.

Agents describe their own contracts with these; the contracts themselves stay with the agent that owns them.
"""
from copy import deepcopy

from jsonschema import Draft202012Validator

# A plain identifier: letters, digits and . _ : - after the first character, at most 100 characters.
ID = {"type": "string", "pattern": "^[A-Za-z0-9][A-Za-z0-9_.:-]{0,99}$"}


def record(properties, required=()):
    """A closed object schema: only `properties`, with `required` among them."""
    return {"type": "object", "properties": properties, "required": list(required), "additionalProperties": False}


def check(schema, value):
    """Return a deep copy of `value` if it matches `schema`; otherwise raise ValueError naming the first failing path."""
    errors = sorted(Draft202012Validator(schema).iter_errors(value), key=lambda e: str(list(e.path)))
    if errors:
        error = errors[0]
        raise ValueError((".".join(map(str, error.path)) + ": " if error.path else "") + error.message)
    return deepcopy(value)


__all__ = ["ID", "check", "record"]
