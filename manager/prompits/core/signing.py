"""Signature algorithms in one place: a registry, key sets and signature lists (crypto agility).

No other module should name a signature algorithm. With this module a signer holds a key set (one identity, one or
more keys: Ed25519, and a new key beside the old one during a rotation) and signs a message for a
purpose. The result is a list with one entry per key, such as `[{"alg": "ed25519", "kid":
"ed25519:3f9c0d1e2a4b5c6d", "sig": "<base64url>"}]`. A verifier holds the signer's public key set and a
requirement: alternatives, each a set of algorithms that must all verify (`[["ed25519"]]`). The
requirement always comes from the verifier, never from the signed object, and `verify` can't be called
without one.

Rules a verifier applies (`verify`):

- Each signature covers `b"prompits-signature/1\\0" + purpose + b"\\0" + message`. The purpose names the format and its
  version (`prompits.parts-list/1`), so a signature made for one format is never accepted for another.
- An entry whose algorithm this verifier doesn't know or can't run here, or whose key it doesn't hold, is
  skipped. Entries of unknown algorithms are only loosely checked, so a later format's entries pass
  through. That keeps older verifiers working when a signer adds a key.
- An entry by a key the verifier holds that does not verify rejects the whole list: someone changed the message or
  the signature.
- The requirement then counts only the algorithms that verified. When the requirement can't be met on
  this platform at all (every alternative needs an algorithm it can't run), the error is
  SignatureUnverifiable, so a caller can say "update the app" instead of "forged".

A public key set is one identity's keys. Never merge two identities' sets: the requirement counts algorithms across
the set, so one key from each would meet a requirement that asks for two algorithms.

Key ids are `<alg>:<hex of SHA-256 of the raw public key>`, 16 hex digits for Ed25519 (the `ed25519:` ids
of `prompits.core.service_tickets.key_id_for`). A key id is a lookup hint; trust comes from the key the
verifier holds.

Formats and rules: docs/spec/signing.md.
"""
from __future__ import annotations

import base64
import binascii
import hashlib
import json
import re
from typing import Any, Iterable, Iterator, Mapping

DOMAIN = b"prompits-signature/1"
MAX_SIGNATURES = 8
MAX_KEYS = 16
MAX_ALTERNATIVES = 8
MAX_ALGS_PER_ALTERNATIVE = 4
# The longest signature text an entry may carry: room for the largest standard signatures of a later
# algorithm (about 50 KB), so its entries pass through as unknown ones instead of breaking the list.
MAX_SIGNATURE_TEXT = 70_000
MAX_KEY_TEXT = 8_000
MAX_FOREIGN_TEXT = 256      # an unknown algorithm's name or key id
MAX_JSON_DEPTH = 64
SAFE_INTEGER = 2 ** 53 - 1  # the largest integer every JSON reader holds exactly

ALG_NAME = re.compile(r"^[a-z0-9][a-z0-9-]{1,31}$")
PURPOSE = re.compile(r"^[a-z0-9][a-z0-9._:/@+-]{0,127}$")
KEY_ID = re.compile(r"^[a-z0-9][a-z0-9-]{1,31}:[0-9a-f]{16,64}$")
B64URL = re.compile(r"^[A-Za-z0-9_-]*$")


class SigningError(ValueError):
    """A key, key set, signature list, purpose, requirement or JSON value is malformed, or a signer can't sign as
    asked."""


class UnknownAlgorithm(SigningError):
    """No algorithm of that name is registered."""


class AlgorithmUnavailable(SigningError):
    """The algorithm is registered, but this platform's cryptography library can't run it."""


class SignatureRejected(PermissionError):
    """The signatures don't prove what the verifier needs: malformed, changed, or short of the requirement."""


class SignatureUnverifiable(SignatureRejected):
    """The requirement can't be met on this platform: every alternative needs an algorithm it can't run.
    Not evidence of forgery; the app needs an update."""


# --- encodings -------------------------------------------------------------------------------------------------------

def b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(bytes(data)).rstrip(b"=").decode("ascii")


