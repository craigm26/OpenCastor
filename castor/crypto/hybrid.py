"""pqc-hybrid-v1 detached signatures: Ed25519 and ML-DSA-65 over the same bytes.

Profile ``pqc-hybrid-v1`` (rcan-spec ``docs/crypto/pqc-profile.md``): Ed25519
(RFC 8032) and ML-DSA-65 (FIPS 204, pure mode, empty context) both sign the
SAME bytes, and both halves must verify.

This is the runtime's copy of the recipe robot-md-gateway uses (its
``robot_md_gateway.pq``), so the two agree byte for byte without the runtime
depending on a gateway release that has it. Every slot the runtime already
signs (the ROBOT.md footer, an INVOKE ``envelope_signature``, a PlatAtlas
incident report) keeps its signing input exactly as before. Only the value
changes: ``alg`` becomes ``pqc-hybrid-v1`` and ``sig`` becomes

    pqc-hybrid-v1.<ed25519 sig, base64url, no padding>.<ml-dsa sig, base64url, no padding>

with ``pq_kid`` (first 8 hex of sha256 of the raw ML-DSA-65 public key) next
to ``kid``.

Verification policy (no downgrade):

- a hybrid signature verifies only if BOTH halves do, against the signer's
  keys on record;
- an Ed25519-only signature still verifies, reported as profile ``ed25519``
  ("classical signature only"), UNLESS the signer's key on record has an
  ML-DSA-65 half. Then it is refused: stripping the ML-DSA half must never
  turn a hybrid record into a valid legacy one;
- ``require_pq`` refuses every Ed25519-only signature.

Key files. A hybrid key file is JSON::

    {"alg": "pqc-hybrid-v1", "pq_kid": "<8 hex>",
     "ed25519": {"pub": <b64>, "sec": <b64 32 bytes>},
     "ml_dsa":  {"pub": <b64 1952 bytes>, "seed": <b64 32 bytes>}}

robot-md's keystore (``ml_dsa.sec``, the 4032-byte expanded key, no seed) is
read too and signs through dilithium-py. An unencrypted PKCS8 PEM Ed25519 key
is a classical signer, as every key this runtime wrote before this module was.

Backends: pyca ``cryptography`` >= 50 (``hazmat.primitives.asymmetric.mldsa``,
OpenSSL-backed) for everything it can do; dilithium-py only for expanded keys.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import json
import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)

#: The profile name, used as ``alg`` and as the combined value's prefix.
PQC_HYBRID_ALG = "pqc-hybrid-v1"
#: ``alg`` of a classical (legacy) signature.
ED25519_ALG = "Ed25519"
#: ``profile`` reported for a verified legacy signature.
PROFILE_CLASSICAL = "ed25519"
#: Human-facing wording for a verified legacy signature.
CLASSICAL_ONLY = "classical signature only"
#: ``pq_alg`` value in an RRF ``/v2/keys`` answer.
RRF_PQ_ALG = "ML-DSA-65"

ML_DSA_65_PUB_BYTES = 1952
ML_DSA_65_SEED_BYTES = 32
ML_DSA_65_EXPANDED_SEC_BYTES = 4032
ML_DSA_65_SIG_BYTES = 3309

_B64URL = frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_")


def pq_kid_of(ml_dsa_pub: bytes) -> str:
    """First 8 hex of SHA-256 over the raw ML-DSA-65 public key."""
    return hashlib.sha256(ml_dsa_pub).hexdigest()[:8]


def _b64url(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64url_decode(text: str) -> bytes:
    if not text or any(c not in _B64URL for c in text):
        raise ValueError("not base64url")
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def encode_hybrid(ed25519_sig: bytes, ml_dsa_sig: bytes) -> str:
    """``pqc-hybrid-v1.<ed25519 b64url>.<ml-dsa b64url>``."""
    return f"{PQC_HYBRID_ALG}.{_b64url(ed25519_sig)}.{_b64url(ml_dsa_sig)}"


def decode_hybrid(value: object) -> tuple[bytes, bytes] | None:
    """(ed25519 sig, ml-dsa sig) from a combined value, or None if malformed."""
    if not isinstance(value, str):
        return None
    parts = value.split(".")
    if len(parts) != 3 or parts[0] != PQC_HYBRID_ALG:
        return None
    try:
        ed, ml = _b64url_decode(parts[1]), _b64url_decode(parts[2])
    except (ValueError, binascii.Error):
        return None
    if len(ed) != 64 or len(ml) != ML_DSA_65_SIG_BYTES:
        return None
    return ed, ml


def ml_dsa_verify(pub: bytes, sig: bytes, message: bytes) -> bool:
    """ML-DSA-65 (FIPS 204, pure, empty context). False on any failure."""
    from cryptography.hazmat.primitives.asymmetric.mldsa import MLDSA65PublicKey

    try:
        MLDSA65PublicKey.from_public_bytes(pub).verify(sig, message)
    except (InvalidSignature, ValueError, TypeError):
        return False
    return True


class MlDsaSigner:
    """An ML-DSA-65 private key: from a 32-byte seed (pyca), or a robot-md
    keystore's expanded 4032-byte key (dilithium-py, when there is no seed)."""

    def __init__(
        self,
        *,
        seed: bytes | None = None,
        expanded: bytes | None = None,
        public: bytes | None = None,
    ) -> None:
        self._pyca = None
        self._expanded = None
        self.seed = seed
        if seed is not None:
            from cryptography.hazmat.primitives.asymmetric.mldsa import MLDSA65PrivateKey

            if len(seed) != ML_DSA_65_SEED_BYTES:
                raise ValueError("ML-DSA-65 seed must be 32 bytes")
            self._pyca = MLDSA65PrivateKey.from_seed_bytes(seed)
            derived = self._pyca.public_key().public_bytes_raw()
            if public is not None and public != derived:
                raise ValueError("ML-DSA-65 public key does not match the seed")
            self.public = derived
        elif expanded is not None:
            if len(expanded) != ML_DSA_65_EXPANDED_SEC_BYTES:
                raise ValueError("ML-DSA-65 expanded secret key must be 4032 bytes")
            if public is None or len(public) != ML_DSA_65_PUB_BYTES:
                raise ValueError("an expanded ML-DSA-65 key needs its 1952-byte public key")
            self._expanded = expanded
            self.public = public
        else:
            raise ValueError("ML-DSA-65 signer needs a seed or an expanded key")

    @classmethod
    def generate(cls) -> MlDsaSigner:
        return cls(seed=os.urandom(ML_DSA_65_SEED_BYTES))

    def sign(self, message: bytes) -> bytes:
        if self._pyca is not None:
            return self._pyca.sign(message)
        try:
            from dilithium_py.ml_dsa import ML_DSA_65
        except ImportError as exc:  # pragma: no cover - depends on the install
            raise RuntimeError(
                "this key file holds only an expanded ML-DSA-65 key; signing with it "
                "needs dilithium-py (pip install dilithium-py), or add the 32-byte seed"
            ) from exc
        return ML_DSA_65.sign(self._expanded, message)


