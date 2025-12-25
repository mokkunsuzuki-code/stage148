# MIT License © 2025 Motohiro Suzuki
"""
Stage147-ready: KeyPool accepts a pluggable KeySource

Goal:
- Keep Stage146 compatibility (QKDKeyPool naming if used)
- Allow injecting any KeySource:
    - OS / PRNG / FILE / QKD_STUB etc.
- Provide a simple pool with "consume(nbytes)" interface.

This is intentionally minimal and safe.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from qsp_core.key_source import KeySource, create_qkd_source, QKDKeySourceType


@dataclass
class KeyPoolStats:
    acquired_bytes: int = 0
    consumed_bytes: int = 0
    refills: int = 0

    @property
    def available_bytes(self) -> int:
        return self.acquired_bytes - self.consumed_bytes


class KeyPool:
    """
    A simple in-memory key pool.

    - Fills from a KeySource.
    - consume(nbytes) returns exact bytes (or raises).
    """

    def __init__(
        self,
        source: KeySource,
        *,
        min_bytes: int = 4096,
        refill_bytes: int = 16384,
        max_bytes: int = 1_048_576,
    ) -> None:
        if min_bytes <= 0 or refill_bytes <= 0 or max_bytes <= 0:
            raise ValueError("min_bytes/refill_bytes/max_bytes must be positive")
        if min_bytes > max_bytes:
            raise ValueError("min_bytes must be <= max_bytes")
        if refill_bytes > max_bytes:
            raise ValueError("refill_bytes must be <= max_bytes")

        self._source = source
        self._min_bytes = int(min_bytes)
        self._refill_bytes = int(refill_bytes)
        self._max_bytes = int(max_bytes)

        self._buf = bytearray()
        self.stats = KeyPoolStats()

        # initial fill
        self._ensure_min()

    def available(self) -> int:
        return len(self._buf)

    def consume(self, nbytes: int) -> bytes:
        if not isinstance(nbytes, int):
            raise TypeError(f"nbytes must be int, got {type(nbytes).__name__}")
        if nbytes <= 0:
            raise ValueError("nbytes must be positive")

        if len(self._buf) < nbytes:
            # try refill to satisfy request
            self._refill_to(nbytes)

        if len(self._buf) < nbytes:
            raise RuntimeError(
                f"KeyPool underflow: need {nbytes}, have {len(self._buf)}"
            )

        out = bytes(self._buf[:nbytes])
        del self._buf[:nbytes]
        self.stats.consumed_bytes += nbytes
        return out

    def _ensure_min(self) -> None:
        if len(self._buf) >= self._min_bytes:
            return
        need = max(self._refill_bytes, self._min_bytes - len(self._buf))
        self._refill(need)

    def _refill_to(self, nbytes_needed: int) -> None:
        """
        Refill enough so that at least nbytes_needed is available.
        """
        if len(self._buf) >= nbytes_needed:
            return
        need = max(self._refill_bytes, nbytes_needed - len(self._buf))
        self._refill(need)

    def _refill(self, nbytes: int) -> None:
        if nbytes <= 0:
            return

        # clamp to max buffer size
        if len(self._buf) >= self._max_bytes:
            return

        can_take = min(nbytes, self._max_bytes - len(self._buf))
        if can_take <= 0:
            return

        chunk = self._source.next_key(can_take)
        if not isinstance(chunk, (bytes, bytearray)):
            raise TypeError("KeySource.next_key must return bytes-like")
        if len(chunk) != can_take:
            raise RuntimeError(
                f"KeySource returned unexpected length: expected {can_take}, got {len(chunk)}"
            )

        self._buf.extend(chunk)
        self.stats.acquired_bytes += can_take
        self.stats.refills += 1

    def top_up(self) -> None:
        """Manual refill to at least min_bytes."""
        self._ensure_min()


# ---- Backward compatibility layer (Stage146 naming) ----
class QKDKeyPool(KeyPool):
    """
    Backward compatible wrapper.

    If your Stage146 uses QKDKeyPool(create_qkd_source(...)), it still works.
    """

    def __init__(
        self,
        source: Optional[KeySource] = None,
        *,
        src_type: QKDKeySourceType | str = QKDKeySourceType.OS,
        file_path: Optional[str] = None,
        min_bytes: int = 4096,
        refill_bytes: int = 16384,
        max_bytes: int = 1_048_576,
    ) -> None:
        if source is None:
            source = create_qkd_source(src_type, file_path=file_path)
        super().__init__(
            source,
            min_bytes=min_bytes,
            refill_bytes=refill_bytes,
            max_bytes=max_bytes,
        )
