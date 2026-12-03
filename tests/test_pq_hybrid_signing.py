"""pqc-hybrid-v1 (Ed25519 + ML-DSA-65) signing across the runtime.

Every slot keeps its signing input; only the value changes. Three things are
proved for each slot: a hybrid signature needs both halves; an Ed25519-only
(legacy) signature still verifies, labelled classical signature only; and an
Ed25519-only signature from a signer whose key on record has an ML-DSA-65 half
is refused (no downgrade). Keys are generated inside each test; nothing here
reads a real robot's key files.
"""

from __future__ import annotations

import base64
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from castor.crypto import hybrid as h

MSG = b"the same bytes for both halves"


def _hybrid() -> h.HybridSigner:
    return h.HybridSigner(ed25519=Ed25519PrivateKey.generate(), ml_dsa=h.MlDsaSigner.generate())


def _pem_key(path: Path) -> Ed25519PrivateKey:
    key = Ed25519PrivateKey.generate()
    path.write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    path.chmod(0o600)
    return key


def _strip_to_classical(signer: h.HybridSigner, message: bytes) -> str:
    """What an attacker can make from a hybrid record: the Ed25519 half alone."""
    halves = h.decode_hybrid(signer.sign(message))
    assert halves is not None
    return base64.b64encode(halves[0]).decode()


# ---------------------------------------------------------------------------
# the detached-signature core
# ---------------------------------------------------------------------------


def test_hybrid_round_trip_needs_both_halves():
    s = _hybrid()
    value = s.sign(MSG)
    assert value.startswith("pqc-hybrid-v1.")
    ok = h.verify_detached(
        alg=s.alg,
        value=value,
        message=MSG,
        ed25519_pub=s.ed25519.public_key(),
        ml_dsa_pub=s.ml_dsa_public,
        pq_kid=s.pq_kid,
    )
    assert ok.ok and ok.profile == "pqc-hybrid-v1"
    assert "both verified" in h.describe(ok)

    ed, ml = h.decode_hybrid(value)
    bad_ml = h.encode_hybrid(ed, bytes([ml[0] ^ 1]) + ml[1:])
    bad_ed = h.encode_hybrid(bytes([ed[0] ^ 1]) + ed[1:], ml)
    for broken, why in ((bad_ml, "ML-DSA-65 half"), (bad_ed, "Ed25519 half")):
        r = h.verify_detached(
            alg=s.alg,
            value=broken,
            message=MSG,
            ed25519_pub=s.ed25519.public_key(),
            ml_dsa_pub=s.ml_dsa_public,
        )
        assert not r.ok and why in r.reason


def test_hybrid_refused_without_an_ml_dsa_key_on_record_or_with_wrong_pq_kid():
    s = _hybrid()
    value = s.sign(MSG)
    no_record = h.verify_detached(
        alg=s.alg, value=value, message=MSG, ed25519_pub=s.ed25519.public_key(), ml_dsa_pub=None
    )
    assert not no_record.ok
    wrong_kid = h.verify_detached(
        alg=s.alg,
        value=value,
        message=MSG,
        ed25519_pub=s.ed25519.public_key(),
        ml_dsa_pub=s.ml_dsa_public,
        pq_kid="00000000",
    )
    assert not wrong_kid.ok and "pq_kid" in wrong_kid.reason


def test_legacy_classical_signature_verifies_labelled_classical_only():
    s = h.HybridSigner(ed25519=Ed25519PrivateKey.generate())
    r = h.verify_detached(
        alg="Ed25519",
        value=s.sign(MSG),
        message=MSG,
        ed25519_pub=s.ed25519.public_key(),
        ml_dsa_pub=None,
    )
    assert r.ok and r.classical_only and r.profile == "ed25519"
    assert "classical signature only" in h.describe(r)


def test_require_pq_refuses_a_legacy_signature():
    s = h.HybridSigner(ed25519=Ed25519PrivateKey.generate())
    r = h.verify_detached(
        alg=None,
        value=s.sign(MSG),
        message=MSG,
        ed25519_pub=s.ed25519.public_key(),
        ml_dsa_pub=None,
        require_pq=True,
    )
    assert not r.ok and "requires pqc-hybrid-v1" in r.reason