@dataclass(frozen=True)
class HybridSigner:
    """A signing identity: Ed25519, plus ML-DSA-65 unless it is a legacy key.

    ``ml_dsa is None`` means a classical (Ed25519-only) key, such as a PKCS8
    PEM file; it signs with ``alg: Ed25519`` exactly as before.
    """

    ed25519: Ed25519PrivateKey
    ml_dsa: MlDsaSigner | None = None

    @property
    def hybrid(self) -> bool:
        return self.ml_dsa is not None

    @property
    def alg(self) -> str:
        return PQC_HYBRID_ALG if self.hybrid else ED25519_ALG

    @property
    def pq_kid(self) -> str | None:
        return pq_kid_of(self.ml_dsa.public) if self.ml_dsa is not None else None

    @property
    def ed25519_public(self) -> bytes:
        return self.ed25519.public_key().public_bytes_raw()

    @property
    def ml_dsa_public(self) -> bytes | None:
        return self.ml_dsa.public if self.ml_dsa is not None else None

    def public_pem(self) -> bytes:
        """SubjectPublicKeyInfo PEM of the Ed25519 half (what RRF calls
        ``public_key_pem``)."""
        return self.ed25519.public_key().public_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PublicFormat.SubjectPublicKeyInfo,
        )

    def sign(self, message: bytes) -> str:
        """The detached value for ``message``: the combined hybrid string, or
        standard base64 of the Ed25519 signature for a classical key."""
        ed = self.ed25519.sign(message)
        if self.ml_dsa is None:
            return base64.b64encode(ed).decode("ascii")
        return encode_hybrid(ed, self.ml_dsa.sign(message))

    def signature_block(self, message: bytes, kid: str) -> dict[str, str]:
        """``{kid, alg, sig}`` (+ ``pq_kid`` when hybrid) over ``message``."""
        block = {"kid": kid, "alg": self.alg, "sig": self.sign(message)}
        if self.pq_kid is not None:
            block["pq_kid"] = self.pq_kid
        return block


