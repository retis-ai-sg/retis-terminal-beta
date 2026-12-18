"""A pinned model bundle checked whole: each resource's digest and every exact dependency.

Compatibility, mapping chains, execution contexts and resolution plans are in phemacast/core/model_chains.py, which
ships nowhere."""
from __future__ import annotations

from prompits.core.capabilities import canonical
from prompits.core.resource_registry import reference, validate_ref
from prompits.core.pulse_models import validate_pds


def verify_bundle(records, roots):
    if not isinstance(records, list) or not 1 <= len(records) <= 256:
        raise ValueError('A bundle contains one to 256 resources.')
    if len(canonical(records).encode()) > 4_000_000:
        raise ValueError('A model bundle exceeds 4 MB.')
    index = {}
    for record in records:
        value = validate_pds(record['resource'])
        ref = validate_ref(record['ref'])
        if reference(value) != ref:
            raise ValueError('Model bundle content digest mismatch.')
        key = canonical(ref)
        if key in index:
            raise ValueError('Duplicate resource in model bundle.')
        index[key] = record
    active, seen = set(), set()
    def visit(ref):
        key = canonical(validate_ref(ref))
        if key in active or len(active) >= 32:
            raise ValueError('Cyclic or excessive model dependencies.')
        if key in seen:
            return
        if key not in index:
            raise ValueError('Exact model dependency is missing.')
        active.add(key)
        for child in index[key]['resource'].get('dependencies', []):
            visit(child)
        active.remove(key); seen.add(key)
    for root in roots:
        visit(root)
    # Unreachable extras can be independently requested, but cannot smuggle an
    # incomplete or differently-versioned graph into an installed package.
    for record in records:
        visit(record['ref'])
    return index