def test_DOWNGRADE_stripped_ml_dsa_half_is_refused():
    """The Ed25519 half of a hybrid signature is a valid Ed25519 signature on its
    own. With the signer's ML-DSA-65 key on record it must not verify."""
    s = _hybrid()
    stripped = _strip_to_classical(s, MSG)
    for alg in ("Ed25519", None):
        r = h.verify_detached(
            alg=alg,
            value=stripped,
            message=MSG,
            ed25519_pub=s.ed25519.public_key(),
            ml_dsa_pub=s.ml_dsa_public,
        )
        assert not r.ok and "no downgrade" in r.reason
    # Without the record it would have passed: that is exactly the attack.
    assert h.verify_detached(
        alg="Ed25519",
        value=stripped,
        message=MSG,
        ed25519_pub=s.ed25519.public_key(),
        ml_dsa_pub=None,
    ).ok


def test_unknown_alg_and_malformed_values_are_refused():
    s = _hybrid()
    pub = s.ed25519.public_key()
    assert not h.verify_detached(
        alg="RS256", value="x", message=MSG, ed25519_pub=pub, ml_dsa_pub=None
    ).ok
    for junk in ("pqc-hybrid-v1.a.b", "pqc-hybrid-v1..", "pqc-hybrid-v1", 42, None):
        assert not h.verify_detached(
            alg="pqc-hybrid-v1",
            value=junk,
            message=MSG,
            ed25519_pub=pub,
            ml_dsa_pub=s.ml_dsa_public,
        ).ok


# ---------------------------------------------------------------------------
# key files
# ---------------------------------------------------------------------------


def test_key_file_round_trip_and_never_overwrites(tmp_path):
    path = tmp_path / "k.json"
    s = h.generate_key_file(path)
    assert path.stat().st_mode & 0o777 == 0o600
    data = json.loads(path.read_text())
    assert data["alg"] == "pqc-hybrid-v1" and data["pq_kid"] == s.pq_kid
    assert len(base64.b64decode(data["ml_dsa"]["seed"])) == 32
    loaded = h.load_signer(path)
    assert loaded.pq_kid == s.pq_kid and loaded.ed25519_public == s.ed25519_public
    with pytest.raises(FileExistsError):
        h.generate_key_file(path)


def test_key_file_with_a_wrong_pq_kid_is_refused(tmp_path):
    path = tmp_path / "k.json"
    h.generate_key_file(path)
    data = json.loads(path.read_text())
    data["pq_kid"] = "deadbeef"
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="pq_kid"):
        h.load_signer(path)


def test_robot_md_expanded_ml_dsa_key_signs_through_dilithium(tmp_path):
    """robot-md's keystore holds the 4032-byte expanded key and no seed."""
    from dilithium_py.ml_dsa import ML_DSA_65

    pk, sk = ML_DSA_65.keygen()
    ed = Ed25519PrivateKey.generate()
    path = tmp_path / "RRN-test.signing.json"
    path.write_text(
        json.dumps(
            {
                "ed25519": {
                    "pub": base64.b64encode(ed.public_key().public_bytes_raw()).decode(),
                    "sec": base64.b64encode(ed.private_bytes_raw()).decode(),
                },
                "ml_dsa": {
                    "pub": base64.b64encode(pk).decode(),
                    "sec": base64.b64encode(sk).decode(),
                },
                "pq_kid": h.pq_kid_of(pk),
            }
        )
    )
    s = h.load_signer(path)
    assert s.hybrid
    r = h.verify_detached(
        alg=s.alg, value=s.sign(MSG), message=MSG, ed25519_pub=ed.public_key(), ml_dsa_pub=pk
    )
    assert r.ok and r.profile == "pqc-hybrid-v1"


def test_add_ml_dsa_to_pem_keeps_the_ed25519_key(tmp_path):
    pem = tmp_path / "manifest-ed25519-private.pem"
    old = _pem_key(pem)
    before = pem.read_bytes()
    out = tmp_path / "manifest-signing.json"
    s = h.add_ml_dsa_to_pem(pem, out)
    assert pem.read_bytes() == before, "the PEM is only read"
    assert s.ed25519_public == old.public_key().public_bytes_raw()
    assert h.load_signer(out).hybrid
    with pytest.raises(FileExistsError):
        h.add_ml_dsa_to_pem(pem, out)
    with pytest.raises(ValueError, match="already"):
        h.add_ml_dsa_to_pem(out, tmp_path / "again.json")


