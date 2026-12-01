"""Independent verifier for Collapse pulses, batches and draws.

Needs only the public files in docs/ (or the live site) and the public key.
"""
from __future__ import annotations

import hashlib
import json
import urllib.request
from pathlib import Path

from .core import (DRAND_API, DRAND_CHAIN, PULSE_TYPE, ZERO_OUTPUT, drand_round_at, key_id, leaf_hash,
                   local_random_value, merkle_root_from_proof, output_value, parse_iso, sha3_256,
                   verify_record_signature, bytes_to_bits)


class Source:
    """Reads public files from a local docs/ directory or a base URL."""

    def __init__(self, base: str):
        self.base = base.rstrip("/")
        self.remote = base.startswith("http")

    def raw(self, rel: str) -> bytes:
        if self.remote:
            with urllib.request.urlopen(f"{self.base}/{rel}", timeout=30) as r:
                return r.read()
        return Path(self.base, rel).read_bytes()

    def json(self, rel: str):
        return json.loads(self.raw(rel))


def longest_run_bits(bits: list[int]) -> int:
    best = cur = 0
    prev = None
    for b in bits:
        cur = cur + 1 if b == prev else 1
        prev = b
        best = max(best, cur)
    return best


def verify_batch(batch: dict, pk: bytes, src: Source) -> list[str]:
    errs = []
    if batch.get("public_key_id") != key_id(pk):
        errs.append("batch key id mismatch")
    if not verify_record_signature(batch, pk):
        errs.append("batch ML-DSA-65 signature INVALID")
    try:
        hb = src.raw(batch["health_report"])
        if sha3_256(hb).hex() != batch["health_report_sha3_256"]:
            errs.append("health report hash mismatch")
        rep = json.loads(hb)
        if not rep["stream_apt"]["pass"] and rep["slices_dropped_apt"] == 0 and rep["apt_windows_alarmed"]:
            errs.append("APT alarms present but no slices dropped")
    except Exception as e:
        errs.append(f"health report unreadable: {e}")
    h = float(batch["h_claimed_per_bit"])
    if batch["raw_bits_per_pulse"] * h < 512 + 64:
        errs.append("raw bits per pulse below full-entropy requirement")
    return errs


def verify_pulse(p: dict, batch: dict, pk: bytes, prev_output: str | None, online: bool = False) -> list[str]:
    errs = []
    i = p["index"]
    if p.get("type") != PULSE_TYPE:
        errs.append("wrong type")
    if p["batch_id"] != batch["batch_id"]:
        errs.append("batch id mismatch")
    if p.get("public_key_id") != key_id(pk):
        errs.append("key id mismatch")
    if not verify_record_signature(p, pk):
        errs.append("ML-DSA-65 signature INVALID")
    if prev_output is not None and p["previous_output"] != prev_output:
        errs.append("chain broken: previous_output mismatch")
    t_expect = parse_iso(batch["first_pulse_time"]) + (i - batch["first_index"]) * batch["period_seconds"]
    if parse_iso(p["time"]) != t_expect:
        errs.append("time does not match committed schedule")
    raw = bytes.fromhex(p["raw_hex"])
    if len(raw) * 8 != batch["raw_bits_per_pulse"] or p["raw_bits"] != batch["raw_bits_per_pulse"]:
        errs.append("raw length mismatch")
    if p["source"]["job_id"] != batch["source"]["job_id"] or p["source"]["backend"] != batch["source"]["backend"]:
        errs.append("source job does not match batch")
    root = merkle_root_from_proof(leaf_hash(i, raw), p["merkle_proof"]).hex()
    if root != batch["merkle_root"]:
        errs.append("Merkle proof does not reach committed root")
    lr = longest_run_bits(bytes_to_bits(raw))
    if lr >= batch["rct_cutoff"] or lr != p["health"]["rct_longest_run"]:
        errs.append("repetition count test failed on revealed raw bits")
    if local_random_value(raw).hex() != p["local_random_value"]:
        errs.append("local_random_value != SHA3-512(raw)")
    d = p["drand"]
    if d["chain"] != DRAND_CHAIN or d["round"] != drand_round_at(parse_iso(p["time"])):
        errs.append("wrong drand round for pulse time")
    if hashlib.sha256(bytes.fromhex(d["signature"])).hexdigest() != d["randomness"]:
        errs.append("drand randomness != sha256(signature)")
    if online:
        with urllib.request.urlopen(f"{DRAND_API}/{DRAND_CHAIN}/public/{d['round']}", timeout=20) as r:
            live = json.loads(r.read())
        if live["signature"] != d["signature"]:
            errs.append("drand signature differs from public drand network")
    if output_value(i, p["previous_output"], p["local_random_value"], d["randomness"]) != p["output_value"]:
        errs.append("output_value recomputation mismatch")
    return errs


def verify_all(base: str, pk: bytes, online: bool = False, only: list[int] | None = None) -> dict:
    src = Source(base)
    idx = src.json("pulses/index.json")["pulses"]
    batches = {}
    report = {"pulses_checked": 0, "batches": {}, "errors": {}}
    prev = None
    for k, entry in enumerate(idx):
        i = entry["index"]
        if i != k:
            report["errors"][str(i)] = ["index gap in archive"]
        p = src.json(f"pulses/{i}.json")
        if k == 0 and p["previous_output"] != ZERO_OUTPUT:
            report["errors"]["0"] = ["genesis previous_output must be zero"]
        bid = p["batch_id"]
        if bid not in batches:
            batches[bid] = src.json(f"batches/{bid}.json")
            report["batches"][bid] = verify_batch(batches[bid], pk, src)
        if only is None or i in only:
            e = verify_pulse(p, batches[bid], pk, prev, online)
            if e:
                report["errors"][str(i)] = e
            report["pulses_checked"] += 1
        prev = p["output_value"]
    report["ok"] = not report["errors"] and not any(report["batches"].values())
    return report
