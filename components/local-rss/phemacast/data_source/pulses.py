"""The three pulses every data source answers, whatever its subject: what its vendor documents (`data_spec`), which of
it is there for a question (`data_availability`) and the data itself (`data_fetch`).

They describe what a source gives in its vendor's own names. What the names mean, how data from several vendors is made
alike and which source suits a question belong to the consultant that plans over the sources, and it publishes its own
pulses for them. `source_pulses(party)` gives the definitions as one party's sources publish them.
"""
from __future__ import annotations

import copy
from typing import Any, Dict

from .symbology import PUBLIC_SCHEMA as SOURCE_SYMBOLOGY_SCHEMA
from .timezones import TIMEZONE_SCHEMA

SOURCE_PIT_TYPE = "DataSource"

STRING = {"type": "string"}
INTEGER = {"type": "integer"}
NUMBER = {"type": "number"}
BOOLEAN = {"type": "boolean"}
OBJECT = {"type": "object"}
STRING_ARRAY = {"type": "array", "items": STRING}


DATA_ACCESS_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "properties": {
        "status": {
            "type": "string",
            "enum": ["ready", "authentication_required", "unavailable", "unknown"],
        },
        "fetch_ready": BOOLEAN,
        "attempt_ready": BOOLEAN,
        "access_mode": {"type": "string", "enum": ["data_source_pulse"]},
        "credential_required": BOOLEAN,
        "credential_configured": BOOLEAN,
        "verification": {
            "type": "string",
            "enum": ["public", "unverified", "verified", "failed", "preflight", "unknown"],
        },
        "verified_at": STRING,
        "reason": STRING,
    },
    "required": [
        "status",
        "fetch_ready",
        "attempt_ready",
        "access_mode",
        "credential_required",
        "credential_configured",
        "verification",
        "verified_at",
        "reason",
    ],
    "additionalProperties": False,
}


CONNECTIVITY_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "properties": {
        "status": {"type": "string", "enum": ["ready", "configured", "requires_configuration", "unavailable"]},
        "transport": STRING,
        "address": STRING,
        "practice_id": STRING,
        "pulse_name": STRING,
        "authentication": STRING,
        "configuration_required": STRING_ARRAY,
        "data_access": DATA_ACCESS_SCHEMA,
        "notes": STRING_ARRAY,
    },
    "required": ["status", "transport", "pulse_name"],
}


SOURCE_PUBLIC_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "properties": {
        "source_id": STRING,
        "source_name": STRING,
        "provider": STRING,
        "description": STRING,
        "connectivity": CONNECTIVITY_SCHEMA,
        "symbology": SOURCE_SYMBOLOGY_SCHEMA,
    },
    "required": ["source_id", "source_name", "provider", "description", "connectivity", "symbology"],
}


COST_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "properties": {
        "model": STRING,
        "amount": NUMBER,
        "currency": STRING,
        "unit": STRING,
        "provider_cost": STRING,
        "notes": STRING_ARRAY,
    },
    "required": ["model", "amount", "currency", "unit"],
}


# A field of the vendor's reply, as the vendor's schema names it (result_shape.fields_from_schema).
FIELD_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "properties": {
        "name": STRING,
        "path": STRING,
        "type": STRING,
        "description": STRING,
        "definition": STRING,
        "required": BOOLEAN,
        "schema": OBJECT,
    },
    "required": ["name", "type"],
}


ENDPOINT_PARAMETER_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "properties": {
        "name": STRING,
        "location": STRING,
        "description": STRING,
        "required": BOOLEAN,
        "schema": OBJECT,
        "default": {},
        "examples": {"type": "array"},
    },
    "required": ["name", "location", "required", "schema"],
}


ENDPOINT_SPEC_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "properties": {
        "endpoint_id": STRING,
        "vendor_id": STRING,
        "name": STRING,
        "description": STRING,
        "category": STRING,
        "transport": STRING,
        "operation": STRING,
        "parameters": {"type": "array", "items": ENDPOINT_PARAMETER_SCHEMA},
        "response_schema": OBJECT,
        "authentication": OBJECT,
        "cost": COST_SCHEMA,
        "quality": OBJECT,
        "documentation_url": STRING,
        "executable": BOOLEAN,
        "pulse_name": STRING,
        "source_pulse_name": STRING,
        "extensions": OBJECT,
    },
    "required": [
        "endpoint_id",
        "vendor_id",
        "name",
        "description",
        "category",
        "transport",
        "operation",
        "parameters",
        "response_schema",
        "authentication",
        "cost",
        "quality",
        "documentation_url",
        "executable",
    ],
}


