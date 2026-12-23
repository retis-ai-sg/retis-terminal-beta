"""The signed parts list: which components a publisher offers, for which platforms, and how to run them.

A parts list travels as an envelope::

    {"payload": {...},
     "signatures": [{"key_id": "...", "algorithm": "ed25519", "signature": "<base64>"}],
     "signature_list": [{"alg": "ed25519", "kid": "ed25519:...", "sig": "<base64url>"}, ...]}

Both cover the canonical JSON of `payload` (sorted keys, no spaces, UTF-8). They are checked on top of HTTPS, so a
mirror or an altered download cannot change what gets installed. `payload.sequence` only grows: a manager refuses a
list older than the newest one it has accepted, so an old list (with old, vulnerable versions) cannot be replayed.

- `signatures` is the first format: one Ed25519 signature over the canonical bytes, by a key id the manager was given.
  Older managers read only this, and skip entries that aren't Ed25519.
- `signature_list` is a `prompits.core.signing` list for the purpose `prompits.parts-list/1`, made by the
  publisher's Ed25519 key and any other key it holds. This manager counts the Ed25519 entry and skips
  entries of algorithms it doesn't know.

What a manager needs (`verify`): the list's Ed25519 entry verifies, or the `signatures` Ed25519 entry
does, as before.

Payload, schema `prompits.parts-list/1`::

    {"schema": "prompits.parts-list/1", "publisher": "...", "sequence": 7, "issued_at": "2026-11-15T00:00:00Z",
     "components": [{
        "id": "example-source", "version": "1.2.0", "optional": true,
        "names": {"en": "Example source"}, "descriptions": {"en": "..."},
        "artifacts": {"macos-arm64": {"url": "https://...", "sha256": "<hex>", "size": 123, "format": "zip"}},
        "run": {"command": ["{python}", "-m", "example"], "env": {"PYTHONPATH": "{component_dir}/lib"},
                "port": 28500, "health_path": "/health"},
        "data": [{"id": "full", "names": {"en": "Full dataset"}, "size": 1000000}],
        "terms": [{"id": "licence", "version": "1", "url": "https://...", "names": {"en": "Licence"}}],
        "settings": [{"id": "limit_gb", "type": "number", "names": {"en": "Storage limit (GB)"}, "default": 20}],
        "pages": ["example-page"]}]}

`run.command` and `run.env` values may use the placeholders `{python}`, `{component_dir}`, `{data_dir}` and
`{port}`, and nothing else. `data` describes data the component downloads itself after install; it is never
part of the package. `settings` declares what the user may change for the component (prompits.components.settings);
a manager that predates it ignores it. `pages` names, by id, the pages the component's program serves to clients on this
computer (an empty list: none), so a client that kept one of them can tell whether its component is offered, installed
or running here. An entry from before it says nothing (`Component.pages` is None); a manager that predates it ignores it.
Signing refuses `pages` in any other shape; reading a list, such `pages` says nothing, as an entry from before does.
"""
from __future__ import annotations

import base64
import json
import re
import string
from dataclasses import dataclass, field, replace
from typing import Any, Mapping

from cryptography.exceptions import InvalidSignature

from prompits.components.settings import SettingsError, parse_fields
from prompits.core import signing
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

SCHEMA = "prompits.parts-list/1"
PURPOSE = "prompits.parts-list/1"
STANDARD = "standard"
LEVELS = (STANDARD,)
ED25519 = signing.Requirement([["ed25519"]])  # what the signature list must meet
# Key id -> the publisher's Ed25519 public key, raw 32 bytes or a cryptography public key object.
TrustedKeys = Mapping[str, Any]
ARCHIVE_FORMATS = ("zip", "tar.gz")
PLACEHOLDERS = frozenset({"python", "component_dir", "data_dir", "port"})

_ID = re.compile(r"^[a-z0-9][a-z0-9-]{0,62}$")
_ENV_NAME = re.compile(r"^[A-Z][A-Z0-9_]{0,63}$")
_VERSION = re.compile(r"^[0-9A-Za-z][0-9A-Za-z.+_-]{0,63}$")
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
# A page a component's program serves, by its id; the most one component names.
_PAGE = re.compile(r"^[a-z0-9][a-z0-9-]{0,79}$")
MAX_PAGES = 32


class PartsListError(ValueError):
    """The parts list is malformed, unsigned, signed by an unknown key, or older than one already accepted."""


