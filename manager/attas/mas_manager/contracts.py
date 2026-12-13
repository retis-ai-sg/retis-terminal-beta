"""The manager's one pulse, its operations and their exact parameter schemas.

The view sends every call as one envelope, `{operation, parameters, request_key}`, so the Phema never changes
when an operation is added; the agent checks each operation's own schema.
"""
from copy import deepcopy

from jsonschema import Draft202012Validator

from prompits.components.settings import MAX_FIELDS

NAME = 'mas_manager_dispatch'
VIEW_ID = 'mas-manager'

COMPONENT = {'type': 'string', 'pattern': '^[a-z0-9][a-z0-9-]{0,62}$'}
TERMS = {'type': 'array', 'maxItems': 20, 'uniqueItems': True,
         'items': {'type': 'string', 'pattern': '^[A-Za-z0-9_.-]{1,64}@[A-Za-z0-9_.-]{1,32}$'}}
LANGUAGE = {'enum': ['en', 'zh-Hant', 'zh-Hans', 'ja', 'es', 'fr']}
DEVICE = {'type': 'string', 'pattern': '^dev-[0-9a-f]{24}$'}
# The role a page from before the open version sends when the owner approves a device (Alvin, 2026-12-06, P1): the
# Manager takes it and gives the device no role.
ROLE = {'enum': ['Viewer', 'Operator', 'Admin']}
# The Phema's read-only `host` parameter: a manager manages only the computer it runs on.
THIS_COMPUTER = 'this-computer'
# A model a Data Consultant's mapping names, as a reference to its definition on Plaza.
MODEL_REF = {'type': 'object', 'additionalProperties': False, 'required': ['id', 'version'],
             'properties': {'id': {'type': 'string', 'pattern': '^[A-Za-z0-9_.:/-]{1,200}$'},
                            'version': {'type': 'string', 'minLength': 1, 'maxLength': 40},
                            'digest': {'type': 'string', 'maxLength': 100}}}
HOST = {'const': THIS_COMPUTER}
NAME_ID = {'type': 'string', 'pattern': '^[A-Za-z0-9_.:-]{1,128}$'}
# A plan asked for a source on this computer: the canonical request, and the source it publishes, so the Data
# Consultant plans for a copy Plaza does not list.
PLAN_REQUEST = {'type': 'object', 'additionalProperties': False, 'required': ['agentId', 'sourceId', 'model', 'model_request'],
                'properties': {'agentId': NAME_ID, 'sourceId': {'type': 'string', 'pattern': '^[A-Za-z0-9_.-]{1,120}$'},
                               'specHash': {'type': 'string', 'maxLength': 128}, 'model': MODEL_REF['properties']['id'],
                               'model_request': {'type': 'object', 'maxProperties': 12}}}
# A calculation over rows the program sends with it (the Calculator fetches nothing): at most MAX_ROWS rows.
CALCULATE_ROWS = 2000
CALCULATE_REQUEST = {'type': 'object', 'additionalProperties': False,
                     'required': ['calculation_name', 'parameters', 'mapping', 'data'],
                     'properties': {'calculation_name': {'type': 'string', 'pattern': '^[a-z][a-z0-9_]{0,63}$'},
                                    'parameters': {'type': 'object', 'maxProperties': 16},
                                    'mapping': {'type': 'object', 'maxProperties': 8},
                                    'result_type': {'enum': ['scalar', 'matrix']},
                                    'data': {'type': 'object', 'additionalProperties': False, 'required': ['rows'],
                                             'properties': {'rows': {'type': 'array', 'maxItems': CALCULATE_ROWS,
                                                                     'items': {'type': 'object', 'maxProperties': 16}}}}}}


SITE = {'type': 'string', 'minLength': 3, 'maxLength': 200}
# Another computer's Retis MAS Manager, as its Bonjour advert names it (phemacast.network.paired MANAGER_ID).
MANAGER = {'type': 'string', 'pattern': '^[A-Za-z0-9_-]{8,80}$'}
# Plaza names a device by an opaque handle that differs on every agent (prompits/core/pipeline_access.py HANDLE).
RELAY_DEVICE = {'type': 'string', 'pattern': '^[0-9a-f]{32}$'}


