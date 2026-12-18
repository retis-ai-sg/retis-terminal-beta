"""Portable, versioned Pulse definitions and model-management operations.

PDS resources describe meaning. Profiles constrain it; mappings implement it;
catalogs package it. Schema discovery has its own stable interface, independent
of the model being queried. Existing 0.1 documents remain readable.
"""
from __future__ import annotations

import copy

from jsonschema import Draft202012Validator
from referencing import Registry, Resource
from referencing.jsonschema import DRAFT202012

from prompits.core.capabilities import canonical
from prompits.core.resource_registry import reference, validate_ref
from .pulse_schemas import SCHEMAS

RESOURCE_TYPES = ("pulse_definition", "pulse_profile", "pulse_mapping", "pulse_catalog")
SCHEMA_QUERY_PULSE = {
    "name": "schema_query", "pulse_name": "schema_query", "pulse_address": "local://schema_query",
    "description": "Search or resolve versioned Pulse resources and exact dependency bundles.",
    "input_schema": {"type": "object", "properties": {
        "refs": {"type": "array", "maxItems": 64, "items": {"type": "object"}},
        "query": {"type": "string"}, "namespace": {"type": "string"},
        "resource_type": {"enum": list(RESOURCE_TYPES)},
        "include_support": {"type": "boolean"},
        "limit": {"type": "integer", "minimum": 1, "maximum": 200},
        "offset": {"type": "integer", "minimum": 0}}},
    "output_schema": {"type": "object", "required": ["schema", "records"], "properties": {
        "schema": {"const": "pulse-schema-query/1"}, "records": {"type": "array"},
        "total": {"type": "integer"}, "bundleDigest": {"type": "string"}}},
    "cost": {"amount": 0, "currency": "plaza_point", "model": "free", "unit": "request"},
}


def meta_schema(version):
    if version not in ("0.1.0", "0.2.0"):
        raise ValueError("Unsupported PDS format version.")
    return SCHEMAS["pds-" + ".".join(version.split(".")[:2])]


def resource_uri(ref):
    validate_ref(ref)
    return "urn:resource:" + ref["id"] + "@" + ref["version"] + ":" + ref["digest"]


def inspect_schema(schema, dependencies=()):
    allowed = {resource_uri(ref) for ref in dependencies}
    anchors = set()
    def children(node):
        # Values in examples/defaults are instance data, including objects
        # containing $ref. They must never be followed as schema dependencies.
        if not isinstance(node,dict):return []
        values=[]
        for key in ('properties','patternProperties','$defs','definitions','dependentSchemas'):
            if isinstance(node.get(key),dict):values.extend(node[key].values())
        for key in ('items','additionalProperties','contains','not','if','then','else','propertyNames','unevaluatedProperties','unevaluatedItems'):
            if isinstance(node.get(key),(dict,bool)):values.append(node[key])
        for key in ('allOf','anyOf','oneOf','prefixItems'):
            if isinstance(node.get(key),list):values.extend(node[key])
        return values
    def anchor_names(value, depth=0):
        if depth>40:raise ValueError('Schema nesting exceeds 40 levels.')
        if isinstance(value,dict):
            anchors.update(value[k] for k in ('$anchor','$dynamicAnchor') if isinstance(value.get(k),str))
            for child in children(value):anchor_names(child, depth+1)
    anchor_names(schema)
    def visit(node, depth=0):
        if depth > 40:
            raise ValueError("Schema nesting exceeds 40 levels.")
        if isinstance(node, dict):
            for key in ("$ref", "$dynamicRef"):
                if key in node:
                    target = node[key]
                    if not isinstance(target, str) or (not target.startswith("#") and target.split("#", 1)[0] not in allowed):
                        raise ValueError("Schema references must be local or exact declared registry dependencies.")
                    if target.startswith('#/'):
                        cursor=schema
                        try:
                            for part in target[2:].split('/'):
                                part=part.replace('~1','/').replace('~0','~')
                                cursor=cursor[int(part)] if isinstance(cursor,list) else cursor[part]
                        except (KeyError,TypeError,ValueError,IndexError):
                            raise ValueError('Local schema dependency is missing: '+target) from None
                    elif target.startswith('#') and len(target)>1 and target[1:] not in anchors:
                        raise ValueError('Schema anchor is not declared: '+target)
            for value in children(node):
                visit(value, depth + 1)
    visit(schema)
    try:
        Draft202012Validator.check_schema(schema)
    except Exception as exc:
        raise ValueError("Invalid JSON Schema contract.") from exc


