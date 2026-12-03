"""Edit and sign ROBOT.md — the operator's pen for the document of record.

WHAT THIS EXISTS TO REPLACE. Adding `sensor.battery` to the bench rover — the
first skill through the gap rail — took a hand-written Python snippet that
stripped the signature footer, spliced a YAML list entry, re-signed with the
right key, and knew that the signature covers the body WITHOUT the newline
before the footer. That is a working process for exactly one person. "Adding
capabilities and manifest updates should be easy" (the operator, verbatim) —
easy for the OPERATOR, while staying impossible for everyone else:

  * The manifest key never leaves the robot, and signing REUSES it — the same
    reuse-don't-refuse contract `castor pair` learned after a rotation
    destroyed a live key.
  * The gateway still only trusts what verifies, and a fresh capability still
    starts outside the gateway's tool allowlist — declaring is not permitting.
  * The phone still cannot do any of this. Easy means one command at the
    robot's own shell, not a new remote surface.

EDITS ARE TEXT-SURGICAL, NOT YAML ROUND-TRIPS. Loading the frontmatter into a
YAML parser and dumping it back would reformat the whole document — and a
ROBOT.md's comments are load-bearing safety prose (the rover's explains why
its wheels must stay off the ground). A capability is added by splicing one
line into the existing list, leaving every other byte alone.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

#: The gateway's footer shapes, verbatim (robot-md-gateway manifest_provenance):
#:   v3 (pqc-hybrid-v1): `<!-- ROBOT-MD-SIG v=3 kid=.. pq_kid=<8 hex> sig=pqc-hybrid-v1.<ed>.<ml> -->`
#:   v2 (Ed25519 only, robot-md-gateway 0.5.0a13+): `<!-- ROBOT-MD-SIG v=2 kid=.. sig=.. -->`
#: Both sign the same bytes: MANIFEST_SIG_CONTEXT + text[:match.start()], the
#: body WITHOUT the newline that precedes the comment (one byte of framing; see
#: castor.up's bench note). The context prefix keeps an INVOKE envelope
#: signature (canonical JSON) from the same key from passing as a manifest
#: signature. The unversioned footer is still matched, so re-signing replaces
#: it, but the gateway refuses it. A hybrid key writes v3; a classical PEM key
#: still writes v2, which verifies as "classical signature only".
MANIFEST_SIG_CONTEXT = b"robot-md/manifest-signature/v2\n"
MANIFEST_SIG_VERSION_HYBRID = "3"
MANIFEST_SIG_VERSION_CLASSICAL = "2"
SIG_RE = re.compile(
    r"\n<!--\s*ROBOT-MD-SIG\s+(?:v=(?P<v>\d+)\s+)?kid=(?P<kid>\S+)"
    r"(?:\s+pq_kid=(?P<pq_kid>[0-9a-f]{8}))?"
    r"\s+sig=(?P<sig>[A-Za-z0-9+/=._-]+)\s*-->\s*\Z"
)


def signed_text(body: str, signer, kid: str) -> str:
    """``body`` with a signature footer. ``signer`` is a
    :class:`castor.crypto.hybrid.HybridSigner` (v3 footer when it has an
    ML-DSA-65 half, v2 when it is classical) or a bare Ed25519 private key
    (v2). The trailing newlines are dropped first, because the gateway
    verifies the body without the newline before the footer."""
    from castor.crypto.hybrid import HybridSigner

    if not isinstance(signer, HybridSigner):
        signer = HybridSigner(ed25519=signer)
    canonical = body.rstrip("\n")
    sig = signer.sign(MANIFEST_SIG_CONTEXT + canonical.encode("utf-8"))
    if signer.hybrid:
        return (
            f"{canonical}\n<!-- ROBOT-MD-SIG v={MANIFEST_SIG_VERSION_HYBRID} kid={kid} "
            f"pq_kid={signer.pq_kid} sig={sig} -->\n"
        )
    return f"{canonical}\n<!-- ROBOT-MD-SIG v={MANIFEST_SIG_VERSION_CLASSICAL} kid={kid} sig={sig} -->\n"



_CAP_LINE = re.compile(r"^(?P<indent>\s*)-\s*(?P<name>[A-Za-z0-9._-]+)\s*$")


@dataclass(frozen=True)
class Manifest:
    """One parsed-enough view of a ROBOT.md: its body, and where things are."""

    body: str
    kid: str | None

    @classmethod
    def load(cls, path: Path) -> Manifest:
        text = path.read_text()
        m = SIG_RE.search(text)
        if m is None:
            return cls(body=text.rstrip("\n"), kid=None)
        return cls(body=text[: m.start()], kid=m.group("kid"))


def capabilities(path: Path) -> list[str]:
    """The declared capability names, in declaration order."""
    return [name for name, _ in _capability_lines(Manifest.load(path).body)]


def _capability_lines(body: str) -> list[tuple[str, int]]:
    """(name, line_index) for each entry of the top-level capabilities list."""
    lines = body.split("\n")
    out: list[tuple[str, int]] = []
    in_caps = False
    for i, line in enumerate(lines):
        if line.rstrip() == "capabilities:":
            in_caps = True
            continue
        if in_caps:
            if line.strip().startswith("#"):
                continue
            m = _CAP_LINE.match(line)
            if m:
                out.append((m.group("name"), i))
            elif line.strip():  # a new top-level key ends the list
                break
    return out


def add_capability(
    path: Path, name: str, *, key_file: Path, kid: str | None = None, comment: str | None = None
) -> bool:
    """Declare one capability and re-sign. False if already declared.

    The new entry is spliced directly after the LAST existing entry, at the
    same indentation, so the document keeps its own shape. An optional comment
    rides above it — a capability with no stated reason is how manifests decay
    into lists nobody can audit.
    """
    manifest = Manifest.load(path)
    entries = _capability_lines(manifest.body)
    if not entries:
        raise ValueError(f"{path} has no top-level `capabilities:` list to add to")
    if any(existing == name for existing, _ in entries):
        return False

    lines = manifest.body.split("\n")
    last_name, last_idx = entries[-1]
    indent = _CAP_LINE.match(lines[last_idx]).group("indent")  # type: ignore[union-attr]
    insert: list[str] = []
    if comment:
        insert += [f"{indent}# {line}" for line in comment.splitlines()]
    insert.append(f"{indent}- {name}")
    lines[last_idx + 1 : last_idx + 1] = insert

    _write_signed(path, "\n".join(lines), key_file=key_file, kid=kid or manifest.kid)
    return True


def remove_capability(path: Path, name: str, *, key_file: Path, kid: str | None = None) -> bool:
    """Withdraw one declaration and re-sign. False if it was not declared.

    Removes the entry line only — a comment above it stays, because prose
    explaining why something WAS declared is history worth keeping in a
    document whose whole job is being auditable.
    """
    manifest = Manifest.load(path)
    entries = _capability_lines(manifest.body)
    hits = [idx for entry, idx in entries if entry == name]
    if not hits:
        return False
    lines = manifest.body.split("\n")
    for idx in reversed(hits):
        del lines[idx]
    _write_signed(path, "\n".join(lines), key_file=key_file, kid=kid or manifest.kid)
    return True


def sign(path: Path, *, key_file: Path, kid: str) -> None:
    """Re-sign after ANY edit — the general 'I changed the manifest' tool.

    Hand edits stay first-class: an operator who rewrote a safety paragraph in
    an editor runs `castor manifest sign` and the document verifies again.
    """
    _write_signed(path, Manifest.load(path).body, key_file=key_file, kid=kid)


def verify(
    path: Path,
    *,
    pub_pem: bytes,
    ml_dsa_pub: bytes | None = None,
    require_pq: bool = False,
) -> tuple[bool, str]:
    """Check the footer the way the GATEWAY will, against the signer's keys.

    ``pub_pem`` is the Ed25519 verify key; ``ml_dsa_pub`` the raw ML-DSA-65
    key on record for the same kid, or None when there is none. A v3 footer
    needs both halves to verify. A v2 footer verifies as "classical signature
    only", unless the signer has an ML-DSA-65 key on record (refused: no
    downgrade) or ``require_pq`` is set.
    """
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

    from castor.crypto.hybrid import (
        CLASSICAL_ONLY,
        ED25519_ALG,
        PQC_HYBRID_ALG,
        verify_detached,
    )

    text = path.read_text()
    m = SIG_RE.search(text)
    if m is None:
        return False, "no ROBOT-MD-SIG footer"
    version = m.group("v")
    if version is None:
        return False, "legacy ROBOT-MD-SIG footer (no v=); re-sign with `castor manifest sign`"
    if version == MANIFEST_SIG_VERSION_HYBRID:
        if m.group("pq_kid") is None:
            return False, "v=3 footer carries no pq_kid"
        alg = PQC_HYBRID_ALG
    elif version == MANIFEST_SIG_VERSION_CLASSICAL:
        if m.group("pq_kid") is not None or m.group("sig").startswith(PQC_HYBRID_ALG):
            return False, "v=2 footer carries a hybrid signature"
        alg = ED25519_ALG
    else:
        return False, f"unknown ROBOT-MD-SIG footer version v={version}"
    try:
        pub = serialization.load_pem_public_key(pub_pem)
    except Exception as exc:  # noqa: BLE001
        return False, f"{type(exc).__name__}: {exc}"
    if not isinstance(pub, Ed25519PublicKey):
        return False, "public key is not Ed25519"
    checked = verify_detached(
        alg=alg,
        value=m.group("sig"),
        message=MANIFEST_SIG_CONTEXT + text[: m.start()].encode("utf-8"),
        ed25519_pub=pub,
        ml_dsa_pub=ml_dsa_pub,
        pq_kid=m.group("pq_kid"),
        require_pq=require_pq,
        legacy_b64_validate=False,
    )
    if not checked.ok:
        if checked.reason == "signature did not verify":
            return False, "signature did not verify against the body"
        return False, checked.reason
    if checked.profile == PQC_HYBRID_ALG:
        return True, (
            f"ok (kid {m.group('kid')}, pq_kid {m.group('pq_kid')}): signed with "
            "ML-DSA-65 (FIPS 204) and Ed25519; both verified"
        )
    return True, f"ok (kid {m.group('kid')}; {CLASSICAL_ONLY})"


def _write_signed(path: Path, body: str, *, key_file: Path, kid: str | None) -> None:
    from castor.crypto.hybrid import load_signer

    if kid is None:
        raise ValueError("no kid: the manifest was never signed and none was given")
    signer = load_signer(key_file)
    # Atomic-ish: a crash mid-write must not leave a half manifest where a
    # gateway restart would read it.
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(signed_text(body, signer, kid))
    tmp.replace(path)
