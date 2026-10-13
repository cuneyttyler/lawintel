"""At-rest encryption for AI provider API keys (product.md §10 — "encryption
at rest... baseline requirement, not later hardening," written for UYAP/matter
data but applies equally to a credential like this). Uses Fernet (symmetric,
authenticated) keyed from Django's own SECRET_KEY via a KDF, so no separate
secret needs provisioning/rotating outside of SECRET_KEY itself — acceptable
for a single admin-managed credential; a dedicated KMS/secret manager would
be the real answer at production scale, not in scope here.
"""

import base64
import functools

from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
from django.conf import settings

# Fixed salt is acceptable here: the "secret" being protected is
# SECRET_KEY itself (already unique per deployment), not a low-entropy
# user password where salting defends against rainbow tables across many
# users — there's exactly one key being derived, deployment-wide.
_SALT = b'hukuk-asistani-ai-provider-key-v1'


@functools.lru_cache(maxsize=1)
def _fernet() -> Fernet:
    kdf = PBKDF2HMAC(algorithm=hashes.SHA256(), length=32, salt=_SALT, iterations=480_000)
    key = base64.urlsafe_b64encode(kdf.derive(settings.SECRET_KEY.encode('utf-8')))
    return Fernet(key)


def encrypt(plaintext: str) -> str:
    return _fernet().encrypt(plaintext.encode('utf-8')).decode('ascii')


def decrypt(ciphertext: str) -> str:
    try:
        return _fernet().decrypt(ciphertext.encode('ascii')).decode('utf-8')
    except InvalidToken:
        # SECRET_KEY changed since this was encrypted, or the value is
        # corrupt — surface as a clear config error, not a silent wrong key.
        raise ValueError('AI sağlayıcı API anahtarı çözülemedi — SECRET_KEY değişmiş olabilir.')
