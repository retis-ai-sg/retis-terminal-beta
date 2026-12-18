"""Provider-neutral contracts for composing Phemars inside other Phemars.

The contract in this module belongs to Phemacast.  It deliberately describes
only generic discovery, trust, attachment, caching, and presentation concerns;
product-specific hosts can advertise additional compatible host contracts.
"""

from __future__ import annotations

import copy
import hashlib
import json
import math
import re
from typing import Any, Mapping, Optional
from urllib.parse import unquote, urlsplit

from prompits.core import directory_search


SUB_PHEMAR_HOST_CONTRACT = "phemacast.sub-phemar-host/v1"
SUB_PHEMAR_SPEC_VERSION = "1"
PHEMAR_FEATURE_CONTRACT = "phemacast.phemar-feature"
PHEMAR_FEATURE_VERSION = "1"
ACCEPT_SUB_PHEMAR_PULSE_NAME = "accept_sub_phemar"
REQUIRED_SUB_PHEMAR_DESCRIPTOR_SECTIONS = (
    "identity",
    "compatibility",
    "sections",
    "supported_pulses",
    "ui",
    "permissions",
    "lifecycle",
)

SUB_PHEMAR_SECTION_KINDS = ("navigation", "sample", "workspace", "status", "action", "content")
SUB_PHEMAR_PLACEMENTS = ("sidebar", "top", "main", "inline")
SUB_PHEMAR_SECTION_VISIBILITIES = ("public", "admin")
SUB_PHEMAR_UI_SURFACE_KINDS = ("iframe", "web-component", "html", "link")
SUB_PHEMAR_SOURCE_MODES = ("parameters", "snapshot")
DEFAULT_SUB_PHEMAR_MAX_DEPTH = 4
DEFAULT_SUB_PHEMAR_REVALIDATE_SECONDS = 60
DEFAULT_SUB_PHEMAR_TOPOLOGY_MAX_NODES = 128
DEFAULT_SUB_PHEMAR_TOPOLOGY_MAX_EDGES = 256
DEFAULT_SUB_PHEMAR_TOPOLOGY_MAX_CHILDREN = 32
DEFAULT_SUB_PHEMAR_TOPOLOGY_TIMEOUT_SECONDS = 10
DEFAULT_SUB_PHEMAR_TOPOLOGY_RESPONSE_BYTES = 1_048_576
SYNTHESIZED_SUB_PHEMAR_CAPABILITY_PROVIDER = "phemacast.sub-phemar"
PHEMAR_HOST_CONTENT_CONTRACT = "phemacast.host-content/v1"
PHEMAR_HOST_CONTENT_VERSION = "1"
PHEMAR_HOST_CONTENT_MAX_ITEMS = 64
PHEMAR_HOST_CONTENT_MAX_SELECT_OPTIONS = 32
PHEMAR_HOST_CONTENT_SLOT_KINDS: dict[str, tuple[str, ...]] = {
    "shell.catalog-menu": ("link",),
    "shell.audience-menu": ("link",),
    "shell.help-menu": ("link",),
    "catalog.cards": ("card",),
    "catalog.routes": ("route",),
    "audience.routes": ("route",),
    "audience.sections": ("section",),
    "contact.interests": ("option",),
    "keys.actions": ("link",),
    "settings.panels": ("panel",),
    "settings.preferences": ("preference",),
    "page.regions": ("section",),
}
PHEMAR_HOST_CONTENT_VALUE_TYPES = ("boolean", "string", "number", "select")
PHEMAR_HOST_CONTENT_ITEM_FIELDS = (
    "id",
    "parent_id",
    "parent_route_id",
    "slot",
    "kind",
    "label",
    "description",
    "detail",
    "surface_id",
    "route_id",
    "region_id",
    "order",
    "icon",
    "tone",
    "value",
    "preference_key",
    "value_type",
    "default_value",
    "options",
)
_PORTABLE_HOST_CONTENT_ROUTE_ID = re.compile(
    r"^[a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?$"
)
_PORTABLE_HOST_CONTENT_ITEM_ID = re.compile(
    r"^[A-Za-z0-9](?:[A-Za-z0-9._:-]{0,126}[A-Za-z0-9])?$"
)
_PORTABLE_HOST_CONTENT_KEY = re.compile(
    r"^[a-z0-9](?:[a-z0-9._-]{0,126}[a-z0-9])?$"
)
_HOST_CONTENT_CONTROL_CHARACTERS = re.compile(r"[\x00-\x1f\x7f]")
DERIVED_PROVIDER_URL_KEYS = {
    "url",
    "embed_url",
    "module_url",
    "style_url",
    "feature_endpoint",
    "descriptor_endpoint",
    "manifest_endpoint",
}


def _copy(value: Any) -> Any:
    """Return a defensive copy of JSON-like data."""
    return copy.deepcopy(value)


def _deep_merge(base: Mapping[str, Any], override: Mapping[str, Any]) -> dict[str, Any]:
    """Recursively merge a configuration mapping without sharing mutable state."""
    merged = _copy(dict(base))
    for key, value in dict(override or {}).items():
        if isinstance(value, Mapping) and isinstance(merged.get(key), Mapping):
            merged[key] = _deep_merge(dict(merged[key]), value)
        else:
            merged[key] = _copy(value)
    return merged