def unb64url(text: str, *, limit: int) -> bytes:
    """Decode unpadded base64url. Only the one canonical spelling of each value is accepted, so a signature or key
    can't be re-spelled to look new (a replay cache keyed by its text would miss it)."""
    if not isinstance(text, str) or not text or len(text) > limit or not B64URL.match(text) or len(text) % 4 == 1:
        raise SigningError("not unpadded base64url text")
    try:
        data = base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))
    except (binascii.Error, ValueError) as error:
        raise SigningError("not unpadded base64url text") from error
    if b64url(data) != text:
        raise SigningError("not the canonical base64url spelling")
    return data


def _check_json(value: Any, depth: int = 0) -> None:
    if depth > MAX_JSON_DEPTH:
        raise SigningError("signed JSON nests too deep")
    if value is None or isinstance(value, bool):
        return
    if isinstance(value, int):
        if abs(value) > SAFE_INTEGER:
            raise SigningError("signed JSON holds integers up to 2^53 - 1 only")
        return
    if isinstance(value, float):
        raise SigningError("signed JSON holds no floats: their spelling differs between languages")
    if isinstance(value, str):
        try:
            value.encode("utf-8")
        except UnicodeEncodeError:
            raise SigningError("signed JSON holds valid Unicode text only") from None
        return
    if isinstance(value, (list, tuple)):
        for item in value:
            _check_json(item, depth + 1)
        return
    if isinstance(value, Mapping):
        for key, item in value.items():
            if not isinstance(key, str):
                raise SigningError("signed JSON object keys are strings")
            _check_json(key, depth + 1)
            _check_json(item, depth + 1)
        return
    raise SigningError(f"signed JSON can't hold {type(value).__name__}")


def canonical_json(value: Any) -> bytes:
    """The bytes a JSON document is signed as: sorted keys, no spaces, UTF-8.

    The same form as `prompits.core.capabilities.canonical` and the parts list, restricted to what every language
    reads the same way: no floats, integers within 2^53 - 1, string keys, valid Unicode. Anything else raises
    SigningError."""
    _check_json(value)
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def _pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key, value in pairs:
        if key in out:
            raise SigningError(f"JSON object repeats the key {key!r}")
        out[key] = value
    return out


def _constant(name: str):
    raise SigningError(f"JSON holds {name}")


def parse_json(text: str | bytes) -> Any:
    """Read a signed document's JSON text strictly: a repeated object key, NaN or Infinity raises SigningError, so two
    readers can't see different documents under one signature. Callers parse envelopes with this, not json.loads."""
    try:
        value = json.loads(text, object_pairs_hook=_pairs, parse_constant=_constant)
    except SigningError:
        raise
    except (ValueError, TypeError, RecursionError) as error:
        raise SigningError("not JSON text") from error
    _check_json(value)
    return value


def signed_bytes(message: bytes, purpose: str) -> bytes:
    """What each algorithm signs: the domain, the purpose and the message, NUL-separated (a purpose has no NUL)."""
    if not isinstance(purpose, str) or not PURPOSE.match(purpose):
        raise SigningError("a purpose is a short lowercase format name, such as prompits.parts-list/1")
    if not isinstance(message, (bytes, bytearray, memoryview)):
        raise SigningError("the message is bytes")
    return DOMAIN + b"\0" + purpose.encode("ascii") + b"\0" + bytes(message)


def key_id(alg: str, public_raw: bytes) -> str:
    return f"{alg}:{hashlib.sha256(bytes(public_raw)).hexdigest()[:algorithm(alg).kid_hex]}"


# --- algorithms ------------------------------------------------------------------------------------------------------

