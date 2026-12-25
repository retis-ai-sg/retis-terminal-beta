"""Attas's data source core, on a site or on its owner's computer (Local yfinance, Local OpenStreetMap, Local RSS):
phemacast's (phemacast/data_source/source.py), registered as Attas's, with Attas's catalogs and reviewed identifier
declarations, and calls to a vendor's HTTP API with the operator's credential (FinancialProviderDataSource).

What only a hosted source adds is in scaffold/hosted.py, and every vendor's own class in scaffold/sources.py, which also
re-exports these names for older imports.
"""

from __future__ import annotations

from dataclasses import asdict
from pathlib import Path
from typing import Any, Callable, Dict, Mapping, Tuple

from phemacast.agents.pulser import ConfigInput
from phemacast.data_source.endpoint_specs import EndpointExecutionResult, EndpointSpec
from phemacast.data_source.source import DEFINITIONS_ONLY_REASON, DataSource

from ..symbology_config import configured
from .provider_access import PROVIDER_EXECUTION_POLICIES, execute_financial_provider_endpoint, provider_endpoint_is_executable

PACKAGE = Path(__file__).resolve().parents[1]


class AbstractDataSource(DataSource):
    """The core of every source in this package."""

    PARTY = "attas"
    CATALOG_ROOT = PACKAGE / "catalogs"
    VENDOR_CONTRACTS = PACKAGE / "vendor_models" / "contracts"
    NOTE_STATUSES = (*DataSource.NOTE_STATUSES, "no-news", "no-financials")

    def _identifiers(self, profile: Mapping[str, Any]) -> Dict[str, Any]:
        return configured(self.vendor_id, profile)


class FinancialProviderDataSource(AbstractDataSource):
    """Shared executable runtime for provider APIs with server-side BYOK isolation.

    A subclass gives source_profile(). A hosted vendor's profile from the provider catalog, and the documentation its
    catalog is refreshed from, are the hosted FinancialProviderDataSource's (scaffold/sources.py).
    """

    VENDOR_ID = ""
    # A source that sets this publishes its vendor's key slot and base URL (from its execution policy), so a
    # user's Terminal can call the vendor with the user's own key. The key itself never reaches the source.
    PUBLISHES_KEY_SLOT = False

    def _key_slot(self) -> Tuple[str, str] | None:
        auth = (PROVIDER_EXECUTION_POLICIES.get(self.VENDOR_ID) or {}).get("auth")
        # Only a bare key in a query parameter or header; a prefixed or signed credential is not a slot a Terminal fills.
        if not self.PUBLISHES_KEY_SLOT or not isinstance(auth, tuple) or len(auth) != 3 or auth[2] or auth[0] not in ("query", "header"):
            return None
        return ("parameter" if auth[0] == "query" else "header"), str(auth[1])

    def _published_authentication(self, endpoint: EndpointSpec) -> Dict[str, Any]:
        from phemacast.data_source.direct_access import declares_key
        published = super()._published_authentication(endpoint)
        slot = self._key_slot()
        if slot and published.get("required") is not False and not declares_key(published):
            published[slot[0]] = slot[1]
        return published

    def _direct_extensions(self, endpoint: EndpointSpec) -> Dict[str, Any]:
        extensions = dict(super()._direct_extensions(endpoint))
        base = (PROVIDER_EXECUTION_POLICIES.get(self.VENDOR_ID) or {}).get("base_url")
        if self._key_slot() and base and not endpoint.extensions.get("attas.base_url"):
            extensions["attas.base_url"] = base
        return extensions

    def __init__(
        self,
        config: ConfigInput | None = None,
        *,
        connection_resolver: Callable[[str], Mapping[str, Any] | None] | None = None,
        http_client: Any = None,
        **kwargs: Any,
    ) -> None:
        self._connection_resolver = connection_resolver
        self._http_client = http_client
        super().__init__(config=config, **kwargs)
        if self._connection_resolver is None and self._credential_store is not None:
            self._connection_resolver = self._credential_store.resolve

    def data_access_status(self) -> Dict[str, Any]:
        configured = self._configured_data_access()
        if configured is not None:
            return self._normalized_data_access(configured)
        policy = PROVIDER_EXECUTION_POLICIES[self.VENDOR_ID]
        credential_required = bool(policy.get("required", True))
        credential_configured = self._source_owned_credential_configured(
            self.VENDOR_ID,
            str(policy.get("env") or ""),
        )
        if not credential_required:
            reason = "The provider route is public and needs no credential."
        elif credential_configured:
            reason = "A source-owned credential is configured; a successful live fetch is still required to verify access."
        else:
            reason = self._missing_credential_reason()
        return self._normalized_data_access(
            fetch_ready=not credential_required,
            attempt_ready=not credential_required or credential_configured,
            credential_required=credential_required,
            credential_configured=credential_configured,
            verification="public" if not credential_required else "unverified" if credential_configured else "unknown",
            reason=reason,
        )

    def is_endpoint_executable(self, endpoint: EndpointSpec) -> bool:
        return provider_endpoint_is_executable(self.VENDOR_ID, endpoint.operation)

    def execute_endpoint(
        self,
        endpoint: EndpointSpec,
        parameters: Mapping[str, Any],
        auth_context: Mapping[str, Any],
    ) -> EndpointExecutionResult:
        if getattr(self, "_definitions_only", False):
            return EndpointExecutionResult(
                status="not_executable",
                endpoint_id=endpoint.endpoint_id,
                data_schema=endpoint.response_schema,
                cost=endpoint.cost,
                error=DEFINITIONS_ONLY_REASON,
            )
        secret_names = {"token", "api_key", "apikey", "api-key", "api_token", "authorization", "secret", "password"}
        if any(str(name).lower() in secret_names for name in auth_context):
            return EndpointExecutionResult(
                status="failed",
                endpoint_id=endpoint.endpoint_id,
                data_schema=endpoint.response_schema,
                cost=endpoint.cost,
                error="Raw credentials are not accepted in auth_context; use an opaque connection_id.",
            )
        policy = PROVIDER_EXECUTION_POLICIES[self.VENDOR_ID]
        api_key = self._resolve_source_owned_credential(
            self.VENDOR_ID,
            auth_context,
            env_name=str(policy.get("env") or ""),
            connection_resolver=self._connection_resolver,
        )
        return execute_financial_provider_endpoint(
            self.VENDOR_ID,
            asdict(endpoint),
            parameters,
            api_key,
            http_client=self._http_client,
        )
