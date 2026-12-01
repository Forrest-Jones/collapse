import json
from pathlib import Path

import pytest

from collapse.core import (DrawStream, bits_to_bytes, bytes_to_bits, canonical, drand_round_at, drand_round_time,
                           leaf_hash, merkle_levels, merkle_proof, merkle_root_from_proof, run_draw,
                           verify_record_signature, make_draw_spec)
from tests.make_vectors import build

V = json.loads(Path(__file__).with_name("vectors.json").read_text())


def test_vectors_are_current():
    fresh = build()
    for k in ("draws", "entries_sha3", "output_value", "merkle"):
        assert fresh[k] == V[k]


def test_vector_signature_verifies():
    m = V["mldsa"]
    assert verify_record_signature(m["record"], bytes.fromhex(m["public_key"]))
    bad = dict(m["record"], n=2)
    assert not verify_record_signature(bad, bytes.fromhex(m["public_key"]))


def test_canonical_rejects_floats():
    with pytest.raises(TypeError):
        canonical({"a": 0.5})
    assert canonical({"b": 1, "a": "é"}) == b'{"a":"\\u00e9","b":1}'


def test_bits_roundtrip():
    bits = [1, 0, 1, 1, 0, 0, 1, 0] * 3
    assert bytes_to_bits(bits_to_bytes(bits)) == bits


def test_merkle_all_sizes():
    for n in range(1, 18):
        leaves = [leaf_hash(i, bytes([i])) for i in range(n)]
        lv = merkle_levels(leaves)
        for i in range(n):
            assert merkle_root_from_proof(leaves[i], merkle_proof(lv, i)) == lv[-1][0]


def test_drand_round_alignment():
    for t in range(1692803367, 1692803367 + 20):
        r = drand_round_at(t)
        assert drand_round_time(r) >= t and drand_round_time(r) - t < 3


def test_stream_uniform_and_deterministic():
    st = DrawStream(b"seed")
    counts = [0] * 6
    for _ in range(60000):
        counts[st.below(6)] += 1
    assert all(9000 < c < 11000 for c in counts)
    assert [DrawStream(b"s").below(6) for _ in range(3)] == [DrawStream(b"s").below(6) for _ in range(3)]


def test_draw_rejects_wrong_entries():
    spec = make_draw_spec("winners", 1, "x", ["a", "b"], winners=1)
    with pytest.raises(ValueError):
        run_draw(spec, "00" * 64, ["a", "c"])


def test_draw_depends_on_pulse():
    spec = make_draw_spec("range", 1, "x", min=1, max=10**9)
    assert run_draw(spec, "00" * 64) != run_draw(spec, "01" + "00" * 63)
