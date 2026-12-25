"""Running a vendor's published HTTP routes: the executor every Data Source shares, and each vendor's policy.

PROVIDER_EXECUTION_POLICIES says where a vendor's API is, where its key goes and what a request may ask. It starts
empty: a source on its owner's computer adds its own vendor's (openstreetmap/source.py, scaffold/fugle.py), and
scaffold/connections.py adds every vendor a site runs, with the sources' stored credentials.
"""

from __future__ import annotations

import base64
import re
from typing import Any, Dict, Mapping
from urllib.parse import quote, urlparse
from phemacast.data_source.endpoint_specs import EndpointExecutionResult



PROVIDER_EXECUTION_POLICIES: Dict[str, Dict[str, Any]] = {}


def provider_endpoint_is_executable(source_id: str, operation: str) -> bool:
    """Return whether an operation is a verified provider API route."""
    policy = PROVIDER_EXECUTION_POLICIES.get(str(source_id or "").strip().lower())
    route = str(operation or "").strip()
    if (
        not policy
        or not route.startswith("/")
        or route.startswith("//")
        or any(marker in route for marker in ("?", "#", "\\"))
        or ".." in route.split("/")
    ):
        return False
    return not route.startswith(tuple(policy.get("deny_prefixes") or ()))


def _mapping(value: Any) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}


def _parameters(endpoint: Mapping[str, Any]) -> Dict[str, Mapping[str, Any]]:
    return {
        str(item.get("name") or ""): item
        for item in endpoint.get("parameters") or []
        if isinstance(item, Mapping) and str(item.get("name") or "")
    }


def _execution_failure(endpoint: Mapping[str, Any], error: str, *, status: str = "failed") -> EndpointExecutionResult:
    return EndpointExecutionResult(
        status=status,
        endpoint_id=str(endpoint.get("endpoint_id") or ""),
        data_schema=_mapping(endpoint.get("response_schema")),
        cost=_mapping(endpoint.get("cost")),
        error=error,
    )


# Binary replies a provider may answer with, passed on as base64 with their type, and the largest one passed on: images
# (checked by their first bytes) and vector tiles (Mapbox Vector Tile protobuf, which has no signature).
IMAGE_MEDIA_TYPES = {"image/png": b"\x89PNG", "image/jpeg": b"\xff\xd8\xff", "image/webp": b"RIFF",
                     "application/vnd.mapbox-vector-tile": b"", "application/x-protobuf": b""}
MAX_IMAGE_BYTES = 1_000_000


