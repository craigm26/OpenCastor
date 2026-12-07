"""Signed ROBOT.md fixtures for the Track 2 parity suite, made at test time.

robot-md-gateway 0.5.0a13 moved the manifest signature to footer v2:

    <!-- ROBOT-MD-SIG v=2 kid=<kid> sig=<base64> -->

where the Ed25519 signature covers ``MANIFEST_SIG_CONTEXT`` followed by the
body (everything before the newline that precedes the footer). The gateway
refuses the old unversioned footer, so fixtures signed before that release
fail provenance and every INVOKE that names them is denied with a 403.

Rather than commit a signing key, this module signs the fixtures with a fresh
key once per test process and writes them to a temporary directory laid out
like the gateway's own ``tests/fixtures/manifests/``:

    signed-good.md      signed, verifies
    signed-tampered.md  the same footer over a changed body, must not verify
    signing-key.kid     the kid named in the footer
    signing-key.pub     the public key, SubjectPublicKeyInfo PEM

The pre-image comes from the installed gateway's ``MANIFEST_SIG_CONTEXT``, so a
future change to the context fails here, loudly, rather than drifting.
"""

from __future__ import annotations

import atexit
import base64
import shutil
import tempfile
from functools import lru_cache
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from robot_md_gateway.manifest_provenance import MANIFEST_SIG_CONTEXT

KID = "robot-md-gateway-fixture-G1G7i_aoRkI"

_GOOD_BODY = f"""---
rcan_version: "3.2"
rrn: "RRN-000000000999"
signing_kid: "{KID}"
---

# Test Robot

A fixture manifest for gateway provenance tests.
"""

_TAMPERED_BODY = _GOOD_BODY.replace("# Test Robot", "# Tampered Robot")


def _footer(priv: Ed25519PrivateKey, body: str) -> str:
    sig = priv.sign(MANIFEST_SIG_CONTEXT + body.encode("utf-8"))
    return f"<!-- ROBOT-MD-SIG v=2 kid={KID} sig={base64.b64encode(sig).decode()} -->\n"


@lru_cache(maxsize=1)
def signed_manifest_dir() -> Path:
    """Return a directory of freshly signed fixtures (one per test process)."""
    out = Path(tempfile.mkdtemp(prefix="opencastor-cert-manifests-"))
    atexit.register(shutil.rmtree, out, ignore_errors=True)

    priv = Ed25519PrivateKey.generate()
    # The footer sits after the body's trailing newline: the gateway's pre-image
    # stops before that newline, so sign the body without it.
    good = _GOOD_BODY.rstrip("\n")
    footer = _footer(priv, good)
    (out / "signed-good.md").write_text(good + "\n" + footer)
    # Same footer, different body: what an edit after signing looks like.
    (out / "signed-tampered.md").write_text(_TAMPERED_BODY.rstrip("\n") + "\n" + footer)
    (out / "signing-key.kid").write_text(KID + "\n")
    (out / "signing-key.pub").write_bytes(
        priv.public_key().public_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PublicFormat.SubjectPublicKeyInfo,
        )
    )
    return out