class Algorithm:
    """One signature algorithm. Subclasses wrap the cryptography library; the registry holds one instance per name.

    `nist_category` is the NIST security category against a quantum computer (0 for classical
    algorithms, which a large quantum computer breaks); `classical_bits` is the security level against
    classical computers. Both go into the CBOM."""

    name: str
    family: str
    standard: str
    oid: str
    quantum_safe: bool
    nist_category: int
    classical_bits: int
    public_size: int
    private_size: int
    signature_size: int
    kid_hex: int = 32

    def available(self) -> bool:
        raise NotImplementedError

    def check_public(self, raw: bytes) -> None:
        """Refuse a public key that is the right size but no key at all (raise SigningError)."""

    def generate(self):
        raise NotImplementedError

    def load_private(self, raw: bytes):
        raise NotImplementedError

    def private_raw(self, private) -> bytes:
        return private.private_bytes_raw()

    def public_raw(self, private) -> bytes:
        return private.public_key().public_bytes_raw()

    def owns(self, private) -> bool:
        raise NotImplementedError

    def sign(self, private, data: bytes) -> bytes:
        return private.sign(data)

    def load_public(self, raw: bytes):
        raise NotImplementedError

    def verify(self, public, signature: bytes, data: bytes) -> bool:
        from cryptography.exceptions import InvalidSignature
        try:
            public.verify(signature, data)
        except InvalidSignature:
            return False
        return True

    def describe(self) -> dict[str, Any]:
        return {"alg": self.name, "family": self.family, "standard": self.standard, "oid": self.oid,
                "quantumSafe": self.quantum_safe, "nistCategory": self.nist_category,
                "classicalBits": self.classical_bits, "publicKeyBytes": self.public_size,
                "signatureBytes": self.signature_size, "available": self.available()}

    def __repr__(self) -> str:
        return f"<Algorithm {self.name}>"


_ED25519_P = 2 ** 255 - 19
# y-coordinates of the eight points of small order (the identity, the point of order 2, two of order 4 share y = 0,
# four of order 8 share two y values). A public key on one of them verifies forged signatures for every message.
_ED25519_ORDER8_Y = 2707385501144840649318225287225658788936804267575313519463743609750303402022
_ED25519_SMALL_ORDER_Y = frozenset({0, 1, _ED25519_P - 1, _ED25519_ORDER8_Y, _ED25519_P - _ED25519_ORDER8_Y})


class Ed25519(Algorithm):
    name = "ed25519"
    family = "eddsa"
    standard = "RFC 8032"
    oid = "1.3.101.112"
    quantum_safe = False
    nist_category = 0
    classical_bits = 128
    public_size = 32
    private_size = 32
    signature_size = 64
    kid_hex = 16  # today's ed25519: ids

    def available(self) -> bool:
        return True

    def check_public(self, raw: bytes) -> None:
        y = int.from_bytes(raw, "little") & ((1 << 255) - 1)
        if y >= _ED25519_P:
            raise SigningError("an Ed25519 public key in a non-canonical encoding")
        if y in _ED25519_SMALL_ORDER_Y:
            raise SigningError("an Ed25519 public key of small order, which verifies forged signatures")

    @staticmethod
    def _module():
        from cryptography.hazmat.primitives.asymmetric import ed25519
        return ed25519

    def generate(self):
        return self._module().Ed25519PrivateKey.generate()

    def load_private(self, raw: bytes):
        return self._module().Ed25519PrivateKey.from_private_bytes(bytes(raw))

    def owns(self, private) -> bool:
        return isinstance(private, self._module().Ed25519PrivateKey)

    def load_public(self, raw: bytes):
        return self._module().Ed25519PublicKey.from_public_bytes(bytes(raw))


_REGISTRY: dict[str, Algorithm] = {}


def register(algorithm: Algorithm) -> Algorithm:
    """Add an algorithm (a later FN-DSA or SLH-DSA). A name is registered once and never replaced."""
    if not isinstance(algorithm, Algorithm) or not ALG_NAME.match(str(getattr(algorithm, "name", ""))):
        raise SigningError("an algorithm needs a short lowercase name")
    if algorithm.name in _REGISTRY:
        raise SigningError(f"{algorithm.name} is already registered")
    if not 16 <= algorithm.kid_hex <= 64:
        raise SigningError("a key id holds 16 to 64 hex digits")
    _REGISTRY[algorithm.name] = algorithm
    return algorithm


def algorithm(name: str) -> Algorithm:
    try:
        return _REGISTRY[name]
    except (KeyError, TypeError):
        raise UnknownAlgorithm(f"unknown signature algorithm {name!r}") from None


def algorithms() -> tuple[Algorithm, ...]:
    return tuple(_REGISTRY.values())


def runnable(name: str) -> bool:
    """True when this platform knows the algorithm and can run it."""
    spec = _REGISTRY.get(name) if isinstance(name, str) else None
    return spec is not None and spec.available()