def validate_pds(value):
    if not isinstance(value, dict):
        raise ValueError("A PDS resource object is required.")
    schema = meta_schema(value.get("pds_version"))
    if value.get('resource_type') in RESOURCE_TYPES:
        schema = {**schema, 'oneOf': [{'$ref': '#/$defs/' + value['resource_type']}]}
    errors = list(Draft202012Validator(schema).iter_errors(value))
    if errors:
        error = errors[0]
        while error.context:
            error = error.context[0]
        raise ValueError("Invalid PDS resource at /" + '/'.join(str(p) for p in error.absolute_path) + ': ' + error.message[:300])
    dependencies = value.get("dependencies", [])
    interface = value.get("interface", {})
    for key in ("request_schema", "response_schema"):
        if key in interface:
            inspect_schema(interface[key], dependencies)
    if value["pds_version"] == "0.1.0":
        return copy.deepcopy(value)
    declared = {canonical(validate_ref(r)) for r in dependencies}
    refs = [value[k] for k in ("base_ref", "target_ref", "source_model_ref") if k in value]
    refs.extend(value.get("fields", {}).values())
    if value["resource_type"] == "pulse_catalog":
        refs.extend(item["ref"] for item in value["items"])
        if value.get("imports"):
            raise ValueError("PDS 0.2 catalogs use exact dependencies instead of unresolved imports.")
    if any(canonical(validate_ref(ref)) not in declared for ref in refs):
        raise ValueError("Every referenced resource must be an exact declared dependency.")
    if value["resource_type"] == "pulse_mapping" and "execution" in value:
        from .pulse_mapping import validate_execution
        validate_execution(value["execution"])
    if value["resource_type"] == "pulse_definition" and value.get("pulse_class") in ("analytic", "artifact"):
        derivation = value.get("derivation") or {}
        if not derivation.get("method_type") or not derivation.get("input_pulse_ids"):
            raise ValueError("Analytic and artifact definitions require method and input lineage.")
    return copy.deepcopy(value)


def validate_payload(resource, payload, bundle=(), *, direction="response_schema"):
    """Validate a result without allowing remote reference retrieval."""
    def bounded(value, depth=0):
        if depth>40:raise ValueError('Payload nesting exceeds 40 levels.')
        if isinstance(value,dict):
            for child in value.values():bounded(child,depth+1)
        elif isinstance(value,list):
            if len(value)>10000:raise ValueError('Payload exceeds 10,000 observations.')
            for child in value:bounded(child,depth+1)
    bounded(payload)
    if len(canonical(payload).encode())>4_000_000:raise ValueError('Payload exceeds 4 MB.')
    schema = resource.get("interface", {}).get(direction)
    if schema is None:
        raise ValueError("Resource does not declare this interface.")
    inspect_schema(schema, resource.get("dependencies", []))
    def denied(uri):
        raise ValueError("Undeclared schema dependency: " + uri)
    resolver = Registry(retrieve=denied)
    for record in bundle:
        dependency = record.get("resource", record)
        validate_pds(dependency)
        ref = reference(dependency)
        nested = dependency.get("interface", {}).get(direction, {})
        resolver = resolver.with_resource(resource_uri(ref), Resource.from_contents(nested, default_specification=DRAFT202012))
    try:
        error = next(Draft202012Validator(schema, registry=resolver).iter_errors(payload),None)
    except Exception as exc:
        raise ValueError("Unresolved or invalid schema dependency.") from exc
    if error:
        raise ValueError("Payload violates declared model: " + error.message[:300])
    return payload
