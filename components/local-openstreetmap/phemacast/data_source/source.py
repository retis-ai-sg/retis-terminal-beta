"""The core every data source runs, on a site or on its owner's computer: its vendor's endpoint catalog, the data_spec,
data_availability and data_fetch pulses in the vendor's names, its card, and serving this computer.

A package subclasses `DataSource` once with what is its own: the party its sources register as, where its vendors'
catalogs are, and its reviewed declarations of the identifiers they take. Each vendor's class then gives
source_profile(), data_access_status() and execute_endpoint().

What only a hosted source does is in hosted_source.py, which no package for an owner's computer ships: registering with
Plaza, a site's own key (`operator_licence`), refreshing the catalog from the vendor's documentation, the consultant's
catalog sync and history plans, and the source lifecycle.
"""

from __future__ import annotations

from abc import ABC
from dataclasses import asdict
from datetime import date, datetime, timezone
import copy
import hashlib
import json
import math
from pathlib import Path
import threading
from typing import Any, Callable, Dict, Mapping

from phemacast.agents.pulser import ConfigInput, _read_config
from phemacast.pulsers.catalog_pulser import CatalogPulser

from . import symbology, vendor_models
from .catalog_reader import JsonCatalogReader, ranked_by_words
from .endpoint_specs import EndpointExecutionResult, EndpointSpec, EndpointSpecSnapshot
from .history import endpoint_history_inputs
from .pulses import SOURCE_PIT_TYPE, source_pulses
from .result_shape import fields_from_schema, table_view
from .source_names import display_name
from .timezones import timezone_fetch


def deep_merge(base: Mapping[str, Any], override: Mapping[str, Any]) -> Dict[str, Any]:
    merged = copy.deepcopy(dict(base))
    for key, value in override.items():
        if isinstance(value, Mapping) and isinstance(merged.get(key), Mapping):
            merged[key] = deep_merge(merged[key], value)
        else:
            merged[key] = copy.deepcopy(value)
    return merged


