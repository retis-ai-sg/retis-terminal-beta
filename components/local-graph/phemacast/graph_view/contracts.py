"""Local Graph's one channel for Graph View: a closed envelope and one schema per operation.

The view (view/graph-view.mjs) calls one reference, `graph`, which reaches Local Graph's pulse `graph_view` with
`{operation, parameters, request_key}`. The operations read and write graphs kept in AssetStorage (the site's, or
Local AssetStorage on this computer) through the person's own Terminal: Local Graph answers with a data request
(phemacast.core.data_requests), the Terminal runs it on the person's account, and calls again with `supplied_data`.
Files the person opens never come here: the view reads them in its own frame.
"""
from copy import deepcopy

from prompits.core.record_schema import check as checked, record

PULSE = 'graph_view'
REFERENCE = 'graph'
VIEW_ID = 'graph-view'
TAG = 'graph-view'  # every graph Graph View saves carries it

AGENT = {'type': 'string', 'minLength': 1, 'maxLength': 200}
ASSET = {'type': 'string', 'minLength': 1, 'maxLength': 200}
OFFSET = {'type': ['integer', 'null'], 'minimum': 0, 'maximum': 10 ** 9}
# A node or relationship as the view's model holds it (graph-formats.mjs); Local Graph fits each to AssetStorage's
# limits (assets.py) before it is written.
ITEM_ID = {'type': 'string', 'minLength': 1, 'maxLength': 2000}
NODE = record({'id': ITEM_ID, 'labels': {'type': 'array', 'maxItems': 64, 'items': {'type': 'string', 'maxLength': 2000}},
               'properties': {'type': 'object'}}, ['id'])
RELATIONSHIP = record({'id': ITEM_ID, 'type': {'type': 'string', 'maxLength': 2000}, 'source': ITEM_ID, 'target': ITEM_ID,
                       'properties': {'type': 'object'}}, ['id', 'source', 'target'])
WRITE_ITEMS = 500  # AssetStorage takes at most 500 nodes or edges in one call

# The envelope names no operation, so a stored Phema stays the same when operations are added.
ENVELOPE = record({'operation': {'type': 'string', 'pattern': '^graph_[a-z_]{1,40}$'},
                   'parameters': {'type': 'object'},
                   'request_key': {'type': 'string', 'pattern': '^[A-Za-z0-9_-]{8,128}$'},
                   # What the viewer's Terminal supplied for this call's data request (phemacast data_requests).
                   'supplied_data': {'type': 'object'}},
                  ['operation', 'parameters', 'request_key'])

OPERATIONS = {
    # The AssetStorage copies this account can use, here and on the site; with `assets`, the graphs each keeps.
    'graph_places': record({'assets': {'type': 'boolean'}}),
    # One step of opening a kept graph: a page of its nodes from `node_offset` and, with `edges`, of its
    # relationships from `edge_offset`. Null offsets read nothing more of that kind.
    'graph_open': record({'agent': AGENT, 'asset_id': ASSET, 'node_offset': OFFSET, 'edge_offset': OFFSET,
                          'edges': {'type': 'boolean'}}, ['agent', 'asset_id']),
    # A node's neighbours in a kept graph, with the relationships between them (at most 100).
    'graph_expand': record({'agent': AGENT, 'asset_id': ASSET, 'node': ITEM_ID}, ['agent', 'asset_id', 'node']),
    # A new, empty graph asset in one AssetStorage, named as the open graph is named.
    'graph_save': record({'agent': AGENT, 'name': {'type': 'string', 'minLength': 1, 'maxLength': 200}}, ['agent', 'name']),
    # Nodes, or relationships, written into a graph asset Graph View saved.
    'graph_write': {**record({'agent': AGENT, 'asset_id': ASSET,
                              'nodes': {'type': 'array', 'minItems': 1, 'maxItems': WRITE_ITEMS, 'items': NODE},
                              'relationships': {'type': 'array', 'minItems': 1, 'maxItems': WRITE_ITEMS, 'items': RELATIONSHIP}},
                             ['agent', 'asset_id']),
                    'oneOf': [{'required': ['nodes']}, {'required': ['relationships']}]},
}

OUTPUT = {'type': 'object', 'properties': {'response': {'type': 'object'}, 'error': {'type': 'string'},
                                           'channel_receipt': {'type': 'string'}}}


def check(value, schema):
    return checked(schema, value)


def definition():
    """Local Graph's pulse, as its card publishes it."""
    return {'name': PULSE, 'pulse_name': PULSE, 'pulse_address': 'phemacast:' + PULSE,
            'description': "Graph View's channel: graphs kept in AssetStorage, read and written through the viewer's "
                           'own Terminal.',
            'input_schema': deepcopy(ENVELOPE), 'output_schema': deepcopy(OUTPUT), 'tags': ['graph', 'local'],
            'cost': 0, 'cost_points': 0}


__all__ = ['ENVELOPE', 'OPERATIONS', 'OUTPUT', 'PULSE', 'REFERENCE', 'TAG', 'VIEW_ID', 'WRITE_ITEMS', 'check',
           'definition']
