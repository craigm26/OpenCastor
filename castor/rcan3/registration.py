"""castor.rcan3.registration — mint an RRN at robotregistryfoundation.org.

rcan 3.8 changed ``rcan.registry.RegistryClient.register()``: rcan.dev stopped
issuing RRNs on 2026-11-28 (rcan-spec #252), so registration now goes to RRF as
an RCAN 3.0 body signed with the robot's own ML-DSA-65 + Ed25519 keys. There is
no API key. The old keyword form (``version=``, ``device_id=``, ``metadata=``)
raises ``TypeError``.

This is the one place OpenCastor calls it, so ``castor wizard`` and
``castor register`` sign with the same identity ``castor rrf register`` uses.
"""

from __future__ import annotations

import asyncio
import os
from pathlib import Path
from typing import Any

from castor.rcan3.identity import load_or_generate_identity


def default_keydir() -> Path:
    """The robot's identity directory: ``$CASTOR_KEYDIR`` or ``~/.castor/keys``."""
    return Path(os.getenv("CASTOR_KEYDIR") or (Path.home() / ".castor" / "keys"))


def register_with_rrf(
    *,
    name: str,
    manufacturer: str,
    model: str,
    firmware_version: str,
    keydir: Path | None = None,
) -> dict[str, Any]:
    """Register this robot at RRF and return RRF's answer (``rrn`` and friends).

    Loads the robot's hybrid identity from ``keydir`` (generating one on first
    use) and signs the registration body with it. Raises whatever the rcan
    client raises (``RCANRegistryError`` on a refusal).
    """
    from rcan.registry import RegistryClient

    ident = load_or_generate_identity(keydir=keydir or default_keydir())

    async def _go() -> dict[str, Any]:
        async with RegistryClient() as client:
            return await client.register(
                name=name,
                manufacturer=manufacturer,
                model=model,
                firmware_version=firmware_version,
                keypair=ident.keypair,
                ed25519_secret=ident.ed25519_secret,
                ed25519_public=ident.ed25519_public,
            )

    return asyncio.run(_go())
