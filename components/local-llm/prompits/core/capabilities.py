"""Product-neutral, owned and versioned capability definitions and matching.

Plaza's own side (namespaces, evidence, search and deprecation) is prompits/core/plaza_capability_registry.py.
"""
from __future__ import annotations

import copy
import hashlib
import json
import re
import sqlite3
import time
from jsonschema import Draft202012Validator
from jsonschema.exceptions import SchemaError
from pathlib import Path

CAPABILITY = re.compile(r"^[a-z][a-z0-9.-]{1,63}:[a-z][a-z0-9._-]{0,127}$")
VERSION = re.compile(r"^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$")


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False, allow_nan=False)


def digest(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()


def version(value):
    if not isinstance(value, str) or not VERSION.fullmatch(value):
        raise ValueError('Use a stable major.minor.patch capability version.')
    return tuple(map(int, value.split('.')))


def may_break(new, old):
    """Whether a contract may change incompatibly from version `old` to version `new`: with a higher major version, or,
    while both are below 1.0.0, with any higher version (semver: 0.y.z is for initial development and may change at any
    time). A version below a 1.0.0 or later that is already published never may."""
    after, before = version(new), version(old)
    return after[0] > before[0] or (after[0] == 0 == before[0] and after > before)


def validate_definition(value):
    if not isinstance(value, dict) or not CAPABILITY.fullmatch(str(value.get('id', ''))):
        raise ValueError('A namespaced capability ID is required.')
    version(value.get('version'))
    if len(canonical(value).encode()) > 128_000:
        raise ValueError('Capability definition exceeds 128 KB.')
    if not isinstance(value.get('description'), str) or not value['description'].strip():
        raise ValueError('Describe the behavior guaranteed by this capability.')
    for key in ('configurationSchema', 'inputSchema', 'outputSchema'):
        if not isinstance(value.get(key), dict):
            raise ValueError(key + ' must be a schema object.')
        # Registry definitions are data. Remote schema loading is never implicit.
        def inspect(node, depth=0):
            if depth > 32: raise ValueError('Schema nesting exceeds 32 levels.')
            if isinstance(node, dict):
                if any(key in node and not str(node[key]).startswith('#') for key in ('$ref', '$dynamicRef', '$recursiveRef')):
                    raise ValueError('Schemas must use local references.')
                for item in node.values(): inspect(item, depth+1)
            elif isinstance(node, list):
                for item in node: inspect(item, depth+1)
        inspect(value[key])
        try: Draft202012Validator.check_schema(value[key])
        except SchemaError as exc: raise ValueError('Invalid capability schema: ' + key) from exc
    dependencies = value.get('dependencies', [])
    if not isinstance(dependencies, list) or len(dependencies) > 64:
        raise ValueError('Invalid capability dependencies.')
    for item in dependencies: validate_requirement(item)
    examples = value.get('examples', [])
    if not isinstance(examples, list) or len(examples) > 32:
        raise ValueError('At most 32 conformance examples are supported.')
    for example in examples:
        if not isinstance(example, dict) or not isinstance(example.get('name'), str):
            raise ValueError('Conformance examples require a name.')
        for field, schema in [('configuration', 'configurationSchema'), ('input', 'inputSchema'), ('output', 'outputSchema')]:
            if field in example:
                errors = list(Draft202012Validator(value[schema]).iter_errors(example[field]))
                if bool(errors) == example.get('valid', True):
                    raise ValueError('Conformance example does not match its expected validity: ' + example['name'])
    return copy.deepcopy(value)


def validate_requirement(item):
    if not isinstance(item, dict) or not CAPABILITY.fullmatch(str(item.get('id', ''))):
        raise ValueError('Invalid capability requirement.')
    version(item.get('version'))
    if 'required' in item and not isinstance(item['required'], bool):
        raise ValueError('Capability required must be boolean.')
    if not isinstance(item.get('features', []), list) or any(not isinstance(x, str) for x in item.get('features', [])):
        raise ValueError('Capability features must be strings.')
    if not isinstance(item.get('limits', {}), dict) or any(isinstance(v, bool) or not isinstance(v, (float, int)) or v < 0 for v in item.get('limits', {}).values()):
        raise ValueError('Capability limits must be nonnegative numbers.')
    canonical(item)


def consolidate_requirements(requirements):
    """Combine repeated requirements without weakening their constraints."""
    grouped = {}
    for item in requirements:
        validate_requirement(item)
        key = (item['id'], item['version'])
        if key not in grouped:
            grouped[key] = copy.deepcopy(item)
            continue
        current = grouped[key]
        current['required'] = current.get('required', True) or item.get('required', True)
        if current.get('features') or item.get('features'):
            current['features'] = sorted(set(current.get('features', [])) | set(item.get('features', [])))
        for name, limit in item.get('limits', {}).items():
            current.setdefault('limits', {})[name] = max(current.get('limits', {}).get(name, 0), limit)
    return list(grouped.values())


def negotiate(requirements, advertisement):
    """Same-major additive matching; limits describe resources requested/available."""
    if not isinstance(requirements, list) or len(requirements) > 128:
        raise ValueError('At most 128 capability requirements are supported.')
    if not isinstance(advertisement, dict) or advertisement.get('schema') != 'capability-advertisement/1':
        raise ValueError('Unsupported capability advertisement.')
    capabilities = advertisement.get('capabilities')
    if not isinstance(capabilities, list) or len(capabilities) > 256:
        raise ValueError('Invalid capability advertisement.')
    offered = {}
    for entry in capabilities:
        validate_requirement(entry)
        key = (entry['id'], entry['version'])
        if key in offered: raise ValueError('Duplicate capability advertisement.')
        offered[key] = entry
    missing, optional, matched = [], [], []
    for need in requirements:
        validate_requirement(need)
        requested = version(need['version'])
        candidates = [v for (id, ver), v in offered.items() if id == need['id'] and version(ver)[0] == requested[0] and version(ver) >= requested]
        compatible = [v for v in candidates if set(need.get('features', [])).issubset(v.get('features', [])) and all(v.get('limits', {}).get(k, -1) >= n for k, n in need.get('limits', {}).items())]
        if compatible:
            selected = min(compatible, key=lambda v: version(v['version']))
            # Verification supplied by a client is not registry endorsement.
            matched.append({'id': need['id'], 'version': selected['version'], 'verification': 'declared'})
        else:
            issue = {'id': need['id'], 'version': need['version'], 'reason': 'constraints' if candidates else 'unsupported-version', 'limits': need.get('limits', {}), 'features': need.get('features', [])}
            (missing if need.get('required', True) else optional).append(issue)
    return {'compatible': not missing, 'missing': missing, 'optionalMissing': optional, 'matched': matched, 'advertisementHash': digest(advertisement)}


class CapabilityRegistry:
    """SQLite persistence with atomic ownership and immutable publication checks."""
    def __init__(self, path, *, reserved=()):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.reserved = set(reserved) | {'system', 'plaza'}
        with self.connect() as db:
            db.execute('CREATE TABLE IF NOT EXISTS capability_namespaces(id TEXT PRIMARY KEY, owner TEXT NOT NULL, created REAL NOT NULL)')
            db.execute('CREATE TABLE IF NOT EXISTS capability_definitions(id TEXT, version TEXT, owner TEXT, digest TEXT, payload TEXT, published REAL, deprecated INTEGER DEFAULT 0, PRIMARY KEY(id,version))')
            db.execute('CREATE TABLE IF NOT EXISTS capability_evidence(id TEXT PRIMARY KEY, capability TEXT, version TEXT, implementation TEXT, issuer TEXT, payload TEXT, created REAL, revoked INTEGER DEFAULT 0)')

    def connect(self):
        db = sqlite3.connect(self.path, timeout=15)
        db.row_factory = sqlite3.Row
        return db

    def negotiate(self, requirements, advertisement):
        """Resolve registered dependencies; unknown definitions are explicit errors."""
        negotiate(requirements, advertisement)  # Validate before graph traversal.
        expanded, visiting, seen = [], set(), set()
        def visit(need, required=True):
            key = (need['id'], need['version'])
            if key in visiting: raise ValueError('Cyclic capability dependency.')
            mandatory = required and need.get('required', True)
            identity = (*key, mandatory, digest(need))
            if identity in seen: return
            if len(seen) >= 128: raise ValueError('Capability dependency graph exceeds 128 nodes.')
            record = self.get(*key)
            seen.add(identity); visiting.add(key)
            expanded.append({**need, 'required': mandatory})
            for child in record['definition'].get('dependencies', []): visit(child, mandatory)
            visiting.remove(key)
        for need in requirements: visit(need)
        result = negotiate(expanded, advertisement)
        implementation = advertisement.get('implementationHash')
        for match in result['matched']:
            try:evidence = self.evidence(match['id'], match['version'], implementation) if implementation else []
            except KeyError:evidence = []  # An unregistered newer implementation is only declared.
            tested = [e for e in evidence if e['trusted'] and not e['revoked'] and e['passed']]
            if tested:
                match.update(verification='tested', evidence=[e['id'] for e in tested])
        return result

    def evidence(self, id, ver, implementation=None):
        self.get(id, ver)
        with self.connect() as db:
            rows = db.execute('SELECT * FROM capability_evidence WHERE capability=? AND version=? ORDER BY created DESC', (id, ver)).fetchall()
        return [{**json.loads(r['payload']), 'id':r['id'], 'createdAt':r['created'], 'revoked':bool(r['revoked'])} for r in rows if not implementation or r['implementation'] == implementation]

    def publish(self, value, owner):
        definition = validate_definition(value)
        fingerprint = digest(definition)
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            namespace = db.execute('SELECT owner FROM capability_namespaces WHERE id=?', (definition['id'].split(':')[0],)).fetchone()
            if not namespace or namespace['owner'] != owner:
                raise PermissionError('Only the namespace owner may publish definitions.')
            old = db.execute('SELECT digest FROM capability_definitions WHERE id=? AND version=?', (definition['id'], definition['version'])).fetchone()
            if old and old['digest'] != fingerprint:
                raise ValueError('Published capability versions are immutable; publish a new version.')
            db.execute('INSERT OR IGNORE INTO capability_definitions(id,version,owner,digest,payload,published) VALUES(?,?,?,?,?,?)', (definition['id'], definition['version'], owner, fingerprint, canonical(definition), time.time()))
        return self.get(definition['id'], definition['version'])

    def get(self, id, ver):
        with self.connect() as db:
            row = db.execute('SELECT * FROM capability_definitions WHERE id=? AND version=?', (id, ver)).fetchone()
        if not row: raise KeyError(id)
        return self._public(row)

    @staticmethod
    def _public(row):
        return {'definition': json.loads(row['payload']), 'owner': row['owner'], 'contentHash': row['digest'], 'publishedAt': row['published'], 'deprecated': bool(row['deprecated']), 'verification': 'declared'}
