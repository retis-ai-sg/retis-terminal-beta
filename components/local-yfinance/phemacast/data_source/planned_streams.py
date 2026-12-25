"""A data source's live stream of a model it pins, mapped by the Data Consultant's plan.

A vendor may stream the same reply its request answers with (a quote, sent again at each trade). Such a source knows no
model here either (planned_models.py): the Consultant's plan for the listings subscribed to says how one reply becomes a
row, and each message is read with it. Where the vendor's messages are written another way than that reply, the plan's
call names the mapping that reads them (`stream`). A subscription reads the plan once, when it opens, so a changed recipe reaches it at
its next connection.
"""
from __future__ import annotations

import copy
import time
from typing import Any, Dict, List, Mapping, Optional

from phemacast.core import model_plans

from .planned_models import PlannedModels, plain


class PlannedStream:
    """One subscription: its listings' rows from the vendor's messages, and the `model-stream/1` envelope around them."""

    def __init__(self, models: PlannedModels, schema: str, instruments: List[str]):
        self.entry = next((entry for entry in models.entries.values() if entry['schema'] == schema), None)
        if self.entry is None:
            raise ValueError('The requested canonical model is not installed on this source.')
        planner = models.planner()
        self.source_id = models.source_id
        self.model = models.definition(planner, self.entry)
        self.plan: Dict[str, Any] = {}
        self.calls: Dict[str, Mapping[str, Any]] = {}
        for first in range(0, len(instruments), model_plans.MAX_INSTRUMENTS):  # a stream may follow more than one plan covers
            plan = models.plan(planner, self.entry, {'instruments': list(instruments[first:first + model_plans.MAX_INSTRUMENTS])})
            self.plan = {**plan, 'mappings': {**self.plan.get('mappings', {}), **plan['mappings']}}
            for call in plan['calls']:
                self.calls.setdefault(call['instrument'], call)

    def row(self, instrument: str, message: Mapping[str, Any]) -> Optional[Dict[str, Any]]:
        """The row a message gives of one listing; None when the plan does not cover the listing."""
        call = self.calls.get(instrument)
        if call is None:
            return None
        call = {**call, 'mapping': call.get('stream') or call['mapping']}
        found = model_plans.call_rows(self.plan, call, {'status': 'completed', 'payload': {'data': plain(message)}})['rows']
        given = self.plan['mappings'][call['mapping']]['fields']
        return {name: found[-1].get(name) for name in given} if found else None

    def event(self, event: Mapping[str, Any], stream_id: str) -> Dict[str, Any]:
        """A stream's event with its rows as the pinned model's, by exact reference.

        It names no lineage for each field: the source, the receive time and the model, which fixes what each field means,
        are here once, and a row has its own time, unit and empty fields. Written out for every field of every row, that was
        most of an event, and readers refuse one over 500,000 characters."""
        rows = event['rows']
        envelope = {
            'schema': 'model-stream/1', 'modelRef': copy.deepcopy(self.entry['modelRef']),
            'mappingRefs': [copy.deepcopy(self.entry['mappingRef'])], 'streamId': stream_id, 'sequence': event['sequence'],
            'kind': 'snapshot' if event.get('snapshot', True) else 'delta', 'keys': list(self.plan['join']['key']),
            'identityDimensions': [name for name in ('currency',) if name in self.model['fields']], 'payload': rows, 'sourceId': self.source_id,
            'eventAt': max((row.get('observedAt') or '' for row in rows), default='') or None, 'receivedAt': time.time(),
            'replay': False, 'resynchronize': 'snapshot-on-gap'}
        return {**event, 'canonical_stream': envelope}