register(Ed25519())


# --- keys ------------------------------------------------------------------------------------------------------------

class PublicKey:
    """A public key and its algorithm. Its JSON form is `{"alg", "kid", "key"}` with the raw key in base64url."""

    __slots__ = ("alg", "raw", "kid", "_loaded")

    def __init__(self, alg: str, raw: bytes):
        spec = algorithm(alg)
        raw = bytes(raw)
        if len(raw) != spec.public_size:
            raise SigningError(f"a {alg} public key is {spec.public_size} bytes")
        spec.check_public(raw)
        self.alg = alg
        self.raw = raw
        self.kid = key_id(alg, raw)
        self._loaded = None

    @classmethod
    def from_json(cls, entry: Any) -> "PublicKey":
        if not isinstance(entry, Mapping) or set(entry) != {"alg", "kid", "key"}:
            raise SigningError("a public key is {alg, kid, key}")
        algorithm(entry["alg"])  # an unknown algorithm is reported as such, whatever its key looks like
        key = cls(entry["alg"], unb64url(entry["key"], limit=MAX_KEY_TEXT))
        if entry["kid"] != key.kid:
            raise SigningError("the key id doesn't match the key")
        return key

    def to_json(self) -> dict[str, str]:
        return {"alg": self.alg, "kid": self.kid, "key": b64url(self.raw)}

    def verify(self, signature: bytes, message: bytes, purpose: str) -> bool:
        """True when `signature` is this key's signature of `message` for `purpose`. Raises AlgorithmUnavailable when
        this platform can't run the algorithm."""
        spec = algorithm(self.alg)
        if not spec.available():
            raise AlgorithmUnavailable(f"{self.alg} can't be checked on this platform")
        data = signed_bytes(message, purpose)
        if len(signature) != spec.signature_size:
            return False
        if self._loaded is None:
            self._loaded = spec.load_public(self.raw)
        return spec.verify(self._loaded, bytes(signature), data)

    def __eq__(self, other: object) -> bool:
        return isinstance(other, PublicKey) and (self.alg, self.raw) == (other.alg, other.raw)

    def __hash__(self) -> int:
        return hash((self.alg, self.raw))

    def __repr__(self) -> str:
        return f"<PublicKey {self.kid}>"


class SigningKey:
    """A private key and its algorithm. Its text never appears in repr, logs or JSON; only `private_bytes` and
    `to_pem` give it out, for the caller to keep in its own 0600 file or keychain."""

    __slots__ = ("alg", "_private", "public_key")

    def __init__(self, alg: str, private):
        spec = algorithm(alg)
        if not spec.owns(private):
            raise SigningError(f"that is not a {alg} private key")
        self.alg = alg
        self._private = private
        self.public_key = PublicKey(alg, spec.public_raw(private))

    @property
    def kid(self) -> str:
        return self.public_key.kid

    @classmethod
    def generate(cls, alg: str) -> "SigningKey":
        spec = algorithm(alg)
        if not spec.available():
            raise AlgorithmUnavailable(f"{alg} can't make keys on this platform")
        return cls(alg, spec.generate())

    @classmethod
    def from_private_bytes(cls, alg: str, raw: bytes) -> "SigningKey":
        """From the raw private key, 32 bytes."""
        spec = algorithm(alg)
        if not spec.available():
            raise AlgorithmUnavailable(f"{alg} can't load keys on this platform")
        if len(bytes(raw)) != spec.private_size:
            raise SigningError(f"a {alg} private key is {spec.private_size} bytes")
        return cls(alg, spec.load_private(raw))

    @classmethod
    def from_pem(cls, pem: bytes, password: bytes | None = None) -> "SigningKey":
        """From a PKCS#8 PEM file; the algorithm is read from the key."""
        from cryptography.exceptions import UnsupportedAlgorithm
        from cryptography.hazmat.primitives.serialization import load_pem_private_key
        try:
            private = load_pem_private_key(bytes(pem), password=password)
        except (ValueError, TypeError, UnsupportedAlgorithm) as error:
            raise SigningError("not a PEM private key this platform can read") from error
        for spec in algorithms():
            if spec.owns(private):
                return cls(spec.name, private)
        raise UnknownAlgorithm("the PEM key's algorithm isn't registered")

    def private_bytes(self) -> bytes:
        return algorithm(self.alg).private_raw(self._private)

    def to_pem(self, password: bytes | None = None) -> bytes:
        """PKCS#8 PEM, encrypted when a password is given. An empty password is refused rather than read as none."""
        from cryptography.hazmat.primitives.serialization import (BestAvailableEncryption, Encoding, NoEncryption,
                                                                  PrivateFormat)
        if password is not None and not password:
            raise SigningError("an empty password; pass None for an unencrypted key")
        encryption = BestAvailableEncryption(password) if password is not None else NoEncryption()
        return self._private.private_bytes(Encoding.PEM, PrivateFormat.PKCS8, encryption)

    def sign(self, message: bytes, purpose: str) -> dict[str, str]:
        signature = algorithm(self.alg).sign(self._private, signed_bytes(message, purpose))
        return {"alg": self.alg, "kid": self.kid, "sig": b64url(signature)}

    def __repr__(self) -> str:
        return f"<SigningKey {self.kid}>"


