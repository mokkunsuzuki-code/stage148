# MIT License © 2025 Motohiro Suzuki
from __future__ import annotations

import hashlib
import hmac


def hkdf_extract(salt: bytes, ikm: bytes, hashmod=hashlib.sha256) -> bytes:
    if salt is None or len(salt) == 0:
        salt = b"\x00" * hashmod().digest_size
    return hmac.new(salt, ikm, hashmod).digest()


def hkdf_expand(prk: bytes, info: bytes, length: int, hashmod=hashlib.sha256) -> bytes:
    if length <= 0:
        raise ValueError("length must be > 0")
    n = (length + hashmod().digest_size - 1) // hashmod().digest_size
    if n > 255:
        raise ValueError("length too large for HKDF")
    okm = b""
    t = b""
    for i in range(1, n + 1):
        t = hmac.new(prk, t + (info or b"") + bytes([i]), hashmod).digest()
        okm += t
    return okm[:length]


def hkdf(ikm: bytes, salt: bytes, info: bytes, length: int = 32, hashmod=hashlib.sha256) -> bytes:
    prk = hkdf_extract(salt, ikm, hashmod)
    return hkdf_expand(prk, info, length, hashmod)