def test_pem_key_is_a_classical_signer(tmp_path):
    pem = tmp_path / "k.pem"
    _pem_key(pem)
    s = h.load_signer(pem)
    assert not s.hybrid and s.alg == "Ed25519" and s.pq_kid is None


def test_pick_key_file_reuses_what_exists(tmp_path):
    hyb, legacy = tmp_path / "a.json", tmp_path / "a.pem"
    assert h.pick_key_file(hyb, legacy, hybrid=True) == hyb
    assert h.pick_key_file(hyb, legacy, hybrid=False) == legacy
    _pem_key(legacy)
    assert h.pick_key_file(hyb, legacy, hybrid=True) == legacy, "reuse, never rotate"
    h.generate_key_file(hyb)
    assert h.pick_key_file(hyb, legacy, hybrid=False) == hyb


# ---------------------------------------------------------------------------
# envelopes and receipts (the gateway's recipe)
# ---------------------------------------------------------------------------


def _receipt(signer: h.HybridSigner) -> dict:
    return h.sign_envelope(signer, {"msg_id": "m1", "decision": "allow", "note": "é"}, "gw-k")


def test_envelope_hybrid_receipt_verifies_and_tamper_fails():
    s = _hybrid()
    env = _receipt(s)
    block = env["envelope_signature"]
    assert block["alg"] == "pqc-hybrid-v1" and block["pq_kid"] == s.pq_kid
    ok = h.verify_envelope_signature(env, ed25519_pub=s.public_pem(), ml_dsa_pub=s.ml_dsa_public)
    assert ok.ok and ok.profile == "pqc-hybrid-v1"
    env["decision"] = "deny"
    assert not h.verify_envelope_signature(
        env, ed25519_pub=s.public_pem(), ml_dsa_pub=s.ml_dsa_public
    ).ok


def test_envelope_downgrade_is_refused_and_legacy_is_labelled():
    s = _hybrid()
    body = {"msg_id": "m2", "decision": "allow"}
    stripped = dict(body)
    stripped["envelope_signature"] = {
        "kid": "gw-k",
        "alg": "Ed25519",
        "sig": _strip_to_classical(s, h.canonical_json(body)),
    }
    refused = h.verify_envelope_signature(
        stripped, ed25519_pub=s.public_pem(), ml_dsa_pub=s.ml_dsa_public
    )
    assert not refused.ok and "no downgrade" in refused.reason

    classical = h.HybridSigner(ed25519=Ed25519PrivateKey.generate())
    legacy = _receipt(classical)
    assert legacy["envelope_signature"]["alg"] == "Ed25519"
    r = h.verify_envelope_signature(legacy, ed25519_pub=classical.public_pem(), ml_dsa_pub=None)
    assert r.ok and r.classical_only
    assert not h.verify_envelope_signature(
        legacy, ed25519_pub=classical.public_pem(), ml_dsa_pub=None, require_pq=True
    ).ok


def test_envelope_interop_with_the_gateway_when_it_has_hybrid_signing(tmp_path):
    """Both directions against robot-md-gateway's own pq module (gateway PR #55).
    Skipped on a released gateway that predates it."""
    pytest.importorskip("robot_md_gateway.pq")
    from robot_md_gateway import pq
    from robot_md_gateway.cert.envelope import sign_envelope as gw_sign
    from robot_md_gateway.cert.envelope import verify_envelope

    s = _hybrid()

    class Resolver:
        def resolve_public_key_pem(self, kid):
            return s.public_pem()

        def resolve_pq_public_key(self, kid):
            return s.ml_dsa_public

    ours = _receipt(s)
    assert verify_envelope(ours, resolver=Resolver()).profile == "pqc-hybrid-v1"
    theirs = gw_sign(pq.load_signer_bytes(h.key_file_bytes(s)), {"msg_id": "x"}, "gw-k")
    assert h.verify_envelope_signature(
        theirs, ed25519_pub=s.public_pem(), ml_dsa_pub=s.ml_dsa_public
    ).ok