class PublicKeySet:
    """The public keys of one identity, by key id. Entries in an algorithm this platform doesn't know are skipped on
    reading (kept in `skipped` by key id), so a signer can add a key of a new algorithm without breaking older
    verifiers. A key id appears once. Never merge two identities' keys into one set."""

    def __init__(self, keys: Iterable[PublicKey] = (), *, skipped: Iterable[str] = ()):
        self._keys: dict[str, PublicKey] = {}
        for key in keys:
            if not isinstance(key, PublicKey):
                raise SigningError("a key set holds PublicKey values")
            if key.kid in self._keys:
                raise SigningError(f"key {key.kid} is listed twice")
            self._keys[key.kid] = key
            if len(self._keys) > MAX_KEYS:
                raise SigningError(f"a key set holds at most {MAX_KEYS} keys")
        self.skipped = tuple(skipped)

    @classmethod
    def from_json(cls, entries: Any) -> "PublicKeySet":
        if not isinstance(entries, list) or len(entries) > MAX_KEYS:
            raise SigningError(f"a key set is a list of at most {MAX_KEYS} keys")
        keys, skipped = [], []
        for entry in entries:
            try:
                keys.append(PublicKey.from_json(entry))
            except UnknownAlgorithm:
                alg, kid = entry.get("alg"), entry.get("kid")
                if not (isinstance(alg, str) and ALG_NAME.match(alg) and isinstance(kid, str) and KEY_ID.match(kid)
                        and kid.startswith(alg + ":")):
                    raise SigningError("a key of an unknown algorithm needs a well-formed name and id") from None
                if kid in skipped:
                    raise SigningError(f"key {kid} is listed twice")
                skipped.append(kid)
        return cls(keys, skipped=skipped)

    def to_json(self) -> list[dict[str, str]]:
        return [key.to_json() for key in self._keys.values()]

    def get(self, kid: str) -> PublicKey | None:
        return self._keys.get(kid)

    @property
    def algs(self) -> frozenset[str]:
        return frozenset(key.alg for key in self._keys.values())

    def __contains__(self, kid: object) -> bool:
        return kid in self._keys

    def __iter__(self) -> Iterator[PublicKey]:
        return iter(self._keys.values())

    def __len__(self) -> int:
        return len(self._keys)

    def __eq__(self, other: object) -> bool:
        return isinstance(other, PublicKeySet) and self._keys == other._keys

    def __repr__(self) -> str:
        return f"<PublicKeySet {sorted(self._keys)}>"


