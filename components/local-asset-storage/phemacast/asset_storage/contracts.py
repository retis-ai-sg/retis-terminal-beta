"""The Asset Storage view's one reference: `asset_console`, an envelope {operation, parameters, request_key}.

AssetStorage answers `{response, channel_receipt}`, or `{error, channel_receipt}` with a message the view shows.
"""
from copy import deepcopy

PULSE = 'asset_console'
REFERENCE = 'asset-console'
VIEW_ID = 'asset-storage'
PHEMA_ID = 'asset-storage'
# What the view reads, what it changes in assets and how it changes stores. Retis MAS Manager decides each group
# (scripts/run_local_asset_storage.py PERMISSION_GROUPS, ADMIN_OPERATIONS).
READS = ('overview', 'list', 'get', 'rows', 'vectors', 'graph')
CHANGES = ('update', 'delete')
STORES = ('store_add', 'store_change', 'store_remove')
OPERATIONS = READS + CHANGES + STORES
REQUEST_KEY = {'type': 'string', 'minLength': 1, 'maxLength': 200}
ENVELOPE = {'type': 'object', 'additionalProperties': False, 'required': ['operation', 'parameters', 'request_key'],
            'properties': {'operation': {'enum': list(OPERATIONS)}, 'parameters': {'type': 'object'},
                           'request_key': deepcopy(REQUEST_KEY)}}
