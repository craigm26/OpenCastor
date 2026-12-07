"""castor.rcan3.identity — ML-DSA-65 + Ed25519 keypair management.

Stores keys at ``~/.castor/keys/`` by default:
- ``ml_dsa.pub.jwk``  — ML-DSA public key JWK (readable)
- ``ml_dsa.priv.jwk`` — ML-DSA private key JWK (mode 0o600)
- ``ed25519.priv.jwk`` — Ed25519 private key bytes as JWK (mode 0o600)

The Ed25519 key is required by ``rcan.sign_body`` for hybrid signing.

Idempotent: call ``load_or_generate_identity()`` any number of times; first
call generates + persists, subsequent calls reload.
"""

from __future__ import annotations

import base64
import json
import logging
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from rcan.crypto import (
    MlDsaKeyPair,
    decode_public_key_jwk,
    encode_public_key_jwk,
    generate_ml_dsa_keypair,
)

logger = logging.getLogger("OpenCastor.Identity")

DEFAULT_KEYDIR = Path.home() / ".castor" / "keys"
_PUB_FILE = "ml_dsa.pub.jwk"
_PRIV_FILE = "ml_dsa.priv.jwk"
_ED25519_FILE = "ed25519.priv.jwk"


@dataclass(frozen=True)
class CastorIdentity:
    """The robot's PQ identity — ML-DSA + Ed25519 hybrid keypair."""

    keypair: MlDsaKeyPair
    public_key_jwk: dict[str, Any]
    keydir: Path
    ed25519_secret: bytes = field(default=b"")
    ed25519_public: bytes = field(default=b"")


def load_or_generate_identity(keydir: Path | None = None) -> CastorIdentity:
    """Load a keypair from ``keydir``; generate + persist one if absent."""
    kd = Path(keydir) if keydir is not None else DEFAULT_KEYDIR
    kd.mkdir(parents=True, exist_ok=True)

    pub_path = kd / _PUB_FILE
    priv_path = kd / _PRIV_FILE
    ed_path = kd / _ED25519_FILE

    if pub_path.exists() and priv_path.exists():
        try:
            pub = json.loads(pub_path.read_text())
            priv = json.loads(priv_path.read_text())
            kp = _jwk_to_keypair(pub, priv)
            if ed_path.exists():
                ed_priv_data = json.loads(ed_path.read_text())
                ed_secret = _b64url_to_bytes(ed_priv_data["d"])
                ed_priv_key = Ed25519PrivateKey.from_private_bytes(ed_secret)
            else:
                ed_priv_key = Ed25519PrivateKey.generate()
                ed_secret = ed_priv_key.private_bytes_raw()
                ed_priv_data = {"d": _bytes_to_b64url(ed_secret)}
                # Use os.open with explicit mode to avoid the umask-default race window.
                fd = os.open(str(ed_path), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
                with os.fdopen(fd, "w") as f:
                    f.write(json.dumps(ed_priv_data, indent=2))
            ed_public = ed_priv_key.public_key().public_bytes_raw()
            logger.debug("loaded existing identity from %s", kd)
            return CastorIdentity(
                keypair=kp,
                public_key_jwk=pub,
                keydir=kd,
                ed25519_secret=ed_secret,
                ed25519_public=ed_public,
            )
        except (json.JSONDecodeError, KeyError, ValueError) as e:
            logger.error("corrupt keypair at %s — not regenerating automatically", kd)
            raise ValueError(
                f"corrupt keypair at {kd} — refusing to regenerate automatically. "
                "Move or delete the existing keys manually if intentional. "
                f"Underlying error: {e}"
            ) from e

    kp = generate_ml_dsa_keypair()
    pub = encode_public_key_jwk(kp)
    priv = _keypair_to_priv_jwk(kp)

    ed_priv_key = Ed25519PrivateKey.generate()
    ed_secret = ed_priv_key.private_bytes_raw()
    ed_public = ed_priv_key.public_key().public_bytes_raw()

    pub_path.write_text(json.dumps(pub, indent=2))
    # Use os.open with explicit mode to avoid the umask-default race window.
    fd = os.open(str(priv_path), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(json.dumps(priv, indent=2))

    ed_priv_data = {"d": _bytes_to_b64url(ed_secret)}
    # Use os.open with explicit mode to avoid the umask-default race window.
    fd = os.open(str(ed_path), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(json.dumps(ed_priv_data, indent=2))

    logger.info("generated new hybrid identity at %s", kd)
    return CastorIdentity(
        keypair=kp,
        public_key_jwk=pub,
        keydir=kd,
        ed25519_secret=ed_secret,
        ed25519_public=ed_public,
    )


def _keypair_to_priv_jwk(kp: MlDsaKeyPair) -> dict[str, Any]:
    """Dump private-key bytes (32-byte FIPS 204 seed or legacy expanded key) alongside pub-key JWK."""
    pub = encode_public_key_jwk(kp)
    secret = (
        getattr(kp, "seed", None) or getattr(kp, "_seed", None) or kp._secret_key  # noqa: SLF001 — legacy dilithium-py expanded secret key
    )
    if secret is None:
        raise ValueError("keypair has no private key — cannot persist")
    return {
        **pub,
        "d": _bytes_to_b64url(secret),
    }


def _jwk_to_keypair(pub: dict[str, Any], priv: dict[str, Any]) -> MlDsaKeyPair:
    """Reconstruct an MlDsaKeyPair from saved JWK blobs (seed or legacy expanded key)."""
    if "d" not in priv:
        raise ValueError("private JWK missing 'd' field")
    pub_kp = decode_public_key_jwk(pub)
    secret_bytes = _b64url_to_bytes(priv["d"])
    if len(secret_bytes) == 32 and hasattr(MlDsaKeyPair, "from_seed"):
        kp = MlDsaKeyPair.from_seed(secret_bytes)
        if kp.public_key_bytes != pub_kp.public_key_bytes:
            raise ValueError("saved ML-DSA-65 seed does not match public JWK")
        return MlDsaKeyPair(
            key_id=pub_kp.key_id,
            public_key_bytes=pub_kp.public_key_bytes,
            _seed=secret_bytes,
        )
    return MlDsaKeyPair(
        key_id=pub_kp.key_id,
        public_key_bytes=pub_kp.public_key_bytes,
        _secret_key=secret_bytes,
    )


def _bytes_to_b64url(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode("ascii")


def _b64url_to_bytes(s: str) -> bytes:
    pad = "=" * (-len(s) % 4)
    return base64.urlsafe_b64decode(s + pad)