def test_sacpaint_receipt_verification():
    from castor.bench.sacpaint.gateway import InvokeResult

    s = _hybrid()

    def result(outcome):
        return InvokeResult(
            tool="arm.state",
            args={},
            msg_id="m",
            status=200,
            body={
                "outcome": outcome,
                "envelope_signature": (outcome or {}).get("envelope_signature"),
            },
            telemetry={},
            elapsed_s=0.0,
        )

    hybrid = result(_receipt(s))
    assert hybrid.verify_receipt(ed25519_pub=s.public_pem(), ml_dsa_pub=s.ml_dsa_public).ok

    body = {"msg_id": "m3"}
    stripped = dict(
        body,
        envelope_signature={
            "kid": "gw-k",
            "alg": "Ed25519",
            "sig": _strip_to_classical(s, h.canonical_json(body)),
        },
    )
    assert (
        not result(stripped)
        .verify_receipt(ed25519_pub=s.public_pem(), ml_dsa_pub=s.ml_dsa_public)
        .ok
    )
    assert not result(None).verify_receipt(ed25519_pub=s.public_pem(), ml_dsa_pub=None).ok


# ---------------------------------------------------------------------------
# ROBOT.md footer
# ---------------------------------------------------------------------------

BODY = "---\nrrn: RRN-000000000099\ncapabilities:\n  - arm.state\n---\n# test robot\n"


def test_manifest_hybrid_key_writes_v3_and_verifies(tmp_path):
    from castor import manifest

    key = tmp_path / "manifest-signing.json"
    s = h.generate_key_file(key)
    path = tmp_path / "ROBOT.md"
    path.write_text(BODY)
    manifest.sign(path, key_file=key, kid="robot-manifest")
    text = path.read_text()
    assert f"v=3 kid=robot-manifest pq_kid={s.pq_kid} sig=pqc-hybrid-v1." in text
    assert manifest.Manifest.load(path).kid == "robot-manifest"
    ok, why = manifest.verify(path, pub_pem=s.public_pem(), ml_dsa_pub=s.ml_dsa_public)
    assert ok and "both verified" in why
    # v3 needs the ML-DSA key on record.
    assert not manifest.verify(path, pub_pem=s.public_pem(), ml_dsa_pub=None)[0]
    # Edits keep the format, and a tampered body fails.
    assert manifest.add_capability(path, "sensor.battery", key_file=key)
    assert "v=3" in path.read_text()
    path.write_text(path.read_text().replace("test robot", "other robot"))
    ok, why = manifest.verify(path, pub_pem=s.public_pem(), ml_dsa_pub=s.ml_dsa_public)
    assert not ok


def test_manifest_DOWNGRADE_v3_relabelled_v2_is_refused(tmp_path):
    from castor import manifest

    s = _hybrid()
    path = tmp_path / "ROBOT.md"
    canonical = BODY.rstrip("\n")
    ed_only = _strip_to_classical(s, manifest.MANIFEST_SIG_CONTEXT + canonical.encode())
    path.write_text(f"{canonical}\n<!-- ROBOT-MD-SIG v=2 kid=k sig={ed_only} -->\n")
    ok, why = manifest.verify(path, pub_pem=s.public_pem(), ml_dsa_pub=s.ml_dsa_public)
    assert not ok and "no downgrade" in why
    # A v=2 footer carrying a hybrid value is refused outright.
    path.write_text(manifest.signed_text(BODY, s, "k").replace("v=3", "v=2"))
    assert not manifest.verify(path, pub_pem=s.public_pem(), ml_dsa_pub=s.ml_dsa_public)[0]


def test_manifest_legacy_pem_still_writes_v2_classical_only(tmp_path):
    from castor import manifest

    key = tmp_path / "manifest-ed25519-private.pem"
    priv = _pem_key(key)
    pub_pem = priv.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
    )
    path = tmp_path / "ROBOT.md"
    path.write_text(BODY)
    manifest.sign(path, key_file=key, kid="k")
    assert "v=2 kid=k sig=" in path.read_text()
    ok, why = manifest.verify(path, pub_pem=pub_pem)
    assert ok and "classical signature only" in why
    ok, why = manifest.verify(path, pub_pem=pub_pem, require_pq=True)
    assert not ok and "requires pqc-hybrid-v1" in why