class KeySet:
    """The private keys of one identity: during a rotation the old and the new key. `sign` signs with
    every key, or with the algorithms asked for."""

    def __init__(self, keys: Iterable[SigningKey]):
        self._keys: dict[str, SigningKey] = {}
        for key in keys:
            if not isinstance(key, SigningKey):
                raise SigningError("a key set holds SigningKey values")
            if key.kid in self._keys:
                raise SigningError(f"key {key.kid} is listed twice")
            self._keys[key.kid] = key
        if not self._keys or len(self._keys) > MAX_SIGNATURES:
            raise SigningError(f"a signing key set holds 1 to {MAX_SIGNATURES} keys")

    @classmethod
    def generate(cls, *algs: str) -> "KeySet":
        return cls(SigningKey.generate(alg) for alg in algs)

    def public(self) -> PublicKeySet:
        return PublicKeySet(key.public_key for key in self._keys.values())

    @property
    def algs(self) -> frozenset[str]:
        return frozenset(key.alg for key in self._keys.values())

    def keys(self) -> tuple[SigningKey, ...]:
        return tuple(self._keys.values())

    def sign(self, message: bytes, purpose: str, *, algs: Iterable[str] | None = None) -> list[dict[str, str]]:
        wanted = None if algs is None else frozenset(algs)
        if wanted is not None and not wanted <= self.algs:
            raise SigningError(f"no key for {', '.join(sorted(wanted - self.algs))}")
        return [key.sign(message, purpose) for key in self._keys.values() if wanted is None or key.alg in wanted]

    def sign_json(self, value: Any, purpose: str, *, algs: Iterable[str] | None = None) -> list[dict[str, str]]:
        return self.sign(canonical_json(value), purpose, algs=algs)

    def __repr__(self) -> str:
        return f"<KeySet {sorted(self._keys)}>"


# --- requirements and verification -----------------------------------------------------------------------------------

class Requirement:
    """Alternatives, each a set of algorithms that must all verify: `[["a"], ["b"]]` takes either,
    `[["a", "b"]]` takes only both. An algorithm this platform doesn't know can be named; an alternative
    that needs it is then never met here."""

    __slots__ = ("alternatives",)

    def __init__(self, alternatives: Iterable[Iterable[str]]):
        if isinstance(alternatives, (str, bytes, Mapping)):
            raise SigningError("a requirement is a list of alternatives")
        given = list(alternatives)
        if not given or len(given) > MAX_ALTERNATIVES:
            raise SigningError(f"a requirement has 1 to {MAX_ALTERNATIVES} alternatives")
        parsed = []
        for alternative in given:
            if isinstance(alternative, (str, bytes, Mapping)):
                raise SigningError("each alternative is a list of algorithm names")
            names = list(alternative)
            if not names or len(names) > MAX_ALGS_PER_ALTERNATIVE or not all(
                    isinstance(n, str) and ALG_NAME.match(n) for n in names):
                raise SigningError(f"each alternative names 1 to {MAX_ALGS_PER_ALTERNATIVE} algorithms")
            names = frozenset(names)
            if names not in parsed:
                parsed.append(names)
        self.alternatives = tuple(parsed)

    @classmethod
    def from_json(cls, value: Any) -> "Requirement":
        if not isinstance(value, list) or not all(isinstance(item, list) for item in value):
            raise SigningError("a requirement is a list of lists of algorithm names")
        return cls(value)

    def to_json(self) -> list[list[str]]:
        return [sorted(names) for names in self.alternatives]

    @property
    def algs(self) -> frozenset[str]:
        return frozenset().union(*self.alternatives)

    def met_by(self, algs: Iterable[str]) -> bool:
        verified = frozenset(algs)
        return any(names <= verified for names in self.alternatives)

    def implies(self, weaker: "Requirement") -> bool:
        """True when meeting this requirement always meets `weaker`: each alternative here contains one of its."""
        return all(any(other <= names for other in weaker.alternatives) for names in self.alternatives)

    def runnable_here(self) -> bool:
        """True when some alternative uses only algorithms this platform can run."""
        return any(all(runnable(name) for name in names) for names in self.alternatives)

    def __eq__(self, other: object) -> bool:
        return isinstance(other, Requirement) and set(self.alternatives) == set(other.alternatives)

    def __hash__(self) -> int:
        return hash(frozenset(self.alternatives))

    def __repr__(self) -> str:
        return f"<Requirement {self.to_json()}>"


