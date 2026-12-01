"""End-to-end: synthetic harvest -> committed batch -> published pulses -> verification + tamper checks."""
import copy
import hashlib
import json

import numpy as np
import pytest

import collapse.batch as batchmod
import collapse.keys as keys
from collapse import health
from collapse.core import mldsa_keygen, iso
from collapse.publish import publish_due
from collapse.verify import verify_all


@pytest.fixture()
def env(tmp_path, monkeypatch):
    pk, sk = mldsa_keygen()
    docs = tmp_path / "docs"
    (docs / "keys").mkdir(parents=True)
    (docs / "keys" / "mldsa65.pub").write_text(pk.hex())
    monkeypatch.setattr(keys, "PUBLIC_KEY_PATH", docs / "keys" / "mldsa65.pub")
    monkeypatch.setenv("COLLAPSE_MLDSA_SK", sk.hex())
    monkeypatch.setenv("COLLAPSE_POOL_KEY", "11" * 32)
    rng = np.random.default_rng(1)
    arr = rng.integers(0, 2, size=(4000, 12), dtype=np.uint8)
    arr[:, 3] = (rng.random(4000) < 0.8).astype(np.uint8)  # a badly biased qubit
    np.save(tmp_path / "j.npy", arr)
    meta = {"job_id": "testjob123", "backend": "fake_qpu", "num_qubits": 12, "physical_qubits": list(range(12)),
            "shots": 4000, "circuit": "H+measure", "qpu_seconds": 1,
            "metrics": {"timestamps": {"created": "2026-01-01T00:00:00Z", "finished": "2026-01-01T00:00:10Z"}},
            "calibration": {"qubits": {str(q): {"t1_s": 1e-4, "t2_s": 1e-4, "readout_error": 0.01} for q in range(12)}}}
    (tmp_path / "j.json").write_text(json.dumps(meta))
    return tmp_path, docs, pk


def fake_drand(rnd):
    sig = hashlib.sha3_256(str(rnd).encode()).digest() * 2
    from collapse.core import DRAND_CHAIN
    return {"chain": DRAND_CHAIN, "round": rnd, "randomness": hashlib.sha256(sig).hexdigest(), "signature": sig.hex()}


def test_health_rejects_biased_qubit(env):
    tmp, _, _ = env
    rep, stream = health.analyze(np.load(tmp / "j.npy"))
    assert 3 in rep["qubits_rejected"]
    assert stream.size == 4000 * len(rep["qubits_accepted"])


def test_end_to_end(env):
    tmp, docs, pk = env
    t0 = 1_800_000_000
    b = batchmod.build_batch(tmp / "j.npy", tmp / "j.json", "b001", 0, t0, 3600, t0 - 100, docs, tmp / "pool")
    assert b["pulse_count"] > 10
    assert publish_due(now=t0 - 1, docs=docs, fetch=fake_drand, pool_dir=tmp / "pool") == []
    got = publish_due(now=t0 + 3600 * 4, docs=docs, fetch=fake_drand, pool_dir=tmp / "pool")
    assert got == [0, 1, 2, 3, 4]
    got = publish_due(now=t0 + 3600 * 6, docs=docs, fetch=fake_drand, pool_dir=tmp / "pool")
    assert got == [5, 6]
    r = verify_all(str(docs), pk)
    assert r["ok"], r
    assert r["pulses_checked"] == 7
    p = json.loads((docs / "pulses" / "3.json").read_text())
    assert p["time"] == iso(t0 + 3 * 3600)
    assert p["source"]["job_id"] == "testjob123"

    # tampering anywhere must be caught
    orig = (docs / "pulses" / "3.json").read_text()
    for field, val in [("output_value", "00" * 64), ("raw_hex", "ff" + p["raw_hex"][2:]),
                       ("time", iso(t0 + 9999)), ("previous_output", "00" * 64)]:
        q = copy.deepcopy(p)
        q[field] = val
        (docs / "pulses" / "3.json").write_text(json.dumps(q))
        assert not verify_all(str(docs), pk)["ok"], field
    (docs / "pulses" / "3.json").write_text(orig)
    assert verify_all(str(docs), pk)["ok"]


def test_wrong_key_fails(env):
    tmp, docs, pk = env
    t0 = 1_800_000_000
    batchmod.build_batch(tmp / "j.npy", tmp / "j.json", "b001", 0, t0, 3600, t0, docs, tmp / "pool")
    publish_due(now=t0, docs=docs, fetch=fake_drand, pool_dir=tmp / "pool")
    other, _ = mldsa_keygen()
    assert not verify_all(str(docs), other)["ok"]


def test_pool_wrong_key_cannot_decrypt(env, monkeypatch):
    tmp, docs, _ = env
    batchmod.build_batch(tmp / "j.npy", tmp / "j.json", "b001", 0, 0, 3600, 0, docs, tmp / "pool")
    monkeypatch.setenv("COLLAPSE_POOL_KEY", "22" * 32)
    with pytest.raises(Exception):
        batchmod.load_pool("b001", tmp / "pool")
