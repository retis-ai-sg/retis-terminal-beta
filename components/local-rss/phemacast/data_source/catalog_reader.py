"""Read a vendor's endpoint catalog (catalogs/<vendor>/): its active snapshot and its hand-kept notes.

A source on its owner's computer reads the catalog its package carries and changes nothing. catalog_repository.py adds what a
site and the people who refresh a catalog do: keeping a new snapshot, and reading the vendor's declared terms.
"""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import re
from typing import Any, Callable, Dict, Iterable, Mapping, Tuple

from .endpoint_specs import EndpointParameterSpec, EndpointSpec, EndpointSpecSnapshot, VendorSpecSource


def _safe_vendor_id(value: str) -> str:
    normalized = re.sub(r"[^a-z0-9._-]+", "-", str(value or "").strip().lower()).strip("-.")
    if not normalized:
        raise ValueError("vendor_id is required")
    return normalized


def snapshot_from_mapping(payload: Mapping[str, Any]) -> EndpointSpecSnapshot:
    sources = tuple(VendorSpecSource(**dict(item)) for item in payload.get("sources") or [])
    endpoints: list[EndpointSpec] = []
    for raw_endpoint in payload.get("endpoints") or []:
        endpoint = dict(raw_endpoint)
        endpoint["parameters"] = tuple(
            EndpointParameterSpec(**dict(parameter))
            for parameter in endpoint.get("parameters") or []
        )
        endpoints.append(EndpointSpec(**endpoint))
    return EndpointSpecSnapshot(
        vendor_id=str(payload.get("vendor_id") or ""),
        retrieved_at=str(payload.get("retrieved_at") or ""),
        content_hash=str(payload.get("content_hash") or ""),
        parser_version=str(payload.get("parser_version") or ""),
        sources=sources,
        endpoints=tuple(endpoints),
        warnings=tuple(str(item) for item in payload.get("warnings") or []),
    )


def _words(value: str) -> tuple[str, ...]:
    normalized = re.sub(r"[^a-z0-9]+", " ", str(value or "").lower())
    return tuple(dict.fromkeys(word for word in normalized.split() if len(word) > 1))


def ranked_by_words(items: Iterable[Any], query: str, texts: Callable[[Any], Tuple[str, str, str, str, str]]) -> list[Any]:
    """The items that hold any word of the query, those holding more of them first: a plain text search that knows nothing
    of what the words mean. `texts` gives an item's identifier, name, category, parameter names and other text. A query
    with no word to look for leaves every item in its order."""
    rows, words = list(items), _words(query)
    if not words:
        return rows
    ranked: list[tuple[int, int, int, Any]] = []
    for index, item in enumerate(rows):
        identifier, name, category, parameters, other = (str(text).lower() for text in texts(item))
        searchable = " ".join((identifier, name, category, parameters, other))
        found = [8 * (word in identifier) + 6 * (word in name) + 4 * (word in category) + 3 * (word in parameters)
                 + (word in searchable) for word in words]
        if any(found):
            ranked.append((sum(1 for score in found if score), sum(found), -index, item))
    ranked.sort(key=lambda row: row[:3], reverse=True)
    return [row[3] for row in ranked]


@dataclass
class JsonCatalogReader:
    """The catalogs in a folder, each read from its active manifest and snapshot."""

    root: Path

    def __post_init__(self) -> None:
        self.root = Path(self.root).expanduser().resolve()

    def _vendor_root(self, vendor_id: str) -> Path:
        return self.root / _safe_vendor_id(vendor_id)

    def notes(self, vendor_id: str) -> Dict[str, Tuple[Mapping[str, Any], ...]]:
        """`<vendor>/notes.json`: {"endpoints": {endpoint_id: [{"text", "source", "observed"}]}}.

        A note records, verbatim, a limit the vendor states somewhere other than its documentation, such
        as an error message, with where it was seen. Refreshing the snapshot never touches it.
        """
        path = self._vendor_root(_safe_vendor_id(vendor_id)) / "notes.json"
        if not path.is_file():
            return {}
        payload = json.loads(path.read_text(encoding="utf-8"))
        endpoints = payload.get("endpoints") if isinstance(payload, Mapping) else None
        if not isinstance(endpoints, Mapping):
            raise ValueError(f"Invalid endpoint notes for {vendor_id}")
        notes: Dict[str, Tuple[Mapping[str, Any], ...]] = {}
        for endpoint_id, items in endpoints.items():
            if not isinstance(items, list) or any(not isinstance(item, Mapping) or not str(item.get("text") or "").strip()
                                                  or not str(item.get("source") or "").strip() for item in items):
                raise ValueError(f"Invalid endpoint notes for {vendor_id}: {endpoint_id}")
            notes[str(endpoint_id)] = tuple(dict(item) for item in items)
        return notes

    def load(self, vendor_id: str) -> EndpointSpecSnapshot:
        vendor = _safe_vendor_id(vendor_id)
        vendor_root = self._vendor_root(vendor)
        manifest_path = vendor_root / "manifest.json"
        if not manifest_path.is_file():
            raise FileNotFoundError(f"No endpoint specification snapshot for {vendor}")
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        relative_path = str(manifest.get("active_snapshot") or "")
        snapshot_path = (vendor_root / relative_path).resolve()
        if vendor_root not in snapshot_path.parents or not snapshot_path.is_file():
            raise ValueError(f"Invalid active endpoint snapshot for {vendor}")
        raw = snapshot_path.read_bytes()
        expected_hash = str(manifest.get("file_hash") or "")
        if expected_hash and hashlib.sha256(raw).hexdigest() != expected_hash:
            raise ValueError(f"Endpoint snapshot file hash mismatch for {vendor}")
        payload = json.loads(raw.decode("utf-8"))
        snapshot = snapshot_from_mapping(payload)
        if _safe_vendor_id(snapshot.vendor_id) != vendor:
            raise ValueError(f"Endpoint snapshot vendor mismatch: {snapshot.vendor_id!r}")
        endpoint_ids = [endpoint.endpoint_id for endpoint in snapshot.endpoints]
        if len(endpoint_ids) != len(set(endpoint_ids)):
            raise ValueError(f"Endpoint snapshot contains duplicate identifiers for {vendor}")
        return snapshot

    def search(
        self,
        vendor_id: str,
        *,
        query: str = "",
        endpoint_id: str = "",
        limit: int = 20,
    ) -> Tuple[EndpointSpec, ...]:
        snapshot = self.load(vendor_id)
        try:
            bounded_limit = max(1, min(int(limit), 500))
        except (TypeError, ValueError):
            bounded_limit = 20
        exact = str(endpoint_id or "").strip().lower()
        if exact:
            matches = [endpoint for endpoint in snapshot.endpoints if endpoint.endpoint_id.lower() == exact]
            return tuple(matches[:bounded_limit])
        return tuple(ranked_by_words(snapshot.endpoints, query, lambda endpoint: (
            endpoint.endpoint_id, endpoint.name, endpoint.category,
            " ".join(parameter.name for parameter in endpoint.parameters),
            f"{endpoint.description} {endpoint.operation} {endpoint.extensions}",
        ))[:bounded_limit])