def json_safe(value: Any) -> Any:
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Mapping):
        return {str(key): json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [json_safe(item) for item in value]
    if hasattr(value, "reset_index") and hasattr(value, "to_dict"):
        try:
            return [json_safe(item) for item in value.reset_index().to_dict(orient="records")]
        except (TypeError, ValueError):
            pass
    if hasattr(value, "to_dict"):
        try:
            return json_safe(value.to_dict())
        except (TypeError, ValueError):
            pass
    if hasattr(value, "tolist"):
        try:
            return json_safe(value.tolist())
        except (TypeError, ValueError):
            pass
    return str(value)

DEFINITIONS_ONLY_REASON = (
    "This source publishes definitions only. Request its data from your own Terminal "
    "with your own provider key; no key or provider request passes through this server."
)


# The vendor terms a source may publish on its card (data_source.terms).
TERMS = ("aiApps", "aiAppsDerived", "derivedLeavesComputer", "valuesInMessages")


class DataSource(CatalogPulser, ABC):
    """Pulser-derived boundary for vendor endpoint specs and direct data access.

    A source gives source_profile(), data_access_status() and execute_endpoint(endpoint, parameters, auth_context).
    A hosted source's base (hosted_source.py) declares them abstract and adds what only a site runs.
    """

    # The party it registers as; its consultant looks for its sources by it. Its vendor's own models
    # (`ai.<party>.vendor.<vendor>`) and its endpoints' extensions (`<party>.base_url`) are named by it too.
    PARTY = ""
    # Where its vendor's endpoint catalog is, unless its config names a folder (`spec_catalog_root`).
    CATALOG_ROOT: Path | None = None
    # The reviewed forms of vendor schemas that can't be published as documented (vendor_models.py).
    VENDOR_CONTRACTS: Path | None = None
    NETWORK_PULSES = ("data_spec", "data_availability", "data_fetch", "schema_query")
    # What the vendor's terms allow for this source's data in AI apps that control a user's Terminal (its MCP). Empty
    # means allowed. {'aiApps': 'forbidden'} makes the Terminal withhold the data from AI apps, and with
    # 'aiAppsDerived': 'allowed' it still shares results a processor computed from it. An operator's config
    # (`ai_apps_terms`) may set it too. It is published as the card's data_source.terms.
    AI_APPS_TERMS: Mapping[str, str] = {}
    # What the vendor's terms allow for what components on the owner's computer make from this source's data, such as a
    # virtual venue's fill tickets (AGENTS.md, Components on one computer share data): {'derivedLeavesComputer':
    # 'allowed'} lets it leave the computer; saying nothing keeps it there. An operator's config (`vendor_terms`) may
    # set it too. Published with the AI app terms as the card's data_source.terms. {'valuesInMessages': 'allowed'} also
    # lets a message the person sends to their own LINE or email carry this source's values; otherwise such a
    # message carries at most what fired, and only with 'derivedLeavesComputer': 'allowed' (phemacast/core/notices.py).
    VENDOR_TERMS: Mapping[str, str] = {}
    # The issues of a model answer that a table may show beside its rows; any other, such as a vendor's error text, never
    # becomes a note (result_shape.table_view).
    NOTE_STATUSES = ("not-found", "mixed-periods", "invalid")
    # What the consultant's memory of a catalog is compared by, after the party's name (hosted_source.py).
    CATALOG_FINGERPRINT_VERSION = "data-source-catalog-v3-parameter-defaults"

    def __init__(
        self,
        config: ConfigInput | None = None,
        *,
        repository: Any = None,
        ingestion: Any = None,
        spec_snapshot: EndpointSpecSnapshot | None = None,
        credential_store: Any = None,
        auto_refresh: bool | None = None,
        **kwargs: Any,
    ):
        if not self.PARTY:
            raise TypeError(f"{type(self).__name__} names no PARTY to register as.")
        config_data = _read_config(config) if config is not None else {}
        self._config_data = dict(config_data) if isinstance(config_data, Mapping) else {}
        # A definitions-only source publishes its catalog, schemas and
        # availability but never executes provider requests or holds keys;
        # users call the provider directly from their own Terminal.
        self._definitions_only = self._spec_only(self._config_data)
        self._credential_store = None if self._definitions_only else credential_store
        self._data_access_guard = threading.RLock()
        self._data_access_verification: Dict[str, Any] = {}
        try:
            self._data_access_verification_ttl_sec = max(
                30,
                int(self._config_data.get("data_access_verification_ttl_sec") or 900),
            )
        except (TypeError, ValueError):
            self._data_access_verification_ttl_sec = 900
        auto_register = bool(kwargs.pop("auto_register", True))
        configured_root = self._config_data.get("spec_catalog_root") or self._config_data.get("endpoint_catalog_root")
        catalog_root = configured_root or self.CATALOG_ROOT
        if repository is None and not catalog_root:
            raise ValueError(f"{type(self).__name__} names no catalog folder (CATALOG_ROOT, or spec_catalog_root in its config).")
        self.spec_repository = repository or self._open_catalog(Path(str(catalog_root)))
        # The vendor's documentation is read only on a site (hosted_source.py builds the readers and parsers).
        self.spec_ingestion = ingestion
        profile = dict(self.source_profile())
        self.vendor_id = str(profile.get("source_id") or profile.get("vendor_id") or "data-source")
        self._symbology = self._identifiers({**profile, **dict(self._config_data.get("source_profile") or {})})
        if spec_snapshot is not None:
            self.spec_repository.save(spec_snapshot)  # a hosted source's repository only
        try:
            self.spec_snapshot = self.spec_repository.load(self.vendor_id)
        except (FileNotFoundError, ValueError):
            self.spec_snapshot = None
        # A site's own key and refreshing the spec from the vendor's documentation (hosted_source.py).
        self._hosted_start(auto_refresh)

        catalog = self._catalog_entries(self.spec_snapshot)
        pulses = source_pulses(self.PARTY)
        supported_pulses = [pulses["data_spec"], pulses["data_availability"]]
        if not self._definitions_only:
            data_fetch = pulses["data_fetch"]
            # The source operator prices its own fetches; a site may publish them free.
            price = self._config_data.get("data_fetch_cost_points")
            if price is not None:
                if type(price) is not int or price < 0:
                    raise ValueError("data_fetch_cost_points must be a non-negative integer.")
                data_fetch["cost_points"] = data_fetch["cost"] = price
            supported_pulses.append(data_fetch)
            supported_pulses.extend(self._hosted_pulses())
        from prompits.core.pulse_models import SCHEMA_QUERY_PULSE
        supported_pulses.append(copy.deepcopy(SCHEMA_QUERY_PULSE))
        for key in ("host", "port", "plaza_url"):
            if key not in kwargs and self._config_data.get(key) is not None:
                kwargs[key] = self._config_data[key]
        name = str(kwargs.pop("name", "") or self._config_data.get("name") or self.__class__.__name__)
        super().__init__(
            config=config,
            name=name,
            supported_pulses=supported_pulses,
            data_catalog=catalog,
            auto_register=False,
            **kwargs,
        )
        if self._credential_store is None and not self._definitions_only:
            self._credential_store = self._open_credential_store()
        if not self._definitions_only:
            self._serve_this_computer()
        self._apply_source_card()
        self._hosted_installs()
        if self.plaza_url and auto_register:
            self.register()

    def _open_catalog(self, root: Path) -> Any:
        """The vendor's endpoint catalog. A hosted source also keeps new snapshots in it (hosted_source.py)."""
        return JsonCatalogReader(root)

    def _identifiers(self, profile: Mapping[str, Any]) -> Dict[str, Any]:
        """The identifiers it takes and returns, as its profile declares them. A package that keeps its sources' reviewed
        declarations looks there when a profile names none. A missing one never means that every identifier is taken."""
        return symbology.configured(self.vendor_id, profile)

    def _hosted_start(self, auto_refresh: bool | None) -> None:
        """A hosted source's own start (hosted_source.py); a source on its owner's computer has none."""

    def _hosted_pulses(self) -> list[Dict[str, Any]]:
        """The pulses only a hosted source adds (historical prices); none on its owner's computer."""
        return []

    def _hosted_installs(self) -> None:
        """What only a hosted source installs once it serves (a provider runtime, the source lifecycle); nothing on its
        owner's computer."""

    def _open_credential_store(self) -> Any:
        """The stored keys a hosted source's config names (hosted_source.py). A source on its owner's computer stores
        none: each Terminal calls the vendor with its own user's key."""
        return None

    def _serve_this_computer(self) -> None:
        """Serve the data pulses to this computer's Terminal, when the config names a local network."""
        from .local_resources import source_local
        source_local(self)

    @classmethod
    def _spec_only(cls, config: Mapping[str, Any]) -> bool:
        """Whether the operator's config publishes definitions only (`data_execution: definitions_only`)."""
        return str(config.get("data_execution") or "").strip().lower() == "definitions_only"

    def _normalized_data_access(
        self,
        value: Mapping[str, Any] | None = None,
        *,
        fetch_ready: bool = False,
        attempt_ready: bool | None = None,
        credential_required: bool = False,
        credential_configured: bool = False,
        verification: str = "",
        verified_at: str = "",
        reason: str = "",
    ) -> Dict[str, Any]:
        configured = dict(value or {})
        required = bool(configured.get("credential_required", credential_required))
        credential = bool(configured.get("credential_configured", credential_configured))
        configured_verification = str(configured.get("verification") or verification or "").strip().lower()
        allowed_verifications = {"public", "unverified", "verified", "failed", "preflight", "unknown"}
        if configured_verification not in allowed_verifications:
            configured_verification = "unknown"
        ready = bool(configured.get("fetch_ready", fetch_ready))
        configured_attempt = configured.get("attempt_ready")
        if configured_attempt is None:
            configured_attempt = attempt_ready if attempt_ready is not None else ready or credential
        can_attempt = bool(configured_attempt)
        if not required and (ready or can_attempt):
            configured_verification = "public" if configured_verification in {"", "unknown", "preflight"} else configured_verification
            ready = configured_verification in {"public", "verified"}
            can_attempt = True
        elif required:
            # A configured credential is only a precondition. Credentialed
            # access is not advertised as usable until a live fetch succeeds.
            can_attempt = bool(can_attempt or credential)
            ready = bool(ready and configured_verification == "verified")
            if configured_verification in {"", "unknown", "preflight"}:
                configured_verification = "unverified" if can_attempt else "unknown"
        if ready:
            can_attempt = True
        status = str(configured.get("status") or "").strip().lower()
        if status not in {"ready", "authentication_required", "unavailable", "unknown"}:
            status = "ready" if ready else "authentication_required" if required else "unavailable"
        if ready:
            status = "ready"
        elif can_attempt and configured_verification == "unverified":
            status = "unknown"
        elif status == "ready":
            status = "unknown" if can_attempt else "authentication_required" if required else "unavailable"
        normalized = {
            "status": status,
            "fetch_ready": ready,
            "attempt_ready": can_attempt,
            "access_mode": "data_source_pulse",
            "credential_required": required,
            "credential_configured": credential,
            "verification": configured_verification or ("unverified" if can_attempt else "unknown"),
            "verified_at": str(configured.get("verified_at") or verified_at or ""),
            "reason": str(configured.get("reason") or reason),
        }

        with self._data_access_guard:
            runtime = copy.deepcopy(self._data_access_verification)
        if not runtime or not can_attempt:
            return normalized
        runtime_verification = str(runtime.get("verification") or "")
        runtime_verified_at = str(runtime.get("verified_at") or "")
        if runtime_verification == "verified" and runtime_verified_at:
            try:
                verified_time = datetime.fromisoformat(runtime_verified_at.replace("Z", "+00:00"))
                if verified_time.tzinfo is None:
                    verified_time = verified_time.replace(tzinfo=timezone.utc)
                age_sec = (datetime.now(timezone.utc) - verified_time.astimezone(timezone.utc)).total_seconds()
            except (TypeError, ValueError):
                age_sec = self._data_access_verification_ttl_sec + 1
            if age_sec <= self._data_access_verification_ttl_sec:
                normalized.update(
                    {
                        "status": "ready",
                        "fetch_ready": True,
                        "verification": "verified",
                        "verified_at": runtime_verified_at,
                        "reason": str(runtime.get("reason") or "A live provider fetch succeeded recently."),
                    }
                )
            else:
                normalized.update(
                    {
                        "status": "unknown",
                        "fetch_ready": False,
                        "verification": "unverified",
                        "verified_at": runtime_verified_at,
                        "reason": "The last successful fetch is stale; run a live fetch to verify current access.",
                    }
                )
        elif runtime_verification == "failed":
            # Only a call can tell whether a provider that didn't answer is back, so the source stays one to ask. A card
            # saying "unavailable" is never asked again: Plaza keeps the card a source registered with, and on 2026-12-24
            # LSEG Workspace registered with it while its app was closed, so its downloads stayed stopped once it was open.
            failed_status = str(runtime.get("status") or "unavailable")
            normalized.update(
                {
                    "status": "unknown" if failed_status == "unavailable" else failed_status,
                    "fetch_ready": False,
                    "verification": "failed",
                    "verified_at": runtime_verified_at,
                    "reason": str(runtime.get("reason") or "The latest live provider access check failed."),
                }
            )
        return normalized

    def _record_data_access_result(self, result: EndpointExecutionResult) -> None:
        """Record only outcomes that prove or disprove the current access path."""
        status = str(result.status or "").strip().lower()
        error = str(result.error or "").strip()
        now = datetime.now(timezone.utc).isoformat()
        update: Dict[str, Any] = {}
        if status == "completed":
            update = {
                "verification": "verified",
                "status": "ready",
                "verified_at": now,
                "reason": "A live provider fetch succeeded recently.",
            }
        elif status == "authentication_required":
            update = {
                "verification": "failed",
                "status": "authentication_required",
                "verified_at": now,
                "reason": error or "The latest provider authentication or entitlement check failed.",
            }
        elif status == "rate_limited":
            update = {
                "verification": "failed",
                "status": "unavailable",
                "verified_at": now,
                "reason": error or "The provider is currently rate limited.",
            }
        elif status == "failed" and any(
            marker in error.lower()
            for marker in (
                "request could not be completed",
                "provider request failed with http status",
                "timed out",
                "connection refused",
                "network is unreachable",
                "resource deadlock avoided",
            )
        ):
            update = {
                "verification": "failed",
                "status": "unavailable",
                "verified_at": now,
                "reason": error or "The latest provider request could not be completed.",
            }
        if not update:
            return
        with self._data_access_guard:
            self._data_access_verification = update
        if hasattr(self, "agent_card"):
            self._apply_source_card()

    def _configured_data_access(self) -> Dict[str, Any] | None:
        if getattr(self, "_definitions_only", False):
            return {
                "status": "unavailable",
                "fetch_ready": False,
                "attempt_ready": False,
                "verification": "unknown",
                "reason": DEFINITIONS_ONLY_REASON,
            }
        profile = self.source_profile()
        connectivity = profile.get("connectivity") if isinstance(profile.get("connectivity"), Mapping) else {}
        configured = connectivity.get("data_access") if isinstance(connectivity, Mapping) else None
        return dict(configured) if isinstance(configured, Mapping) else None

    def _source_owned_credential_configured(self, source_id: str, env_name: str = "") -> bool:
        """Whether the source holds a key of its own: a hosted source may (hosted_source.py)."""
        return False

    def _resolve_source_owned_credential(
        self,
        source_id: str,
        auth_context: Mapping[str, Any],
        *,
        env_name: str = "",
        connection_resolver: Callable[[str], Mapping[str, Any] | None] | None = None,
    ) -> str:
        """The source's own key for a request: none here; a hosted source's is hosted_source.py's."""
        return ""

    def _profile_with_data_access(self) -> Dict[str, Any]:
        profile = copy.deepcopy(dict(self.source_profile()))
        profile["symbology"] = symbology.advertised(self._symbology)
        connectivity = copy.deepcopy(dict(profile.get("connectivity") or {}))
        access = self.data_access_status()
        connectivity["data_access"] = access
        if access["attempt_ready"]:
            connectivity["configuration_required"] = []
        profile["connectivity"] = connectivity
        profile["modelSupport"] = self.answered_models() + self._owner_installed_models()
        profile["modelProtocol"] = "canonical-result/1"
        profile['nativeModelNamespace'] = vendor_models.namespace(self.PARTY, self.vendor_id)
        profile['historical_inputs'] = (self._model_history_inputs() + self._hosted_history_inputs()
                                        + endpoint_history_inputs(self))
        from .timezones import TIMEZONE_SUPPORT
        profile['timezoneSupport'] = copy.deepcopy(TIMEZONE_SUPPORT)
        profile['directAccess'] = self._direct_access()
        # Only a source whose operator owns the data it serves may use the operator's own key.
        profile['operatorOwnedData'] = self._operator_owned_data()
        profile.update(self._hosted_profile())
        terms = self._ai_apps_terms()
        if terms:
            profile['terms'] = terms
        return profile

    def answered_models(self, endpoint: EndpointSpec | None = None) -> list[Dict[str, Any]]:
        """The canonical models it answers, or those one of its endpoints does: none, unless it answers them from the
        consultant's plans (planned_models.py). A source knows only its vendor's API."""
        return []

    def _vendor_models(self, refs: Any = None) -> list[Dict[str, Any]]:
        """Its vendor's endpoints as models of their own, in the vendor's terms."""
        return vendor_models.installed_native(self, refs)

    def execute_model(self, request: Mapping[str, Any], auth_context: Mapping[str, Any]) -> Dict[str, Any]:
        """Its answer to a request for one of its vendor's own models, or for one a site's owner installed."""
        if str((request.get("target_model") or {}).get("id", "")).startswith(vendor_models.namespace(self.PARTY, self.vendor_id) + ".dataset."):
            return vendor_models.execute_native(self, request, auth_context)
        if not request.get("mapping_ref"):  # an installed model is asked for by its mapping
            raise ValueError("No installed source mapping for this model.")
        return self.execute_installed_model(request, auth_context)

    def _owner_installed_models(self, endpoint: EndpointSpec | None = None) -> list[Dict[str, Any]]:
        """The models a site's owner installed on a hosted source (phemacast/data_source/installed_models.py); none on its
        owner's computer, where no Plaza holds their bundles."""
        return []

    def _owner_installed_resources(self) -> list[Dict[str, Any]]:
        """Those models' published resources."""
        return []

    def execute_installed_model(self, request: Mapping[str, Any], auth_context: Mapping[str, Any]) -> Dict[str, Any]:
        """Answer a model a site's owner installed: only a hosted source has any."""
        raise ValueError("The requested target and exact tested mapping chain are not installed.")

    def _hosted_card(self) -> Dict[str, Any]:
        """What a hosted source's card adds (its LAN endpoint); nothing on its owner's computer."""
        return {}

    def _model_history_inputs(self) -> list[Dict[str, Any]]:
        """The binding of the history model it answers; none, unless it answers one from the consultant's plans
        (planned_models.py)."""
        return []

    def _hosted_history_inputs(self) -> list[Dict[str, Any]]:
        """History inputs only a hosted source publishes (historical price mappings); none on its owner's computer."""
        return []

    def _hosted_profile(self) -> Dict[str, Any]:
        """What only a hosted source adds to its card's profile (a site's own key); nothing on its owner's computer."""
        return {}

    def _ai_apps_terms(self) -> Dict[str, str]:
        """The vendor's terms for AI apps and for what is made from its data on the owner's computer (AI_APPS_TERMS and
        VENDOR_TERMS, then the operator's `ai_apps_terms` and `vendor_terms`), checked."""
        config = self._config_data
        terms = {**dict(self.AI_APPS_TERMS or {}), **dict(getattr(self, "VENDOR_TERMS", None) or {}),
                 **dict(config.get("ai_apps_terms") or {}), **dict(config.get("vendor_terms") or {})}
        for key, value in terms.items():
            if key not in TERMS or value not in ("allowed", "forbidden"):
                raise ValueError(f"A source's terms name {', '.join(TERMS)} as allowed or forbidden, not {key}={value!r}.")
        return terms

    def _direct_access(self) -> Dict[str, Any]:
        from .direct_access import summary
        endpoints = self.spec_snapshot.endpoints if self.spec_snapshot else ()
        return summary(((e.transport, self._published_authentication(e), {**dict(e.extensions), **self._direct_extensions(e)})
                       for e in endpoints), self.PARTY)

    def _operator_owned_data(self) -> bool:
        return self._config_data.get("operator_owned_data") is True

    def _operator_key_allowed(self) -> bool:
        # A vendor's data belongs to the vendor. Users bring their own keys in
        # their Terminal, which calls the vendor directly; a source uses its
        # operator's key (credential store or environment) only when that
        # operator owns the data it serves, or (on a site, hosted_source.py)
        # when its site holds the vendor's written agreement for the site's own
        # key (site_key.py). This gate covers every source that reads its key
        # through the two helpers above.
        return self._operator_owned_data()

    def _missing_credential_reason(self) -> str:
        if self._operator_key_allowed():
            return "A source-owned provider credential is required before Data Source pulse access can fetch data."
        if self._direct_access()["credential"] != "none":
            return "Save your own key for this provider in your Terminal; it calls the provider directly."
        return ("Not available with your own key yet: this source publishes no direct call for your Terminal, "
                "and its operator's key serves only data the operator owns.")

    def _apply_source_card(self) -> None:
        card = dict(self.agent_card or {})
        profile = self._profile_with_data_access()
        card["name"] = self.name
        # What people see: the name without its class suffix (source_names.py). Plaza and every lookup keep `name`.
        card["display_name"] = display_name(self.name)
        card["role"] = "pulser"
        card["party"] = self.PARTY
        card["pit_type"] = SOURCE_PIT_TYPE
        card["description"] = str(profile.get("description") or "Data Source agent.")
        card["tags"] = self._merge_unique(card.get("tags"), [self.PARTY, "data-agent", "data-source", self.vendor_id])
        meta = dict(card.get("meta") or {})
        meta["party"] = self.PARTY
        meta["pit_type"] = SOURCE_PIT_TYPE
        meta["data_source"] = profile
        meta.update(self._hosted_card())
        meta["endpoint_count"] = len(self.spec_snapshot.endpoints) if self.spec_snapshot else 0
        meta["spec_snapshot"] = self._snapshot_metadata()
        card["meta"] = meta
        self.agent_card = card

    def _snapshot_metadata(self) -> Dict[str, Any]:
        snapshot = self.spec_snapshot
        if snapshot is None:
            return {"status": "missing", "vendor_id": self.vendor_id, "endpoint_count": 0}
        return {
            "status": "ready",
            "vendor_id": snapshot.vendor_id,
            "retrieved_at": snapshot.retrieved_at,
            "content_hash": snapshot.content_hash,
            # Changes when the snapshot or its hand-kept notes change, so a reader of this spec knows to re-read it.
            "spec_hash": hashlib.sha256(
                (snapshot.content_hash + json.dumps(self._vendor_notes(), sort_keys=True)).encode("utf-8")
            ).hexdigest(),
            "parser_version": snapshot.parser_version,
            "endpoint_count": len(snapshot.endpoints),
        }

    def _public_source(self) -> Dict[str, Any]:
        profile = self._profile_with_data_access()
        connectivity = copy.deepcopy(dict(profile.get("connectivity") or {}))
        connectivity.setdefault("status", "ready" if self.spec_snapshot else "requires_configuration")
        connectivity.setdefault("transport", "local_pulser")
        connectivity.setdefault("address", str((self.agent_card or {}).get("address") or ""))
        connectivity.setdefault("practice_id", "get_pulse_data")
        connectivity.setdefault("pulse_name", "data_availability")
        connectivity.setdefault("authentication", "source-dependent")
        connectivity.setdefault("configuration_required", [])
        connectivity.setdefault("notes", [])
        return {
            "source_id": self.vendor_id,
            "source_name": str(profile.get("source_name") or self.name),
            "provider": str(profile.get("provider") or self.vendor_id),
            "description": str(profile.get("description") or ""),
            "connectivity": connectivity,
            "symbology": profile["symbology"],
        }

    @staticmethod
    def _fields_from_schema(schema: Mapping[str, Any]) -> list[Dict[str, Any]]:
        return fields_from_schema(schema)

    def is_endpoint_executable(self, endpoint: EndpointSpec) -> bool:
        """Return runtime execution capability independently of spec licensing."""
        return bool(endpoint.executable)

    @staticmethod
    def _endpoint_input_schema(endpoint: EndpointSpec) -> Dict[str, Any]:
        properties = {}
        for parameter in endpoint.parameters:
            schema = copy.deepcopy(dict(parameter.schema))
            if parameter.default is not None:
                schema.setdefault('default', copy.deepcopy(parameter.default))
            properties[parameter.name] = schema
        return {'type': 'object', 'properties': properties,
                'required': [parameter.name for parameter in endpoint.parameters if parameter.required]}

    def _catalog_entries(self, snapshot: EndpointSpecSnapshot | None) -> list[Dict[str, Any]]:
        """Its vendor's endpoints as datasets, in the vendor's own names. What they mean (their subject, their
        frequency, the party's names for their fields) and which of them suits a question is the consultant's to say."""
        if snapshot is None:
            return []
        entries: list[Dict[str, Any]] = []
        for endpoint in snapshot.endpoints:
            entries.append(
                {
                    "dataset_id": endpoint.endpoint_id,
                    "name": endpoint.name,
                    "description": endpoint.description,
                    "source": endpoint.vendor_id,
                    "provider": self.source_profile().get("provider", endpoint.vendor_id),
                    "source_pulse_name": endpoint.pulse_name,
                    "pulse_name": "data_fetch",
                    "fetch_pulse": "data_fetch",
                    "tags": [endpoint.vendor_id, endpoint.category, endpoint.transport],
                    "input_schema": self._endpoint_input_schema(endpoint),
                    "output_schema": dict(endpoint.response_schema),
                    "data_schema": dict(endpoint.response_schema),
                    "fields": self._fields_from_schema(endpoint.response_schema),
                    "sample_data": {"illustrative": True, "operation": endpoint.operation},
                    "cost": dict(endpoint.cost),
                    "quality": dict(endpoint.quality),
                    "coverage": {"category": endpoint.category},
                    "freshness": {"spec_retrieved_at": snapshot.retrieved_at},
                    "authentication": dict(endpoint.authentication),
                    "entitlement": dict(endpoint.authentication),
                    "lineage": {
                        "vendor_id": endpoint.vendor_id,
                        "endpoint_id": endpoint.endpoint_id,
                        "documentation_url": endpoint.documentation_url,
                    },
                    "caveats": list(endpoint.quality.get("notes") or []),
                    "executable": self.is_endpoint_executable(endpoint),
                    "operation": endpoint.operation,
                    "category": endpoint.category,
                }
            )
        return entries

    def resolve_endpoint(
        self,
        repository: Any = None,
        *,
        endpoint_id: str = "",
        query: str = "",
    ) -> EndpointSpec:
        selected_repository = repository or self.spec_repository
        matches = selected_repository.search(
            self.vendor_id,
            endpoint_id=endpoint_id,
            query=query,
            limit=2,
        )
        if not matches:
            raise LookupError(f"No endpoint specification matched {endpoint_id or query!r}")
        if not endpoint_id and len(matches) > 1:
            raise LookupError(f"Endpoint query is ambiguous: {query!r}")
        return matches[0]

    def _direct_extensions(self, endpoint: EndpointSpec) -> Dict[str, Any]:
        """Extra published extensions a user's Terminal needs to call this vendor itself."""
        return {}

    def _published_authentication(self, endpoint: EndpointSpec) -> Dict[str, Any]:
        """The endpoint's authentication as published; a source may add where its vendor expects the key."""
        return dict(endpoint.authentication)

    def _vendor_notes(self) -> Dict[str, Any]:
        """The vendor's hand-kept endpoint notes (repository `notes`), re-read when the file changes."""
        reader = getattr(self.spec_repository, "notes", None)
        if not callable(reader):
            return {}
        vendor_root = getattr(self.spec_repository, "_vendor_root", None)
        path = Path(vendor_root(self.vendor_id)) / "notes.json" if callable(vendor_root) else None
        stamp = path.stat().st_mtime_ns if path is not None and path.is_file() else None
        cached = getattr(self, "_notes_cache", None)
        if cached is None or cached[0] != stamp:
            try:
                notes = {key: [dict(item) for item in items] for key, items in reader(self.vendor_id).items()}
            except (OSError, ValueError):
                notes = {}
            self._notes_cache = (stamp, notes)
        return self._notes_cache[1]

    def _endpoint_payload(self, endpoint: EndpointSpec) -> Dict[str, Any]:
        payload = json_safe(asdict(endpoint))
        payload["authentication"] = json_safe(self._published_authentication(endpoint))
        direct = self._direct_extensions(endpoint)
        if direct:
            payload["extensions"] = {**dict(payload.get("extensions") or {}), **json_safe(direct)}
        notes = self._vendor_notes().get(endpoint.endpoint_id)
        if notes:
            payload["extensions"] = {**dict(payload.get("extensions") or {}), "vendor_notes": json_safe(notes)}
        payload["executable"] = self.is_endpoint_executable(endpoint)
        payload["source_pulse_name"] = str(payload.get("pulse_name") or "").strip()
        payload["pulse_name"] = "data_fetch"
        payload["canonical_models"] = self.answered_models(endpoint) + self._owner_installed_models(endpoint)
        return payload

    def data_spec(self, input_data: Mapping[str, Any]) -> Dict[str, Any]:
        query = str(input_data.get("query") or "").strip()
        endpoint_id = str(input_data.get("endpoint_id") or "").strip()
        try:
            limit = max(1, min(int(input_data.get("limit") or 20), 500))
        except (TypeError, ValueError):
            limit = 20
        try:
            offset = max(0, int(input_data.get("offset") or 0))
        except (TypeError, ValueError):
            offset = 0
        warnings: list[str] = []
        try:
            snapshot = self.spec_repository.load(self.vendor_id)
            matches = snapshot.endpoints if not query and not endpoint_id else self.spec_repository.search(
                self.vendor_id, query=query, endpoint_id=endpoint_id, limit=500,
            )
            endpoints = matches[offset:offset + limit]
            total = len(matches)
            if (query or endpoint_id) and total == 500:
                warnings.append("Refine the search: search results are limited to 500 matches.")
            self.spec_snapshot = snapshot
        except (FileNotFoundError, ValueError) as exc:
            endpoints = ()
            snapshot = None
            total = 0
            warnings.append(str(exc))
        return {
            "query": query,
            "endpoint_id": endpoint_id,
            "source": self._public_source(),
            "endpoints": [self._endpoint_payload(endpoint) for endpoint in endpoints],
            "count": len(endpoints),
            "offset": offset,
            "total": total,
            "snapshot": self._snapshot_metadata() if snapshot else {"status": "missing", "vendor_id": self.vendor_id},
            "warnings": list(dict.fromkeys(warnings + (list(snapshot.warnings) if snapshot else []))),
        }

    @staticmethod
    def _catalog_matches(catalog: list[Dict[str, Any]], query: str) -> list[Dict[str, Any]]:
        """The datasets whose documentation holds the query's words, as `data_spec` searches them."""
        return ranked_by_words(catalog, query, lambda entry: (
            entry.get("dataset_id", ""), entry.get("name", ""), entry.get("category", ""),
            " ".join((entry.get("input_schema") or {}).get("properties") or {}),
            f"{entry.get('description', '')} {entry.get('operation', '')} {' '.join(map(str, entry.get('tags') or []))}",
        ))

    def data_availability(self, input_data: Mapping[str, Any]) -> Dict[str, Any]:
        query = str(input_data.get("query") or "").strip()
        try:
            limit = max(1, min(int(input_data.get("limit") or 10), 500))
        except (TypeError, ValueError):
            limit = 10
        snapshot = self.spec_snapshot
        warnings = list(snapshot.warnings) if snapshot else [f"No endpoint specification snapshot for {self.vendor_id}"]
        # The normalized catalog is built when the source starts and replaced
        # whenever its specification snapshot is refreshed.  Rebuilding it for
        # every availability request is especially expensive for large vendor
        # schemas (for example, Morningstar's hundreds of OpenAPI operations).
        # The consultant's catalog synchronization (an empty query with
        # `catalog_sync`) is a hosted source's (hosted_source.py).
        catalog = list(self.data_catalog or ())
        datasets = self._catalog_matches(catalog, query)[:limit]
        connectivity = self._public_source()["connectivity"]
        available = bool(datasets) and connectivity.get("status") not in {"unavailable", "requires_configuration"}
        executable_count = sum(1 for dataset in datasets if dataset.get("executable"))
        return {
            "query": query,
            "source": self._public_source(),
            "available": available,
            "datasets": datasets,
            "count": len(datasets),
            "match_reason": (f"{len(datasets)} documented endpoint access route(s); "
                             f"{executable_count} route(s) currently executable."),
            "as_of": datetime.now(timezone.utc).isoformat(),
            "warnings": warnings,
        }

    @timezone_fetch
    def data_fetch(self, input_data: Mapping[str, Any]) -> Dict[str, Any]:
        if getattr(self, "_definitions_only", False):
            return {
                "status": "not_executable",
                "dataset_id": str(input_data.get("endpoint_id") or input_data.get("dataset_id") or ""),
                "error": DEFINITIONS_ONLY_REASON,
            }
        if input_data.get("target_model"):
            context = input_data.get("auth_context") if isinstance(input_data.get("auth_context"), Mapping) else {}
            query = input_data.get("model_request") if isinstance(input_data.get("model_request"), Mapping) else {}
            try:
                answer = self.execute_model(input_data, context)
            except ValueError as exc:
                # A model request this source cannot answer, such as items it does not cover, is an answer the caller
                # can act on, not a server error (reported 2026-11, issue 74).
                return {"status": "failed", "source": self._public_source(), "backend_id": self.vendor_id,
                        "data": {"items": []}, "canonical_data": {"items": []}, "warnings": [], "error": str(exc)}
            return table_view(answer, query.get("table"), self.NOTE_STATUSES)
        endpoint_id = str(input_data.get("endpoint_id") or input_data.get("dataset_id") or "").strip()
        parameters = input_data.get("parameters") if isinstance(input_data.get("parameters"), Mapping) else {}
        auth_context = input_data.get("auth_context") if isinstance(input_data.get("auth_context"), Mapping) else {}
        try:
            endpoint = self.resolve_endpoint(endpoint_id=endpoint_id)
            result = self.execute_endpoint(endpoint, parameters, auth_context)
        except Exception as exc:
            result = EndpointExecutionResult(status="failed", endpoint_id=endpoint_id, error=str(exc))
        self._record_data_access_result(result)
        data = json_safe(result.data)
        if not isinstance(data, Mapping):
            data = {"items": data}
        cost = json_safe(result.cost) if result.cost else {
            "model": "unknown",
            "amount": 0,
            "currency": "USD",
            "unit": "request",
            "provider_cost": "Unknown because no endpoint specification was resolved.",
            "notes": [],
        }
        # The vendor's data in the vendor's own names, with their schema unless the caller asked for the data alone.
        return {
            "status": result.status,
            "source": self._public_source(),
            "dataset_id": endpoint_id,
            "backend_id": self.vendor_id,
            "data": dict(data),
            **({} if input_data.get("canonical") is False else {"data_schema": json_safe(result.data_schema)}),
            "cost": cost,
            "warnings": list(result.warnings),
            "error": result.error,
        }

    def fetch_pulse_payload(
        self,
        pulse_name: str,
        input_data: Dict[str, Any],
        pulse_definition: Dict[str, Any],
    ) -> Dict[str, Any]:
        if pulse_name == "schema_query":
            from prompits.core.pulse_resources import query_installed
            from prompits.core.resource_registry import reference
            installed = self._owner_installed_resources()
            own = vendor_models.party_namespace(self.PARTY)
            native = self._vendor_models(input_data.get('refs')) if input_data.get('include_support') or str(input_data.get('namespace','')).startswith(own) or any(str(r.get('id','')).startswith(own) for r in input_data.get('refs',[])) else []
            installed.extend(r for entry in native for r in (entry['model'],entry['mapping'],*entry.get('dependencies',[])))
            values = { (r['id'], r['version']):r for r in installed }
            result = query_installed(list(values.values()), input_data or {})
            if input_data.get('include_support'):
                requested=input_data.get('refs',[])
                result['support']=[vendor_models.support(e) for e in native if not requested or reference(e['model']) in requested]
            return result
        if pulse_name == "data_spec":
            return self.data_spec(input_data or {})
        if pulse_name == "data_availability":
            return self.data_availability(input_data or {})
        if pulse_name == "data_fetch":
            # A site's own key wraps it on a hosted source (hosted_source.py).
            return self.data_fetch(input_data or {})
        return super().fetch_pulse_payload(pulse_name, input_data or {}, pulse_definition)
