📄 Stage148 SPEC

MIT License © 2025 Motohiro Suzuki

Title

Stage148｜QKD（E91）KeySource の統合（Qiskit）

Purpose

QKD（量子鍵配送）を「理論」や「思想」ではなく、
実際に差し替え可能な鍵供給ソース（KeySource）として統合することを目的とする。

Stage147 で確立した「鍵供給の可換化」を前提に、
QKD（E91）を 複数鍵源の1つとして正しく位置づける。

Scope（対象範囲）
含まれるもの

Qiskit + Aer による E91 プロトコルの量子シミュレーション

以下の量子指標を伴う KeySource 実装

raw key

QBER

CHSH 相関値

KeySource / KeySourceType への完全統合

KeyPool に投入可能なメタ情報設計

含まれないもの（意図的）

誤り訂正（EC）

プライバシー増幅（PA）

実量子通信（光ファイバ等）

※ これらは Stage149 以降で扱う。

Design Principles（重要な設計思想）

❌ QKD を唯一の鍵にしない

✅ 複数の鍵供給源の一つとして扱う

❌ 「量子＝絶対安全」という前提を置かない

✅ 品質指標（QBER / CHSH）をメタ情報として明示

Architecture Overview
KeySource
 ├─ OS / PRNG / FILE
 ├─ QKD_STUB
 └─ E91 (Stage148)
       ├─ raw_key
       ├─ QBER
       └─ CHSH S


E91 は KeySource 抽象に完全準拠し、
AES / HKDF / SessionCipher 側からは他の鍵源と区別されない。

Metrics
Metric	Description
raw_bits	生成された raw key のビット数
QBER	Quantum Bit Error Rate
CHSH S	Bell 不等式相関値
entropy_estimate_bits	推定エントロピー（粗）
trust_level	実験値（simulated / experimental）
Security Notes

CHSH > 2 を満たす場合、古典相関を超える量子相関が確認される

QBER は raw key 段階では高くなることが想定内

実運用セキュリティは Stage149 の HKDF 混合で担保する

Outcome / Value

QKD を 構造として組み込んだ証明

研究・教育・広報価値が高い

Stage149（QKD + PQC-KEM）への自然な接続点