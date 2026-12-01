"""Turn a raw IBM harvest into a signed, Merkle-committed batch of future pulses."""
from __future__ import annotations

import base64
import json
import math
import os
from pathlib import Path

import numpy as np
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from . import health
from .core import (BATCH_TYPE, canonical, iso, key_id, leaf_hash, merkle_levels, sha3_256, sign_record)
from .keys import REPO, pool_key, public_key, signing_key

DOCS = REPO / "docs"
POOL_DIR = REPO / "pool"
SECURITY_MARGIN_BITS = 64
OUTPUT_BITS = 512


def raw_bits_per_pulse(h: float) -> int:
    """Raw bits needed so that n*h >= 512 + 64 (90B full-entropy rule), rounded up to bytes."""
    n = math.ceil((OUTPUT_BITS + SECURITY_MARGIN_BITS) / h)
    return int(math.ceil(n / 8) * 8)


def encrypt_pool(obj: dict, key: bytes, aad: bytes) -> bytes:
    nonce = os.urandom(12)
    return nonce + AESGCM(key).encrypt(nonce, canonical(obj), aad)


def decrypt_pool(blob: bytes, key: bytes, aad: bytes) -> dict:
    return json.loads(AESGCM(key).decrypt(blob[:12], blob[12:], aad))


def f4(x: float) -> str:
    return f"{x:.6f}"


def build_batch(raw_npy: Path, meta_json: Path, batch_id: str, first_index: int, first_time: int,
                period: int, created: int, out_docs: Path = DOCS, out_pool: Path = POOL_DIR) -> dict:
    arr = np.load(raw_npy)
    meta = json.loads(meta_json.read_text())
    report, stream = health.analyze(arr)
    h = report["h_claimed"]
    n = raw_bits_per_pulse(h)
    rct_c = health.rct_cutoff(h)
    apt_c = health.apt_cutoff(h)

    # Online-style APT over the pooled stream: drop slices overlapping an alarming window.
    W = health.APT_WINDOW
    nw = stream.size // W
    win = stream[: nw * W].reshape(-1, W)
    bad_windows = set(np.flatnonzero((win == win[:, :1]).sum(axis=1) >= apt_c).tolist())

    raws, offsets, dropped_rct, dropped_apt = [], [], 0, 0
    for k in range(stream.size // n):
        a, b = k * n, (k + 1) * n
        sl = stream[a:b]
        if health.longest_run(sl) >= rct_c:
            dropped_rct += 1
            continue
        if any(w in bad_windows for w in range(a // W, (b - 1) // W + 1)):
            dropped_apt += 1
            continue
        raws.append(np.packbits(sl).tobytes())
        offsets.append(a)
    leaves = [leaf_hash(first_index + i, r) for i, r in enumerate(raws)]
    root = merkle_levels(leaves)[-1][0]

    nacc = len(report["qubits_accepted"])
    phys = meta["physical_qubits"]
    cal = meta.get("calibration", {}).get("qubits", {})
    acc_phys = [phys[q] for q in report["qubits_accepted"]]
    def med(key):
        vals = [cal[str(q)][key] for q in acc_phys if str(q) in cal and cal[str(q)].get(key) is not None]
        return f"{float(np.median(vals)):.6g}" if vals else "n/a"

    report_public = {
        "batch_id": batch_id,
        "job_id": meta["job_id"],
        "backend": meta["backend"],
        "methods": "NIST SP 800-90B section 4.4.1 RCT, 4.4.2 APT (W=1024), 6.3.1 MCV, 6.3.3 Markov; alpha=2^-20",
        **{k: v for k, v in report.items()},
        "rct_cutoff": rct_c,
        "apt_cutoff": apt_c,
        "raw_bits_per_pulse": n,
        "slices_total": stream.size // n,
        "slices_dropped_rct": dropped_rct,
        "slices_dropped_apt": dropped_apt,
        "apt_windows_alarmed": len(bad_windows),
        "expected_false_alarm_note": "RCT/APT are online tests with a per-sample false alarm rate near 2^-20; on ~1e7 samples a handful of alarms is expected. Affected slices are discarded, never used.",
        "calibration_last_update": meta.get("calibration", {}).get("last_update"),
        "calibration_median_accepted": {"t1_s": med("t1_s"), "t2_s": med("t2_s"), "readout_error": med("readout_error")},
    }
    out_docs.joinpath("batches").mkdir(parents=True, exist_ok=True)
    hpath = out_docs / "batches" / f"{batch_id}-health.json"
    hbytes = (json.dumps(report_public, indent=1) + "\n").encode()
    hpath.write_bytes(hbytes)

    pk = public_key()
    batch = {
        "type": BATCH_TYPE,
        "batch_id": batch_id,
        "created": iso(created),
        "source": {
            "provider": "IBM Quantum Platform (Open Plan)",
            "job_id": meta["job_id"],
            "backend": meta["backend"],
            "circuit": meta["circuit"],
            "shots": int(meta["shots"]),
            "qubits_measured": int(meta["num_qubits"]),
            "physical_qubits_accepted": acc_phys,
            "job_created": meta["metrics"]["timestamps"]["created"],
            "job_finished": meta["metrics"]["timestamps"]["finished"],
            "qpu_charge_seconds": int(meta["qpu_seconds"]),
            "stream_order": "shot-major; within a shot, accepted qubits in ascending physical index",
        },
        "health_report": f"batches/{batch_id}-health.json",
        "health_report_sha3_256": sha3_256(hbytes).hex(),
        "h_claimed_per_bit": f4(h),
        "h_stream_mcv": f4(report["h_stream_mcv"]),
        "h_stream_markov": f4(report["h_stream_markov"]),
        "rct_cutoff": rct_c,
        "conditioner": "SHA3-512 (NIST SP 800-90B vetted conditioning component); full-entropy rule raw_bits*h >= 512+64",
        "raw_bits_per_pulse": n,
        "first_index": first_index,
        "pulse_count": len(raws),
        "first_pulse_time": iso(first_time),
        "period_seconds": period,
        "merkle_root": root.hex(),
        "leaf_rule": "SHA3-256(0x00 || u64be(index) || raw); node = SHA3-256(0x01 || L || R); odd node promoted",
        "public_key_id": key_id(pk),
    }
    batch = sign_record(batch, signing_key())
    (out_docs / "batches" / f"{batch_id}.json").write_text(json.dumps(batch, indent=1) + "\n")

    pool = {"batch_id": batch_id, "first_index": first_index, "raw_bits_per_pulse": n,
            "job_id": meta["job_id"], "backend": meta["backend"], "accepted_per_shot": nacc,
            "raw": base64.b64encode(b"".join(raws)).decode(), "offsets": offsets}
    out_pool.mkdir(parents=True, exist_ok=True)
    (out_pool / f"{batch_id}.pool.enc").write_bytes(encrypt_pool(pool, pool_key(), batch_id.encode()))
    return batch


def load_pool(batch_id: str, pool_dir: Path | None = None) -> dict:
    return decrypt_pool((Path(pool_dir or POOL_DIR) / f"{batch_id}.pool.enc").read_bytes(), pool_key(), batch_id.encode())