def test_manifest_v3_footer_verifies_at_the_gateway(tmp_path):
    """The gateway's own manifest_provenance accepts what castor signs (gateway PR #55)."""
    pytest.importorskip("robot_md_gateway.pq")
    from robot_md_gateway.manifest_provenance import verify_manifest

    from castor import manifest

    s = _hybrid()
    path = tmp_path / "ROBOT.md"
    path.write_text(manifest.signed_text(BODY, s, "robot-manifest"))

    class Resolver:
        def resolve_public_key_pem(self, kid):
            return s.public_pem()

        def resolve_pq_public_key(self, kid):
            return s.ml_dsa_public

    result = verify_manifest(path, resolver=Resolver(), require_pq=True)
    assert result.accepted and result.profile == "pqc-hybrid-v1", result.reason


# ---------------------------------------------------------------------------
# pairing, castor up, the RRF stub
# ---------------------------------------------------------------------------


def test_pairing_generates_a_hybrid_identity_and_reuses_it(tmp_path):
    from castor import pairing

    key = tmp_path / "gateway-attestation.json"
    ident = pairing.generate_attestation_identity(key, hybrid=True)
    assert ident.pq_kid and ident.kid.startswith("gw-")
    assert h.load_signer(key).pq_kid == ident.pq_kid
    ml_pub = base64.b64decode(pairing.ml_dsa_pub_file(key).read_text())
    assert h.pq_kid_of(ml_pub) == ident.pq_kid
    again = pairing.generate_attestation_identity(key)
    assert again.kid == ident.kid and again.pq_kid == ident.pq_kid

    payload = pairing.build_pair_payload(
        gateway_url="http://x:8080",
        bearer="b",
        manifest_path="/m",
        rrn="RRN-000000000099",
        attest_kid=ident.kid,
        attest_pub="AAAA",
        attest_pq_kid=ident.pq_kid,
    )
    assert payload["attest_pq_kid"] == ident.pq_kid
    assert "attest_pq_sha256" not in payload, "only rides when the caller passes it"
    assert ident.pq_pub_sha256 == hashlib.sha256(ml_pub).hexdigest()
    assert again.pq_pub_sha256 == ident.pq_pub_sha256, "stable when the key is reused"


def test_pair_qr_pins_the_full_ml_dsa_key_hash(tmp_path):
    """attest_pq_kid is 32 bits: a source answering the app's key fetch could grind
    ~2^32 ML-DSA-65 keypairs to match it. The QR also carries the full SHA-256 of
    the raw public key (robot-md-gateway's pq_pub_sha256), so a ground key with a
    colliding pq_kid is still told apart."""
    from castor import pairing

    manifest = tmp_path / "ROBOT.md"
    manifest.write_text(BODY)
    key = tmp_path / "attn" / "gateway-attestation.json"
    key.parent.mkdir()
    s = h.generate_key_file(key)
    result = pairing.run_pair(
        manifest_path=manifest,
        gateway_url="http://192.168.1.50:8080",
        bearer="tok-actuate",
        rrn="RRN-000000000011",
        key_file=key,
        env_file=tmp_path / "gw.env",
        for_link=True,
    )
    payload = result.payload
    digest = payload["attest_pq_sha256"]
    assert digest == hashlib.sha256(s.ml_dsa_public).hexdigest()
    assert len(digest) == 64 and digest == digest.lower()
    assert payload["attest_pq_kid"] == s.pq_kid == digest[:8]
    # What the app does with a fetched key: accept it only on a full-hash match.
    ground = bytes(len(s.ml_dsa_public))  # stands in for a key whose pq_kid collides
    assert hashlib.sha256(ground).hexdigest() != digest
    # The link the camera resolves still fits the scan budget, and decodes back.
    link = pairing.pair_link(payload)
    assert len(link.encode()) <= pairing.PAIR_QR_BYTE_BUDGET
    assert pairing.decode_pair_link(link)["attest_pq_sha256"] == digest


def test_classical_pairing_carries_no_pq_fields(tmp_path):
    from castor import pairing

    manifest = tmp_path / "ROBOT.md"
    manifest.write_text(BODY)
    key = tmp_path / "gw.pem"
    _pem_key(key)
    result = pairing.run_pair(
        manifest_path=manifest,
        gateway_url="http://192.168.1.50:8080",
        bearer="tok",
        rrn="RRN-000000000011",
        key_file=key,
        env_file=tmp_path / "gw.env",
    )
    assert result.identity.pq_pub_sha256 is None
    assert "attest_pq_kid" not in result.payload and "attest_pq_sha256" not in result.payload