class Verification:
    """What a signature list proved: which keys verified, and which entries were skipped and why
    (`unknown-algorithm`, `unavailable`, `unknown-key`)."""

    __slots__ = ("verified", "skipped")

    def __init__(self, verified: Iterable[tuple[str, str]], skipped: Iterable[tuple[str, str, str]]):
        self.verified = tuple(verified)
        self.skipped = tuple(skipped)

    @property
    def algs(self) -> frozenset[str]:
        return frozenset(alg for alg, _ in self.verified)

    @property
    def kids(self) -> frozenset[str]:
        return frozenset(kid for _, kid in self.verified)

    def meets(self, requirement: Requirement) -> bool:
        return requirement.met_by(self.algs)

    def to_json(self) -> dict[str, Any]:
        return {"verified": [{"alg": alg, "kid": kid} for alg, kid in self.verified],
                "skipped": [{"alg": alg, "kid": kid, "reason": reason} for alg, kid, reason in self.skipped]}

    def __repr__(self) -> str:
        return f"<Verification verified={list(self.kids)} skipped={len(self.skipped)}>"


def _short(value: Any) -> str:
    return value if isinstance(value, str) and len(value) <= MAX_FOREIGN_TEXT and value.isprintable() else "?"


def parse_signatures(value: Any) -> list[tuple[str, str, str, bool]]:
    """Check a signature list's shape and return (alg, kid, sig text, known) for each entry.

    An entry of a registered algorithm is exactly `{alg, kid, sig}` with a key id of its own algorithm and base64url
    text. An entry of any other algorithm is only checked loosely (short printable strings, its text within
    MAX_SIGNATURE_TEXT, extra fields allowed), so a later format's entries pass through older verifiers. A key id
    appears once. Signature text is decoded only for keys the verifier holds."""
    if not isinstance(value, list) or not value or len(value) > MAX_SIGNATURES:
        raise SignatureRejected(f"a signature list holds 1 to {MAX_SIGNATURES} entries")
    entries, seen = [], set()
    for entry in value:
        if not isinstance(entry, Mapping):
            raise SignatureRejected("a signature is an object")
        alg, kid, sig = entry.get("alg"), entry.get("kid"), entry.get("sig")
        if not isinstance(sig, str) or not sig or len(sig) > MAX_SIGNATURE_TEXT:
            raise SignatureRejected("a signature carries its text")
        known = isinstance(alg, str) and alg in _REGISTRY
        if known:
            if set(entry) != {"alg", "kid", "sig"}:
                raise SignatureRejected(f"a {alg} signature is exactly {{alg, kid, sig}}")
            if not isinstance(kid, str) or not KEY_ID.match(kid) or not kid.startswith(alg + ":"):
                raise SignatureRejected(f"a {alg} signature names a {alg} key id")
            if not B64URL.match(sig):
                raise SignatureRejected("a signature is base64url text")
        elif _short(alg) == "?" or _short(kid) == "?":
            raise SignatureRejected("a signature names its algorithm and key id")
        if kid in seen:
            raise SignatureRejected(f"key {kid} signed twice")
        seen.add(kid)
        entries.append((alg, kid, sig, known))
    return entries


def verify(message: bytes, purpose: str, signatures: Any, keys: PublicKeySet,
           requirement: Requirement) -> Verification:
    """Check a signature list against a signer's public key set and the verifier's requirement.

    The requirement is the verifier's own (its policy level), never read from the signed object. Raises
    SignatureRejected when the list is malformed, when an entry by a key in `keys` doesn't verify, or when the
    verified algorithms don't meet `requirement`; SignatureUnverifiable (a SignatureRejected) when no alternative of
    the requirement can run on this platform. Entries this platform can't check are skipped (see the module doc)."""
    if not isinstance(keys, PublicKeySet):
        raise SigningError("keys is a PublicKeySet")
    if not isinstance(requirement, Requirement):
        raise SigningError("a verifier states its requirement")
    signed_bytes(message, purpose)  # a bad purpose is the caller's error, raised before anything is read
    verified, skipped = [], []
    for alg, kid, text, known in parse_signatures(signatures):
        if not known:
            skipped.append((_short(alg), _short(kid), "unknown-algorithm"))
            continue
        key = keys.get(kid)
        if key is None:
            skipped.append((alg, kid, "unknown-key"))
            continue
        if not algorithm(alg).available():
            skipped.append((alg, kid, "unavailable"))
            continue
        try:
            signature = unb64url(text, limit=MAX_SIGNATURE_TEXT)
        except SigningError:
            raise SignatureRejected(f"the {alg} signature by {kid} is not canonical base64url") from None
        if not key.verify(signature, message, purpose):
            raise SignatureRejected(f"the {alg} signature by {kid} doesn't match")
        verified.append((alg, kid))
    result = Verification(verified, skipped)
    if not result.meets(requirement):
        have = ", ".join(sorted(result.algs)) or "none"
        if not requirement.runnable_here():
            raise SignatureUnverifiable(f"this platform can't check what {requirement.to_json()} needs "
                                        f"(verified: {have})")
        raise SignatureRejected(f"the signatures that verified ({have}) don't meet {requirement.to_json()}")
    return result


