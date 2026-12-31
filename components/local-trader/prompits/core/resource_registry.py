"""Product-neutral immutable resources, ownership, evidence and dependency bundles.

Resource families install their own validators. No network access or executable
code is derived from a published document. Every read, including dependency
resolution, applies the caller's current audience permissions. Plaza's own side
(namespaces, delegates, search, proposals and evidence) is
prompits/core/plaza_resource_registry.py.
"""
from __future__ import annotations

import copy
import json
import os
from pathlib import Path
import re
import sqlite3
import time

from .capabilities import canonical, digest, may_break, version

NAMESPACE = re.compile(r"^[a-z][a-z0-9]*(?:[.-][a-z0-9][a-z0-9_-]*)*$")
HASH = re.compile(r"^[0-9a-f]{64}$")
MAX_BYTES = 512_000
MAX_BUNDLE = 256


def reference(resource):
    return {"id": resource["id"], "version": resource["version"], "digest": digest(resource)}


def validate_ref(value):
    if not isinstance(value, dict) or set(value) != {"id", "version", "digest"}:
        raise ValueError("An exact id, version and digest reference is required.")
    if not isinstance(value["id"], str) or not 1 <= len(value["id"]) <= 256:
        raise ValueError("Invalid resource identifier.")
    version(value["version"])
    if not isinstance(value["digest"], str) or not HASH.fullmatch(value["digest"]):
        raise ValueError("Resource digest must be SHA-256.")
    return value


def validate_resource(value):
    if not isinstance(value, dict) or len(canonical(value).encode()) > MAX_BYTES:
        raise ValueError("Resource must be an object of at most 512 KB.")
    ns = value.get("namespace", "")
    if not isinstance(ns, str) or len(ns) > 128 or not NAMESPACE.fullmatch(ns):
        raise ValueError("A qualified resource namespace is required.")
    name = value.get("id", "")
    if not isinstance(name, str) or not name.startswith((ns + ".", ns + ":")) or len(name) > 256:
        raise ValueError("Resource ID must belong to its declared namespace.")
    version(value.get("version"))
    if not isinstance(value.get("resource_type"), str) or not value["resource_type"]:
        raise ValueError("Resource type is required.")
    dependencies = value.get("dependencies", [])
    if not isinstance(dependencies, list) or len(dependencies) > 64:
        raise ValueError("A resource supports at most 64 direct dependencies.")
    seen = set()
    for ref in dependencies:
        validate_ref(ref)
        key = (ref["id"], ref["version"])
        if key in seen or key == (name, value["version"]):
            raise ValueError("Duplicate or self-referencing dependency.")
        seen.add(key)
    return copy.deepcopy(value)