DATA_SPEC_INPUT_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "properties": {
        "query": {
            "type": "string",
            "description": "Natural-language search across the source's documented endpoint specifications.",
        },
        "endpoint_id": {
            "type": "string",
            "description": "Exact endpoint identifier when a single known specification is requested.",
        },
        "limit": {"type": "integer", "minimum": 1, "maximum": 500},
    },
    "anyOf": [{"required": ["query"]}, {"required": ["endpoint_id"]}],
    "additionalProperties": False,
}


DATA_SPEC_OUTPUT_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "properties": {
        "query": STRING,
        "endpoint_id": STRING,
        "source": SOURCE_PUBLIC_SCHEMA,
        "endpoints": {"type": "array", "items": ENDPOINT_SPEC_SCHEMA},
        "count": INTEGER,
        "offset": {"type": "integer", "minimum": 0},
        "total": {"type": "integer", "minimum": 0},
        "snapshot": OBJECT,
        "warnings": STRING_ARRAY,
    },
    "required": ["query", "endpoint_id", "source", "endpoints", "count", "snapshot", "warnings"],
    "additionalProperties": False,
}


# A dataset as its source describes it: what the vendor documents, in the vendor's names.
DATASET_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "properties": {
        "dataset_id": STRING,
        "name": STRING,
        "description": STRING,
        "pulse_name": STRING,
        "source_pulse_name": STRING,
        "input_schema": OBJECT,
        "output_schema": OBJECT,
        "data_schema": OBJECT,
        "fields": {"type": "array", "items": FIELD_SCHEMA},
        "cost": COST_SCHEMA,
        "quality": OBJECT,
        "authentication": OBJECT,
        "entitlement": OBJECT,
        "sample_data": OBJECT,
        "tags": STRING_ARRAY,
        "coverage": OBJECT,
        "freshness": OBJECT,
        "caveats": STRING_ARRAY,
        "fetch_pulse": STRING,
        "executable": BOOLEAN,
    },
    "required": ["dataset_id", "name", "description", "pulse_name", "data_schema", "cost", "sample_data"],
}


DATA_AVAILABILITY_INPUT_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "properties": {
        "query": {
            "type": "string",
            "description": "Natural-language question about data available from this source.",
        },
        "use_case": STRING,
        "fields": STRING_ARRAY,
        "preferences": {
            "type": "object",
            "description": "`catalog_sync` with an empty query asks for the whole catalog; `catalog_fingerprints` names the "
                           "one the caller already has.",
        },
        "limit": {"type": "integer", "minimum": 1},
    },
    "required": ["query"],
    "additionalProperties": False,
}


DATA_AVAILABILITY_OUTPUT_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "properties": {
        "query": STRING,
        "source": SOURCE_PUBLIC_SCHEMA,
        "available": BOOLEAN,
        "datasets": {"type": "array", "items": DATASET_SCHEMA},
        "count": INTEGER,
        "match_reason": STRING,
        "catalog_fingerprint": {
            "type": "string",
            "description": (
                "Stable digest of the source catalog and public connectivity profile. "
                "Consultants use it to skip rebuilding unchanged retrieval memory."
            ),
        },
        "catalog_not_modified": {
            "type": "boolean",
            "description": (
                "True when the caller supplied the current catalog fingerprint and "
                "the source intentionally omitted unchanged datasets."
            ),
        },
        "as_of": {"type": "string", "format": "date-time"},
        "warnings": STRING_ARRAY,
    },
    "required": [
        "query",
        "source",
        "available",
        "datasets",
        "count",
        "as_of",
        "warnings",
    ],
    "additionalProperties": False,
}


