"""The manager's one pulse, its operations and their exact parameter schemas.

The view sends every call as one envelope, `{operation, parameters, request_key}`, so the Phema never changes
when an operation is added; the agent checks each operation's own schema.
"""
from copy import deepcopy

from jsonschema import Draft202012Validator

from phemacast.core import notices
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


# A source on a site this computer is linked to, for the key a program here holds for it (Local Alerts' key, AGENTS.md
# the component-key exception; Alvin, 2026-12-14: "no hard wired Fugle, use any data source"): which site, and the
# source by its published id. `page` asks for one page of the source's own published API description (its data_spec);
# without it the read answers the source's published card section alone. Never data, never a key.
SPEC_REQUEST = {'type': 'object', 'additionalProperties': False, 'required': ['site', 'source'],
                'properties': {'site': {'type': 'string', 'pattern': '^https://[^\\s/?#]{3,200}$'},
                               'source': {'type': 'string', 'pattern': '^[A-Za-z0-9_.-]{1,120}$'},
                               'page': {'type': 'object', 'additionalProperties': False,
                                        'properties': {'limit': {'type': 'integer', 'minimum': 1, 'maximum': 500},
                                                       'offset': {'type': 'integer', 'minimum': 0, 'maximum': 5000},
                                                       'endpoint_id': {'type': 'string', 'pattern': '^[A-Za-z0-9_.:/-]{1,200}$'}}}}}


