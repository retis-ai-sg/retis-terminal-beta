"""Expose selected Pulser operations as a local resource this computer's Terminal uses (no pairing)."""
import copy

from fastapi import HTTPException
from starlette.concurrency import run_in_threadpool

from .service import install_local_resource

# Card entries a pulser that is also a data source publishes about itself (its source id and its spec's hash), so
# this computer's Terminal lists it as a source and a model planner can plan for it (phemacast.core.model_plans).
SOURCE_META = ('data_source', 'spec_snapshot')


def install_pulser_local(pulser, *, views=None, phemas=None):
    """`views` (release digest -> folder) serves the pulser's agent views; the card's `phemacast_agent_views`
    catalog is described with them. `phemas` (id -> {name, revision, phema}) are Phemas the pulser ships, which
    the Terminal keeps in its own library. A pulser whose card describes it as a data source (SOURCE_META) is
    described with that too."""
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

    def describe():
        public_fields = {'name', 'description', 'input_schema', 'output_schema', 'tags'}
        pulses = [
            {k: v for k, v in p.items() if k in public_fields}
            for p in pulser.supported_pulses if p.get('name') in allowed]
        meta = {'supported_pulses': pulses}
        card = (getattr(pulser, 'agent_card', None) or {}).get('meta') or {}
        meta.update({key: copy.deepcopy(card[key]) for key in SOURCE_META if isinstance(card.get(key), dict)})
        catalog = card.get('phemacast_agent_views')
        if views is not None and catalog:
            meta['phemacast_agent_views'] = catalog
        if groups:
            meta['permission_groups'] = copy.deepcopy(groups)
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
        return await run_in_threadpool(pulser.get_pulse_data, input_data=params, pulse_name=parameters['pulse_name'])

    handlers = {'schema_query': schema, 'fetch': fetch}
    # Terminal pulse execution addresses operations by the advertised pulse name.
    # Keep the generic fetch envelope for direct local clients as well.
    if config.get('allowExecution'):
        for pulse_name in allowed:
            if pulse_name in handlers:
                raise ValueError('Shared pulse name conflicts with a local-resource operation.')
            async def execute(parameters, caller, pulse_name=pulse_name):
                return await fetch({'pulse_name': pulse_name, 'params': parameters}, caller)
            handlers[pulse_name] = execute
    return install_local_resource(pulser.app, config, describe, handlers, views=views, phemas=phemas)