def _feature_digest(candidate: Any) -> str:
    """Return a deterministic digest for a submitted descriptor."""
    canonical = json.dumps(candidate, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _phemar_host_content_schema() -> dict[str, Any]:
    """Return the provider-neutral hosted-content extension schema."""
    kinds = sorted(
        {
            kind
            for slot_kinds in PHEMAR_HOST_CONTENT_SLOT_KINDS.values()
            for kind in slot_kinds
        }
    )
    item_schema: dict[str, Any] = {
        "type": "object",
        "required": ["id", "slot", "kind", "label"],
        "properties": {
            "id": {
                "type": "string",
                "minLength": 1,
                "maxLength": 128,
                "pattern": _PORTABLE_HOST_CONTENT_ITEM_ID.pattern,
            },
            "parent_id": {
                "type": "string",
                "minLength": 1,
                "maxLength": 128,
                "pattern": _PORTABLE_HOST_CONTENT_ITEM_ID.pattern,
            },
            "parent_route_id": {
                "type": "string",
                "maxLength": 64,
                "pattern": _PORTABLE_HOST_CONTENT_ROUTE_ID.pattern,
            },
            "slot": {"enum": list(PHEMAR_HOST_CONTENT_SLOT_KINDS)},
            "kind": {"enum": kinds},
            "label": {"type": "string", "minLength": 1, "maxLength": 160},
            "description": {"type": "string", "maxLength": 500},
            "detail": {"type": "string", "maxLength": 300},
            "surface_id": {"type": "string", "minLength": 1, "maxLength": 128},
            "route_id": {
                "type": "string",
                "pattern": _PORTABLE_HOST_CONTENT_ROUTE_ID.pattern,
            },
            "region_id": {
                "type": "string",
                "pattern": _PORTABLE_HOST_CONTENT_ROUTE_ID.pattern,
            },
            "order": {"type": "number"},
            "icon": {
                "type": "string",
                "maxLength": 128,
                "pattern": _PORTABLE_HOST_CONTENT_KEY.pattern,
            },
            "tone": {
                "type": "string",
                "maxLength": 128,
                "pattern": _PORTABLE_HOST_CONTENT_KEY.pattern,
            },
            "value": {"type": "string", "minLength": 1, "maxLength": 160},
            "preference_key": {
                "type": "string",
                "pattern": _PORTABLE_HOST_CONTENT_KEY.pattern,
            },
            "value_type": {"enum": list(PHEMAR_HOST_CONTENT_VALUE_TYPES)},
            "default_value": {"type": ["boolean", "string", "number"]},
            "options": {
                "type": "array",
                "minItems": 1,
                "maxItems": PHEMAR_HOST_CONTENT_MAX_SELECT_OPTIONS,
                "items": {
                    "type": "object",
                    "required": ["value", "label"],
                    "properties": {
                        "value": {"type": "string", "minLength": 1, "maxLength": 128},
                        "label": {"type": "string", "minLength": 1, "maxLength": 160},
                    },
                    "additionalProperties": False,
                },
            },
        },
        "allOf": [
            {
                "if": {"properties": {"kind": {"const": "route"}}, "required": ["kind"]},
                "then": {"required": ["route_id", "surface_id"]},
            },
            {
                "if": {
                    "properties": {"kind": {"enum": ["link", "card"]}},
                    "required": ["kind"],
                },
                "then": {"anyOf": [{"required": ["surface_id"]}, {"required": ["route_id"]}]},
            },
            {
                "if": {
                    "properties": {"kind": {"enum": ["panel", "section"]}},
                    "required": ["kind"],
                },
                "then": {"required": ["surface_id"]},
            },
            {
                "if": {"properties": {"kind": {"const": "option"}}, "required": ["kind"]},
                "then": {"required": ["value"]},
            },
            {
                "if": {
                    "properties": {"kind": {"const": "preference"}},
                    "required": ["kind"],
                },
                "then": {"required": ["preference_key", "value_type"]},
            },
            {
                "if": {
                    "properties": {"slot": {"const": "page.regions"}},
                    "required": ["slot"],
                },
                "then": {"required": ["region_id", "surface_id"]},
            },
            {
                "if": {"required": ["parent_id"]},
                "then": {
                    "properties": {
                        "slot": {"const": "shell.catalog-menu"},
                        "kind": {"const": "link"},
                    }
                },
            },
            {
                "if": {"required": ["parent_route_id"]},
                "then": {
                    "properties": {"slot": {"const": "shell.catalog-menu"}, "kind": {"const": "link"}},
                    "not": {"required": ["parent_id"]},
                },
            },
        ],
        "additionalProperties": False,
    }
    return {
        "type": "object",
        "required": ["contract", "version", "endpoint", "pulse_name", "items"],
        "properties": {
            "contract": {"const": PHEMAR_HOST_CONTENT_CONTRACT},
            "version": {"const": PHEMAR_HOST_CONTENT_VERSION},
            "endpoint": {"type": "string", "pattern": "^/(?!/)"},
            "pulse_name": {"type": "string", "minLength": 1, "maxLength": 128},
            "items": {
                "type": "array",
                "minItems": 1,
                "maxItems": PHEMAR_HOST_CONTENT_MAX_ITEMS,
                "items": item_schema,
            },
        },
        "additionalProperties": False,
    }


def build_phemar_host_content_spec() -> dict[str, Any]:
    """Describe portable host regions that an attached Phemar may contribute."""
    return {
        "contract": PHEMAR_HOST_CONTENT_CONTRACT,
        "version": PHEMAR_HOST_CONTENT_VERSION,
        "descriptor_extension": "extensions.host_content",
        "acceptance_pulse_name": ACCEPT_SUB_PHEMAR_PULSE_NAME,
        "pulse_mode": "validation-only",
        "delivery": {
            "endpoint_field": "endpoint",
            "pulse_field": "pulse_name",
            "cache": "host keeps the last validated artifact while revalidating",
        },
        "max_items": PHEMAR_HOST_CONTENT_MAX_ITEMS,
        "slots": [
            {"id": slot, "kinds": list(kinds)}
            for slot, kinds in PHEMAR_HOST_CONTENT_SLOT_KINDS.items()
        ],
        "item_fields": list(PHEMAR_HOST_CONTENT_ITEM_FIELDS),
        "preference_value_types": list(PHEMAR_HOST_CONTENT_VALUE_TYPES),
        "schema": _phemar_host_content_schema(),
        "rules": {
            "endpoint": "safe same-origin relative path beginning with a single slash",
            "pulse_name": "must reference descriptor.supported_pulses[].pulse_name",
            "surface_id": "must reference descriptor.ui.surfaces[].id",
            "direct_links": "link and card items may target a declared surface directly",
            "route_aliases": "route items bind a unique child-scoped route_id to a declared surface",
            "route_references": "link and card route_id values must reference a route item in this extension",
            "catalog_menu_hierarchy": (
                "shell.catalog-menu links may declare a portable parent_id that references "
                "another shell.catalog-menu link in this extension; only one child level is allowed"
            ),
            "catalog_menu_parent_route": (
                "parent_route_id optionally groups a link under the unique root menu for that route "
                "among accepted sibling contributions, instead of parent_id; unresolved, ambiguous, "
                "or cyclic references remain flat and never grant provider access"
            ),
            "page_regions": "page.regions sections require a portable region_id and declared surface",
            "unique_ids": ["items.id", "route items.route_id", "preference items.preference_key"],
            "slot_kind_compatibility": {
                slot: list(kinds) for slot, kinds in PHEMAR_HOST_CONTENT_SLOT_KINDS.items()
            },
            "rendering": "all labels and descriptions are text; arbitrary markup and scripts are not accepted",
        },
    }


def _candidate_schema() -> dict[str, Any]:
    """Return the portable feature descriptor schema advertised by every host."""
    schema_object = {
        "type": "object",
        "required": ["type"],
        "properties": {"type": {"type": ["string", "array"]}},
        "additionalProperties": True,
    }
    return {
        "type": "object",
        "required": [
            "contract",
            "version",
            "id",
            "name",
            *REQUIRED_SUB_PHEMAR_DESCRIPTOR_SECTIONS,
        ],
        "properties": {
            "contract": {"const": PHEMAR_FEATURE_CONTRACT},
            "version": {"const": PHEMAR_FEATURE_VERSION},
            "id": {"type": "string", "minLength": 1},
            "name": {"type": "string", "minLength": 1},
            "identity": {
                "type": "object",
                "required": ["id", "name", "role", "agent_id"],
                "properties": {
                    "id": {"type": "string", "minLength": 1},
                    "name": {"type": "string", "minLength": 1},
                    "role": {"const": "phemar"},
                    "agent_id": {"type": "string", "minLength": 1},
                },
            },
            "compatibility": {
                "type": "object",
                "required": ["host_contracts"],
                "properties": {
                    "host_contracts": {
                        "type": "array",
                        "contains": {"const": SUB_PHEMAR_HOST_CONTRACT},
                    },
                    "source_modes": {
                        "type": "array",
                        "items": {"enum": list(SUB_PHEMAR_SOURCE_MODES)},
                        "uniqueItems": True,
                    },
                },
            },
            "sections": {
                "type": "array",
                "minItems": 1,
                "items": {
                    "type": "object",
                    "required": ["id", "label", "kind", "placement"],
                    "properties": {
                        "id": {"type": "string", "minLength": 1},
                        "label": {"type": "string", "minLength": 1},
                        "kind": {"enum": list(SUB_PHEMAR_SECTION_KINDS)},
                        "placement": {"enum": list(SUB_PHEMAR_PLACEMENTS)},
                        "surface_id": {"type": "string", "minLength": 1},
                        "pulse_name": {"type": "string", "minLength": 1},
                        "visibility": {"enum": list(SUB_PHEMAR_SECTION_VISIBILITIES)},
                    },
                    "additionalProperties": True,
                },
            },
            "supported_pulses": {
                "type": "array",
                "minItems": 1,
                "items": {
                    "type": "object",
                    "required": ["name", "pulse_name", "input_schema", "output_schema"],
                    "properties": {
                        "name": {"type": "string", "minLength": 1},
                        "pulse_name": {"type": "string", "minLength": 1},
                        "input_schema": _copy(schema_object),
                        "output_schema": _copy(schema_object),
                    },
                    "additionalProperties": True,
                },
            },
            "ui": {
                "type": "object",
                "required": ["surfaces"],
                "properties": {
                    "surfaces": {
                        "type": "array",
                        "minItems": 1,
                        "items": {
                            "type": "object",
                            "required": ["id", "kind", "placement", "path"],
                            "properties": {
                                "id": {"type": "string", "minLength": 1},
                                "kind": {"enum": list(SUB_PHEMAR_UI_SURFACE_KINDS)},
                                "placement": {"enum": list(SUB_PHEMAR_PLACEMENTS)},
                                "path": {"type": "string", "pattern": "^/(?!/)"},
                                "title": {"type": "string"},
                                "label": {"type": "string"},
                            },
                            "additionalProperties": True,
                        },
                    }
                },
            },
            "permissions": {"type": "object"},
            "lifecycle": {"type": "object"},
            "extensions": {
                "type": "object",
                "properties": {"host_content": _phemar_host_content_schema()},
                "additionalProperties": True,
            },
        },
        "additionalProperties": True,
    }


def build_sub_phemar_spec(overrides: Optional[Mapping[str, Any]] = None) -> dict[str, Any]:
    """Build the inherited host contract, enforcing its non-negotiable safeguards."""
    defaults = {
        "contract": SUB_PHEMAR_HOST_CONTRACT,
        "version": SUB_PHEMAR_SPEC_VERSION,
        "accepts": {"contract": PHEMAR_FEATURE_CONTRACT, "version": PHEMAR_FEATURE_VERSION},
        "required_sections": list(REQUIRED_SUB_PHEMAR_DESCRIPTOR_SECTIONS),
        "candidate_schema": _candidate_schema(),
        "host_content": build_phemar_host_content_spec(),
        "acceptance": {
            "pulse_name": ACCEPT_SUB_PHEMAR_PULSE_NAME,
            "practice_id": ACCEPT_SUB_PHEMAR_PULSE_NAME,
            "pulse_mode": "validation-only",
            "http_path": "/api/sub-phemars/accept",
            "validation_path": "/api/sub-phemars/validate",
            "mutation_authorization": "host-admin",
        },
        "discovery": {
            "spec_path": "/api/sub-phemars/spec",
            "descriptor_path": "/api/sub-phemars/descriptor",
            "registry_path": "/api/sub-phemars",
            "manager_path": "/sub-phemars",
        },
        "trust": {
            "required": True,
            "source": "plaza",
            "mode": "explicit-server-verification",
            "status_path": directory_search.PATH,
            "status_query": {"view": "trust", "pit_type": "Phemar", "live_only": 1, "id": "<provider agent id>"},
            "requirements": ["trusted", "live", "requestable", "matching_agent_identity"],
            "client_assertions_accepted": False,
            "host_admin_approval": {
                "durable": True,
                "viewer_token_persisted": False,
                "plaza_ui_initial_trust": "current-viewer-trusted-row",
                "direct_admin_initial_trust": "explicit-admin-approval-with-live-requestable-plaza-row",
                "revalidation_requires": [
                    "pinned_plaza_registration",
                    "pinned_provider_origin",
                    "live",
                    "requestable",
                    "matching_descriptor",
                    "matching_topology",
                ],
                "viewer_trust_required_after_approval": False,
            },
        },
        "storage": {
            "source_of_truth": "server",
            "registry_field": "phemar.sub_phemars",
            "browser_cache": "non-authoritative",
        },
        "cache": {
            "strategy": "stale-while-revalidate",
            "serve_last_known_good": True,
            "revalidate_after_seconds": DEFAULT_SUB_PHEMAR_REVALIDATE_SECONDS,
            "show_connection_errors_only_after_user_action": True,
            "background_revalidation_on_read": True,
            "manual_revalidation_path": "/api/sub-phemars/revalidate",
        },
        "safety": {
            "reject_self": True,
            "reject_cycles": True,
            "max_depth": DEFAULT_SUB_PHEMAR_MAX_DEPTH,
            "identity_fields": ["identity.agent_id", "identity.id"],
            "topology_source": "bounded-server-observed-provider-registries",
            "topology_fail_closed": True,
            "topology_max_nodes": DEFAULT_SUB_PHEMAR_TOPOLOGY_MAX_NODES,
            "topology_max_edges": DEFAULT_SUB_PHEMAR_TOPOLOGY_MAX_EDGES,
            "topology_max_children_per_node": DEFAULT_SUB_PHEMAR_TOPOLOGY_MAX_CHILDREN,
            "topology_timeout_seconds": DEFAULT_SUB_PHEMAR_TOPOLOGY_TIMEOUT_SECONDS,
        },
        "display": {
            "required_info": list(REQUIRED_SUB_PHEMAR_DESCRIPTOR_SECTIONS),
        },
    }
    spec = _deep_merge(defaults, overrides or {})

    # Config may tighten these rules but must not turn them off.
    spec["contract"] = SUB_PHEMAR_HOST_CONTRACT
    spec["version"] = SUB_PHEMAR_SPEC_VERSION
    spec["accepts"] = {"contract": PHEMAR_FEATURE_CONTRACT, "version": PHEMAR_FEATURE_VERSION}
    spec["required_sections"] = list(REQUIRED_SUB_PHEMAR_DESCRIPTOR_SECTIONS)
    spec["candidate_schema"] = _candidate_schema()
    spec["host_content"] = build_phemar_host_content_spec()
    spec.setdefault("acceptance", {}).update(
        {
            "pulse_name": ACCEPT_SUB_PHEMAR_PULSE_NAME,
            "practice_id": ACCEPT_SUB_PHEMAR_PULSE_NAME,
            "pulse_mode": "validation-only",
            "http_path": "/api/sub-phemars/accept",
            "validation_path": "/api/sub-phemars/validate",
            "mutation_authorization": "host-admin",
        }
    )
    spec.setdefault("trust", {}).update(
        {
            "required": True,
            "source": "plaza",
            "mode": "explicit-server-verification",
            "client_assertions_accepted": False,
            "host_admin_approval": {
                "durable": True,
                "viewer_token_persisted": False,
                "plaza_ui_initial_trust": "current-viewer-trusted-row",
                "direct_admin_initial_trust": "explicit-admin-approval-with-live-requestable-plaza-row",
                "revalidation_requires": [
                    "pinned_plaza_registration",
                    "pinned_provider_origin",
                    "live",
                    "requestable",
                    "matching_descriptor",
                    "matching_topology",
                ],
                "viewer_trust_required_after_approval": False,
            },
        }
    )
    spec.setdefault("storage", {}).update(
        {"source_of_truth": "server", "browser_cache": "non-authoritative"}
    )
    spec.setdefault("cache", {}).update(
        {
            "strategy": "stale-while-revalidate",
            "serve_last_known_good": True,
            "background_revalidation_on_read": True,
            "manual_revalidation_path": "/api/sub-phemars/revalidate",
        }
    )
    safety = spec.setdefault("safety", {})
    safety.update(
        {
            "reject_self": True,
            "reject_cycles": True,
            "topology_source": "bounded-server-observed-provider-registries",
            "topology_fail_closed": True,
        }
    )
    try:
        configured_depth = int(safety.get("max_depth") or DEFAULT_SUB_PHEMAR_MAX_DEPTH)
    except (TypeError, ValueError):
        configured_depth = DEFAULT_SUB_PHEMAR_MAX_DEPTH
    safety["max_depth"] = max(1, min(configured_depth, 32))
    for key, default, maximum in (
        ("topology_max_nodes", DEFAULT_SUB_PHEMAR_TOPOLOGY_MAX_NODES, 512),
        ("topology_max_edges", DEFAULT_SUB_PHEMAR_TOPOLOGY_MAX_EDGES, 2048),
        ("topology_max_children_per_node", DEFAULT_SUB_PHEMAR_TOPOLOGY_MAX_CHILDREN, 128),
        ("topology_timeout_seconds", DEFAULT_SUB_PHEMAR_TOPOLOGY_TIMEOUT_SECONDS, 30),
    ):
        try:
            configured = int(safety.get(key) or default)
        except (TypeError, ValueError):
            configured = default
        safety[key] = max(1, min(configured, maximum))
    spec.setdefault("display", {})["required_info"] = list(REQUIRED_SUB_PHEMAR_DESCRIPTOR_SECTIONS)
    return spec


def accept_sub_phemar_supported_pulse(spec: Optional[Mapping[str, Any]] = None) -> dict[str, Any]:
    """Return the typed pulse definition inherited by every Phemar."""
    contract = build_sub_phemar_spec(spec)
    return {
        "id": ACCEPT_SUB_PHEMAR_PULSE_NAME,
        "name": ACCEPT_SUB_PHEMAR_PULSE_NAME,
        "pulse_name": ACCEPT_SUB_PHEMAR_PULSE_NAME,
        "pulse_address": f"plaza://pulse/{ACCEPT_SUB_PHEMAR_PULSE_NAME}",
        "practice_id": ACCEPT_SUB_PHEMAR_PULSE_NAME,
        "description": "Describe the host contract and validate a Phemar feature descriptor without mutating attachments.",
        "tags": ["phemar", "sub-phemar", "composition", "plaza-trusted"],
        "input_schema": {
            "type": "object",
            "properties": {
                "candidate": _copy(contract["candidate_schema"]),
                "provider_agent_id": {
                    "type": "string",
                    "description": "Plaza registration id when it differs from the descriptor's stable logical id.",
                },
                "provider_address": {"type": "string"},
            },
        },
        "output_schema": {
            "type": "object",
            "required": ["contract", "accepted", "attached", "issues", "digest"],
            "properties": {
                "contract": {"const": SUB_PHEMAR_HOST_CONTRACT},
                "accepted": {"type": ["boolean", "null"]},
                "attached": {"type": "boolean"},
                "issues": {"type": "array"},
                "digest": {"type": ["string", "null"]},
                "attachment": {"type": ["object", "null"]},
            },
        },
    }


def _issue(issues: list[dict[str, str]], code: str, path: str, message: str) -> None:
    issues.append({"code": code, "path": path, "message": message})


def _required_text(document: Mapping[str, Any], field: str, path: str, issues: list[dict[str, str]]) -> str:
    value = document.get(field)
    if not isinstance(value, str) or not value.strip():
        _issue(issues, "required_text", f"{path}.{field}", "A non-empty string is required.")
        return ""
    return value.strip()


def _required_mapping(
    document: Mapping[str, Any], field: str, path: str, issues: list[dict[str, str]]
) -> Optional[Mapping[str, Any]]:
    value = document.get(field)
    if not isinstance(value, Mapping):
        _issue(issues, "required_object", f"{path}.{field}", "A JSON object is required.")
        return None
    return value


def _required_list(
    document: Mapping[str, Any], field: str, path: str, issues: list[dict[str, str]]
) -> Optional[list[Any]]:
    value = document.get(field)
    if not isinstance(value, list) or not value:
        _issue(issues, "required_list", f"{path}.{field}", "A non-empty array is required.")
        return None
    return value


def _unique(value: str, *, path: str, seen: set[str], issues: list[dict[str, str]]) -> None:
    if not value:
        return
    if value in seen:
        _issue(issues, "duplicate_id", path, f"Identifier '{value}' must be unique.")
    else:
        seen.add(value)


def _safe_ui_path(value: Any) -> bool:
    if not isinstance(value, str) or not value or value != value.strip():
        return False
    if not value.startswith("/") or value.startswith("//") or "\\" in value:
        return False
    if any(character in value for character in ("\r", "\n", "\t")):
        return False
    parsed = urlsplit(value)
    if parsed.scheme or parsed.netloc or parsed.fragment:
        return False
    decoded = unquote(parsed.path)
    return "\\" not in decoded and all(segment not in {".", ".."} for segment in decoded.split("/"))


def _host_content_text(
    document: Mapping[str, Any],
    field: str,
    path: str,
    issues: list[dict[str, str]],
    *,
    required: bool = False,
    max_length: int = 500,
) -> str:
    """Read one bounded, text-only host-content value."""
    if field not in document:
        if required:
            _issue(issues, "required_text", f"{path}.{field}", "A non-empty string is required.")
        return ""
    value = document.get(field)
    if not isinstance(value, str) or not value.strip():
        _issue(
            issues,
            "required_text" if required else "host_content_text",
            f"{path}.{field}",
            "A non-empty string is required." if required else "The value must be a non-empty string.",
        )
        return ""
    normalized = value.strip()
    if len(normalized) > max_length:
        _issue(
            issues,
            "host_content_length",
            f"{path}.{field}",
            f"The value must contain at most {max_length} characters.",
        )
    if _HOST_CONTENT_CONTROL_CHARACTERS.search(normalized):
        _issue(
            issues,
            "host_content_control",
            f"{path}.{field}",
            "Control characters are not allowed.",
        )
    return normalized


def _descriptor_pulse_names(descriptor: Mapping[str, Any]) -> set[str]:
    pulses = descriptor.get("supported_pulses")
    if not isinstance(pulses, list):
        return set()
    return {
        str(pulse.get("pulse_name")).strip()
        for pulse in pulses
        if isinstance(pulse, Mapping)
        and isinstance(pulse.get("pulse_name"), str)
        and str(pulse.get("pulse_name")).strip()
    }


def _descriptor_surface_ids(descriptor: Mapping[str, Any]) -> set[str]:
    ui = descriptor.get("ui")
    if not isinstance(ui, Mapping) or not isinstance(ui.get("surfaces"), list):
        return set()
    return {
        str(surface.get("id")).strip()
        for surface in ui["surfaces"]
        if isinstance(surface, Mapping)
        and isinstance(surface.get("id"), str)
        and str(surface.get("id")).strip()
    }


def _finite_json_number(value: Any) -> bool:
    """Return whether a value is a finite JSON-style number without int overflow."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    return isinstance(value, int) or math.isfinite(value)


def _validate_host_content_default(
    item: Mapping[str, Any],
    *,
    value_type: str,
    option_values: set[str],
    path: str,
    issues: list[dict[str, str]],
) -> None:
    """Validate a preference default against its declared portable value type."""
    if "default_value" not in item:
        return
    value = item.get("default_value")
    valid = False
    if value_type == "boolean":
        valid = isinstance(value, bool)
    elif value_type == "string":
        valid = isinstance(value, str) and len(value) <= 500 and not _HOST_CONTENT_CONTROL_CHARACTERS.search(value)
    elif value_type == "number":
        valid = _finite_json_number(value)
    elif value_type == "select":
        valid = isinstance(value, str) and value in option_values
    if not valid:
        _issue(
            issues,
            "host_content_preference_default",
            f"{path}.default_value",
            "The default value must match value_type and, for select, one declared option.",
        )


def _validate_host_content_preference_options(
    item: Mapping[str, Any],
    *,
    value_type: str,
    path: str,
    issues: list[dict[str, str]],
) -> set[str]:
    """Validate bounded select options and return their normalized values."""
    if value_type != "select":
        if "options" in item:
            _issue(
                issues,
                "host_content_preference_options",
                f"{path}.options",
                "Options are only allowed when value_type is 'select'.",
            )
        return set()
    options = item.get("options")
    if not isinstance(options, list) or not options:
        _issue(
            issues,
            "host_content_preference_options",
            f"{path}.options",
            "A select preference requires a non-empty options array.",
        )
        return set()
    if len(options) > PHEMAR_HOST_CONTENT_MAX_SELECT_OPTIONS:
        _issue(
            issues,
            "host_content_preference_option_limit",
            f"{path}.options",
            f"At most {PHEMAR_HOST_CONTENT_MAX_SELECT_OPTIONS} options are allowed.",
        )
    values: set[str] = set()
    for index, option in enumerate(options[:PHEMAR_HOST_CONTENT_MAX_SELECT_OPTIONS]):
        option_path = f"{path}.options[{index}]"
        if not isinstance(option, Mapping):
            _issue(
                issues,
                "host_content_preference_option_type",
                option_path,
                "Each select option must be a JSON object.",
            )
            continue
        for field in sorted(set(option) - {"value", "label"}, key=str):
            _issue(
                issues,
                "host_content_preference_option_property",
                f"{option_path}.{field}",
                "Unsupported select-option property.",
            )
        value = _host_content_text(
            option,
            "value",
            option_path,
            issues,
            required=True,
            max_length=128,
        )
        _host_content_text(
            option,
            "label",
            option_path,
            issues,
            required=True,
            max_length=160,
        )
        _unique(value, path=f"{option_path}.value", seen=values, issues=issues)
    return values


def validate_phemar_host_content(candidate: Any) -> dict[str, Any]:
    """Validate an optional portable hosted-content extension.

    The complete Phemar descriptor is required so pulse and UI-surface
    references are checked in the same trust decision as the attachment.
    """
    issues: list[dict[str, str]] = []
    if not isinstance(candidate, Mapping):
        _issue(issues, "candidate_type", "$", "A Phemar feature descriptor is required.")
        return {
            "accepted": False,
            "present": False,
            "issues": issues,
            "digest": _feature_digest(candidate),
        }
    descriptor = dict(candidate)
    extensions = descriptor.get("extensions")
    if extensions is None:
        return {
            "accepted": True,
            "present": False,
            "issues": [],
            "digest": _feature_digest(candidate),
        }
    if not isinstance(extensions, Mapping):
        _issue(issues, "extensions_type", "$.extensions", "Descriptor extensions must be a JSON object.")
        return {
            "accepted": False,
            "present": False,
            "issues": issues,
            "digest": _feature_digest(candidate),
        }
    if "host_content" not in extensions:
        return {
            "accepted": True,
            "present": False,
            "issues": [],
            "digest": _feature_digest(candidate),
        }

    extension_path = "$.extensions.host_content"
    extension = extensions.get("host_content")
    if not isinstance(extension, Mapping):
        _issue(
            issues,
            "host_content_type",
            extension_path,
            "Hosted content must be a JSON object.",
        )
        return {
            "accepted": False,
            "present": True,
            "issues": issues,
            "digest": _feature_digest(extension),
        }
    content = dict(extension)
    for field in sorted(
        set(content) - {"contract", "version", "endpoint", "pulse_name", "items"},
        key=str,
    ):
        _issue(
            issues,
            "host_content_property",
            f"{extension_path}.{field}",
            "Unsupported hosted-content property.",
        )

    contract = _host_content_text(
        content,
        "contract",
        extension_path,
        issues,
        required=True,
        max_length=80,
    )
    if contract and contract != PHEMAR_HOST_CONTENT_CONTRACT:
        _issue(
            issues,
            "unsupported_host_content_contract",
            f"{extension_path}.contract",
            f"Expected '{PHEMAR_HOST_CONTENT_CONTRACT}'.",
        )
    version = _host_content_text(
        content,
        "version",
        extension_path,
        issues,
        required=True,
        max_length=16,
    )
    if version and version != PHEMAR_HOST_CONTENT_VERSION:
        _issue(
            issues,
            "unsupported_host_content_version",
            f"{extension_path}.version",
            f"Expected version '{PHEMAR_HOST_CONTENT_VERSION}'.",
        )
    endpoint = _host_content_text(
        content,
        "endpoint",
        extension_path,
        issues,
        required=True,
        max_length=500,
    )
    if endpoint and not _safe_ui_path(endpoint):
        _issue(
            issues,
            "unsafe_host_content_endpoint",
            f"{extension_path}.endpoint",
            "The endpoint must be a safe same-origin relative path beginning with a single slash.",
        )
    pulse_name = _host_content_text(
        content,
        "pulse_name",
        extension_path,
        issues,
        required=True,
        max_length=128,
    )
    if pulse_name and pulse_name not in _descriptor_pulse_names(descriptor):
        _issue(
            issues,
            "host_content_pulse_reference",
            f"{extension_path}.pulse_name",
            "The referenced supported pulse does not exist.",
        )

    items = content.get("items")
    if not isinstance(items, list) or not items:
        _issue(
            issues,
            "host_content_items",
            f"{extension_path}.items",
            "A non-empty array is required.",
        )
        items = []
    elif len(items) > PHEMAR_HOST_CONTENT_MAX_ITEMS:
        _issue(
            issues,
            "host_content_item_limit",
            f"{extension_path}.items",
            f"At most {PHEMAR_HOST_CONTENT_MAX_ITEMS} items are allowed.",
        )

    declared_route_ids = {
        str(item.get("route_id")).strip()
        for item in items[:PHEMAR_HOST_CONTENT_MAX_ITEMS]
        if isinstance(item, Mapping)
        and item.get("kind") == "route"
        and isinstance(item.get("route_id"), str)
        and _PORTABLE_HOST_CONTENT_ROUTE_ID.fullmatch(str(item.get("route_id")).strip())
    }
    surface_ids = _descriptor_surface_ids(descriptor)
    item_ids: set[str] = set()
    route_ids: set[str] = set()
    preference_keys: set[str] = set()
    contact_values: set[str] = set()
    known_item_fields = set(PHEMAR_HOST_CONTENT_ITEM_FIELDS)
    known_kinds = {
        kind
        for slot_kinds in PHEMAR_HOST_CONTENT_SLOT_KINDS.values()
        for kind in slot_kinds
    }
    item_records: list[dict[str, Any]] = []
    for index, raw_item in enumerate(items[:PHEMAR_HOST_CONTENT_MAX_ITEMS]):
        path = f"{extension_path}.items[{index}]"
        if not isinstance(raw_item, Mapping):
            _issue(
                issues,
                "host_content_item_type",
                path,
                "Each content item must be a JSON object.",
            )
            continue
        item = dict(raw_item)
        for field in sorted(set(item) - known_item_fields, key=str):
            _issue(
                issues,
                "host_content_item_property",
                f"{path}.{field}",
                "Unsupported hosted-content item property.",
            )

        item_id = _host_content_text(item, "id", path, issues, required=True, max_length=128)
        if item_id:
            if not _PORTABLE_HOST_CONTENT_ITEM_ID.fullmatch(item_id):
                _issue(
                    issues,
                    "host_content_item_id",
                    f"{path}.id",
                    "The item id must be portable.",
                )
            _unique(item_id, path=f"{path}.id", seen=item_ids, issues=issues)
        slot = _host_content_text(item, "slot", path, issues, required=True, max_length=80)
        kind = _host_content_text(item, "kind", path, issues, required=True, max_length=32)
        allowed_kinds = PHEMAR_HOST_CONTENT_SLOT_KINDS.get(slot) if slot else None
        if slot and allowed_kinds is None:
            _issue(
                issues,
                "host_content_slot",
                f"{path}.slot",
                f"Allowed slots: {', '.join(PHEMAR_HOST_CONTENT_SLOT_KINDS)}.",
            )
        if kind and kind not in known_kinds:
            _issue(
                issues,
                "host_content_kind",
                f"{path}.kind",
                f"Allowed kinds: {', '.join(sorted(known_kinds))}.",
            )
        elif kind and allowed_kinds is not None and kind not in allowed_kinds:
            _issue(
                issues,
                "host_content_slot_kind",
                f"{path}.kind",
                f"Kind '{kind}' is not allowed in slot '{slot}'.",
            )

        parent_id = _host_content_text(
            item,
            "parent_id",
            path,
            issues,
            max_length=128,
        )
        parent_route_id = _host_content_text(item, "parent_route_id", path, issues, max_length=64)
        if parent_route_id:
            if not _PORTABLE_HOST_CONTENT_ROUTE_ID.fullmatch(parent_route_id):
                _issue(issues, "host_content_parent_route", f"{path}.parent_route_id", "The parent route must be portable.")
            if slot != "shell.catalog-menu" or kind != "link" or parent_id:
                _issue(issues, "host_content_parent_scope", f"{path}.parent_route_id", "Use parent_route_id only on catalog-menu links, without parent_id.")
            if parent_route_id == item.get("route_id"):
                _issue(issues, "host_content_parent_self", f"{path}.parent_route_id", "A menu link cannot be its own parent route.")
        if parent_id:
            if not _PORTABLE_HOST_CONTENT_ITEM_ID.fullmatch(parent_id):
                _issue(
                    issues,
                    "host_content_parent_id",
                    f"{path}.parent_id",
                    "The parent id must be portable.",
                )
            if slot != "shell.catalog-menu" or kind != "link":
                _issue(
                    issues,
                    "host_content_parent_scope",
                    f"{path}.parent_id",
                    "parent_id is only allowed on shell.catalog-menu link items.",
                )
        item_records.append(
            {
                "id": item_id,
                "parent_id": parent_id,
                "parent_route_id": parent_route_id,
                "path": path,
                "slot": slot,
                "kind": kind,
            }
        )

        _host_content_text(item, "label", path, issues, required=True, max_length=160)
        _host_content_text(item, "description", path, issues, max_length=500)
        _host_content_text(item, "detail", path, issues, max_length=300)
        for field in ("icon", "tone"):
            token = _host_content_text(item, field, path, issues, max_length=128)
            if token and not _PORTABLE_HOST_CONTENT_KEY.fullmatch(token):
                _issue(
                    issues,
                    "host_content_style_token",
                    f"{path}.{field}",
                    "Display tokens must be portable lowercase identifiers.",
                )
        if "order" in item:
            order = item.get("order")
            if not _finite_json_number(order):
                _issue(
                    issues,
                    "host_content_order",
                    f"{path}.order",
                    "Order must be a finite number.",
                )

        route_required = kind == "route"
        route_id = _host_content_text(
            item,
            "route_id",
            path,
            issues,
            required=route_required,
            max_length=64,
        )
        if route_id:
            if not _PORTABLE_HOST_CONTENT_ROUTE_ID.fullmatch(route_id):
                _issue(
                    issues,
                    "host_content_route_id",
                    f"{path}.route_id",
                    "Route id must be a portable lowercase identifier.",
                )
            if kind == "route":
                _unique(route_id, path=f"{path}.route_id", seen=route_ids, issues=issues)
            elif kind in {"link", "card"}:
                if route_id not in declared_route_ids:
                    _issue(
                        issues,
                        "host_content_route_reference",
                        f"{path}.route_id",
                        "The referenced route is not declared by this extension.",
                    )
            else:
                _issue(
                    issues,
                    "host_content_kind_field",
                    f"{path}.route_id",
                    "route_id is only allowed on route, link, and card items.",
                )

        surface_required = kind in {"route", "panel", "section"}
        surface_id = _host_content_text(
            item,
            "surface_id",
            path,
            issues,
            required=surface_required,
            max_length=128,
        )
        if surface_id:
            if kind not in {"link", "card", "route", "panel", "section"}:
                _issue(
                    issues,
                    "host_content_kind_field",
                    f"{path}.surface_id",
                    "This item kind cannot target a UI surface.",
                )
            elif surface_id not in surface_ids:
                _issue(
                    issues,
                    "host_content_surface_reference",
                    f"{path}.surface_id",
                    "The referenced UI surface does not exist.",
                )
        if kind in {"link", "card"} and not surface_id and not route_id:
            _issue(
                issues,
                "host_content_target",
                path,
                "Link and card items require a surface_id or declared route_id target.",
            )

        region_required = slot == "page.regions"
        region_id = _host_content_text(
            item,
            "region_id",
            path,
            issues,
            required=region_required,
            max_length=64,
        )
        if region_id:
            if not _PORTABLE_HOST_CONTENT_ROUTE_ID.fullmatch(region_id):
                _issue(
                    issues,
                    "host_content_region_id",
                    f"{path}.region_id",
                    "Region id must be a portable lowercase identifier.",
                )
            if not region_required:
                _issue(
                    issues,
                    "host_content_kind_field",
                    f"{path}.region_id",
                    "region_id is only allowed in the page.regions slot.",
                )

        if kind == "option":
            value = _host_content_text(
                item,
                "value",
                path,
                issues,
                required=True,
                max_length=160,
            )
            _unique(value, path=f"{path}.value", seen=contact_values, issues=issues)
        elif "value" in item:
            _issue(
                issues,
                "host_content_kind_field",
                f"{path}.value",
                "value is only allowed on option items.",
            )

        preference_fields = {"preference_key", "value_type", "default_value", "options"}
        if kind == "preference":
            preference_key = _host_content_text(
                item,
                "preference_key",
                path,
                issues,
                required=True,
                max_length=128,
            )
            if preference_key:
                if not _PORTABLE_HOST_CONTENT_KEY.fullmatch(preference_key):
                    _issue(
                        issues,
                        "host_content_preference_key",
                        f"{path}.preference_key",
                        "Preference key must be a portable lowercase identifier.",
                    )
                _unique(
                    preference_key,
                    path=f"{path}.preference_key",
                    seen=preference_keys,
                    issues=issues,
                )
            value_type = _host_content_text(
                item,
                "value_type",
                path,
                issues,
                required=True,
                max_length=32,
            )
            if value_type and value_type not in PHEMAR_HOST_CONTENT_VALUE_TYPES:
                _issue(
                    issues,
                    "host_content_preference_type",
                    f"{path}.value_type",
                    f"Allowed value types: {', '.join(PHEMAR_HOST_CONTENT_VALUE_TYPES)}.",
                )
            option_values = _validate_host_content_preference_options(
                item,
                value_type=value_type,
                path=path,
                issues=issues,
            )
            _validate_host_content_default(
                item,
                value_type=value_type,
                option_values=option_values,
                path=path,
                issues=issues,
            )
        else:
            for field in sorted(preference_fields & set(item)):
                _issue(
                    issues,
                    "host_content_kind_field",
                    f"{path}.{field}",
                    f"{field} is only allowed on preference items.",
                )

    catalog_links: dict[str, dict[str, Any]] = {}
    parent_by_id: dict[str, str] = {}
    for record in item_records:
        item_id = record["id"]
        if (
            item_id
            and _PORTABLE_HOST_CONTENT_ITEM_ID.fullmatch(item_id)
            and record["slot"] == "shell.catalog-menu"
            and record["kind"] == "link"
        ):
            catalog_links.setdefault(item_id, record)
            parent_id = record["parent_id"]
            if parent_id and _PORTABLE_HOST_CONTENT_ITEM_ID.fullmatch(parent_id):
                parent_by_id.setdefault(item_id, parent_id)

    cyclic_item_ids: set[str] = set()
    for start_id in parent_by_id:
        chain: list[str] = []
        positions: dict[str, int] = {}
        current_id = start_id
        while current_id in parent_by_id:
            if current_id in positions:
                cycle = chain[positions[current_id] :]
                if len(cycle) > 1:
                    cyclic_item_ids.update(cycle)
                break
            positions[current_id] = len(chain)
            chain.append(current_id)
            current_id = parent_by_id[current_id]

    for record in item_records:
        item_id = record["id"]
        parent_id = record["parent_id"]
        if (
            not item_id
            or not parent_id
            or record["slot"] != "shell.catalog-menu"
            or record["kind"] != "link"
            or not _PORTABLE_HOST_CONTENT_ITEM_ID.fullmatch(parent_id)
        ):
            continue
        parent_path = f"{record['path']}.parent_id"
        if parent_id == item_id:
            _issue(
                issues,
                "host_content_parent_self",
                parent_path,
                "A catalog-menu link cannot be its own parent.",
            )
            continue
        parent = catalog_links.get(parent_id)
        if parent is None:
            _issue(
                issues,
                "host_content_parent_reference",
                parent_path,
                "The referenced parent must be another shell.catalog-menu link in this extension.",
            )
            continue
        if item_id in cyclic_item_ids:
            _issue(
                issues,
                "host_content_parent_cycle",
                parent_path,
                "Catalog-menu parent relationships cannot form a cycle.",
            )
        elif parent.get("parent_id") or parent.get("parent_route_id"):
            _issue(
                issues,
                "host_content_parent_nested",
                parent_path,
                "Only one catalog-menu child level is allowed; a parent cannot have a parent_id.",
            )

    return {
        "accepted": not issues,
        "present": True,
        "issues": issues,
        "digest": _feature_digest(content),
    }


def _identity_tokens(identity: Any) -> set[str]:
    if isinstance(identity, Mapping):
        values = (identity.get("agent_id"), identity.get("id"))
    elif isinstance(identity, (list, tuple, set)):
        tokens: set[str] = set()
        for entry in identity:
            tokens.update(_identity_tokens(entry))
        return tokens
    else:
        values = (identity,)
    return {str(value or "").strip().lower() for value in values if str(value or "").strip()}


def validate_sub_phemar_descriptor(
    candidate: Any,
    *,
    parent_identity: Any = None,
    parent_ancestry: Any = None,
    max_depth: int = DEFAULT_SUB_PHEMAR_MAX_DEPTH,
    requested_depth: Optional[int] = None,
) -> dict[str, Any]:
    """Validate one child descriptor and enforce generic composition safety."""
    issues: list[dict[str, str]] = []
    digest = _feature_digest(candidate)
    if not isinstance(candidate, Mapping):
        _issue(issues, "candidate_type", "$", "The candidate must be a JSON object.")
        return {"accepted": False, "issues": issues, "digest": digest, "descriptor": None}
    descriptor = _copy(dict(candidate))
    contract = _required_text(descriptor, "contract", "$", issues)
    if contract and contract != PHEMAR_FEATURE_CONTRACT:
        _issue(issues, "unsupported_contract", "$.contract", f"Expected '{PHEMAR_FEATURE_CONTRACT}'.")
    version = _required_text(descriptor, "version", "$", issues)
    if version and version != PHEMAR_FEATURE_VERSION:
        _issue(issues, "unsupported_version", "$.version", f"Expected version '{PHEMAR_FEATURE_VERSION}'.")
    _required_text(descriptor, "id", "$", issues)
    _required_text(descriptor, "name", "$", issues)

    identity = _required_mapping(descriptor, "identity", "$", issues)
    child_tokens: set[str] = set()
    if identity is not None:
        _required_text(identity, "id", "$.identity", issues)
        _required_text(identity, "name", "$.identity", issues)
        role = _required_text(identity, "role", "$.identity", issues)
        _required_text(identity, "agent_id", "$.identity", issues)
        if role and role.lower() != "phemar":
            _issue(issues, "identity_role", "$.identity.role", "The role must be 'phemar'.")
        child_tokens = _identity_tokens(identity)

    compatibility = _required_mapping(descriptor, "compatibility", "$", issues)
    if compatibility is not None:
        host_contracts = _required_list(compatibility, "host_contracts", "$.compatibility", issues)
        if host_contracts is not None:
            normalized = [str(value).strip() for value in host_contracts if isinstance(value, str) and value.strip()]
            if len(normalized) != len(host_contracts):
                _issue(issues, "host_contract_type", "$.compatibility.host_contracts", "Every host contract must be a non-empty string.")
            if SUB_PHEMAR_HOST_CONTRACT not in normalized:
                _issue(issues, "incompatible_host", "$.compatibility.host_contracts", f"The candidate must declare '{SUB_PHEMAR_HOST_CONTRACT}'.")

    pulses = _required_list(descriptor, "supported_pulses", "$", issues)
    pulse_names: set[str] = set()
    if pulses is not None:
        for index, pulse in enumerate(pulses):
            path = f"$.supported_pulses[{index}]"
            if not isinstance(pulse, Mapping):
                _issue(issues, "pulse_type", path, "Each supported pulse must be a JSON object.")
                continue
            _required_text(pulse, "name", path, issues)
            pulse_name = _required_text(pulse, "pulse_name", path, issues)
            _unique(pulse_name, path=f"{path}.pulse_name", seen=pulse_names, issues=issues)
            for schema_field in ("input_schema", "output_schema"):
                schema = _required_mapping(pulse, schema_field, path, issues)
                if schema is not None and not schema.get("type"):
                    _issue(issues, "schema_type", f"{path}.{schema_field}.type", "The schema must declare a type.")

    ui = _required_mapping(descriptor, "ui", "$", issues)
    surfaces: Optional[list[Any]] = None
    surface_ids: set[str] = set()
    if ui is not None:
        surfaces = _required_list(ui, "surfaces", "$.ui", issues)
        if surfaces is not None:
            for index, surface in enumerate(surfaces):
                path = f"$.ui.surfaces[{index}]"
                if not isinstance(surface, Mapping):
                    _issue(issues, "surface_type", path, "Each UI surface must be a JSON object.")
                    continue
                surface_id = _required_text(surface, "id", path, issues)
                _unique(surface_id, path=f"{path}.id", seen=surface_ids, issues=issues)
                kind = _required_text(surface, "kind", path, issues)
                if kind and kind not in SUB_PHEMAR_UI_SURFACE_KINDS:
                    _issue(issues, "surface_kind", f"{path}.kind", f"Allowed kinds: {', '.join(SUB_PHEMAR_UI_SURFACE_KINDS)}.")
                placement = _required_text(surface, "placement", path, issues)
                if placement and placement not in SUB_PHEMAR_PLACEMENTS:
                    _issue(issues, "placement", f"{path}.placement", f"Allowed placements: {', '.join(SUB_PHEMAR_PLACEMENTS)}.")
                if not any(isinstance(surface.get(key), str) and surface.get(key).strip() for key in ("title", "label")):
                    _issue(issues, "surface_label", path, "A non-empty title or label is required.")
                if not _safe_ui_path(surface.get("path")):
                    _issue(issues, "unsafe_ui_path", f"{path}.path", "UI paths must be safe same-origin relative paths.")

    sections = _required_list(descriptor, "sections", "$", issues)
    section_ids: set[str] = set()
    if sections is not None:
        for index, section in enumerate(sections):
            path = f"$.sections[{index}]"
            if not isinstance(section, Mapping):
                _issue(issues, "section_type", path, "Each section must be a JSON object.")
                continue
            section_id = _required_text(section, "id", path, issues)
            _unique(section_id, path=f"{path}.id", seen=section_ids, issues=issues)
            _required_text(section, "label", path, issues)
            kind = _required_text(section, "kind", path, issues)
            if kind and kind not in SUB_PHEMAR_SECTION_KINDS:
                _issue(issues, "section_kind", f"{path}.kind", f"Allowed kinds: {', '.join(SUB_PHEMAR_SECTION_KINDS)}.")
            placement = _required_text(section, "placement", path, issues)
            if placement and placement not in SUB_PHEMAR_PLACEMENTS:
                _issue(issues, "placement", f"{path}.placement", f"Allowed placements: {', '.join(SUB_PHEMAR_PLACEMENTS)}.")
            visibility = section.get("visibility")
            if visibility is not None and visibility not in SUB_PHEMAR_SECTION_VISIBILITIES:
                _issue(
                    issues,
                    "section_visibility",
                    f"{path}.visibility",
                    f"Allowed visibility values: {', '.join(SUB_PHEMAR_SECTION_VISIBILITIES)}.",
                )
            surface_id = section.get("surface_id")
            if surface_id is not None and (not isinstance(surface_id, str) or not surface_id.strip() or (surfaces is not None and surface_id not in surface_ids)):
                _issue(issues, "surface_reference", f"{path}.surface_id", "The referenced UI surface does not exist.")
            pulse_name = section.get("pulse_name")
            if pulse_name is not None and (not isinstance(pulse_name, str) or not pulse_name.strip() or (pulses is not None and pulse_name not in pulse_names)):
                _issue(issues, "pulse_reference", f"{path}.pulse_name", "The referenced supported pulse does not exist.")

    host_content = validate_phemar_host_content(descriptor)
    issues.extend(_copy(host_content["issues"]))
    _required_mapping(descriptor, "permissions", "$", issues)
    lifecycle = _required_mapping(descriptor, "lifecycle", "$", issues)

    parent_tokens = _identity_tokens(parent_identity)
    ancestor_tokens = _identity_tokens(parent_ancestry)
    if child_tokens & parent_tokens:
        _issue(issues, "self_attachment", "$.identity", "A Phemar cannot attach itself.")
    if child_tokens & ancestor_tokens:
        _issue(issues, "attachment_cycle", "$.identity", "The child is already an ancestor of this Phemar.")
    if lifecycle is not None:
        child_ancestry = _identity_tokens(lifecycle.get("ancestry"))
        if parent_tokens & child_ancestry:
            _issue(issues, "attachment_cycle", "$.lifecycle.ancestry", "The child ancestry already contains this Phemar.")
        attached_children = lifecycle.get("attached_children")
        descendants = lifecycle.get("descendants")
        child_descendants = _identity_tokens(
            [
                *(attached_children if isinstance(attached_children, list) else []),
                *(descendants if isinstance(descendants, list) else []),
            ]
        )
        if parent_tokens & child_descendants:
            _issue(
                issues,
                "attachment_cycle",
                "$.lifecycle.descendants",
                "The candidate already contains this Phemar in its attached descendants.",
            )

    try:
        depth = int(requested_depth if requested_depth is not None else 1)
    except (TypeError, ValueError):
        depth = 0
    if depth < 1:
        _issue(issues, "attachment_depth", "$.lifecycle.attachment_depth", "Attachment depth must be a positive integer.")
    if depth > max_depth:
        _issue(issues, "max_depth", "$.lifecycle.attachment_depth", f"Attachment depth exceeds the host limit of {max_depth}.")

    return {
        "accepted": not issues,
        "issues": issues,
        "digest": digest,
        "descriptor": descriptor if not issues else None,
        "depth": depth,
    }


__all__ = [
    "ACCEPT_SUB_PHEMAR_PULSE_NAME",
    "DEFAULT_SUB_PHEMAR_MAX_DEPTH",
    "PHEMAR_FEATURE_CONTRACT",
    "PHEMAR_FEATURE_VERSION",
    "PHEMAR_HOST_CONTENT_CONTRACT",
    "PHEMAR_HOST_CONTENT_ITEM_FIELDS",
    "PHEMAR_HOST_CONTENT_MAX_ITEMS",
    "PHEMAR_HOST_CONTENT_SLOT_KINDS",
    "PHEMAR_HOST_CONTENT_VALUE_TYPES",
    "PHEMAR_HOST_CONTENT_VERSION",
    "REQUIRED_SUB_PHEMAR_DESCRIPTOR_SECTIONS",
    "SUB_PHEMAR_HOST_CONTRACT",
    "SUB_PHEMAR_SPEC_VERSION",
    "accept_sub_phemar_supported_pulse",
    "build_phemar_host_content_spec",
    "build_sub_phemar_spec",
    "validate_sub_phemar_descriptor",
    "validate_phemar_host_content",
]
