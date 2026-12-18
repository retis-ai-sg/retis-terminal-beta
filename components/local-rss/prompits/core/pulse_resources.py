"""Two versions of a pulse resource compared (`compare_resources`), and a source's installed bundle read
(`query_installed`), apart from `prompits.core.pulse_models`.

A registry that accepts new versions and a source that answers schema queries use these; a program that only
validates resources and payloads leaves this module out.
"""
from __future__ import annotations

import copy

from prompits.core.capabilities import canonical, digest
from prompits.core.resource_registry import reference, validate_ref
from .pulse_models import validate_pds


def compare_resources(before, after):
    """Conservative compatibility; semantic stability is stronger than semver."""
    validate_pds(before); validate_pds(after)
    changed = []
    def diff(left, right, path=""):
        if len(changed) >= 200 or left == right:
            return
        if isinstance(left, dict) and isinstance(right, dict):
            for key in sorted(set(left) | set(right)):
                diff(left.get(key), right.get(key), path + "/" + key.replace("~", "~0").replace("/", "~1"))
        else:
            changed.append(path or "/")
    diff(before, after)
    semantic = before.get("resource_type") != after.get("resource_type")
    if before["resource_type"] == "pulse_definition":
        semantic |= before.get("pulse_class") != after.get("pulse_class")
        keys = ("definition", "entity_types", "identifiers", "dimensions", "units", "time_semantics")
        semantic |= any(before["concept"].get(k) != after["concept"].get(k) for k in keys)
    def incompatible(old, new):
        if old == new:
            return False
        if not isinstance(old, dict) or not isinstance(new, dict):
            return True
        op, np = old.get("properties", {}), new.get("properties", {})
        if set(old.get("required", [])) != set(new.get("required", [])):
            return True
        if any(k not in np or incompatible(op[k], np[k]) for k in op):
            return True
        if set(np) - set(op) and old.get("additionalProperties") is False:
            return True
        if 'items' in old or 'items' in new:
            if incompatible(old.get('items'), new.get('items')):
                return True
        return {k: v for k, v in old.items() if k not in ("properties", "description", "title", 'items')} != {k: v for k, v in new.items() if k not in ("properties", "description", "title", 'items')}
    breaking = bool(semantic or any(incompatible(before.get("interface", {}).get(k, {}), after.get("interface", {}).get(k, {}))
                                    for k in ("request_schema", "response_schema")))
    if before["resource_type"] == "pulse_profile":
        breaking |= any(before.get(k) != after.get(k) for k in ("base_ref", "constraints"))
        breaking |= any(after.get('fields', {}).get(k) != v for k, v in before.get('fields', {}).items())
    if before["resource_type"] == "pulse_mapping":
        breaking |= any(before.get(k) != after.get(k) for k in ("target_ref", "source_model_ref", "relation", "execution"))
    return {"semanticChange": bool(semantic), "breaking": bool(breaking), "compatible": not breaking, "changes": changed}


def query_installed(resources, request):
    """Read a source's public installed bundle; this is not registry endorsement."""
    if not isinstance(request, dict):
        raise ValueError("Schema query must be an object.")
    index={(r['id'],r['version']):r for r in resources}
    refs=request.get('refs')
    if refs:
        if not isinstance(refs,list) or len(refs)>64:
            raise ValueError('At most 64 exact roots are supported.')
        seen,active,records=set(),set(),[]
        def visit(ref):
            validate_ref(ref);key=(ref['id'],ref['version'])
            if key in active or len(active)>32:
                raise ValueError('Invalid or excessive dependency graph.')
            value=index.get(key)
            if value is None or reference(value)!=ref:
                raise ValueError('Requested exact resource is not installed.')
            if key in seen:return
            if len(seen)>=256:raise ValueError('Invalid or excessive dependency graph.')
            active.add(key)
            for child in value.get('dependencies',[]):visit(child)
            active.remove(key);seen.add(key)
            records.append({'resource':copy.deepcopy(value),'ref':ref,'verification':'declared'})
        for ref in refs:visit(ref)
        return {'schema':'pulse-schema-query/1','records':records,'total':len(records),'roots':refs,
                'bundleDigest':digest([r['ref'] for r in records]),'sourceMode':'installed-bundle'}
    limit,offset=request.get('limit',50),request.get('offset',0)
    if type(limit) is not int or not 1<=limit<=200 or type(offset) is not int or offset<0:
        raise ValueError('Invalid schema query page.')
    query=str(request.get('query','')).lower();namespace=request.get('namespace');kind=request.get('resource_type')
    matches=[r for r in resources if (not kind or r['resource_type']==kind) and (not namespace or r['namespace']==namespace or r['namespace'].startswith(namespace+'.')) and (not query or query in canonical(r).lower())]
    return {'schema':'pulse-schema-query/1','records':[{'resource':copy.deepcopy(r),'ref':reference(r),'verification':'declared'} for r in matches[offset:offset+limit]],
            'total':len(matches),'sourceMode':'installed-bundle'}
