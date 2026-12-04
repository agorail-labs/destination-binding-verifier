# SIMULATED — deterministic simulated keys and signing for this fixture.
# Test keys are derived deterministically from labelled seed strings;
# they protect nothing and must never be used elsewhere.
# Signing: ECDSA over NIST P-256 with SHA-256 and RFC 6979 deterministic
# nonces (cryptography >= 43, deterministic_signing=True), so rebuilds
# are byte-identical. Signature values are the DER encoding, hex-encoded.
# Canonical JSON: UTF-8, keys sorted, no insignificant whitespace.

from __future__ import annotations

import hashlib
import json

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec

SIM = ("SIMULATED — test fixture only. Simulated keys, simulated parties, "
       "simulated records. No live claim rests on this file.")

_CURVE_ORDER = int(
    "FFFFFFFF00000000FFFFFFFFFFFFFFFFBCE6FAADA7179E84F3B9CAC2FC632551", 16)


def canonical_json(obj) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False).encode("utf-8")


def keypair(seed_label: str):
    scalar = int.from_bytes(hashlib.sha256(seed_label.encode()).digest(),
                            "big") % (_CURVE_ORDER - 1) + 1
    return ec.derive_private_key(scalar, ec.SECP256R1())


def public_json(priv) -> dict:
    numbers = priv.public_key().public_numbers()
    return {"kty": "EC-SIM", "crv": "P-256",
            "x": format(numbers.x, "064x"), "y": format(numbers.y, "064x")}


def private_hex(priv) -> str:
    return format(priv.private_numbers().private_value, "064x")


def public_from_json(pub: dict):
    return ec.EllipticCurvePublicNumbers(
        int(pub["x"], 16), int(pub["y"], 16), ec.SECP256R1()).public_key()


def sign_payload(priv, payload: dict) -> str:
    sig = priv.sign(canonical_json(payload),
                    ec.ECDSA(hashes.SHA256(), deterministic_signing=True))
    return sig.hex()


def verify_payload(pub: dict, payload: dict, signature_hex: str) -> bool:
    try:
        public_from_json(pub).verify(
            bytes.fromhex(signature_hex), canonical_json(payload),
            ec.ECDSA(hashes.SHA256()))
        return True
    except (InvalidSignature, ValueError):
        return False


def envelope(record_type: str, signer: str, payload: dict, priv) -> dict:
    return {"_simulation": SIM, "record_type": record_type,
            "signer": signer, "payload": payload,
            "signature": sign_payload(priv, payload)}