class ResourceRegistry:
    def __init__(self, path, *, validators=None, comparators=None, reserved=()):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.validators = dict(validators or {})
        self.comparators = dict(comparators or {})
        self.reserved = set(reserved) | {"system", "plaza"}
        with self.connect() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS resource_namespaces(
                    namespace TEXT PRIMARY KEY, owner TEXT NOT NULL, created REAL NOT NULL);
                CREATE TABLE IF NOT EXISTS resource_delegates(
                    namespace TEXT, delegate TEXT, PRIMARY KEY(namespace,delegate));
                CREATE TABLE IF NOT EXISTS resource_versions(
                    id TEXT, version TEXT, namespace TEXT, family TEXT, owner TEXT,
                    digest TEXT, payload TEXT, visibility TEXT, audience TEXT,
                    published REAL, deprecated INTEGER DEFAULT 0,
                    PRIMARY KEY(id,version));
                CREATE INDEX IF NOT EXISTS resource_search ON resource_versions(namespace,family,id);
                CREATE TABLE IF NOT EXISTS resource_proposals(
                    id TEXT PRIMARY KEY, owner TEXT, payload TEXT, created REAL);
                CREATE TABLE IF NOT EXISTS resource_evidence(
                    id TEXT PRIMARY KEY, resource_id TEXT, version TEXT, issuer TEXT,
                    payload TEXT, revoked INTEGER DEFAULT 0);
                CREATE TABLE IF NOT EXISTS resource_audit(
                    seq INTEGER PRIMARY KEY AUTOINCREMENT, actor TEXT, action TEXT,
                    resource TEXT, version TEXT, created REAL);
            """)
        os.chmod(self.path, 0o600)

    def connect(self):
        db = sqlite3.connect(self.path, timeout=15)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        return db

    @staticmethod
    def _audit(db, actor, action, id, ver=""):
        db.execute("INSERT INTO resource_audit(actor,action,resource,version,created) VALUES(?,?,?,?,?)",
                   (actor, action, id, ver, time.time()))

    @staticmethod
    def _authority(db, namespace, actor):
        rows = list(db.execute("SELECT namespace,owner FROM resource_namespaces"))
        parents = [r for r in rows if namespace == r["namespace"] or namespace.startswith(r["namespace"] + ".")]
        if not parents:
            raise PermissionError("Claim the resource namespace before publishing.")
        row = max(parents, key=lambda r: len(r["namespace"]))
        delegated = db.execute("SELECT 1 FROM resource_delegates WHERE namespace=? AND delegate=?",
                               (row["namespace"], actor)).fetchone()
        if row["owner"] != actor and not delegated:
            raise PermissionError("Only the namespace owner or an active delegate may publish.")
        return row["owner"]

    @staticmethod
    def _readable(row, actor):
        return row["visibility"] == "public" or row["owner"] == actor or actor in json.loads(row["audience"])

    @staticmethod
    def _record(row):
        return {"resource": json.loads(row["payload"]), "ref": {"id": row["id"], "version": row["version"], "digest": row["digest"]},
                "owner": row["owner"], "publishedAt": row["published"], "deprecated": bool(row["deprecated"]),
                "visibility": row["visibility"], "verification": "declared"}

    def _get(self, db, ref, actor):
        validate_ref(ref)
        row = db.execute("SELECT * FROM resource_versions WHERE id=? AND version=?", (ref["id"], ref["version"])).fetchone()
        if not row or not self._readable(row, actor):
            raise KeyError("Resource unavailable.")
        if row["digest"] != ref["digest"]:
            raise ValueError("Resource digest mismatch.")
        return self._record(row)

    def get(self, id, ver, actor="", *, expected_digest=None):
        version(ver)
        with self.connect() as db:
            row = db.execute("SELECT * FROM resource_versions WHERE id=? AND version=?", (id, ver)).fetchone()
            if not row or not self._readable(row, actor):
                raise KeyError("Resource unavailable.")
            if expected_digest and row["digest"] != expected_digest:
                raise ValueError("Resource digest mismatch.")
            return self._record(row)

    def validate(self, value):
        resource = validate_resource(value)
        if resource["resource_type"] == "operation-contract":
            from .operation_contracts import validate_operation
            validate_operation(resource)
        validator = self.validators.get(resource["resource_type"])
        if validator:
            validator(resource)
        return resource

    def publish(self, value, actor, *, visibility="public", audience=()):
        resource = self.validate(value)
        if visibility not in ("public", "private") or not isinstance(audience, (list, tuple)) or len(audience) > 100 or any(not isinstance(x, str) or not x for x in audience):
            raise ValueError("Invalid publication audience.")
        ref = reference(resource)
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            owner = self._authority(db, resource["namespace"], actor)
            old = db.execute("SELECT * FROM resource_versions WHERE id=? AND version=?", (ref["id"], ref["version"])).fetchone()
            if old:
                if old["digest"] != ref["digest"] or old["visibility"] != visibility or json.loads(old["audience"]) != sorted(set(audience)):
                    raise ValueError("Published content and audience are immutable; publish a new version.")
                return self._record(old)
            previous = list(db.execute("SELECT payload FROM resource_versions WHERE id=?", (ref["id"],)))
            compare = self.comparators.get(resource["resource_type"])
            if compare:
                for row in previous:
                    outcome = compare(json.loads(row["payload"]), resource)
                    if outcome.get("semanticChange"):
                        raise ValueError("Meaning changed; publish a new resource ID.")
                    if outcome.get("breaking") and not may_break(resource["version"], json.loads(row["payload"])["version"]):
                        raise ValueError("Incompatible contract change requires a new major version.")
            for dependency in resource.get("dependencies", []):
                record = self._get(db, dependency, actor)
                if visibility == "public" and record["visibility"] != "public":
                    raise ValueError("A public resource cannot depend on a private resource.")
                self._bundle(db, [dependency], actor)
            db.execute("INSERT INTO resource_versions VALUES(?,?,?,?,?,?,?,?,?,?,0)",
                       (resource["id"], resource["version"], resource["namespace"], resource["resource_type"], owner,
                        ref["digest"], canonical(resource), visibility, canonical(sorted(set(audience))), time.time()))
            self._audit(db, actor, "publish", ref["id"], ref["version"])
            # A publisher can receive the document it supplied even when the
            # owner excludes it from subsequent private reads.
            return self._record(db.execute("SELECT * FROM resource_versions WHERE id=? AND version=?", (ref["id"], ref["version"])).fetchone())

    def _bundle(self, db, refs, actor):
        if not isinstance(refs, list) or not refs or len(refs) > 64:
            raise ValueError("Resolve between one and 64 roots.")
        seen, active, records = set(), set(), []
        def visit(ref, depth=0):
            validate_ref(ref)
            key = (ref["id"], ref["version"], ref["digest"])
            if key in active or depth > 32:
                raise ValueError("Cyclic or excessively deep dependency graph.")
            if key in seen:
                return
            if len(seen) >= MAX_BUNDLE:
                raise ValueError("Dependency bundle exceeds 256 resources.")
            record = self._get(db, ref, actor)
            seen.add(key); active.add(key)
            for child in record["resource"].get("dependencies", []):
                visit(child, depth + 1)
            records.append(record); active.remove(key)
        for ref in refs:
            visit(ref)
        if len(canonical(records).encode()) > 4_000_000:
            raise ValueError("Dependency bundle exceeds 4 MB.")
        return records

    def bundle(self, refs, actor=""):
        with self.connect() as db:
            records = self._bundle(db, refs, actor)
        return {"schema": "resource-bundle/1", "roots": refs, "records": records, "digest": digest([r["ref"] for r in records])}