@dataclass(frozen=True)
class Artifact:
    url: str
    sha256: str
    size: int
    format: str


@dataclass(frozen=True)
class RunSpec:
    command: tuple[str, ...]
    env: Mapping[str, str] = field(default_factory=dict)
    port: int | None = None
    health_path: str = "/health"
    # Variables only whoever starts the component hands over (a key its host app keeps): never written to any
    # record, so after a restart of the manager the component waits until they are handed over again.
    handover: tuple[str, ...] = ()


@dataclass(frozen=True)
class Component:
    id: str
    version: str
    names: Mapping[str, str]
    descriptions: Mapping[str, str]
    artifacts: Mapping[str, Artifact]
    run: RunSpec | None
    optional: bool = True
    data: tuple[Mapping[str, Any], ...] = ()
    terms: tuple[Mapping[str, Any], ...] = ()
    settings: tuple[Mapping[str, Any], ...] = ()
    # The pages its program serves, by id; None when the entry doesn't say (one from before entries named them).
    pages: tuple[str, ...] | None = None
    raw: Mapping[str, Any] = field(default_factory=dict, compare=False, repr=False)

    def artifact_for(self, platform: str) -> Artifact | None:
        return self.artifacts.get(platform)

    def name(self, language: str = "en") -> str:
        return self.names.get(language) or self.names.get("en") or self.id


@dataclass(frozen=True)
class PartsList:
    publisher: str
    sequence: int
    issued_at: str
    components: tuple[Component, ...]
    # The strongest level its signatures met when it was verified (`verify`); empty for a payload parsed unchecked.
    signed_level: str = ""

    def component(self, component_id: str) -> Component | None:
        return next((item for item in self.components if item.id == component_id), None)


def canonical_bytes(payload: Mapping[str, Any]) -> bytes:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def sign(payload: Mapping[str, Any], private_key, key_id: str, **more_keys: Any) -> dict[str, Any]:
    """Wrap `payload` in a signed envelope (release tooling): `private_key` is the publisher's Ed25519 private
    key (a cryptography key object), which makes the `signatures` entry. This copy signs with no other key."""
    if any(more_keys.values()):
        raise PartsListError("this copy signs parts lists with the Ed25519 key alone")
    parse_payload(payload, strict=True)
    signature = private_key.sign(canonical_bytes(payload))
    envelope = {
        "payload": payload,
        "signatures": [{"key_id": key_id, "algorithm": "ed25519", "signature": base64.b64encode(signature).decode("ascii")}],
    }
    return envelope


def publisher_keys(trusted_keys: TrustedKeys, public_keys: Any = ()) -> signing.PublicKeySet:
    """The publisher's keys for `signature_list`: the Ed25519 keys the manager trusts for `signatures` (the
    same keys, named by their `ed25519:` ids there). This copy takes no other key, so `public_keys` is
    passed over."""
    found: dict[str, signing.PublicKey] = {}
    try:
        for value in trusted_keys.values():
            key = signing.PublicKey("ed25519", _raw(value))
            found.setdefault(key.kid, key)
        return signing.PublicKeySet(found.values())
    except (signing.SigningError, TypeError) as error:
        raise PartsListError(f"a parts list key is not usable: {error}") from error


def verify(envelope: Mapping[str, Any], trusted_keys: TrustedKeys, *, min_sequence: int = 0, public_keys: Any = (),
           level: str = STANDARD) -> PartsList:
    """Check the envelope's signatures and parse it.

    `trusted_keys` maps the `signatures` key ids to raw 32-byte Ed25519 public keys. `level` is what this
    manager needs: `standard`, the only level here. Raises PartsListError unless the signatures meet it and
    `sequence >= min_sequence`.
    """
    if level not in LEVELS:
        raise PartsListError(f"unknown signature level {level!r}")
    if not isinstance(envelope, Mapping) or not isinstance(envelope.get("payload"), Mapping):
        raise PartsListError("parts list has no payload")
    payload = envelope["payload"]
    try:
        signed_level = _check_list(envelope, payload, publisher_keys(trusted_keys, public_keys), STANDARD)
    except PartsListError as error:
        if not _legacy_verified(envelope, payload, trusted_keys):
            raise PartsListError(f"parts list is not signed by a trusted key ({error})") from None
        signed_level = STANDARD
    return _parsed(payload, min_sequence, signed_level)