def test_pq_fields_still_leave_a_rich_surface_qr_scannable():
    """64 more hex characters come out of the capability surface's budget, never
    out of scannability: a fat surface is trimmed and the link stays in budget."""
    from castor import pairing

    fat = {
        "capabilities": ["arm.pick", "arm.place"],
        "software_stop": True,
        "contracts": {
            f"arm.step{i}": {"args": {f"arg{j}": {"kind": "float"} for j in range(20)}}
            for i in range(30)
        },
    }
    payload = pairing.build_pair_payload(
        gateway_url="http://192.168.1.50:8080",
        bearer="rmg_live_actuate_x",
        manifest_path="/home/pi/rover/ROBOT.md",
        rrn="RRN-000000000012",
        estop_url="http://192.168.1.50:8082/api/stop",
        attest_kid="gw-0123456789ab",
        attest_pub="MCowBQYDK2VwAyEA" + "A" * 44,
        attest_pq_kid="0123abcd",
        attest_pq_sha256="0123abcd" + "e" * 56,
        console_url="http://192.168.1.50:8082",
        console_token="rmg_view_y",
        capability_surface=fat,
        for_link=True,
    )
    assert payload["attest_pq_sha256"].startswith("0123abcd")
    assert payload["capability_surface"]["capabilities"] == ["arm.pick", "arm.place"]
    assert len(pairing.pair_link(payload).encode()) <= pairing.PAIR_QR_BYTE_BUDGET


def test_pairing_reuses_a_legacy_pem_identity_unchanged(tmp_path):
    from castor import pairing

    key = tmp_path / "gateway-attestation.pem"
    _pem_key(key)
    before = key.read_bytes()
    ident = pairing.generate_attestation_identity(key, hybrid=True)
    assert key.read_bytes() == before, "re-pairing never adds a half to a live key"
    assert ident.pq_kid is None
    fresh = pairing.generate_attestation_identity(tmp_path / "new.pem", hybrid=False)
    assert fresh.pq_kid is None and not h.load_signer(fresh.key_file).hybrid


def test_rrf_stub_serves_the_ml_dsa_key(tmp_path):
    from castor import up
    from castor.rrf_stub import ml_dsa_pub_path, pq_fields

    key = tmp_path / "keys" / up.MANIFEST_KEY_HYBRID
    s = h.generate_key_file(key)
    stub = tmp_path / "keys" / "rrf"
    up.publish_manifest_key(key, "robot-manifest", stub)
    assert (stub / "robot-manifest.pem").read_bytes() == s.public_pem()
    fields = pq_fields(stub, "robot-manifest")
    assert fields["pq_alg"] == "ML-DSA-65" and fields["pq_kid"] == s.pq_kid
    assert base64.b64decode(fields["pq_public_key_b64"]) == s.ml_dsa_public
    assert pq_fields(stub, "nobody") == {}
    ml_dsa_pub_path(stub, "robot-manifest").write_text("bm90IGEga2V5")
    with pytest.raises(ValueError):
        pq_fields(stub, "robot-manifest")


def test_up_signs_new_manifests_hybrid_and_keeps_existing_pems(tmp_path):
    from castor import manifest, up

    home = tmp_path / "robot"
    path = up.manifest_key_path(home, hybrid=True)
    assert path.name == up.MANIFEST_KEY_HYBRID
    text = up.sign_manifest(BODY, path, "robot-manifest")
    assert "v=3" in text and h.load_signer(path).hybrid
    (tmp_path / "ROBOT.md").write_text(text)
    s = h.load_signer(path)
    assert manifest.verify(
        tmp_path / "ROBOT.md", pub_pem=s.public_pem(), ml_dsa_pub=s.ml_dsa_public
    )[0]

    legacy_home = tmp_path / "old"
    (legacy_home / "keys").mkdir(parents=True)
    _pem_key(legacy_home / "keys" / up.MANIFEST_KEY_LEGACY)
    assert up.manifest_key_path(legacy_home, hybrid=True).name == up.MANIFEST_KEY_LEGACY
    assert "v=2" in up.sign_manifest(BODY, up.manifest_key_path(legacy_home), "k")


