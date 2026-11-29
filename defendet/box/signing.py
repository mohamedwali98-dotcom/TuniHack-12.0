"""Ed25519 signatures over BoxManifests (SPEC §7.6).

The key lives at secrets/defendet_signing_key (git-ignored) and is made on first run. The signature
covers every manifest field except `signature`, as canonical JSON.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

from defendet.core.models import BoxManifest

KEY_PATH = Path("secrets/defendet_signing_key")


def load_or_create_key(path: Path = KEY_PATH) -> Ed25519PrivateKey:
    if path.exists():
        key = serialization.load_pem_private_key(path.read_bytes(), password=None)
        if not isinstance(key, Ed25519PrivateKey):
            raise ValueError(f"{path} is not an Ed25519 key")
        return key
    key = Ed25519PrivateKey.generate()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                       serialization.NoEncryption()))
    os.chmod(path, 0o600)
    return key


def _signed_bytes(m: BoxManifest) -> bytes:
    return json.dumps(m.model_dump(mode="json", exclude={"signature"}), sort_keys=True,
                      separators=(",", ":")).encode()


def sign_manifest(m: BoxManifest, key: Ed25519PrivateKey) -> BoxManifest:
    return m.model_copy(update={"signature": key.sign(_signed_bytes(m)).hex()})


def verify_manifest(m: BoxManifest, public_key: Ed25519PublicKey) -> bool:
    if not m.signature:
        return False
    try:
        public_key.verify(bytes.fromhex(m.signature), _signed_bytes(m))
        return True
    except (InvalidSignature, ValueError):
        return False
