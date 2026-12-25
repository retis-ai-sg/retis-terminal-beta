"""Expose selected Pulser operations as a local resource this computer's Terminal uses (no pairing)."""
import copy

from fastapi import HTTPException
from starlette.concurrency import run_in_threadpool

from .resource_install import MAX_REQUEST_BYTES, install_local_resource

# Card entries a pulser that is also a data source publishes about itself (its source id and its spec's hash), so
# this computer's Terminal lists it as a source and a model planner can plan for it (phemacast.core.model_plans).
SOURCE_META = ('data_source', 'spec_snapshot')


def install_pulser_local(pulser, *, views=None, phemas=None, handlers=None, streams=None, max_request=MAX_REQUEST_BYTES):
    """`views` (release digest -> folder) serves the pulser's agent views; the card's `phemacast_agent_views`
    catalog is described with them. `phemas` (id -> {name, revision, phema}) are Phemas the pulser ships, which
    the Terminal keeps in its own library. A pulser whose card describes it as a data source (SOURCE_META) is
    described with that too. `handlers` (operation -> async (parameters, caller)) and `streams` (operation -> async
    generator of (parameters, caller)) are operations of its own beside its shared pulses, which get who asked (the
    Manager's word, `service.py`); they run only while local execution is allowed. `max_request` is the largest call it
    takes, in bytes."""
    config = pulser.raw_config.get('local_network')
    if not config:
        return None
    allowed = set(config.get('pulses', []))
    # What a paired device may do here, as Retis MAS Manager decides it (phemacast/network/paired.py): groups of this
    # resource's operations ({name, description, operations, level: read|write}), from its local configuration or its
    # class. Only in this computer's descriptor, never on a Plaza card. A declaration that isn't valid stops the start.
    groups = copy.deepcopy(config.get('permission_groups') or getattr(pulser, 'LOCAL_PERMISSION_GROUPS', None) or [])
    if groups:
        from prompits.core.access_roles import normalize_groups
        normalize_groups(groups)
    # The operations only its owner uses (Retis MAS Manager's `admin_operations`): this computer and the owner's own
    # account through Plaza. Every other operation is every paired device's once the owner shares the component (the
    # open version, Alvin, 2026-12-06).
    admin = list(config.get('admin_operations') or getattr(pulser, 'LOCAL_ADMIN_OPERATIONS', None) or [])
    # The operations a program on one of the owner's other computers may call through that computer's Retis MAS
    # Manager, paired with this one (`peer_operations`, its `mas_remote_call`), which this computer's Manager also opens
    # to every device paired with it while the component is shared: none unless declared, never all of its owner-only
    # ones, and never one that changes stores, keys, sharing, or trust and approval decisions.
    peer = list(config.get('peer_operations') or getattr(pulser, 'LOCAL_PEER_OPERATIONS', None) or [])
    # The operations it calls on the owner's other computers through this computer's Retis MAS Manager
    # (`remote_calls`, the Manager's `mas_remote_call`, which sends only those for it): none unless declared.
    remote = [str(name) for name in config.get('remote_calls') or getattr(pulser, 'LOCAL_REMOTE_CALLS', None) or []][:16]
    # Whether it sends files of this computer to the owner's other computers (the Manager's `mas_file_send`): no unless
    # it says so.
    sends_files = config.get('sends_files') is True
    # The pulses it calls on a linked site as itself, or as one of its child agents (`child_calls`, the MAS Manager's
    # `mas_child_call`, which sends only those for it), and the child agents it runs (`children`: {key, name, kind}, each
    # key relative to this component; AGENTS.md "Child agents"): none unless declared.
    child_calls = [str(name) for name in config.get('child_calls') or getattr(pulser, 'LOCAL_CHILD_CALLS', None) or []][:16]
    children = [{field: str(row[field]) for field in ('key', 'name', 'kind') if field in row}
                for row in config.get('children') or getattr(pulser, 'LOCAL_CHILDREN', None) or [] if isinstance(row, dict)]
    # How long an operation of its own may take, in seconds, where that is longer than usual (`operation_seconds`:
    # {operation: seconds}): this computer's programs wait that long for it (client.call_seconds).
    slow = {str(name): value for name, value in (config.get('operation_seconds') or {}).items()
            if type(value) in (int, float) and value > 0}
    # Its streams that start work or change what it keeps (Retis MAS Manager's `write_streams`): a device needs Write
    # for them. Every other stream is a read.
    writing = [name for name in config.get('write_streams') or [] if name in (streams or {})]

    def describe():
        public_fields = {'name', 'description', 'input_schema', 'output_schema', 'tags'}
        # Its own operations that are also pulses on its card are described like the shared ones.
        described = allowed | (set(handlers or {}) | set(streams or {}) if config.get('allowExecution') else set())
        pulses = [
            {k: v for k, v in p.items() if k in public_fields}
            for p in pulser.supported_pulses if p.get('name') in described]
        meta = {'supported_pulses': pulses}
        card = (getattr(pulser, 'agent_card', None) or {}).get('meta') or {}
        meta.update({key: copy.deepcopy(card[key]) for key in SOURCE_META if isinstance(card.get(key), dict)})
        catalog = card.get('phemacast_agent_views')
        if views is not None and catalog:
            meta['phemacast_agent_views'] = catalog
        if groups:
            meta['permission_groups'] = copy.deepcopy(groups)
        if admin:
            meta['admin_operations'] = list(admin)
        if peer:
            meta['peer_operations'] = list(peer)
        if remote:
            meta['remote_calls'] = list(remote)
        if sends_files:
            meta['sends_files'] = True
        if child_calls:
            meta['child_calls'] = list(child_calls)
        if children:
            meta['children'] = copy.deepcopy(children)
        if slow:
            meta['operation_seconds'] = dict(slow)
        if writing:
            meta['write_streams'] = list(writing)
        return {'name': pulser.name, 'pulses': pulses, 'meta': meta}

    async def schema(parameters, caller):
        return describe()

    async def fetch(parameters, caller):
        if not config.get('allowExecution'):
            raise HTTPException(403, 'Local execution is disabled.')
        if set(parameters) != {'pulse_name', 'params'} or parameters.get('pulse_name') not in allowed or not isinstance(parameters.get('params'), dict):
            raise HTTPException(422, 'Select a shared pulse and its parameters.')
        params = parameters['params']
        if any(k in params for k in ('api_key', 'openai_api_key', '_caller', 'auth_context', 'caller_user_token')):
            raise HTTPException(422, 'Provider credentials and caller overrides are not accepted.')
        # A pulser that keeps a record of who asked (Local AssetStorage's audit trail) gets the Manager's word with the
        # call; the others run as before.
        own = getattr(pulser, 'local_pulse_data', None)
        if callable(own):
            return await run_in_threadpool(own, params, parameters['pulse_name'], dict(caller or {}))
        return await run_in_threadpool(pulser.get_pulse_data, input_data=params, pulse_name=parameters['pulse_name'])

    own, handlers = handlers or {}, {'schema_query': schema, 'fetch': fetch}
    # Terminal pulse execution addresses operations by the advertised pulse name.
    # Keep the generic fetch envelope for direct local clients as well.
    if config.get('allowExecution'):
        for pulse_name in allowed:
            if pulse_name in handlers:
                raise ValueError('Shared pulse name conflicts with a local-resource operation.')
            async def execute(parameters, caller, pulse_name=pulse_name):
                return await fetch({'pulse_name': pulse_name, 'params': parameters}, caller)
            handlers[pulse_name] = execute
        for name, handler in own.items():
            if name in handlers:
                raise ValueError('A local operation conflicts with a shared pulse or another operation.')
            handlers[name] = handler
    return install_local_resource(pulser.app, config, describe, handlers, views=views, phemas=phemas,
                                  streams=dict(streams or {}) if config.get('allowExecution') else None,
                                  max_request=max_request)