def _parsed(payload: Mapping[str, Any], min_sequence: int, signed_level: str) -> PartsList:
    """The verified payload parsed, unless it is older than `min_sequence`."""
    parts = parse_payload(payload)
    if parts.sequence < min_sequence:
        raise PartsListError(f"parts list sequence {parts.sequence} is older than accepted {min_sequence}")
    return replace(parts, signed_level=signed_level)


def _check_list(envelope: Mapping[str, Any], payload: Mapping[str, Any], keys: signing.PublicKeySet,
                level: str) -> str:
    """Verify `signature_list` to `level`; the strongest level it meets."""
    if "signature_list" not in envelope:
        raise PartsListError("it has no signature list")
    try:
        signing.verify_json(payload, PURPOSE, envelope["signature_list"], keys, ED25519)
    except signing.SignatureUnverifiable:
        raise PartsListError(f"this computer can't check {level} signatures; it needs a newer app") from None
    except (signing.SignatureRejected, signing.SigningError) as error:
        raise PartsListError(f"its signature list doesn't meet {level}: {error}") from None
    return STANDARD


def _raw(value: Any) -> bytes:
    return value.public_bytes_raw() if hasattr(value, "public_bytes_raw") else bytes(value)


def _legacy_verified(envelope: Mapping[str, Any], payload: Mapping[str, Any], trusted_keys: TrustedKeys) -> bool:
    """The first format: one Ed25519 signature by a trusted key id, checked exactly as managers before step 4a do."""
    message = canonical_bytes(payload)
    for entry in envelope.get("signatures") or ():
        if not isinstance(entry, Mapping) or entry.get("algorithm") != "ed25519":
            continue
        key = trusted_keys.get(str(entry.get("key_id") or ""))
        if key is None:
            continue
        try:
            signature = base64.b64decode(str(entry.get("signature") or ""), validate=True)
            Ed25519PublicKey.from_public_bytes(_raw(key)).verify(signature, message)
        except (InvalidSignature, ValueError):
            continue
        return True
    return False


def parse_payload(payload: Mapping[str, Any], *, strict: bool = False) -> PartsList:
    """The parts list a payload holds. `strict` (signing, at build time) also refuses a field a later parts list may
    shape otherwise (`pages`); reading a list, such a field says nothing instead."""
    if payload.get("schema") != SCHEMA:
        raise PartsListError(f"unsupported parts list schema {payload.get('schema')!r}")
    sequence = payload.get("sequence")
    if not isinstance(sequence, int) or isinstance(sequence, bool) or sequence < 0:
        raise PartsListError("parts list sequence must be a non-negative integer")
    components = []
    seen = set()
    for raw in payload.get("components") or ():
        component = parse_component(raw, strict=strict)
        if component.id in seen:
            raise PartsListError(f"component {component.id} is listed twice")
        seen.add(component.id)
        components.append(component)
    return PartsList(
        publisher=str(payload.get("publisher") or ""),
        sequence=sequence,
        issued_at=str(payload.get("issued_at") or ""),
        components=tuple(components),
    )


def parse_component(raw: Any, *, strict: bool = False) -> Component:
    if not isinstance(raw, Mapping):
        raise PartsListError("component entry must be an object")
    component_id = str(raw.get("id") or "")
    if not _ID.match(component_id):
        raise PartsListError(f"invalid component id {component_id!r}")
    version = str(raw.get("version") or "")
    if not _VERSION.match(version) or version in {".", ".."}:
        raise PartsListError(f"{component_id}: invalid version {version!r}")
    artifacts = {}
    for platform, item in (raw.get("artifacts") or {}).items():
        artifacts[str(platform)] = _parse_artifact(component_id, platform, item)
    run = _parse_run(component_id, raw.get("run")) if raw.get("run") is not None else None
    try:
        settings = parse_fields(component_id, raw.get("settings"))
    except SettingsError as error:
        raise PartsListError(str(error)) from error
    return Component(
        id=component_id,
        version=version,
        names=_text_map(raw.get("names")),
        descriptions=_text_map(raw.get("descriptions")),
        artifacts=artifacts,
        run=run,
        optional=bool(raw.get("optional", True)),
        data=tuple(_parse_data(component_id, item) for item in raw.get("data") or ()),
        terms=tuple(dict(item) for item in raw.get("terms") or () if isinstance(item, Mapping)),
        settings=settings,
        pages=_parse_pages(component_id, raw["pages"], strict) if "pages" in raw else None,
        raw=dict(raw),
    )


