"""NIST SP 800-90B-style health tests and min-entropy estimates for binary data.

Implemented (and only these; this is not a formal 90B validation):

* Repetition Count Test (90B section 4.4.1)
* Adaptive Proportion Test (90B section 4.4.2), window W = 1024 for binary
* Most Common Value estimate (90B section 6.3.1)
* Markov estimate (90B section 6.3.3)

All functions take numpy uint8 arrays of 0/1 values.
"""
from __future__ import annotations

import math

import numpy as np

ALPHA = 2.0 ** -20  # false-positive probability recommended by 90B
APT_WINDOW = 1024


def rct_cutoff(h: float, alpha: float = ALPHA) -> int:
    return 1 + math.ceil(-math.log2(alpha) / h)


def apt_cutoff(h: float, window: int = APT_WINDOW, alpha: float = ALPHA) -> int:
    """Smallest c with P[Binom(W-1... W, p) >= c] <= alpha, p = 2^-h (90B 4.4.2)."""
    p = 2.0 ** -h
    # survival function of Binomial(window, p) computed in log space
    logs = [math.lgamma(window + 1) - math.lgamma(k + 1) - math.lgamma(window - k + 1)
            + k * math.log(p) + (window - k) * math.log1p(-p) if 0 < p < 1 else (0.0 if k == window else -math.inf)
            for k in range(window + 1)]
    tail = 0.0
    for c in range(window, -1, -1):
        tail += math.exp(logs[c])
        if tail > alpha:
            return c + 1
    return 1


def longest_run(bits: np.ndarray) -> int:
    if bits.size == 0:
        return 0
    change = np.flatnonzero(np.diff(bits.astype(np.int8)) != 0)
    edges = np.concatenate(([-1], change, [bits.size - 1]))
    return int(np.diff(edges).max())


def rct(bits: np.ndarray, h: float) -> dict:
    c = rct_cutoff(h)
    lr = longest_run(bits)
    return {"cutoff": c, "longest_run": lr, "pass": lr < c}


def apt(bits: np.ndarray, h: float, window: int = APT_WINDOW) -> dict:
    c = apt_cutoff(h, window)
    n = (bits.size // window) * window
    if n == 0:
        return {"cutoff": c, "window": window, "max_count": 0, "windows": 0, "pass": True}
    w = bits[:n].reshape(-1, window)
    first = w[:, :1]
    counts = (w == first).sum(axis=1)
    m = int(counts.max())
    return {"cutoff": c, "window": window, "max_count": m, "windows": int(w.shape[0]), "pass": m < c}


def mcv_min_entropy(bits: np.ndarray) -> float:
    L = bits.size
    ones = int(bits.sum())
    p_hat = max(ones, L - ones) / L
    p_u = min(1.0, p_hat + 2.576 * math.sqrt(p_hat * (1 - p_hat) / (L - 1)))
    return -math.log2(p_u)


def markov_min_entropy(bits: np.ndarray) -> float:
    b = bits.astype(np.int8)
    L = b.size
    p1 = b.mean()
    p0 = 1 - p1
    a, n = b[:-1], b[1:]
    c00 = int(((a == 0) & (n == 0)).sum()); c01 = int(((a == 0) & (n == 1)).sum())
    c10 = int(((a == 1) & (n == 0)).sum()); c11 = int(((a == 1) & (n == 1)).sum())
    def r(x, y):
        return x / (x + y) if x + y else 0.0
    P00, P01, P10, P11 = r(c00, c01), r(c01, c00), r(c10, c11), r(c11, c10)
    def lg(x):
        return math.log2(x) if x > 0 else -math.inf
    cands = [
        lg(p0) + 127 * lg(P00),
        lg(p0) + 64 * lg(P01) + 63 * lg(P10),
        lg(p0) + lg(P01) + 126 * lg(P11),
        lg(p1) + lg(P10) + 126 * lg(P00),
        lg(p1) + 64 * lg(P10) + 63 * lg(P01),
        lg(p1) + 127 * lg(P11),
    ]
    return min(-max(cands) / 128, 1.0)


def analyze(arr: np.ndarray, min_qubit_entropy: float = 0.9) -> dict:
    """Per-qubit screening plus whole-stream estimates.

    ``arr`` has shape (shots, qubits). A qubit is accepted only if its own MCV
    min-entropy is >= ``min_qubit_entropy`` and it passes RCT and APT at that
    entropy level. The pooled stream (shot-major over accepted qubits) gets a
    conservative claim H = min(worst accepted-qubit MCV, pooled MCV, pooled Markov).
    """
    shots, nq = arr.shape
    per_q = []
    accepted = []
    for q in range(nq):
        col = arr[:, q]
        h = mcv_min_entropy(col)
        hq = max(h, 1e-6)
        r1, r2 = rct(col, hq), apt(col, hq)
        ok = h >= min_qubit_entropy and r1["pass"] and r2["pass"]
        per_q.append({"qubit": q, "ones_fraction": float(col.mean()), "mcv_h": h,
                      "rct_longest": r1["longest_run"], "apt_max": r2["max_count"], "accepted": ok})
        if ok:
            accepted.append(q)
    stream = arr[:, accepted].reshape(-1)
    h_q = min(p["mcv_h"] for p in per_q if p["accepted"])
    h_mcv = mcv_min_entropy(stream)
    h_markov = markov_min_entropy(stream)
    h = min(h_q, h_mcv, h_markov)
    return {
        "shots": shots,
        "qubits_measured": nq,
        "qubits_accepted": accepted,
        "qubits_rejected": [p["qubit"] for p in per_q if not p["accepted"]],
        "min_qubit_entropy_threshold": min_qubit_entropy,
        "per_qubit": per_q,
        "stream_bits": int(stream.size),
        "stream_ones_fraction": float(stream.mean()),
        "h_worst_accepted_qubit_mcv": h_q,
        "h_stream_mcv": h_mcv,
        "h_stream_markov": h_markov,
        "h_claimed": h,
        "stream_rct": rct(stream, h),
        "stream_apt": apt(stream, h),
    }, stream