def execute_financial_provider_endpoint(
    source_id: str,
    endpoint: Mapping[str, Any],
    parameters: Mapping[str, Any],
    api_key: str = "",
    *,
    http_client: Any = None,
) -> EndpointExecutionResult:
    """Execute an allowlisted financial-provider route without accepting raw secrets."""
    normalized_source = str(source_id or "").strip().lower()
    policy = PROVIDER_EXECUTION_POLICIES.get(normalized_source)
    operation = str(endpoint.get("operation") or "").strip()
    if not policy or not provider_endpoint_is_executable(normalized_source, operation):
        return _execution_failure(endpoint, "This catalog entry is documentation, not an executable provider API route.", status="not_executable")

    if policy.get("workflow_adapter"):
        return _execution_failure(endpoint, "This product requires its source-owned workflow adapter.")

    credential = str(api_key or "").strip()
    if bool(policy.get("required", True)) and not credential:
        return _execution_failure(endpoint, "A valid provider connection is required for live data access.", status="authentication_required")
    secret_names = {"token", "api_key", "apikey", "api-key", "api_token", "authorization", "secret", "password"}
    if any(str(name).lower() in secret_names for name in parameters):
        return _execution_failure(endpoint, "Raw API credentials are not accepted as endpoint parameters; use a source-owned connection.")

    specs = _parameters(endpoint)
    path_parameter_names = tuple(dict.fromkeys(re.findall(r"\{([A-Za-z][A-Za-z0-9_-]*)\}", operation)))
    missing = [
        name for name, spec in specs.items()
        if spec.get("required") and spec.get("default") is None
        and (parameters.get(name) is None or parameters.get(name) == "")
    ]
    missing.extend(
        name
        for name in path_parameter_names
        if name not in missing and (parameters.get(name) is None or parameters.get(name) == "")
    )
    if missing:
        return _execution_failure(endpoint, f"Missing required endpoint parameter(s): {', '.join(missing)}")

    resolved_path = operation
    query: Dict[str, Any] = dict(policy.get("defaults") or {})
    headers: Dict[str, str] = {"Accept": "application/json, application/vnd.sdmx.data+json;q=0.9, text/csv;q=0.8, application/xml;q=0.7"}
    headers.update({str(k): str(v) for k, v in (policy.get("headers") or {}).items()})
    body: Any = None
    for name, value in parameters.items():
        if value is None:
            continue
        spec = specs.get(name) or {}
        location = str(
            spec.get("location")
            or ("path" if name in path_parameter_names else "body" if name == "body" else "query")
        )
        if location == "path":
            marker = "{" + name + "}"
            if marker not in resolved_path:
                return _execution_failure(endpoint, f"Path parameter {name!r} is not present in the endpoint route.")
            resolved_path = resolved_path.replace(marker, quote(str(value), safe="+,:@"))
        elif location == "body":
            body = value
        elif location in {"query", "formData"}:
            query[name] = value
        elif location == "header":
            if name.lower() in secret_names or name.lower() in {"host", "content-length"}:
                return _execution_failure(endpoint, f"Request header {name!r} is controlled by the Data Source.")
            headers[name] = str(value)
        else:
            return _execution_failure(endpoint, f"Unsupported parameter location: {location}")
    if "{" in resolved_path or "}" in resolved_path:
        return _execution_failure(endpoint, "One or more endpoint path parameters are unresolved.")

    auth = policy.get("auth")
    if credential and isinstance(auth, tuple) and len(auth) == 3:
        location, name, prefix = auth
        if location == "header":
            headers[str(name)] = f"{prefix}{credential}"
        elif location == "query":
            query[str(name)] = f"{prefix}{credential}"
        elif location == "basic_username":
            encoded = base64.b64encode(f"{credential}:".encode("utf-8")).decode("ascii")
            headers[str(name)] = f"{prefix}{encoded}"
        elif location == "basic_pair":
            if ":" not in credential:
                return _execution_failure(endpoint, "The configured provider credential must contain a username and password pair.", status="authentication_required")
            encoded = base64.b64encode(credential.encode("utf-8")).decode("ascii")
            headers[str(name)] = f"{prefix}{encoded}"
    method = str(_mapping(endpoint.get("extensions")).get("attas.http_method") or "GET").upper()
    if method not in {"GET", "POST"}:
        return _execution_failure(endpoint, f"Unsupported HTTP method: {method}")
    base_url = str(policy["base_url"]).rstrip("/")
    documented_base = str(_mapping(endpoint.get("extensions")).get("attas.base_url") or "").rstrip("/")
    if documented_base:
        parsed_base = urlparse(documented_base)
        allowed_hosts = {str(item).lower() for item in policy.get("allowed_base_hosts") or ()}
        if parsed_base.scheme == "https" and parsed_base.hostname and parsed_base.hostname.lower() in allowed_hosts:
            base_url = documented_base
    url = f"{base_url}{resolved_path}"
    options: Dict[str, Any] = {"params": query or None, "headers": headers}
    if body is not None:
        options["json"] = body

    client = http_client
    owns_client = client is None
    try:
        if client is None:
            import httpx
            client = httpx.Client(timeout=30, follow_redirects=False)  # tls: third-party (the vendor's API)
        response = client.request(method, url, **options)
        status_code = int(getattr(response, "status_code", 0) or 0)
        if status_code in {401, 402, 403}:
            return _execution_failure(endpoint, "The provider rejected the credential, credits, or endpoint entitlement.", status="authentication_required")
        if status_code == 429:
            return _execution_failure(endpoint, "The provider rate limit was reached.", status="rate_limited")
        refusal = policy["refusal"](status_code, response) if policy.get("refusal") else ""
        if refusal:  # what this vendor says when the key's plan doesn't cover the request
            return _execution_failure(endpoint, refusal, status="authentication_required")
        if status_code < 200 or status_code >= 300:
            return _execution_failure(endpoint, f"Provider request failed with HTTP status {status_code}.")
        content_type = str(getattr(response, "headers", {}).get("content-type", "")).split(";", 1)[0].strip().lower()
        if content_type in IMAGE_MEDIA_TYPES:
            # A picture or a vector tile travels as base64 with its type; read as text it would be garbled.
            content = bytes(getattr(response, "content", b"") or b"")
            if len(content) > MAX_IMAGE_BYTES:
                return _execution_failure(endpoint, "The provider's file is larger than a Data Source passes on.")
            if not content.startswith(IMAGE_MEDIA_TYPES[content_type]):
                return _execution_failure(endpoint, "The provider's reply is not the image its media type says.")
            raw = {"content_base64": base64.b64encode(content).decode("ascii"), "content_type": content_type}
        else:
            try:
                raw = response.json()
            except Exception:
                text = str(getattr(response, "text", ""))
                raw = {"content": text, "content_type": content_type or "text/plain"}
        normalized = raw if isinstance(raw, Mapping) else {"items": raw}
        return EndpointExecutionResult(
            status="completed",
            endpoint_id=str(endpoint.get("endpoint_id") or ""),
            data=dict(normalized),
            data_schema=_mapping(endpoint.get("response_schema")),
            cost=_mapping(endpoint.get("cost")),
        )
    except Exception:
        return _execution_failure(endpoint, "The provider request could not be completed.")
    finally:
        if owns_client and client is not None:
            client.close()
