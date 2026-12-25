"""A Data Source that knows no canonical model: it answers model requests from the Data Consultant's plans.

It pins, in its own package, the models it answers and the exact mapping the Consultant publishes for each
(catalogs/<source>/models.json, written by scripts/pin_source_models.py). Asked for one, it has the Consultant plan the
request, makes the vendor calls the plan names and maps the replies as the plan says (phemacast/data_source/
planned_models.py). A source that answers no canonical model derives from source_base.AbstractDataSource alone."""
from __future__ import annotations

import copy
from dataclasses import replace
from functools import cached_property
import json
from pathlib import Path
import re
import time
from typing import Any, Dict, Mapping

from phemacast.data_source.planned_models import PlannedModels, model_history
from phemacast.data_source.endpoint_specs import EndpointExecutionResult, EndpointSpec

from .source_base import AbstractDataSource


class PlannedDataSource(AbstractDataSource):
    # How long a table of every listing, read by an endpoint that takes no parameter, answers further model requests.
    TABLE_SECONDS = 0
    # How the vendor asks for a window of history, for a source that pins a history model: its names for `start`, `end` and
    # `interval`, its `intervals`, the `default_interval`, and `date_only` when it takes days. Empty: the card offers no
    # binding for that model.
    MODEL_HISTORY: Mapping[str, Any] = {}

    @cached_property
    def _kept_tables(self) -> Dict[str, tuple]:
        return {}

    @cached_property
    def planned_models(self) -> PlannedModels:
        pins = Path(__file__).resolve().parents[1] / "catalogs" / self.vendor_id / "models.json"
        return PlannedModels(self.vendor_id, json.loads(pins.read_text(encoding="utf-8")), self.model_planner)

    def model_planner(self) -> Any:
        """Where the plans and the models' definitions come from. A site's source asks the Data Consultant and Plaza
        itself (scaffold/hosted.py). On its owner's computer the Retis MAS Manager that runs it asks for it."""
        hosted = getattr(super(), "model_planner", None)
        if hosted is not None:
            return hosted()
        from phemacast.network.manager_reads import ManagerReads
        return ManagerReads("local-" + self.vendor_id)

    def answered_models(self, endpoint: EndpointSpec | None = None) -> list[Dict[str, Any]]:
        """The models it pins, or those one of its endpoints gives fields of."""
        return self.planned_models.support(endpoint.endpoint_id if endpoint is not None else None)

    def _model_history_inputs(self) -> list[Dict[str, Any]]:
        """The binding of the history model it pins, for a form that asks for a window. The pins say which of the model's
        fields the form may read (`history`)."""
        entry = next((entry for entry in self.planned_models.entries.values() if entry.get("history")), None)
        if entry is None or not self.MODEL_HISTORY:
            return []
        return [model_history(copy.deepcopy(entry["modelRef"]), entry["history"]["fields"], self.MODEL_HISTORY)]

    def execute_model(self, request: Mapping[str, Any], auth_context: Mapping[str, Any]) -> Dict[str, Any]:
        """Its answer to a model request; its vendor's own models and those a site's owner installed as any source."""
        if not self.planned_models.answers(request.get("target_model")):
            return super().execute_model(request, auth_context)
        self._check_bindings(request.get("model_request"))
        answer = self.planned_models.answer(request, lambda endpoint_id, parameters: self._planned_call(
            endpoint_id, parameters, auth_context))
        return {**answer, "source": self._public_source(), "backend_id": self.vendor_id}

    def _check_bindings(self, query: Any) -> None:
        """Refuse a listing bound to a vendor symbol of a type this source doesn't take, instead of asking for another."""
        bindings = query.get("instrumentBindings") if isinstance(query, Mapping) else None
        if bindings is None:
            return
        accepted = self._symbology["input_types"] or self._symbology["output_types"]
        instruments, bound = query.get("instruments"), {}
        if not isinstance(bindings, list) or not isinstance(instruments, list) or len(bindings) != len(instruments):
            raise ValueError("Provide one source symbol binding per requested instrument.")
        for binding in bindings:
            if (not isinstance(binding, dict) or set(binding) != {"instrument", "symbol", "type"} or binding["instrument"] not in instruments
                    or binding["instrument"] in bound or binding["type"] not in accepted or not isinstance(binding["symbol"], str)
                    or not re.fullmatch(r"[A-Za-z0-9.^=_/-]{1,80}", binding["symbol"])):
                raise ValueError("Invalid source symbol binding or unsupported identifier type.")
            bound[binding["instrument"]] = binding["symbol"]
        if len(set(bound.values())) != len(bound):
            raise ValueError("Multiple listings map to the same source symbol.")

    def _planned_call(self, endpoint_id: str, parameters: Mapping[str, Any], auth_context: Mapping[str, Any]) -> EndpointExecutionResult:
        """One vendor call a plan names, made as any data_fetch of that endpoint is; a failure is its result. The plan
        may come from a newer Data Consultant than this copy of the source, so the copy checks it against its own spec."""
        try:
            endpoint = self.resolve_endpoint(endpoint_id=endpoint_id)
            unknown = sorted(set(parameters) - {parameter.name for parameter in endpoint.parameters})
            if unknown:
                raise ValueError("This copy of the source does not take " + ", ".join(unknown) + ". Update it, then try again.")
            if not self.is_endpoint_executable(endpoint):
                raise ValueError("Required source operation is unavailable: " + endpoint_id)
            whole = self.TABLE_SECONDS and not endpoint.parameters
            read, kept = self._kept_tables.get(endpoint_id, (0.0, None)) if whole else (0.0, None)
            if kept is not None and time.monotonic() - read < self.TABLE_SECONDS:
                return kept
            result = self.execute_endpoint(endpoint, parameters, auth_context)
            if whole and result.status == "completed":
                self._kept_tables[endpoint_id] = (time.monotonic(), replace(result, cost={}))
        except Exception as exc:
            result = EndpointExecutionResult(status="failed", endpoint_id=endpoint_id, error=str(exc))
        self._record_data_access_result(result)
        return result
