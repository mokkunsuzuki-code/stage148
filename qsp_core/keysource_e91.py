# MIT License © 2025 Motohiro Suzuki
"""
Stage148: E91 QKD KeySource (Qiskit Aer)

Outputs:
- raw key bits (from Z/Z subset)
- QBER (from Z/Z subset)
- CHSH S value (from 4 setting pairs)

Design notes:
- QKD is treated as ONE key source, not the only one.
- This module is standalone: it can be integrated into Stage147 KeySource later.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from math import pi
from typing import Dict, Tuple, List, Optional
import secrets

from qiskit import QuantumCircuit
from qiskit_aer import AerSimulator


@dataclass(frozen=True)
class E91Report:
    raw_key_bits: str
    raw_key_bytes: bytes
    qber: float
    chsh_s: float
    shots_chsh: int
    shots_key: int
    settings: Dict[str, float]
    timestamp_utc: str

    # optional “meta” for Stage147 integration later
    source_type: str = "QKD_E91"
    entropy_estimate: float = 0.0
    trust_level: float = 0.0


def _iso_utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _pack_bits_to_bytes(bitstr: str) -> bytes:
    # pack "0101..." into bytes
    if not bitstr:
        return b""
    pad = (-len(bitstr)) % 8
    bitstr_padded = bitstr + ("0" * pad)
    out = bytearray()
    for i in range(0, len(bitstr_padded), 8):
        out.append(int(bitstr_padded[i : i + 8], 2))
    return bytes(out)


def _measure_in_basis(qc: QuantumCircuit, qubit: int, theta: float) -> None:
    """
    Measure along axis in X-Z plane:
      rotate by Ry(-theta) then measure Z.

    theta=0      -> Z basis
    theta=pi/2   -> X basis
    theta=pi/4   -> (Z+X)/sqrt(2)
    theta=-pi/4  -> (Z-X)/sqrt(2)
    """
    qc.ry(-theta, qubit)


def _make_bell_pair_circuit(theta_a: float, theta_b: float) -> QuantumCircuit:
    qc = QuantumCircuit(2, 2)
    # |Φ+> = (|00> + |11>)/sqrt(2)
    qc.h(0)
    qc.cx(0, 1)

    _measure_in_basis(qc, 0, theta_a)
    _measure_in_basis(qc, 1, theta_b)

    qc.measure(0, 0)  # Alice -> c0
    qc.measure(1, 1)  # Bob   -> c1
    return qc


def _run_counts(sim: AerSimulator, theta_a: float, theta_b: float, shots: int) -> Dict[str, int]:
    qc = _make_bell_pair_circuit(theta_a, theta_b)
    job = sim.run(qc, shots=shots)
    result = job.result()
    return result.get_counts(qc)


def _corr_from_counts(counts: Dict[str, int]) -> float:
    """
    Correlation E = <A*B> with A,B in {+1,-1}
    Map bit 0->+1, bit 1->-1
    counts keys are like 'b1b0' depending on qiskit ordering,
    but with measure(0->c0, 1->c1) and 2 classical bits,
    bitstring is typically 'c1c0' (BobAlice).
    We'll parse robustly.
    """
    total = sum(counts.values())
    if total <= 0:
        return 0.0

    def s(bit: str) -> int:
        return +1 if bit == "0" else -1

    acc = 0
    for key, n in counts.items():
        # key like "10" => c1c0 => Bob, Alice
        key = key.replace(" ", "")
        if len(key) != 2:
            continue
        b = key[0]
        a = key[1]
        acc += s(a) * s(b) * n
    return acc / total


def _qber_from_counts_zz(counts: Dict[str, int]) -> float:
    """
    For Z/Z subset, Bell state ideally yields perfectly correlated bits:
      00 or 11 are correct, 01 or 10 are errors.
    """
    total = sum(counts.values())
    if total <= 0:
        return 0.0
    # key is c1c0 (BobAlice)
    err = 0
    for key, n in counts.items():
        key = key.replace(" ", "")
        if len(key) != 2:
            continue
        b = key[0]
        a = key[1]
        if a != b:
            err += n
    return err / total


class E91KeySource:
    """
    Standalone E91 key source.

    Typical usage:
        src = E91KeySource()
        rep = src.generate(key_shots=4096, chsh_shots=8192)
        print(rep.chsh_s, rep.qber, len(rep.raw_key_bits))
    """

    def __init__(self, seed: Optional[int] = None) -> None:
        self.sim = AerSimulator()
        self.seed = seed

        # Standard CHSH-maximizing angles (X-Z plane)
        # a0=0, a1=pi/2, b0=pi/4, b1=-pi/4
        self.theta_a0 = 0.0
        self.theta_a1 = pi / 2
        self.theta_b0 = pi / 4
        self.theta_b1 = -pi / 4

    def generate(self, key_shots: int = 4096, chsh_shots: int = 8192) -> E91Report:
        if key_shots <= 0:
            raise ValueError("key_shots must be > 0")
        if chsh_shots <= 0:
            raise ValueError("chsh_shots must be > 0")

        # --- KEY (Z/Z only) ---
        counts_zz = _run_counts(self.sim, self.theta_a0, self.theta_b0, shots=key_shots)
        qber = _qber_from_counts_zz(counts_zz)

        # Build raw key from the Z/Z outcomes:
        # Use Alice's bit (c0) as raw key bit; keep all shots.
        # QKD in reality discards some; here we keep all for a clean base.
        # Parse counts: key is "c1c0" => BobAlice
        bits: List[str] = []
        for key, n in counts_zz.items():
            key = key.replace(" ", "")
            if len(key) != 2:
                continue
            alice_bit = key[1]
            bits.extend([alice_bit] * n)

        # Optional: shuffle deterministically if seed provided, else cryptographically.
        if self.seed is None:
            secrets.SystemRandom().shuffle(bits)
        else:
            # simple deterministic shuffle
            import random
            r = random.Random(self.seed)
            r.shuffle(bits)

        raw_key_bits = "".join(bits)
        raw_key_bytes = _pack_bits_to_bytes(raw_key_bits)

        # --- CHSH ---
        counts_a0b0 = _run_counts(self.sim, self.theta_a0, self.theta_b0, shots=chsh_shots)
        counts_a0b1 = _run_counts(self.sim, self.theta_a0, self.theta_b1, shots=chsh_shots)
        counts_a1b0 = _run_counts(self.sim, self.theta_a1, self.theta_b0, shots=chsh_shots)
        counts_a1b1 = _run_counts(self.sim, self.theta_a1, self.theta_b1, shots=chsh_shots)

        e_a0b0 = _corr_from_counts(counts_a0b0)
        e_a0b1 = _corr_from_counts(counts_a0b1)
        e_a1b0 = _corr_from_counts(counts_a1b0)
        e_a1b1 = _corr_from_counts(counts_a1b1)

        s_val = e_a0b0 + e_a0b1 + e_a1b0 - e_a1b1

        # --- meta: entropy + trust (simple heuristic) ---
        # Entropy estimate: (1 - QBER) as a rough “quality” proxy (0..1).
        entropy_est = max(0.0, min(1.0, 1.0 - qber))

        # Trust: based on CHSH violation (2 is classical limit, 2*sqrt(2) is ideal)
        # Map |S| in [2, 2.828] -> [0, 1]
        s_abs = abs(s_val)
        trust = 0.0
        if s_abs > 2.0:
            trust = (min(s_abs, 2.0 * (2**0.5)) - 2.0) / ((2.0 * (2**0.5)) - 2.0)

        return E91Report(
            raw_key_bits=raw_key_bits,
            raw_key_bytes=raw_key_bytes,
            qber=float(qber),
            chsh_s=float(s_val),
            shots_chsh=int(chsh_shots),
            shots_key=int(key_shots),
            settings={
                "a0": self.theta_a0,
                "a1": self.theta_a1,
                "b0": self.theta_b0,
                "b1": self.theta_b1,
            },
            timestamp_utc=_iso_utc_now(),
            entropy_estimate=float(entropy_est),
            trust_level=float(trust),
        )
