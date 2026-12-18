"""Local Graph: Graph View's owner, a Retis MAS Manager component on the person's own computer.

Alvin, 2026-12-11: "build a Graph View to view and explore graphe data. support multiple data format, neo4j browser
style", then "Local component" for where it runs (plan: docs/plans/graph-view.md). It serves Graph View's release and
Phema and answers its one pulse, `graph_view`. Files the person opens are read in the view's own frame and never
reach it. For graphs kept in AssetStorage it answers with data requests the person's Terminal runs on their account
(assets.py), and holds what comes back only for the call. It keeps no user data, never registers with Plaza and calls
no other agent.
"""
from __future__ import annotations

from typing import Any, Dict

from fastapi import HTTPException
from phemacast.agents.pulser import Pulser
from phemacast.core.data_requests import REQUEST, SUPPLIED

from . import assets, contracts

NAME = 'Local Graph'
DESCRIPTION = ('Graph View on this computer: open graph files (Neo4j JSON and Cypher results, GraphML, GEXF, GML, DOT, '
               'CSV, d3 JSON) and graphs kept in AssetStorage, and explore them Neo4j Browser style. Nothing is kept.')


def envelope(parameters: Any) -> Dict[str, Any]:
    """`graph_view`: {operation, parameters, request_key} -> {response | error, channel_receipt}, or the data request
    the Terminal must run first (it then calls again with `supplied_data` beside the three)."""
    try:
        data = contracts.check(parameters, contracts.ENVELOPE)
    except ValueError as error:
        raise HTTPException(422, 'Give an operation, its parameters and a request key: ' + str(error)[:200]) from None
    receipt, operation = data['request_key'], data['operation']
    if operation not in contracts.OPERATIONS:
        return {'error': 'Local Graph has no operation ' + operation[:60] + '.', 'channel_receipt': receipt}
    try:
        inner = contracts.check(data['parameters'], contracts.OPERATIONS[operation])
    except ValueError as error:
        return {'error': str(error)[:300], 'channel_receipt': receipt}
    # A save makes one new graph however many rounds the Terminal takes: its request key names it.
    inner['_request'] = receipt
    try:
        answer, pending = assets.run(operation, inner, data.get(SUPPLIED))
    except assets.Unavailable as error:
        return {'error': str(error)[:300], 'channel_receipt': receipt}
    if pending:
        return {'schema': REQUEST, 'requests': pending}
    return {'response': answer, 'channel_receipt': receipt}


class LocalGraph(Pulser):
    # What a paired device may do with Local Graph (phemacast/network/paired.py): use Graph View, which reads and
    # writes AssetStorage only through that device's own Terminal. Only in this computer's descriptor.
    LOCAL_PERMISSION_GROUPS = [
        {'name': 'Explore graphs', 'level': 'read',
         'description': "Use Graph View; graphs in AssetStorage are read and saved through the device's own Terminal.",
         'operations': [contracts.PULSE]},
    ]

    def __init__(self, config, **kwargs):
        config = {**dict(config), 'supported_pulses': [contracts.definition()], 'role': 'graph'}
        kwargs.setdefault('auto_register', False)
        super().__init__(config=config, **kwargs)

    def get_pulse_data(self, input_data=None, pulse_name=None, pulse_address=None, output_schema=None):
        name = pulse_name or (pulse_address.split(':', 1)[-1] if pulse_address else '')
        if name != contracts.PULSE or not isinstance(input_data, dict):
            raise HTTPException(422, 'Local Graph answers only graph_view, with object input.')
        return envelope({key: value for key, value in input_data.items() if key != '_caller'})


__all__ = ['DESCRIPTION', 'LocalGraph', 'NAME', 'envelope']
