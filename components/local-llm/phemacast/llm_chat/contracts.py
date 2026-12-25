"""Local Chat's one reference, `llm_local_chat`: an envelope {operation, parameters, request_key}.

Local LLM (phemacast/pulsers/local_chat.py) answers `{response, channel_receipt}`, or `{error, channel_receipt}` with a
message the page shows. `llm_chat_tool` may answer with a data request instead (phase 4, release 0.3 #4): the person's
Terminal runs one of its own tools, or fetches from their data sources, for a model's answer and calls again with
`supplied_data`.

The chat operations are for everyone Local LLM is switched on for; the administrators' ones (`ADMIN_OPERATIONS`) go under
Retis MAS Manager's `Manager: Configure`, so on the office network only this computer and Admin devices reach them, and
through Plaza only the computer owner's own account does (attas/mas_manager/door.py).
"""
from copy import deepcopy

PULSE = 'llm_local_chat'
REFERENCE = 'local-chat'
VIEW_ID = 'local-chat'
PHEMA_ID = 'local-chat'
# A question's answer piece by piece on /local/v2/stream, for AI apps and agents; the page reads it every 0.4 s instead.
STREAM = 'llm_chat_stream'
CHAT = ('llm_chat_start', 'llm_chat_read', 'llm_chat_stop', 'llm_chat_models', 'llm_chat_conversations',
        'llm_chat_conversation', 'llm_chat_delete',
        # Phases 1 to 3 (2026-12-09): versions, deleting a message, names, pins, export; system prompts, presets, each
        # person's instructions; documents and the office library.
        'llm_chat_version', 'llm_chat_delete_message', 'llm_chat_rename', 'llm_chat_pin', 'llm_chat_export',
        'llm_chat_setup', 'llm_chat_presets', 'llm_chat_instructions', 'llm_chat_attach', 'llm_chat_detach',
        'llm_chat_library',
        # Phase 4 (2026-12-09): pictures with a question, and the tools a model calls while it answers (the person's OK
        # when the settings ask for it, and a Terminal tool's data request carried by the page).
        'llm_chat_attach_image', 'llm_chat_drop_image', 'llm_chat_image', 'llm_chat_tool', 'llm_chat_tool_ok',
        # Release 0.3 #5 (2026-12-22): the person's own memory (memory.py).
        'llm_chat_memory',
        # Release 0.3 #10 (2026-12-22): what other agents on this computer keep, brought in (importer.py).
        'llm_chat_import')
# Start, read and stop are also Local LLM's own operations, beside the envelope.
DIRECT = ('llm_chat_start', 'llm_chat_read', 'llm_chat_stop')
ADMIN = ('llm_admin_overview', 'llm_admin_set_models', 'llm_admin_stop', 'llm_admin_people', 'llm_admin_delete_person',
         'llm_admin_log', 'llm_admin_log_entry', 'llm_admin_export', 'llm_admin_settings', 'llm_admin_presets',
         'llm_admin_preset_save', 'llm_admin_preset_delete', 'llm_admin_library', 'llm_admin_library_read')
ADMIN_OPERATIONS = tuple(f'{PULSE}:{name}' for name in ADMIN)
OPERATIONS = CHAT + ADMIN
REQUEST_KEY = {'type': 'string', 'minLength': 1, 'maxLength': 200}
# `supplied_data`: what the person's Terminal hands back when Local LLM answers `llm_chat_tool` with a data request
# (phemacast.core.data_requests): the Terminal runs the request, then calls again with its answers (phase 4).
ENVELOPE = {'type': 'object', 'additionalProperties': False, 'required': ['operation', 'parameters', 'request_key'],
            'properties': {'operation': {'enum': list(OPERATIONS)}, 'parameters': {'type': 'object'},
                           'request_key': deepcopy(REQUEST_KEY), 'supplied_data': {'type': 'object'}}}
PULSE_DEFINITION = {
    'party': 'System', 'name': PULSE, 'pulse_address': 'local://' + PULSE, 'tags': ['llm'], 'cost': 0,
    'description': "Local Chat: each person's conversations with the models on this computer, answered in turn, and "
                   'its administrators\' page.',
    'input_schema': deepcopy(ENVELOPE),
    'output_schema': {'type': 'object', 'properties': {'response': {'type': 'object'}, 'error': {'type': 'string'},
                                                       'channel_receipt': {'type': 'string'}}},
}
# What the states of an answer are called.
STATES = ('waiting', 'writing', 'done', 'stopped', 'error', 'gone')