# ---------------------------------------------------------------------------
# console drive check, incident reports, CLI
# ---------------------------------------------------------------------------


def test_console_drive_signer_signs_hybrid_with_a_hybrid_key(tmp_path, monkeypatch):
    from castor.console import models

    key = tmp_path / "console-signing.json"
    s = h.generate_key_file(key)
    monkeypatch.setenv(models.SIGNING_KEY_ENV, str(key))
    monkeypatch.setenv(models.SIGNING_KID_ENV, "console-kid")
    kid, signer = models.drive_signer()
    assert kid == "console-kid" and signer.hybrid
    assert "pqc-hybrid-v1" in models.drive_signing_startup_line()
    env = h.sign_envelope(signer, {"msg_id": "c", "tool_name": "status.report"}, kid)
    assert h.verify_envelope_signature(
        env, ed25519_pub=s.public_pem(), ml_dsa_pub=s.ml_dsa_public, require_pq=True
    ).ok


def test_console_drive_signer_still_fails_closed_on_junk(tmp_path, monkeypatch):
    from castor.console import models

    junk = tmp_path / "junk.json"
    junk.write_text('{"ed25519": {"sec": "AAAA"}}')
    monkeypatch.setenv(models.SIGNING_KEY_ENV, str(junk))
    monkeypatch.setenv(models.SIGNING_KID_ENV, "console-kid")
    with pytest.raises(models.DriveSignerUnavailable) as exc:
        models.drive_signer()
    assert "AAAA" not in str(exc.value)


def test_incident_report_signed_hybrid_with_a_hybrid_attestation_key(tmp_path):
    from castor import platatlas_incident as pi

    key = tmp_path / "attestation-signing.json"
    s = h.generate_key_file(key)
    body = {"type": pi.ENVELOPE_TYPE, "summary": "test"}
    signed = pi.sign_incident_report(body, key, "gw-k")
    block = signed["envelope_signature"]
    assert block["alg"] == "pqc-hybrid-v1" and block["pq_kid"] == s.pq_kid
    pre = pi.canonical_json_string(signed, exclude="envelope_signature").encode()
    r = h.verify_detached(
        alg=block["alg"],
        value=block["sig"],
        message=pre,
        ed25519_pub=s.ed25519.public_key(),
        ml_dsa_pub=s.ml_dsa_public,
        pq_kid=block["pq_kid"],
    )
    assert r.ok
    legacy = tmp_path / "a.pem"
    _pem_key(legacy)
    assert pi.sign_incident_report(body, legacy, "gw-k")["envelope_signature"]["alg"] == "Ed25519"


def test_cli_keygen_add_pq_and_manifest_verify_require_pq(tmp_path, capsys):
    from castor import cli, manifest

    home = tmp_path / "robot"
    (home / "keys" / "rrf").mkdir(parents=True)
    pem = home / "keys" / "manifest-ed25519-private.pem"
    _pem_key(pem)
    path = home / "ROBOT.md"
    path.write_text(BODY)
    manifest.sign(path, key_file=pem, kid="robot-manifest")
    from castor import up

    up.publish_manifest_key(pem, "robot-manifest", home / "keys" / "rrf")

    def verify(require_pq: bool) -> int:
        return cli.cmd_manifest(
            SimpleNamespace(
                home=str(home),
                manifest=None,
                manifest_action="verify",
                pub_file=None,
                ml_dsa_pub_file=None,
                require_pq=require_pq,
                key_file=None,
                kid=None,
            )
        )

    assert verify(False) == 0
    assert verify(True) == 1

    out = home / "keys" / "manifest-signing.json"
    cli.cmd_keygen(SimpleNamespace(add_pq=str(pem), out=str(out), hybrid=False))
    assert h.load_signer(out).hybrid
    # Publishing the ML-DSA half makes the old v2 footer a downgrade: refused.
    up.publish_manifest_key(out, "robot-manifest", home / "keys" / "rrf")
    assert verify(False) == 1
    # Re-signing picks the hybrid key file and writes v3, which verifies strictly.
    cli.cmd_manifest(
        SimpleNamespace(
            home=str(home),
            manifest=None,
            manifest_action="sign",
            pub_file=None,
            key_file=None,
            kid=None,
        )
    )
    assert "v=3" in path.read_text()
    assert verify(True) == 0
    capsys.readouterr()
