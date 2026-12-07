"""Compatibility checks for the cryptography update with synthetic data only."""
from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.exceptions import InvalidSignature
import pytest


def test_fernet_roundtrip_and_wrong_key():
    engine = Fernet(Fernet.generate_key())
    token = engine.encrypt(b"synthetic credential")
    assert engine.decrypt(token) == b"synthetic credential"
    with pytest.raises(InvalidToken):
        Fernet(Fernet.generate_key()).decrypt(token)


def test_dataset_signature_verification():
    key = Ed25519PrivateKey.generate()
    message = b"synthetic dataset manifest"
    signature = key.sign(message)
    key.public_key().verify(signature, message)
    with pytest.raises(InvalidSignature):
        key.public_key().verify(signature, message + b"changed")
