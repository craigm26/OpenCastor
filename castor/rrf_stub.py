"""Loopback RRF key resolver — serves the kid lookups a lone robot needs.

The gateway verifies its manifest's ROBOT-MD-SIG footer by resolving the kid
through OPENCASTOR_OPS_RRF_URL. On a fleet that is the Robot Registry; on a
single robot in a kitchen it is this: GET /v2/keys/<kid> answered from PEM
files in a directory. `castor up` installs it as a user unit and drops the
robot's own verify keys in.

A signer with a pqc-hybrid-v1 key also has ``<kid>.ml-dsa-65.pub`` (base64 of
the raw 1952-byte ML-DSA-65 public key) next to its PEM. The answer then
carries it the way RRF does (``pq_public_key_b64``, ``pq_alg: ML-DSA-65``,
``pq_kid``), which is what makes the gateway check both halves and refuse an
Ed25519-only signature from that kid. A malformed ML-DSA file answers 500
rather than a record without it: dropping the field would quietly turn the
no-downgrade rule off for that signer.

Env: RRF_KEY_DIR (directory of <kid>.pem), RRF_PORT (default 8090).
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import json
import os
import re
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

KEY_DIR = Path(os.environ.get("RRF_KEY_DIR", str(Path.home() / "robot" / "keys" / "rrf")))
PORT = int(os.environ.get("RRF_PORT", "8090"))

# Tight on purpose: the kid becomes a filename, and this regex is what stands
# between a URL path and a directory traversal.
KID_RE = re.compile(r"^/v2/keys/([A-Za-z0-9._-]+)$")


#: Size of a raw ML-DSA-65 public key (FIPS 204).
ML_DSA_65_PUB_BYTES = 1952


def ml_dsa_pub_path(key_dir: Path, kid: str) -> Path:
    return key_dir / f"{kid}.ml-dsa-65.pub"


def pq_fields(key_dir: Path, kid: str) -> dict:
    """The RRF ``/v2/keys`` ML-DSA-65 fields for ``kid``, or {} when it has none.

    Raises ValueError when the file is there but is not a base64 1952-byte key.
    """
    path = ml_dsa_pub_path(key_dir, kid)
    if not path.is_file():
        return {}
    text = path.read_text().strip()
    try:
        raw = base64.b64decode(text, validate=True)
    except (ValueError, binascii.Error):
        raise ValueError(f"{path} is not base64") from None
    if len(raw) != ML_DSA_65_PUB_BYTES:
        raise ValueError(f"{path} is not a 1952-byte ML-DSA-65 public key")
    return {
        "pq_public_key_b64": text,
        "pq_alg": "ML-DSA-65",
        "pq_kid": hashlib.sha256(raw).hexdigest()[:8],
    }


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):  # noqa: N802 - BaseHTTPRequestHandler's spelling
        m = KID_RE.match(self.path)
        pem = KEY_DIR / f"{m.group(1)}.pem" if m else None
        if pem is None or not pem.is_file():
            self.send_response(404)
            self.end_headers()
            return
        record = {"kid": m.group(1), "public_key_pem": pem.read_text()}
        try:
            record.update(pq_fields(KEY_DIR, m.group(1)))
        except ValueError:
            self.send_response(500)
            self.end_headers()
            return
        body = json.dumps(record).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):  # keep journald quiet
        pass


def main() -> None:
    HTTPServer(("127.0.0.1", PORT), Handler).serve_forever()


if __name__ == "__main__":
    main()
