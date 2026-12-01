"""Regenerate tests/vectors.json (cross-implementation vectors for Python <-> JS)."""
import json
from pathlib import Path

from collapse.core import (canonical, entries_hash, leaf_hash, make_draw_spec, merkle_levels, merkle_proof,
                           mldsa_keygen, output_value, run_draw, sign_record)

OUT = "ab" * 64
ENTRIES = ["alice", "bob", "carol", "dave", "  erin  ", "", "frank", "Zoë ✨", "grace"]


def build():
    v = {"pulse_output": OUT, "entries": ENTRIES, "draws": []}
    specs = [
        make_draw_spec("winners", 7, "Holiday raffle ✨", ENTRIES, winners=3),
        make_draw_spec("shuffle", 7, "seating", ENTRIES),
        make_draw_spec("dice", 7, "2d6", sides=6, count=2),
        make_draw_spec("dice", 8, "d20 x5", sides=20, count=5),
        make_draw_spec("lottery", 9, "6/49", pick=6, max=49),
        make_draw_spec("range", 9, "big range", min=1, max=10**12),
    ]
    for s in specs:
        v["draws"].append({"spec": s, "canonical": canonical(s).decode(),
                           "result": run_draw(s, OUT, ENTRIES if "entries_sha3" in s else None)})
    v["entries_sha3"] = entries_hash(ENTRIES)
    v["output_value"] = {"index": 5, "prev": "11" * 64, "local": "22" * 64, "drand": "33" * 32,
                         "expect": output_value(5, "11" * 64, "22" * 64, "33" * 32)}
    leaves = [leaf_hash(i, bytes([i]) * 79) for i in range(5)]
    levels = merkle_levels(leaves)
    v["merkle"] = {"raw_len": 79, "root": levels[-1][0].hex(),
                   "proofs": [merkle_proof(levels, i) for i in range(5)]}
    return v


def add_signature(v):
    pk, sk = mldsa_keygen()
    rec = sign_record({"type": "collapse.test", "n": 1, "label": "Zoë"}, sk)
    v["mldsa"] = {"public_key": pk.hex(), "record": rec}
    return v


if __name__ == "__main__":
    p = Path(__file__).with_name("vectors.json")
    p.write_text(json.dumps(add_signature(build()), indent=1, ensure_ascii=False) + "\n")
    print("wrote", p)