def verify_json(value: Any, purpose: str, signatures: Any, keys: PublicKeySet,
                requirement: Requirement) -> Verification:
    try:
        message = canonical_json(value)
    except SigningError as error:
        raise SignatureRejected(f"the signed value isn't signable JSON: {error}") from None
    return verify(message, purpose, signatures, keys, requirement)


# --- pins and TLS identities -------------------------------------------------------------------------------

PIN = re.compile(r"^[A-Za-z0-9_-]{43}$")  # base64url of a SHA-256 digest
MAX_PINS = 4


def read_pins(value: Any) -> list[dict[str, str]]:
    """A list of pins as a card or a grant carries it: 1-4 `{alg, sha256}`, each a quantum-safe algorithm this module
    knows, one per algorithm. Raises SigningError otherwise."""
    if not isinstance(value, list) or not 1 <= len(value) <= MAX_PINS:
        raise SigningError(f"pins are a list of 1-{MAX_PINS}")
    pins, algs = [], set()
    for entry in value:
        if not isinstance(entry, Mapping) or set(entry) != {"alg", "sha256"}:
            raise SigningError("a pin is {alg, sha256}")
        alg, digest = entry["alg"], entry["sha256"]
        if not isinstance(alg, str) or not isinstance(digest, str) or not PIN.match(digest):
            raise SigningError("a pin names an algorithm and a base64url SHA-256")
        if not algorithm(alg).quantum_safe:
            raise SigningError("pins name quantum-safe keys")
        if alg in algs:
            raise SigningError(f"two pins for {alg}")
        unb64url(digest, limit=64)  # canonical base64url
        algs.add(alg)
        pins.append({"alg": alg, "sha256": digest})
    return pins


def self_signed_certificate(key: SigningKey, common_name: str, *, days: int = 30) -> tuple[bytes, bytes]:
    """`(certificate PEM, key PEM)`: an X.509 certificate self-signed with `key`, an Ed25519 key, for a
    TLS identity (`prompits.core.pipeline_tls`)."""
    import datetime
    import secrets
    from cryptography import x509
    from cryptography.hazmat.primitives.serialization import Encoding
    from cryptography.x509.oid import NameOID
    if not isinstance(key, SigningKey) or key.alg != "ed25519":
        raise SigningError("a TLS identity certificate is an Ed25519 key's")
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, (common_name or "prompits-agent")[:64])])
    now = datetime.datetime.now(datetime.timezone.utc)
    certificate = (x509.CertificateBuilder().subject_name(name).issuer_name(name)
                   .public_key(key._private.public_key())
                   .serial_number(int.from_bytes(secrets.token_bytes(16), "big") >> 1)
                   .not_valid_before(now - datetime.timedelta(hours=1))
                   .not_valid_after(now + datetime.timedelta(days=days))
                   .sign(key._private, algorithm=None))
    return certificate.public_bytes(Encoding.PEM), key.to_pem()


def certificate_key(der: bytes) -> PublicKey:
    """The Ed25519 identity key in a DER X.509 certificate. Raises SigningError for a certificate that can't be read
    or holds any other key."""
    from cryptography import x509
    from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
    try:
        public = x509.load_der_x509_certificate(bytes(der)).public_key()
    except (ValueError, TypeError) as error:
        raise SigningError("not a readable certificate") from error
    if not isinstance(public, algorithm("ed25519")._module().Ed25519PublicKey):
        raise SigningError("the certificate's key is not an Ed25519 identity")
    return PublicKey("ed25519", public.public_bytes(Encoding.Raw, PublicFormat.Raw))
