"""Owner sets: what a person keeps in a view for one owner, kept by an agent that keeps that owner.

A page can show several owners' work in turn, such as each Trader's own strategies in a Strategy Monitor. The page
names whose work it shows now (the `set_owner` page value: the owner's key, its name and the agent that keeps it), and
each view on the page keeps its working copy in its own page values, marked with that owner. The owner's keeper keeps
each owner's sets for good, one per part (one view's kind of work), and answers two pulses:

- READ: one owner's set for one part, with its revision (none yet: no value, revision 0);
- PUT: replace that set; the answer is its new revision.

A view's own agent asks the person's Terminal to call them (a data request), holding the set only for that call, so a
set reaches its keeper the way every other call the person makes does. Each view is the only writer of its own part,
and saves its set before it shows another owner's, so nothing it kept is lost at a switch.
"""
import json

from prompits.core.record_schema import record

READ = 'owner_set_read'
PUT = 'owner_set_put'
# The page value naming whose sets the page shows now; each view keeps its working copy marked with that owner's key.
PAGE_VALUE = 'set_owner'
# One set, as compact JSON text: a view hands its whole set in one call, which passes through its own agent, so it stays
# well inside what one call carries (an agent may count the spaces JSON can add, or bound a call more tightly).
MOST_CHARACTERS = 150_000
MOST_PARTS = 8

OWNER = {'type': 'string', 'minLength': 1, 'maxLength': 64, 'pattern': r'^[A-Za-z0-9_-]+$'}
PART = {'type': 'string', 'minLength': 1, 'maxLength': 40, 'pattern': r'^[a-z][a-z0-9_]*$'}
AGENT = {'type': 'string', 'minLength': 1, 'maxLength': 128, 'pattern': r'^[A-Za-z0-9_.:@-]+$'}
REVISION = {'type': 'integer', 'minimum': 0}
NAME = {'type': 'string', 'maxLength': 160}

READ_INPUT = record({'owner': OWNER, 'part': PART}, ['owner', 'part'])
PUT_INPUT = record({'owner': OWNER, 'part': PART, 'value': {'type': 'object'}}, ['owner', 'part', 'value'])
READ_OUTPUT = record({'owner': OWNER, 'part': PART, 'value': {'type': ['object', 'null']}, 'revision': REVISION},
                     ['owner', 'part', 'value', 'revision'])
PUT_OUTPUT = record({'owner': OWNER, 'part': PART, 'revision': REVISION}, ['owner', 'part', 'revision'])
# The page value: whose sets the page shows, and which agent keeps them (none: they are kept with the page only).
OWNER_VALUE = record({'key': OWNER, 'name': NAME, 'keeper': AGENT}, ['key', 'name'])

DESCRIPTIONS = {
    READ: "One owner's kept set for one view (its part), with its revision.",
    PUT: "Replace one owner's kept set for one view (its part); answers its new revision.",
}


def characters(value):
    """A set's size as the JSON text it travels as."""
    return len(json.dumps(value, separators=(',', ':'), ensure_ascii=False))


def checked_value(value):
    """A set to keep: an object no larger than one call carries."""
    if not isinstance(value, dict):
        raise ValueError('Keep a set as an object.')
    if characters(value) > MOST_CHARACTERS:
        raise ValueError(f'This set is larger than {MOST_CHARACTERS:,} characters. Remove some of it first.')
    return value


def definitions(tags=()):
    """The two pulses a keeper publishes."""
    return [{'name': name, 'pulse_name': name, 'pulse_address': 'phemacast:' + name, 'description': DESCRIPTIONS[name],
             'input_schema': schema, 'output_schema': output, 'tags': list(tags), 'cost': 0, 'cost_points': 0}
            for name, schema, output in ((READ, READ_INPUT, READ_OUTPUT), (PUT, PUT_INPUT, PUT_OUTPUT))]
