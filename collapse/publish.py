"""Publish every pulse whose scheduled time has passed (pool-only; no QPU calls)."""
from __future__ import annotations

import base64
import json
import time
import urllib.request
from pathlib import Path

from .batch import DOCS, load_pool
from .core import (DRAND_API, DRAND_CHAIN, PULSE_TYPE, ZERO_OUTPUT, drand_round_at, iso, key_id, leaf_hash,
                   local_random_value, merkle_levels, merkle_proof, output_value, parse_iso, sign_record)
from .health import longest_run
from .keys import public_key, signing_key

import hashlib
import numpy as np


def fetch_drand(rnd: int, retries: int = 5) -> dict:
    url = f"{DRAND_API}/{DRAND_CHAIN}/public/{rnd}"
    last = None
    for i in range(retries):
        try:
            with urllib.request.urlopen(url, timeout=20) as r:
                d = json.loads(r.read())
            if hashlib.sha256(bytes.fromhex(d["signature"])).hexdigest() != d["randomness"]:
                raise ValueError("drand randomness != sha256(signature)")
            return {"chain": DRAND_CHAIN, "round": int(d["round"]), "randomness": d["randomness"],
                    "signature": d["signature"]}
        except Exception as e:  # pragma: no cover - network
            last = e
            time.sleep(2 * (i + 1))
    raise SystemExit(f"drand fetch failed for round {rnd}: {last}")


def load_batches(docs: Path = DOCS) -> list[dict]:
    out = []
    for p in sorted((docs / "batches").glob("b*.json")):
        if p.name.endswith("-health.json") or p.name == "index.json":
            continue
        out.append(json.loads(p.read_text()))
    return sorted(out, key=lambda b: b["first_index"])


def pulse_time(batch: dict, index: int) -> int:
    return parse_iso(batch["first_pulse_time"]) + (index - batch["first_index"]) * batch["period_seconds"]


def existing(docs: Path) -> list[int]:
    return sorted(int(p.stem) for p in (docs / "pulses").glob("[0-9]*.json"))


def write_index(docs: Path) -> None:
    idx = []
    for i in existing(docs):
        p = json.loads((docs / "pulses" / f"{i}.json").read_text())
        idx.append({"index": p["index"], "time": p["time"], "output_value": p["output_value"],
                    "job_id": p["source"]["job_id"], "backend": p["source"]["backend"], "batch_id": p["batch_id"]})
    (docs / "pulses" / "index.json").write_text(json.dumps({"count": len(idx), "pulses": idx}, indent=0) + "\n")
    bl = []
    for b in load_batches(docs):
        h = json.loads((docs / b["health_report"]).read_text())
        bl.append({"batch_id": b["batch_id"], "job_id": b["source"]["job_id"], "backend": b["source"]["backend"],
                   "shots": b["source"]["shots"], "qubits_measured": b["source"]["qubits_measured"],
                   "qubits_accepted": len(b["source"]["physical_qubits_accepted"]),
                   "raw_bits_harvested": b["source"]["shots"] * b["source"]["qubits_measured"],
                   "stream_bits": h["stream_bits"], "qpu_charge_seconds": b["source"]["qpu_charge_seconds"],
                   "job_created": b["source"]["job_created"], "h_claimed_per_bit": b["h_claimed_per_bit"],
                   "h_stream_mcv": b["h_stream_mcv"], "h_stream_markov": b["h_stream_markov"],
                   "raw_bits_per_pulse": b["raw_bits_per_pulse"], "first_index": b["first_index"],
                   "pulse_count": b["pulse_count"], "first_pulse_time": b["first_pulse_time"],
                   "period_seconds": b["period_seconds"], "merkle_root": b["merkle_root"],
                   "slices_dropped_rct": h["slices_dropped_rct"], "slices_dropped_apt": h["slices_dropped_apt"],
                   "calibration_median_accepted": h["calibration_median_accepted"]})
    (docs / "batches" / "index.json").write_text(json.dumps({"batches": bl}, indent=1) + "\n")
    if idx:
        last = idx[-1]["index"]
        (docs / "pulses" / "latest.json").write_text((docs / "pulses" / f"{last}.json").read_text())


def publish_due(now: int | None = None, docs: Path = DOCS, limit: int = 1000, fetch=fetch_drand, pool_dir: Path | None = None) -> list[int]:
    now = int(time.time()) if now is None else now
    (docs / "pulses").mkdir(parents=True, exist_ok=True)
    have = existing(docs)
    nxt = have[-1] + 1 if have else 0
    prev = json.loads((docs / "pulses" / f"{have[-1]}.json").read_text())["output_value"] if have else ZERO_OUTPUT
    sk, pk = signing_key(), public_key()
    published, cache = [], {}
    for batch in load_batches(docs):
        end = batch["first_index"] + batch["pulse_count"]
        while batch["first_index"] <= nxt < end and len(published) < limit:
            t = pulse_time(batch, nxt)
            if t > now:
                break
            if batch["batch_id"] not in cache:
                pool = load_pool(batch["batch_id"], pool_dir)
                n8 = pool["raw_bits_per_pulse"] // 8
                raw_all = base64.b64decode(pool["raw"])
                raws = [raw_all[i * n8:(i + 1) * n8] for i in range(len(pool["offsets"]))]
                leaves = [leaf_hash(pool["first_index"] + i, r) for i, r in enumerate(raws)]
                levels = merkle_levels(leaves)
                assert levels[-1][0].hex() == batch["merkle_root"], "pool does not match committed root"
                cache[batch["batch_id"]] = (pool, raws, levels)
            pool, raws, levels = cache[batch["batch_id"]]
            pos = nxt - batch["first_index"]
            raw = raws[pos]
            off = pool["offsets"][pos]
            aps = pool["accepted_per_shot"]
            nbits = pool["raw_bits_per_pulse"]
            lrv = local_random_value(raw).hex()
            dr = fetch(drand_round_at(t))
            rec = {
                "type": PULSE_TYPE,
                "index": nxt,
                "time": iso(t),
                "batch_id": batch["batch_id"],
                "source": {"provider": "IBM Quantum", "job_id": pool["job_id"], "backend": pool["backend"],
                           "stream_bit_offset": off, "shots": [off // aps, (off + nbits - 1) // aps]},
                "raw_bits": nbits,
                "raw_hex": raw.hex(),
                "health": {"rct_longest_run": longest_run(np.unpackbits(np.frombuffer(raw, np.uint8))),
                           "rct_cutoff": batch["rct_cutoff"]},
                "merkle_proof": merkle_proof(levels, pos),
                "local_random_value": lrv,
                "drand": dr,
                "previous_output": prev,
                "output_value": output_value(nxt, prev, lrv, dr["randomness"]),
                "public_key_id": key_id(pk),
            }
            rec = sign_record(rec, sk)
            (docs / "pulses" / f"{nxt}.json").write_text(json.dumps(rec, indent=1) + "\n")
            published.append(nxt)
            prev = rec["output_value"]
            nxt += 1
    write_index(docs)
    return published
