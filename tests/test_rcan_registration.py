"""Tests for rcan.dev registration flow in wizard and CLI."""

from __future__ import annotations

import pathlib
from unittest.mock import AsyncMock, MagicMock, patch

# ---------------------------------------------------------------------------
# _print_manual_registration_url
# ---------------------------------------------------------------------------


def test_manual_url_printed(capsys):
    from castor.wizard import _print_manual_registration_url

    _print_manual_registration_url(
        {"metadata": {"manufacturer": "acme", "model": "arm"}},
        "My Robot",
        manufacturer="acme",
        model="arm",
    )
    out = capsys.readouterr().out
    assert "robotregistryfoundation.org" in out
    assert "acme" in out


def test_manual_url_empty_config(capsys):
    from castor.wizard import _print_manual_registration_url

    _print_manual_registration_url({}, "TestBot")
    out = capsys.readouterr().out
    assert "robotregistryfoundation.org" in out


# ---------------------------------------------------------------------------
# _offer_rcan_registration — user skips
# ---------------------------------------------------------------------------


def test_offer_registration_skip(monkeypatch, capsys):
    from castor.wizard import _offer_rcan_registration

    monkeypatch.setattr("builtins.input", lambda _: "n")
    result = _offer_rcan_registration({}, "TestBot", "test.rcan.yaml")
    assert result is None


def test_offer_registration_eof(monkeypatch):
    from castor.wizard import _offer_rcan_registration

    monkeypatch.setattr("builtins.input", lambda _: (_ for _ in ()).throw(EOFError()))
    result = _offer_rcan_registration({}, "TestBot", "test.rcan.yaml")
    assert result is None


# ---------------------------------------------------------------------------
# _programmatic_register — success
# ---------------------------------------------------------------------------


def test_programmatic_register_success(capsys):
    from castor.wizard import _programmatic_register

    mock_result = {"rrn": "RRN-000000000042", "uri": "rcan://registry.rcan.dev/acme/arm/v1/x"}

    with patch(
        "castor.rcan3.registration.register_with_rrf", return_value=mock_result
    ) as fake_register:
        rrn = _programmatic_register(
            manufacturer="acme",
            model="arm",
            version="v1",
            device_id="x",
            meta={},
            robot_name="TestBot",
        )

    assert rrn == "RRN-000000000042"
    fake_register.assert_called_once_with(
        name="TestBot", manufacturer="acme", model="arm", firmware_version="v1"
    )
    out = capsys.readouterr().out
    assert "RRN-000000000042" in out


def test_programmatic_register_network_error(capsys):
    from castor.wizard import _programmatic_register

    with patch(
        "castor.rcan3.registration.register_with_rrf",
        side_effect=Exception("Connection refused"),
    ):
        rrn = _programmatic_register(
            manufacturer="acme",
            model="arm",
            version="v1",
            device_id="x",
            meta={},
            robot_name="TestBot",
        )

    assert rrn is None
    out = capsys.readouterr().out
    assert "robotregistryfoundation.org" in out or "Error" in out


# ---------------------------------------------------------------------------
# RegistryClient — ensure register flow produces RRN
# ---------------------------------------------------------------------------


def test_register_with_rrf_signs_with_the_robot_identity(tmp_path):
    """castor's caller matches the released rcan RegistryClient.register().

    rcan 3.8 replaced the rcan.dev API-key form (version=, device_id=,
    metadata=) with a body signed by the robot's own keys and posted to RRF.
    This drives the real client with only the HTTP layer faked, so a drift in
    either signature fails here instead of in a user's wizard.
    """
    from rcan import verify_body

    from castor.rcan3.identity import load_or_generate_identity
    from castor.rcan3.registration import register_with_rrf

    result_data = {"rrn": "RRN-000000000099", "registered_at": "2026-12-03T00:00:00Z"}
    mock_resp = MagicMock()
    mock_resp.status_code = 201
    mock_resp.json.return_value = result_data
    mock_resp.raise_for_status = MagicMock()

    mock_http = AsyncMock()
    mock_http.request = AsyncMock(return_value=mock_resp)
    mock_http.is_closed = False

    with patch("httpx.AsyncClient", return_value=mock_http):
        result = register_with_rrf(
            name="unit-001",
            manufacturer="myco",
            model="mybot",
            firmware_version="v2",
            keydir=tmp_path / "keys",  # never the robot's real ~/.castor/keys
        )

    assert result["rrn"] == "RRN-000000000099"
    method, path = mock_http.request.call_args.args
    body = mock_http.request.call_args.kwargs["json"]
    assert (method, path) == ("POST", "/v2/robots/register")
    assert body["name"] == "unit-001"
    assert body["manufacturer"] == "myco"
    assert body["firmware_version"] == "v2"
    # Signed by the identity created in the test keydir, not the default one.
    ident = load_or_generate_identity(keydir=tmp_path / "keys")
    assert verify_body(body, ident.keypair.public_key_bytes)


# ---------------------------------------------------------------------------
# CLI — castor register (parse check)
# ---------------------------------------------------------------------------


def test_cli_register_subcommand_exists():
    import subprocess
    import sys

    result = subprocess.run(
        [sys.executable, "-m", "castor.cli", "register", "--help"],
        capture_output=True,
        text=True,
        cwd=str(pathlib.Path(__file__).parent.parent),
    )
    assert "rcan.dev" in result.stdout or "register" in result.stdout.lower()


def test_cli_compliance_subcommand_exists():
    import subprocess
    import sys

    result = subprocess.run(
        [sys.executable, "-m", "castor.cli", "compliance", "--help"],
        capture_output=True,
        text=True,
        cwd=str(pathlib.Path(__file__).parent.parent),
    )
    assert (
        "conformance" in result.stdout.lower()
        or "rcan" in result.stdout.lower()
        or result.returncode == 0
    )