def _b64field(obj: object, name: str) -> bytes | None:
    if not isinstance(obj, dict):
        return None
    raw = obj.get(name)
    if raw in (None, ""):
        return None
    if not isinstance(raw, str):
        raise ValueError(f"{name} is not a base64 string")
    return base64.b64decode(raw, validate=True)


def is_key_file_json(raw: bytes) -> bool:
    return raw.lstrip().startswith(b"{")


def load_signer_bytes(raw: bytes) -> HybridSigner:
    """A signer from a key file's bytes: a hybrid JSON key file, robot-md's
    keystore, or an unencrypted PKCS8 PEM Ed25519 key (classical).

    Raises ValueError on anything else, including a ``pq_kid`` that does not
    match the ML-DSA public key. Messages never include key bytes.
    """
    if is_key_file_json(raw):
        try:
            data = json.loads(raw)
            ed_sec = _b64field(data.get("ed25519"), "sec")
            if ed_sec is None or len(ed_sec) != 32:
                raise ValueError("ed25519.sec is not a 32-byte key")
            ed = Ed25519PrivateKey.from_private_bytes(ed_sec)
            ml = data.get("ml_dsa")
            seed = _b64field(ml, "seed")
            expanded = _b64field(ml, "sec")
            pub = _b64field(ml, "pub")
        except (AttributeError, TypeError, binascii.Error, json.JSONDecodeError) as exc:
            raise ValueError(f"not a key file ({type(exc).__name__})") from None
        ml_signer = None
        if seed is not None:
            ml_signer = MlDsaSigner(seed=seed, public=pub)
        elif expanded is not None:
            ml_signer = MlDsaSigner(expanded=expanded, public=pub)
        signer = HybridSigner(ed25519=ed, ml_dsa=ml_signer)
        declared = data.get("pq_kid")
        if ml_signer is not None and declared and declared != signer.pq_kid:
            raise ValueError("pq_kid does not match the ML-DSA-65 public key")
        return signer
    try:
        priv = serialization.load_pem_private_key(raw, password=None)
    except (ValueError, TypeError) as exc:
        raise ValueError(f"not an unencrypted PEM private key ({type(exc).__name__})") from None
    if not isinstance(priv, Ed25519PrivateKey):
        raise ValueError("PEM key is not Ed25519")
    return HybridSigner(ed25519=priv)


def load_signer(path: str | Path) -> HybridSigner:
    return load_signer_bytes(Path(path).expanduser().read_bytes())


def key_file_bytes(signer: HybridSigner) -> bytes:
    """The JSON key file for a hybrid signer that holds its ML-DSA seed."""
    if signer.ml_dsa is None or signer.ml_dsa.seed is None:
        raise ValueError("only a hybrid signer with an ML-DSA-65 seed can be written")
    data: dict[str, Any] = {
        "alg": PQC_HYBRID_ALG,
        "pq_kid": signer.pq_kid,
        "ed25519": {
            "pub": base64.b64encode(signer.ed25519_public).decode(),
            "sec": base64.b64encode(signer.ed25519.private_bytes_raw()).decode(),
        },
        "ml_dsa": {
            "pub": base64.b64encode(signer.ml_dsa.public).decode(),
            "seed": base64.b64encode(signer.ml_dsa.seed).decode(),
        },
    }
    return (json.dumps(data, indent=2) + "\n").encode()