SITE = {'type': 'string', 'minLength': 3, 'maxLength': 200}
# Another computer's Retis MAS Manager, as its Bonjour advert names it (phemacast.network.paired MANAGER_ID).
MANAGER = {'type': 'string', 'pattern': '^[A-Za-z0-9_-]{8,80}$'}
# Where `mas_notify` sends: a kind (phemacast/core/notices.py DESTINATIONS) or the delivery agent's id for one of the
# owner's linked destinations; never an address.
DESTINATION = {'anyOf': [{'enum': list(notices.DESTINATIONS)}, {'type': 'string', 'pattern': notices.DESTINATION_ID.pattern}]}
# Plaza names a device by an opaque handle that differs on every agent (prompits/core/pipeline_access.py HANDLE).
RELAY_DEVICE = {'type': 'string', 'pattern': '^[0-9a-f]{32}$'}
# A Plaza agent by its exact id, as Plaza's directory search answers it.
PLAZA_AGENT = {'type': 'string', 'pattern': '^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$'}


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
    # The settings form's folder browser: one folder of this computer (home when none is named), its subfolders and
    # where to start from; and the options a choice lists from this computer (a project's branches, the components
    # here) for the values the form holds now. Alvin, 2026-12-14: "browse the folder no manual input. also all text
    # fields which can be selected". Only the owner on this computer asks (OWNER_OPERATIONS).
    # With `files`, a folder's files too, for choosing one to send to the owner's other computer.
    # `hidden`: also the folders whose names start with "." (Alvin, 2026-12-15: "Add a show-hidden box").
    'mas_folders': record({'path': {'type': 'string', 'minLength': 1, 'maxLength': 1000}, 'files': {'type': 'boolean'},
                           'hidden': {'type': 'boolean'}}),
    'mas_setting_options': record({'component': COMPONENT, 'field': {'type': 'string', 'pattern': '^[a-z][a-z0-9_]{0,39}$'},
                                   # an entry's choice, or one in the entry's own list ('channels.room')
                                   'item': {'type': 'string', 'pattern': '^[a-z][a-z0-9_]{0,39}(\\.[a-z][a-z0-9_]{0,39})?$'},
                                   'values': {'type': 'object', 'maxProperties': MAX_FIELDS}, 'language': LANGUAGE,
                                   # the form's Refresh: the component reads again now what it lists
                                   'refresh': {'type': 'boolean'}},
                                  ['component', 'field']),
    # A row a component lists on its settings form that the owner chose to fix now (the form's popup; Alvin, 2026-12-19:
    # "it should popup a dialog to ask user if want to solve now, not just display it"): the rows by the keys the
    # component listed them with, and what it said it did.
    'mas_setting_fix': record({'component': COMPONENT, 'field': {'type': 'string', 'pattern': '^[a-z][a-z0-9_]{0,39}$'},
                               'fix': {'type': 'string', 'pattern': '^[a-z][a-z0-9_-]{0,39}$'},
                               'rows': {'type': 'array', 'minItems': 1, 'maxItems': 50,
                                        'items': {'type': 'string', 'minLength': 1, 'maxLength': 200}},
                               'language': LANGUAGE},
                              ['component', 'field', 'fix', 'rows']),
    # Paired devices (devices.py, door.py): the owner's decisions, on this computer only. A device is paired or it
    # isn't (the open version, Alvin, 2026-12-06).
    'mas_devices': record({'language': LANGUAGE}),
    # Another computer's Manager may be approved both ways, and allowed to send files here (Alvin, 2026-12-15: "Build,
    # both ways preset, and make file transfer allowed").
    'mas_device_approve': record({'device': DEVICE, 'role': ROLE, 'both': {'type': 'boolean'}, 'files': {'type': 'boolean'}},
                                 ['device']),
    'mas_device_files': record({'device': DEVICE, 'on': {'type': 'boolean'}}, ['device', 'on']),
    # Pair back again with a computer approved both ways, when that didn't go through the first time.
    'mas_device_pair_back': record({'device': DEVICE}, ['device']),
    # The AssetStorage on this computer that keeps the files your other computers send (None: the only one installed).
    'mas_files_to': record({'component': {'anyOf': [COMPONENT, {'type': 'null'}]}}, ['component']),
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
    # The Plaza agents the owner lets use a component this computer shares on Plaza (B1, Alvin, 2026-12-11), such as the
    # site's Order Processor sending orders to Local Virtual Venue: find one by its name, list them, let one in or out.
    # Plaza keeps them, as the owner's role for the component (plaza_link.py AGENT_ROLE); such an agent also asks under
    # Devices on Plaza at its first call. On this computer only.
    'mas_relay_agents': record({'site': SITE}, ['site']),
    'mas_relay_agent_find': record({'site': SITE, 'text': {'type': 'string', 'minLength': 2, 'maxLength': 80}}, ['site', 'text']),
    'mas_relay_agent': record({'site': SITE, 'component': COMPONENT, 'agent': PLAZA_AGENT, 'on': {'type': 'boolean'}},
                              ['site', 'component', 'agent', 'on']),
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
    # Release 0.3 #2 (docs/plans/release-0.3-2-delivery.md): it may also go to the owner's phone and, through this
    # computer's Plaza link and the site's delivery agent, to the LINE users and email addresses the
    # owner linked there. The caller names kinds or the delivery agent's ids for them, never an address. Off the
    # computer it carries the lower of `style` and `cap` (the most the notice's sources let leave), using `brief` for
    # a short message; a caller that doesn't say what its sources allow sends nothing of the notice. `account` and
    # `site` come only from the Terminal: the window whose run made the notice, which must be the link's own.
    'mas_notify': record({'sender': COMPONENT, 'title': {'type': 'string', 'minLength': 1, 'maxLength': 80},
                          'body': {'type': 'string', 'maxLength': 240},
                          'destinations': {'type': 'array', 'minItems': 1, 'maxItems': 12, 'uniqueItems': True,
                                           'items': DESTINATION},
                          'style': {'enum': list(notices.STYLES)}, 'cap': {'enum': list(notices.STYLES)},
                          'brief': record({'title': {'type': 'string', 'minLength': 1, 'maxLength': 80},
                                           'body': {'type': 'string', 'maxLength': 240}}, ['title']),
                          'account': {'type': 'string', 'pattern': '^[A-Za-z0-9_.:@-]{1,128}$'}, 'site': SITE},
                         ['sender', 'title']),
    # The destinations the owner linked at the site's delivery agent (kind, a masked label, state and its id), read
    # through the link, so a view here offers only those. Only programs on this computer ask.
    'mas_notify_destinations': record({'sender': COMPONENT}, ['sender']),
    # A read through this computer's Plaza link for a program here (Alvin, 2026-12-03: "Yes, add the read"): the
    # Data Consultants' published mappings, or the model definitions they name; and (2026-12-14) the sources each
    # linked site lists that publish a live stream for a person's own key, and one such source's published card and API
    # description (`spec`). Free, read-only, never kept here; only programs on this computer ask, never a paired device
    # or Plaza.
    'mas_read_plaza': {**record({'sender': COMPONENT, 'read': {'enum': ['mappings', 'models', 'plan', 'calculate', 'sources', 'spec']},
                                 'refs': {'type': 'array', 'maxItems': 8, 'items': MODEL_REF},
                                 'request': {'type': 'object'}}, ['sender', 'read']),
                       # A plan and a calculation each name exactly what they ask for; the two reads before name nothing.
                       'allOf': [{'if': {'properties': {'read': {'const': 'plan'}}},
                                  'then': {'required': ['request'], 'properties': {'request': PLAN_REQUEST}}},
                                 {'if': {'properties': {'read': {'const': 'calculate'}}},
                                  'then': {'required': ['request'], 'properties': {'request': CALCULATE_REQUEST}}},
                                 {'if': {'properties': {'read': {'const': 'spec'}}},
                                  'then': {'required': ['request'], 'properties': {'request': SPEC_REQUEST}}},
                                 {'if': {'properties': {'read': {'enum': ['mappings', 'models', 'sources']}}},
                                  'then': {'not': {'required': ['request']}}}]},
    # The owner's other computers, paired with this Manager on this network (computers.py; Alvin, 2026-12-11, "Pair the
    # Managers"): the Managers found here and those asked or paired, asking one to pair (its owner approves the code
    # there), and forgetting one. The owner's, on this computer.
    'mas_computers': record({}),
    'mas_computer_pair': record({'manager': MANAGER}, ['manager']),
    'mas_computer_forget': record({'manager': MANAGER}, ['manager']),
    # The owner confirms here a pairing this Manager asked for, having seen the same code on that computer's page (P4
    # security review, finding 12): until then programs here reach nothing there.
    'mas_computer_confirm': record({'manager': MANAGER}, ['manager']),
    # The owner sends a file of this computer to a paired computer that takes files from it (files.py).
    'mas_computer_send_file': record({'manager': MANAGER, 'path': {'type': 'string', 'minLength': 1, 'maxLength': 1000}},
                                     ['manager', 'path']),
    # For a program here: every agent those computers share with this one, and one of the operations an agent there
    # lists for its peers, sent through the pairing, whichever agent it is (Alvin, 2026-12-13, "any agent can talk to
    # agents on other computers"). Only programs on this computer ask, never a paired device or Plaza; nothing of it is
    # kept here. A call goes only for a sender that declares the operation it calls (`meta.remote_calls` in the
    # descriptor it serves this computer; P4 security review, finding 11); the listing stays open to every program here.
    # The listing also says how each paired computer is reached now (`computers`: 'network', 'pipeline' or 'offline' with
    # when it last answered; Files' place menu, release 0.3.5).
    'mas_remote_components': record({'sender': COMPONENT, 'components': {'type': 'array', 'maxItems': 16, 'items': COMPONENT}},
                                    ['sender']),
    'mas_remote_call': record({'sender': COMPONENT, 'computer': MANAGER, 'component': COMPONENT,
                               'operation': {'type': 'string', 'pattern': '^[a-z][a-z0-9_]{0,63}$'},
                               # At most 32 fields here, and 64 KB in all at the call (computers.MAX_PARAMETERS).
                               'parameters': {'type': 'object', 'maxProperties': 32}},
                              ['sender', 'computer', 'component', 'operation']),
    # For a program here that lists `send_file` among its remote calls: one of this computer's files to a paired
    # computer that takes files from this one (files.py), such as a session's attachment a coding consultant carries.
    'mas_file_send': record({'sender': COMPONENT, 'computer': MANAGER,
                             'path': {'type': 'string', 'minLength': 1, 'maxLength': 1000},
                             'note': {'type': 'string', 'maxLength': 500}}, ['sender', 'computer', 'path']),
    # For a program here that is a child agent of this computer's Plaza links (child_agents.py; Alvin, 2026-12-16): one
    # pulse of an agent on a linked site, called as itself or as one of the children it reported, with no person. It
    # calls only the pulses it declares (`meta.child_calls`), and `note` says who it is: signed for this exact call with
    # the key its MAS Manager started it with. `site` picks one linked site; without it, the first that publishes the
    # agent. Without `agent`, the agent each site's Plaza trusts for this computer that offers `pulse` (one narrowed
    # search, such as a site's Forum for `forum_console`). Only programs on this computer ask, never a paired device or
    # Plaza.
    'mas_child_call': record({'sender': COMPONENT, 'child': {'type': 'string', 'minLength': 1, 'maxLength': 1024,
                                                             'pattern': '^[a-z0-9][a-z0-9-]{0,62}(/[a-z0-9][a-z0-9-]{0,62})*$'},
                              'site': SITE, 'agent': PLAZA_AGENT,
                              'pulse': {'type': 'string', 'pattern': '^[a-z][a-z0-9_]{0,63}$'},
                              'params': {'type': 'object', 'maxProperties': 32},
                              'note': {'type': 'string', 'minLength': 1, 'maxLength': 2000}},
                             ['sender', 'pulse', 'note']),
    # The sites a program here may call through as itself or a child (`mas_child_call`): those this computer is connected
    # to now, while the owner shares the program on Plaza. Signed like a call (Alvin, 2026-12-19: "mas manager should not
    # linked to forum, just discover and join. try to discover from plaza").
    'mas_child_sites': record({'sender': COMPONENT, 'note': {'type': 'string', 'minLength': 1, 'maxLength': 2000}},
                              ['sender', 'note']),
}
# Only the owner, on this computer, decides who pairs and what is shared; the door never runs these for a device.
OWNER_OPERATIONS = frozenset({'mas_devices', 'mas_device_approve', 'mas_device_deny', 'mas_device_revoke',
                              'mas_device_rename', 'mas_notice_seen', 'mas_sharing', 'mas_component_share',
                              'mas_plaza_connect', 'mas_plaza_disconnect', 'mas_plaza_location', 'mas_plaza_share',
                              'mas_manager_name', 'mas_folders', 'mas_setting_options', 'mas_setting_fix',
                              'mas_relay_devices', 'mas_relay_device', 'mas_relay_limit',
                              'mas_computers', 'mas_computer_pair', 'mas_computer_forget', 'mas_computer_confirm',
                              'mas_computer_send_file', 'mas_device_files', 'mas_device_pair_back', 'mas_files_to',
                              'mas_relay_agents', 'mas_relay_agent_find', 'mas_relay_agent'})
# The Sharing tab's relay devices and agents: Plaza's, asked as the owner through this computer's link (never through
# the door).
RELAY_OPERATIONS = frozenset({'mas_relay_devices', 'mas_relay_device', 'mas_relay_limit',
                              'mas_relay_agents', 'mas_relay_agent_find', 'mas_relay_agent'})
# Asked only by programs on this computer (127.0.0.1), never through the door or Plaza.
LOCAL_OPERATIONS = frozenset({'mas_notify', 'mas_notify_destinations', 'mas_read_plaza', 'mas_terminal_key', 'mas_remote_components', 'mas_remote_call',
                              'mas_file_send', 'mas_child_call', 'mas_child_sites'})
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