DATA_FETCH_INPUT_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "properties": {
        "timezone": TIMEZONE_SCHEMA,
        "target_model": {"type": "object", "description": "Exact published PDS model reference: id, version and digest."},
        "mapping_ref": {"type": "object", "description": "Optional exact installed source mapping reference."},
        "mapping_chain": {"type": "array", "maxItems": 3, "items": {"type": "object"}, "description": "Exact, source-installed and fixture-verified model projection chain."},
        "model_request": {"type": "object", "description": "Source-independent fields, subjects, time span and semantic arguments."},
        "source_id": {
            "type": "string",
            "description": "The Data Source the caller chose.",
        },
        "source": STRING,
        "dataset_id": {
            "type": "string",
            "description": "Dataset identifier chosen from data_availability.",
        },
        "endpoint_id": {
            "type": "string",
            "description": "Exact documented endpoint identifier chosen from data_spec or data_availability.",
        },
        "parameters": {
            "type": "object",
            "description": "Request parameters for the chosen dataset.",
        },
        "fields": {
            "type": "array",
            "items": STRING,
            "description": "Optional names of the fields the caller will use.",
        },
        "backend_id": STRING,
        "auth_context": {
            "type": "object",
            "description": "Opaque source-issued authorization context; never raw credentials.",
        },
        "access_mode": {
            "type": "string",
            "enum": ["data_source_pulse", "source_endpoint"],
            "description": "Route live data through the Data Source pulse or directly to an allowlisted vendor endpoint.",
        },
        "canonical": {
            "type": "boolean",
            "description": "false returns the vendor's data alone, without its schema.",
        },
    },
    "required": ["parameters"],
    "anyOf": [{"required": ["dataset_id"]}, {"required": ["endpoint_id"]}, {"required": ["target_model", "model_request"]}],
    "additionalProperties": False,
}


DATA_FETCH_OUTPUT_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "properties": {
        "request_timezone": TIMEZONE_SCHEMA,
        "canonical_result": {"type": "object", "description": "Versioned canonical result with exact model, mapping and field lineage."},
        "status": {
            "type": "string",
            "enum": ["completed", "accepted", "authentication_required", "not_executable", "failed"],
        },
        "source": SOURCE_PUBLIC_SCHEMA,
        "dataset_id": STRING,
        "backend_id": STRING,
        "data": OBJECT,
        "data_schema": OBJECT,
        # Only for a request that named a model: the rows its published mapping made.
        "canonical_data": OBJECT,
        "cost": COST_SCHEMA,
        "job_id": STRING,
        "warnings": STRING_ARRAY,
        "error": STRING,
        "access_mode": {
            "type": "string",
            "enum": ["data_source_pulse", "source_endpoint"],
        },
    },
    "required": [
        "status",
        "source",
        "dataset_id",
        "backend_id",
        "data",
        "warnings",
    ],
    "additionalProperties": False,
}


def source_pulses(party: str) -> Dict[str, Dict[str, Any]]:
    """The three pulses, by name, as one party's sources publish them. Each call gives its own copy."""
    def pulse(name: str, tag: str, description: str, input_schema: Any, output_schema: Any, points: int,
              example: Dict[str, Any]) -> Dict[str, Any]:
        return copy.deepcopy({
            "name": name,
            "pulse_name": name,
            "pulse_address": f"plaza://pulse/{party}/{name}",
            "description": description,
            "tags": [party, "data-agent", "data-source", tag],
            "input_schema": input_schema,
            "output_schema": output_schema,
            "cost_points": points,
            "cost": points,
            "test_data": example,
        })

    pulses = (
        pulse("data_spec", "specification",
              "Search or retrieve documented vendor API endpoint specifications from a Data Source.",
              DATA_SPEC_INPUT_SCHEMA, DATA_SPEC_OUTPUT_SCHEMA, 0, {"query": "daily history", "limit": 5}),
        pulse("data_availability", "availability",
              "Describe which datasets and fields are available from this Data Source for a natural-language query.",
              DATA_AVAILABILITY_INPUT_SCHEMA, DATA_AVAILABILITY_OUTPUT_SCHEMA, 0,
              {"query": "What daily history do you have?"}),
        pulse("data_fetch", "fetch",
              "Fetch data from this Data Source: one of its vendor's endpoints in the vendor's own names, or a published "
              "model it answers.",
              DATA_FETCH_INPUT_SCHEMA, DATA_FETCH_OUTPUT_SCHEMA, 1, {"endpoint_id": "", "parameters": {}}),
    )
    return {item["pulse_name"]: item for item in pulses}