def record(properties, required=()):
    return {'type': 'object', 'additionalProperties': False, 'properties': deepcopy(properties), 'required': list(required)}


_OPERATIONS = {
    # Everything the page shows: this computer, the accepted parts list, every component's row and recent events.
    'mas_status': record({'language': LANGUAGE}),
    # Read the publisher's parts list again now (it is also read once a day).
    'mas_check_updates': record({}),
    'mas_install': record({'component': COMPONENT, 'accept_terms': TERMS}, ['component']),
    # `restart: false` switches at the component's next start; the page asks before restarting a component the
    # viewer depends on, such as the Terminal.
    'mas_update': record({'component': COMPONENT, 'restart': {'type': 'boolean'}, 'accept_terms': TERMS}, ['component']),
    'mas_start': record({'component': COMPONENT}, ['component']),
    'mas_stop': record({'component': COMPONENT}, ['component']),
    'mas_restart': record({'component': COMPONENT}, ['component']),
    'mas_rollback': record({'component': COMPONENT}, ['component']),
    'mas_remove': record({'component': COMPONENT, 'keep_data': {'type': 'boolean'}}, ['component']),
    'mas_logs': record({'component': COMPONENT, 'lines': {'type': 'integer', 'minimum': 1, 'maximum': 1000}}, ['component']),
    # Fetch one of the data sets a component offers (its parts list names the download), or stop that download.
    'mas_download_data': record({'component': COMPONENT, 'data': COMPONENT}, ['component', 'data']),
    'mas_stop_download': record({'component': COMPONENT}, ['component']),
    # The third-party notices of what a component installs (its THIRD_PARTY_NOTICES.txt), one part at a time from
    # `offset` (a character index; the answer names the next part's).
    'mas_notices': record({'component': COMPONENT, 'offset': {'type': 'integer', 'minimum': 0, 'maximum': 100_000_000}},
                          ['component']),
    # A problem report: records, recent events and every log's end, without credentials, saved on this computer.
    'mas_report': record({}),
    # The settings an installed component declares, as the page's form gives them (field id -> value); a running
    # component restarts to read them. The manager checks each value against the component's own declaration.
    # The page's form sends every field the component declares: as many as a component may declare (F25, walk round 7:
    # Local LLM's 36 were refused at 16).
    'mas_settings': record({'component': COMPONENT, 'values': {'type': 'object', 'maxProperties': MAX_FIELDS}},
                           ['component', 'values']),
    # Paired devices (devices.py, door.py): the owner's decisions, on this computer only. A device is paired or it
    # isn't (the open version, Alvin, 2026-12-06).
    'mas_devices': record({'language': LANGUAGE}),
    'mas_device_approve': record({'device': DEVICE, 'role': ROLE}, ['device']),
    'mas_device_deny': record({'device': DEVICE}, ['device']),
    'mas_device_revoke': record({'device': DEVICE}, ['device']),
    # The page's one-time note about the open version is read (P7).
    'mas_notice_seen': record({}),
    # The owner's own name for a paired device (an iPhone tells only "localhost" or its model).
    'mas_device_rename': record({'device': DEVICE, 'name': {'type': 'string', 'minLength': 1, 'maxLength': 80}}, ['device', 'name']),
    'mas_sharing': record({'on': {'type': 'boolean'}}, ['on']),
    'mas_component_share': record({'component': COMPONENT, 'on': {'type': 'boolean'}}, ['component', 'on']),
    # This computer on its Plazas (plaza_link.py): link it to a site too (the owner approves there), leave one, name
    # where this computer is, and switch a component on or off for Plaza. On this computer only. A site may be typed
    # without its scheme (taken as https://).
    'mas_plaza_connect': record({'site': {'type': 'string', 'minLength': 3, 'maxLength': 200}}, ['site']),
    'mas_plaza_disconnect': record({'site': {'type': 'string', 'minLength': 3, 'maxLength': 200}}),
    'mas_plaza_location': record({'location': {'type': 'string', 'maxLength': 40}}, ['location']),
    'mas_plaza_share': record({'component': COMPONENT, 'on': {'type': 'boolean'}}, ['component', 'on']),
    # This MAS Manager's own name (empty: the one its launcher gives, if any), which this computer's Terminals show
    # beside it and its components when several MAS Managers run here (Alvin, 2026-12-13). On this computer only.
    'mas_manager_name': record({'name': {'type': 'string', 'maxLength': 40}}, ['name']),
    # The devices that use this computer's link through the relay on one of its sites (Plaza's device access,
    # docs/spec/pipeline-access.md), and the owner's decisions there: allow, block or remove a device, and the link's
    # limit. An allowed device uses everything this computer shares (P6, 2026-12-06). Plaza decides and keeps them; on
    # this computer only.
    'mas_relay_devices': record({'site': SITE}, ['site']),
    'mas_relay_device': {**record({'site': SITE, 'device': RELAY_DEVICE, 'state': {'enum': ['allowed', 'blocked']},
                                   'remove': {'const': True}}, ['site', 'device']),
                         'anyOf': [{'required': [key]} for key in ('state', 'remove')]},
    'mas_relay_limit': record({'site': SITE, 'limit': {'type': 'integer', 'minimum': 0, 'maximum': 1000}}, ['site', 'limit']),
    # A desktop notification on this computer for a program here, such as Local Alerts when an alert fires (Alvin,
    # 2026-12-03: "a desktop notification from MAS Manager on that computer"). Only programs on this computer ask:
    # never a paired device or Plaza. The Manager shows it and keeps nothing of it.
    # A paired device's push token and the grant its Plaza signed for it (Plaza's device push), so an alert that fires
    # here wakes the phone with a fixed push and it reads the details from this computer; none turns pushes off.
    'mas_device_push': record({'token': {'type': 'string', 'pattern': '^[0-9a-f]{64,200}$'},
                               'grant': {'type': 'string', 'pattern': '^dpg1\\.[A-Za-z0-9_-]{8,400}\\.[A-Za-z0-9_-]{43}$'},
                               'on': {'type': 'boolean'}}, ['on']),
    # Where this computer's Terminal reads its key, to say which account is signed in to the window that asks a
    # component (door.py `terminal_key`, Office LLM phase 5): a file only this computer's user reads. Only programs on
    # this computer ask, never a paired device or Plaza.
    'mas_terminal_key': record({}),
    'mas_notify': record({'sender': COMPONENT, 'title': {'type': 'string', 'minLength': 1, 'maxLength': 80},
                          'body': {'type': 'string', 'maxLength': 240}}, ['sender', 'title']),
    # A read through this computer's Plaza link for a program here (Alvin, 2026-12-03: "Yes, add the read"): the
    # Data Consultants' published mappings, or the model definitions they name. Free, read-only, never kept here;
    # only programs on this computer ask, never a paired device or Plaza.
    'mas_read_plaza': {**record({'sender': COMPONENT, 'read': {'enum': ['mappings', 'models', 'plan', 'calculate']},
                                 'refs': {'type': 'array', 'maxItems': 8, 'items': MODEL_REF},
                                 'request': {'type': 'object'}}, ['sender', 'read']),
                       # A plan and a calculation each name exactly what they ask for; the two reads before name nothing.
                       'allOf': [{'if': {'properties': {'read': {'const': 'plan'}}},
                                  'then': {'required': ['request'], 'properties': {'request': PLAN_REQUEST}}},
                                 {'if': {'properties': {'read': {'const': 'calculate'}}},
                                  'then': {'required': ['request'], 'properties': {'request': CALCULATE_REQUEST}}},
                                 {'if': {'properties': {'read': {'enum': ['mappings', 'models']}}},
                                  'then': {'not': {'required': ['request']}}}]},
    # The owner's other computers, paired with this Manager on this network (computers.py; Alvin, 2026-12-11, "Pair the
    # Managers"): the Managers found here and those asked or paired, asking one to pair (its owner approves the code
    # there), and forgetting one. The owner's, on this computer.
    'mas_computers': record({}),
    'mas_computer_pair': record({'manager': MANAGER}, ['manager']),
    'mas_computer_forget': record({'manager': MANAGER}, ['manager']),
    # For a program here: every agent those computers share with this one, and one of the operations an agent there
    # lists for its peers, sent through the pairing, whichever agent it is (Alvin, 2026-12-13, "any agent can talk to
    # agents on other computers"). Only programs on this computer ask, never a paired device or Plaza; nothing of it is
    # kept here.
    'mas_remote_components': record({'sender': COMPONENT, 'components': {'type': 'array', 'maxItems': 16, 'items': COMPONENT}},
                                    ['sender']),
    'mas_remote_call': record({'sender': COMPONENT, 'computer': MANAGER, 'component': COMPONENT,
                               'operation': {'type': 'string', 'pattern': '^[a-z][a-z0-9_]{0,63}$'},
                               # At most 32 fields here, and 64 KB in all at the call (computers.MAX_PARAMETERS).
                               'parameters': {'type': 'object', 'maxProperties': 32}},
                              ['sender', 'computer', 'component', 'operation']),
}
# Only the owner, on this computer, decides who pairs and what is shared; the door never runs these for a device.
OWNER_OPERATIONS = frozenset({'mas_devices', 'mas_device_approve', 'mas_device_deny', 'mas_device_revoke',
                              'mas_device_rename', 'mas_notice_seen', 'mas_sharing', 'mas_component_share',
                              'mas_plaza_connect', 'mas_plaza_disconnect', 'mas_plaza_location', 'mas_plaza_share',
                              'mas_manager_name',
                              'mas_relay_devices', 'mas_relay_device', 'mas_relay_limit',
                              'mas_computers', 'mas_computer_pair', 'mas_computer_forget'})
