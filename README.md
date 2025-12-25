📘 Stage148 README

MIT License © 2025 Motohiro Suzuki

Overview

Stage148 introduces E91-based Quantum Key Distribution as a pluggable KeySource
within the QSP (Quantum-Safe Protocol) framework.

QKD is treated as one of many interchangeable key sources, not as a special or exclusive mechanism.

Requirements
python >= 3.10
pip install qiskit qiskit-aer


確認：

python3 -c "from qiskit_aer import AerSimulator; print('Aer OK')"

How to Run (Standalone Demo)
python3 run_e91_demo.py


Example output:

CHSH S        : 2.81
QBER          : 0.15
raw_key_bits  : 4096
trust_level   : 0.98

Usage as KeySource
from qsp_core.key_source import create_key_source

ks = create_key_source("e91")
key = ks.next_key(32)
meta = ks.last_meta()

Environment Knobs
export QSP_E91_SHOTS_KEY=4096
export QSP_E91_SHOTS_CHSH=4096

Why This Matters

QKD is not assumed to be perfect

Key quality is explicitly observable

Hybrid designs (Stage149) become straightforward