def _parse_pages(component_id: str, value: Any, strict: bool = False) -> tuple[str, ...] | None:
    """The pages a component's program serves: distinct page ids, at most MAX_PAGES. Read in any other shape (one a
    later parts list may give it, or a mistake), it says nothing (None), as an entry from before does, and the list
    stands; only signing (`strict`) refuses it."""
    if (not isinstance(value, list) or len(value) > MAX_PAGES
            or not all(isinstance(page, str) and _PAGE.match(page) for page in value) or len(set(value)) != len(value)):
        if strict:
            raise PartsListError(f"{component_id}: pages must list at most {MAX_PAGES} distinct page ids")
        return None
    return tuple(value)


def _parse_artifact(component_id: str, platform: str, item: Any) -> Artifact:
    if not isinstance(item, Mapping):
        raise PartsListError(f"{component_id}/{platform}: artifact must be an object")
    url = str(item.get("url") or "")
    if not url.startswith("https://"):
        raise PartsListError(f"{component_id}/{platform}: artifact url must use https")
    sha256 = str(item.get("sha256") or "").lower()
    if not _SHA256.match(sha256):
        raise PartsListError(f"{component_id}/{platform}: sha256 must be 64 hex characters")
    size = item.get("size")
    if not isinstance(size, int) or isinstance(size, bool) or size <= 0:
        raise PartsListError(f"{component_id}/{platform}: size must be a positive integer")
    archive_format = str(item.get("format") or "zip")
    if archive_format not in ARCHIVE_FORMATS:
        raise PartsListError(f"{component_id}/{platform}: unsupported format {archive_format!r}")
    return Artifact(url=url, sha256=sha256, size=size, format=archive_format)


def _parse_data(component_id: str, item: Any) -> dict[str, Any]:
    """Data a component downloads after install; `command` (optional) is how the manager starts that download."""
    if not isinstance(item, Mapping) or not _ID.match(str(item.get("id") or "")):
        raise PartsListError(f"{component_id}: each data entry needs a short lowercase id")
    command = item.get("command")
    if command is not None:
        if not isinstance(command, list) or not command or not all(isinstance(part, str) for part in command):
            raise PartsListError(f"{component_id}/{item['id']}: data command must be a non-empty list of strings")
        for part in command:
            _check_placeholders(component_id, part)
    return dict(item)


def _parse_run(component_id: str, raw: Any) -> RunSpec:
    if not isinstance(raw, Mapping):
        raise PartsListError(f"{component_id}: run must be an object")
    command = raw.get("command")
    if not isinstance(command, list) or not command or not all(isinstance(part, str) for part in command):
        raise PartsListError(f"{component_id}: run.command must be a non-empty list of strings")
    env = raw.get("env") or {}
    if not isinstance(env, Mapping) or not all(isinstance(k, str) and isinstance(v, str) for k, v in env.items()):
        raise PartsListError(f"{component_id}: run.env must map strings to strings")
    for text in [*command, *env.values()]:
        _check_placeholders(component_id, text)
    port = raw.get("port")
    if port is not None and (not isinstance(port, int) or isinstance(port, bool) or not 1 <= port <= 65535):
        raise PartsListError(f"{component_id}: run.port must be 1-65535")
    health_path = str(raw.get("health_path") or "/health")
    if not health_path.startswith("/"):
        raise PartsListError(f"{component_id}: run.health_path must start with /")
    handover = raw.get("handover") or []
    if (not isinstance(handover, list) or not all(isinstance(name, str) and _ENV_NAME.match(name) for name in handover)
            or set(handover) & set(env)):
        raise PartsListError(f"{component_id}: run.handover must list variable names that run.env does not set")
    return RunSpec(command=tuple(command), env=dict(env), port=port, health_path=health_path, handover=tuple(handover))


def _check_placeholders(component_id: str, text: str):
    try:
        names = {name for _, name, _, _ in string.Formatter().parse(text) if name is not None}
    except ValueError as error:
        raise PartsListError(f"{component_id}: bad placeholder in {text!r}") from error
    unknown = names - PLACEHOLDERS
    if unknown:
        raise PartsListError(f"{component_id}: unknown placeholder(s) {sorted(unknown)} in {text!r}")


def _text_map(value: Any) -> dict[str, str]:
    if not isinstance(value, Mapping):
        return {}
    return {str(key): str(text) for key, text in value.items() if isinstance(text, str)}