def _write_new(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as fh:
        fh.write(data)


def generate_key_file(path: str | Path) -> HybridSigner:
    """Write a NEW hybrid key file (mode 600) and return its signer.

    Refuses to overwrite (FileExistsError): rotating a key is a decision, not
    a side effect.
    """
    path = Path(path).expanduser()
    signer = HybridSigner(ed25519=Ed25519PrivateKey.generate(), ml_dsa=MlDsaSigner.generate())
    _write_new(path, key_file_bytes(signer))
    return signer


def add_ml_dsa_to_pem(pem_path: str | Path, out_path: str | Path) -> HybridSigner:
    """Write a NEW hybrid key file that keeps ``pem_path``'s Ed25519 key and adds
    a fresh ML-DSA-65 key.

    The Ed25519 half, and so its kid and every record it signed, stays the
    same; verifiers learn the ML-DSA half when its public key is published next
    to the existing one. ``pem_path`` is only read. Refuses to overwrite.
    """
    classical = load_signer(pem_path)
    if classical.hybrid:
        raise ValueError(f"{pem_path} already has an ML-DSA-65 half")
    signer = HybridSigner(ed25519=classical.ed25519, ml_dsa=MlDsaSigner.generate())
    _write_new(Path(out_path).expanduser(), key_file_bytes(signer))
    return signer


def mldsa_available() -> bool:
    """Whether this ``cryptography`` build has ML-DSA (pyca >= 50 on OpenSSL 3.5+)."""
    try:
        from cryptography.hazmat.primitives.asymmetric.mldsa import MLDSA65PrivateKey

        MLDSA65PrivateKey.from_seed_bytes(b"\x00" * ML_DSA_65_SEED_BYTES)
    except Exception:  # noqa: BLE001 - any failure means "not here"
        return False
    return True


@dataclass(frozen=True)
class Verified:
    ok: bool
    #: ``pqc-hybrid-v1`` or ``ed25519`` when ok, else None.
    profile: str | None
    reason: str

    @property
    def classical_only(self) -> bool:
        return self.ok and self.profile == PROFILE_CLASSICAL


def verify_detached(
    *,
    alg: object,
    value: object,
    message: bytes,
    ed25519_pub: Ed25519PublicKey,
    ml_dsa_pub: bytes | None,
    pq_kid: object = None,
    require_pq: bool = False,
    legacy_b64_validate: bool = True,
) -> Verified:
    """Check one detached signature under the no-downgrade policy.

    ``alg`` is the slot's declared algorithm (None or ``Ed25519`` for a legacy
    slot). ``ml_dsa_pub`` is the signer's ML-DSA-65 key ON RECORD (a registry,
    the RRF stub, a pairing), never one the signed object carries. ``pq_kid``,
    when the object carries one, must match it.
    """
    if alg == PQC_HYBRID_ALG:
        halves = decode_hybrid(value)
        if halves is None:
            return Verified(False, None, f"{PQC_HYBRID_ALG} signature is malformed")
        if ml_dsa_pub is None:
            return Verified(
                False,
                None,
                "signer has no ML-DSA-65 key on record; a hybrid signature cannot be checked",
            )
        if pq_kid is not None and pq_kid != pq_kid_of(ml_dsa_pub):
            return Verified(False, None, "pq_kid does not match the signer's ML-DSA-65 key")
        ed_sig, ml_sig = halves
        try:
            ed25519_pub.verify(ed_sig, message)
        except InvalidSignature:
            return Verified(False, None, "Ed25519 half did not verify")
        if not ml_dsa_verify(ml_dsa_pub, ml_sig, message):
            return Verified(False, None, "ML-DSA-65 half did not verify")
        return Verified(True, PQC_HYBRID_ALG, "ok")
    if alg not in (None, ED25519_ALG):
        return Verified(False, None, f"unknown signature alg {alg!r}")
    if ml_dsa_pub is not None:
        return Verified(
            False,
            None,
            "classical (Ed25519-only) signature from a signer whose key on record has an "
            "ML-DSA-65 half; refused (no downgrade)",
        )
    if require_pq:
        return Verified(
            False,
            None,
            f"{CLASSICAL_ONLY}; this verifier requires {PQC_HYBRID_ALG} (ML-DSA-65 and Ed25519)",
        )
    if not isinstance(value, str) or not value:
        return Verified(False, None, "signature missing")
    try:
        sig = base64.b64decode(value, validate=legacy_b64_validate)
    except (ValueError, binascii.Error):
        return Verified(False, None, "signature is not valid base64")
    try:
        ed25519_pub.verify(sig, message)
    except InvalidSignature:
        return Verified(False, None, "signature did not verify")
    return Verified(True, PROFILE_CLASSICAL, f"ok ({CLASSICAL_ONLY})")


def canonical_json(obj: Mapping[str, Any], exclude: str | None = None) -> bytes:
    """RCAN canonical JSON bytes (``rcan.encoding.canonical_json``), with one
    top-level key dropped. The same pre-image robot-md-gateway signs and checks
    (``robot_md_gateway.canonical.canonical_json``) for every envelope."""
    from rcan.encoding import canonical_json as _rcan_canonical_json

    return _rcan_canonical_json(dict(obj), exclude=exclude)


def sign_envelope(signer: HybridSigner, body: dict, kid: str) -> dict:
    """Attach ``envelope_signature`` over ``canonical_json(body)`` (mutates and
    returns ``body``). Hybrid signer: ``{kid, alg: pqc-hybrid-v1, sig, pq_kid}``;
    classical signer: ``{kid, alg: Ed25519, sig: <standard base64>}``."""
    if "envelope_signature" in body:
        raise ValueError("body already carries an envelope_signature")
    body["envelope_signature"] = signer.signature_block(canonical_json(body), kid)
    return body


def verify_envelope_signature(
    envelope: Mapping[str, Any],
    *,
    ed25519_pub: Ed25519PublicKey | bytes,
    ml_dsa_pub: bytes | None,
    require_pq: bool = False,
) -> Verified:
    """Check a gateway receipt (or any envelope) by the gateway's recipe.

    ``ed25519_pub`` is the signer's Ed25519 key on record (a key object, or
    PEM bytes); ``ml_dsa_pub`` its ML-DSA-65 key on record, or None when the
    record has none. A hybrid receipt needs both halves; a classical one
    verifies as "classical signature only" unless the signer has an ML-DSA-65
    key on record (refused: no downgrade) or ``require_pq`` is set.
    """
    block = envelope.get("envelope_signature") if isinstance(envelope, Mapping) else None
    if not isinstance(block, Mapping):
        return Verified(False, None, "no envelope_signature")
    if isinstance(ed25519_pub, bytes):
        loaded = serialization.load_pem_public_key(ed25519_pub)
        if not isinstance(loaded, Ed25519PublicKey):
            return Verified(False, None, "signer's key on record is not Ed25519")
        ed25519_pub = loaded
    return verify_detached(
        alg=block.get("alg"),
        value=block.get("sig"),
        message=canonical_json(envelope, exclude="envelope_signature"),
        ed25519_pub=ed25519_pub,
        ml_dsa_pub=ml_dsa_pub,
        pq_kid=block.get("pq_kid"),
        require_pq=require_pq,
    )


def describe(verified: Verified) -> str:
    """One line for a person: what was checked, in plain words."""
    if not verified.ok:
        return f"FAILED: {verified.reason}"
    if verified.profile == PQC_HYBRID_ALG:
        return "signed with ML-DSA-65 (FIPS 204) and Ed25519; both verified"
    return f"verified, {CLASSICAL_ONLY} (Ed25519)"


__all__ = [
    "CLASSICAL_ONLY",
    "ED25519_ALG",
    "PQC_HYBRID_ALG",
    "PROFILE_CLASSICAL",
    "RRF_PQ_ALG",
    "HybridSigner",
    "MlDsaSigner",
    "Verified",
    "add_ml_dsa_to_pem",
    "canonical_json",
    "decode_hybrid",
    "describe",
    "encode_hybrid",
    "generate_key_file",
    "key_file_bytes",
    "load_signer",
    "load_signer_bytes",
    "ml_dsa_verify",
    "mldsa_available",
    "pq_kid_of",
    "sign_envelope",
    "verify_detached",
    "verify_envelope_signature",
]


def gateway_reads_hybrid_keys() -> bool:
    """Whether the robot-md-gateway installed next to this runtime loads hybrid
    key files and checks v=3 footers (its ``robot_md_gateway.pq`` module).

    A gateway that predates it loads only a PEM attestation key and refuses a
    v=3 manifest footer, so ``castor up`` / ``castor pair`` keep writing
    classical keys for it rather than leaving the robot unable to start.
    """
    import importlib.util

    try:
        return importlib.util.find_spec("robot_md_gateway.pq") is not None
    except (ImportError, ValueError):
        return False


def hybrid_keys_supported() -> bool:
    """New keys are hybrid when both this runtime and the gateway can use them."""
    return mldsa_available() and gateway_reads_hybrid_keys()


def pick_key_file(hybrid_path: Path, legacy_pem: Path, *, hybrid: bool | None = None) -> Path:
    """Which key file to sign with: an existing hybrid key file, else an
    existing legacy PEM (reuse, never rotate), else where a NEW key goes
    (``hybrid_path`` when hybrid keys are supported, ``legacy_pem`` otherwise)."""
    if hybrid_path.exists():
        return hybrid_path
    if legacy_pem.exists():
        return legacy_pem
    if hybrid is None:
        hybrid = hybrid_keys_supported()
    return hybrid_path if hybrid else legacy_pem


def write_new_key(path: Path, *, hybrid: bool) -> HybridSigner:
    """Write a NEW key file at ``path`` (0600, never overwrites): hybrid JSON,
    or an Ed25519 PKCS8 PEM when ``hybrid`` is False."""
    if hybrid:
        return generate_key_file(path)
    priv = Ed25519PrivateKey.generate()
    _write_new(
        Path(path).expanduser(),
        priv.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption(),
        ),
    )
    return HybridSigner(ed25519=priv)