# The Sharing tab's relay devices: Plaza's, asked as the owner through this computer's link (never through the door).
RELAY_OPERATIONS = frozenset({'mas_relay_devices', 'mas_relay_device', 'mas_relay_limit'})
# Asked only by programs on this computer (127.0.0.1), never through the door or Plaza.
LOCAL_OPERATIONS = frozenset({'mas_notify', 'mas_read_plaza', 'mas_terminal_key', 'mas_remote_components', 'mas_remote_call'})
# What a paired device may ask of this Manager through the door: only what shows a shared component (its status, its
# licences); managing it is this computer's. Never a problem report, which carries this computer's logs and its
# Terminal's.
DEVICE_OPERATIONS = frozenset(_OPERATIONS) - OWNER_OPERATIONS - LOCAL_OPERATIONS - {'mas_report'}
# The page may name this computer as the host; no manager answers for another computer.
SCHEMAS = {name: {**schema, 'properties': {**schema['properties'], 'host': HOST}} for name, schema in _OPERATIONS.items()}

ID = {'type': 'string', 'minLength': 1, 'maxLength': 128, 'pattern': '^[A-Za-z0-9_.:-]+$'}
ENVELOPE = record({'operation': {'type': 'string', 'pattern': '^mas_[a-z_]{1,32}$'}, 'parameters': {'type': 'object'},
                   'request_key': ID}, ['operation', 'parameters', 'request_key'])


def check(schema, value):
    errors = sorted(Draft202012Validator(schema).iter_errors(value), key=lambda e: list(e.absolute_path))
    if errors:
        where = '/'.join(str(part) for part in errors[0].absolute_path)
        raise ValueError(('Invalid ' + where + ': ' if where else 'Invalid request: ') + errors[0].message[:200])
    return deepcopy(value)


def definition():
    return {'name': NAME, 'pulse_name': NAME, 'pulse_address': 'attas:' + NAME,
            'description': 'Free: installs, updates, starts, stops and watches Retis components on this computer.',
            'input_schema': deepcopy(ENVELOPE), 'output_schema': {'type': 'object'}, 'cost': 0, 'cost_points': 0}
