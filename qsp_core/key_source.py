# MIT License © 2025 Motohiro Suzuki
"""
Stage147+148: Pluggable KeySource

- Stage147: OS / PRNG / FILE / QKD_STUB
- Stage148: E91 (Qiskit) KeySource with metrics (raw key, QBER, CHSH)

Compatibility:
- create_qkd_source / QKDKeySourceType preserved for older stages.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from pathlib import Path
import os
import secrets
import time
from typing import Optional, Protocol, Dict, Any


class KeySource(Protocol):
    def next_key(self, nbytes: int) -> bytes: ...
    def last_meta(self) -> Dict[str, Any]: ...


class KeySourceType(str, Enum):
    PRNG = "prng"
    OS = "os"
    FILE = "file"
    QKD_STUB = "qkd_stub"
    E91 = "e91"  # Stage148


QKDKeySourceType = KeySourceType


@dataclass(frozen=True)
class KeySourceConfig:
    type: KeySourceType = KeySourceType.OS
    file_path: Optional[str] = None
    seed: Optional[int] = None


def _validate_nbytes(nbytes: int) -> None:
    if not isinstance(nbytes, int):
        raise TypeError(f"nbytes must be int, got {type(nbytes).__name__}")
    if nbytes <= 0:
        raise ValueError(f"nbytes must be positive, got {nbytes}")
    if nbytes > 1024 * 1024:
        raise ValueError(f"nbytes too large: {nbytes}")


class _BaseMeta:
    def __init__(self, *, source_type: str) -> None:
        self._meta: Dict[str, Any] = {
            "source_type": source_type,
            "timestamp": time.time(),
            "entropy_estimate_bits": None,
            "trust_level": None,   # experimental value by design
        }

    def _set(self, k: str, v: Any) -> None:
        self._meta[k] = v

    def last_meta(self) -> Dict[str, Any]:
        # return a copy for safety
        return dict(self._meta)


class PRNGKeySource(_BaseMeta):
    def __init__(self) -> None:
        super().__init__(source_type="prng")

    def next_key(self, nbytes: int) -> bytes:
        _validate_nbytes(nbytes)
        b = secrets.token_bytes(nbytes)
        self._set("timestamp", time.time())
        self._set("entropy_estimate_bits", nbytes * 8)
        self._set("trust_level", "dev/prng")
        return b


class OSEntropyKeySource(_BaseMeta):
    def __init__(self) -> None:
        super().__init__(source_type="os")

    def next_key(self, nbytes: int) -> bytes:
        _validate_nbytes(nbytes)
        b = os.urandom(nbytes)
        self._set("timestamp", time.time())
        self._set("entropy_estimate_bits", nbytes * 8)
        self._set("trust_level", "os")
        return b


class FileKeySource(_BaseMeta):
    def __init__(self, file_path: str) -> None:
        super().__init__(source_type="file")
        if not isinstance(file_path, str) or not file_path.strip():
            raise TypeError("file_path must be non-empty str")
        self.path = Path(file_path).expanduser().resolve()
        if not self.path.exists():
            raise FileNotFoundError(f"Key file not found: {self.path}")
        if not self.path.is_file():
            raise ValueError(f"Key file is not a file: {self.path}")
        self._fp = self.path.open("rb")
        self._pos = 0

    def next_key(self, nbytes: int) -> bytes:
        _validate_nbytes(nbytes)
        data = self._fp.read(nbytes)
        self._pos += len(data)
        self._set("timestamp", time.time())
        self._set("entropy_estimate_bits", None)  # unknown unless annotated externally
        self._set("trust_level", "imported/file")
        if len(data) != nbytes:
            raise RuntimeError(
                f"Key file exhausted: needed {nbytes} bytes, got {len(data)} bytes "
                f"(path={self.path}, pos={self._pos})"
            )
        return data

    def close(self) -> None:
        try:
            self._fp.close()
        except Exception:
            pass


class QKDStubKeySource(_BaseMeta):
    def __init__(self) -> None:
        super().__init__(source_type="qkd_stub")

    def next_key(self, nbytes: int) -> bytes:
        _validate_nbytes(nbytes)
        b = os.urandom(nbytes)
        self._set("timestamp", time.time())
        self._set("entropy_estimate_bits", nbytes * 8)
        self._set("trust_level", "stub")
        return b


class E91KeySource(_BaseMeta):
    """
    Stage148: E91 QKD simulation source via Qiskit.

    Behavior:
    - Generates a batch of E91 raw key + metrics.
    - Serves bytes from an internal buffer.
    - Updates meta with QBER/CHSH for each generated batch.

    Env knobs are handled by the factory (create_key_source):
      QSP_E91_SHOTS_KEY / QSP_E91_SHOTS_CHSH
    """

    def __init__(self, *, shots_key: int, shots_chsh: int) -> None:
        super().__init__(source_type="e91")
        if shots_key <= 0 or shots_chsh <= 0:
            raise ValueError("shots_key/shots_chsh must be positive")
        self.shots_key = int(shots_key)
        self.shots_chsh = int(shots_chsh)
        self._buf = bytearray()

    def _refill(self, min_bytes: int) -> None:
        from qsp_core.e91_qiskit import e91_generate

        key_bytes, metrics = e91_generate(
            shots_key=self.shots_key,
            shots_chsh=self.shots_chsh,
        )
        self._buf.extend(key_bytes)

        # Meta update
        self._set("timestamp", time.time())
        self._set("entropy_estimate_bits", metrics.raw_bits)  # rough
        self._set("trust_level", "simulated/e91")
        self._set("qber", metrics.qber)
        self._set("chsh_s", metrics.chsh_s)
        self._set("raw_bits", metrics.raw_bits)

        # Ensure at least min_bytes available (rarely needed, but safe)
        if len(self._buf) < min_bytes:
            # In simulation, key size per batch depends on shots; regenerate once.
            key_bytes2, metrics2 = e91_generate(
                shots_key=self.shots_key,
                shots_chsh=self.shots_chsh,
            )
            self._buf.extend(key_bytes2)
            # keep the latest metrics
            self._set("qber", metrics2.qber)
            self._set("chsh_s", metrics2.chsh_s)
            self._set("raw_bits", metrics2.raw_bits)

    def next_key(self, nbytes: int) -> bytes:
        _validate_nbytes(nbytes)
        if len(self._buf) < nbytes:
            self._refill(nbytes)
        out = bytes(self._buf[:nbytes])
        del self._buf[:nbytes]
        return out


def create_key_source(
    src_type: KeySourceType | str,
    *,
    file_path: Optional[str] = None,
    seed: Optional[int] = None,
) -> KeySource:
    if isinstance(src_type, str):
        st = src_type.strip().lower()
        try:
            src_type = KeySourceType(st)
        except ValueError as e:
            raise ValueError(f"Unknown key source type: {src_type!r}") from e

    if src_type == KeySourceType.OS:
        return OSEntropyKeySource()

    if src_type == KeySourceType.PRNG:
        _ = seed
        return PRNGKeySource()

    if src_type == KeySourceType.FILE:
        if not file_path:
            raise ValueError("file_path is required for KeySourceType.FILE")
        return FileKeySource(file_path)

    if src_type == KeySourceType.QKD_STUB:
        return QKDStubKeySource()

    if src_type == KeySourceType.E91:
        # env knobs
        shots_key = int(os.getenv("QSP_E91_SHOTS_KEY", "2048"))
        shots_chsh = int(os.getenv("QSP_E91_SHOTS_CHSH", "2048"))
        return E91KeySource(shots_key=shots_key, shots_chsh=shots_chsh)

    raise ValueError(f"Unsupported key source type: {src_type}")


def create_qkd_source(
    src_type: QKDKeySourceType | str = QKDKeySourceType.OS,
    *,
    file_path: Optional[str] = None,
    seed: Optional[int] = None,
) -> KeySource:
    return create_key_source(src_type, file_path=file_path, seed=seed)
