"""Core primitives shared by the harvester, beacon, draw tools and verifier.

Everything here is deterministic and mirrored byte-for-byte by the browser
verifier in ``web/src/core.js``. Test vectors in ``tests/vectors.json`` keep
the two implementations in lockstep.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
from typing import Any, Iterable

ZERO_OUTPUT = "00" * 64
PULSE_TYPE = "collapse.pulse.v1"
BATCH_TYPE = "collapse.batch.v1"
DRAW_TYPE = "collapse.draw.v1"
OUTPUT_DOMAIN = b"collapse-pulse-v1"
DRAW_DOMAIN = b"collapse-draw-v1"

# drand "quicknet" (League of Entropy): unchained BLS on G1, 3 s period.
DRAND_CHAIN = "52db9ba70e0cc0f6eaf7803dd07447a1f5477735fd3f661792ba94600c84e971"
DRAND_GENESIS = 1692803367
DRAND_PERIOD = 3
DRAND_PUBLIC_KEY = (
    "83cf0f2896adee7eb8b5f01fcad3912212c437e0073e911fb90022d3e760183c8c4b450b6a0a6c3ac6a5776a2d1064510"
    "d1fec758c921cc22b0e17e63aaf4bcb5ed66304de9cf809bd274ca73bab4af5a6e9c76a4bc09e76eae8991ef5ece45a"
)
DRAND_API = "https://api.drand.sh"

# SHA3-256 of the Collapse ML-DSA-65 public key (docs/keys/mldsa65.pub). Pinned so remote verification
# does not have to trust the key served by the website.
PINNED_KEY_ID = "d779286911901adabf8aab70d731e23a003b75b5f14a7aa190e556c4a90d0885"


# ---------------------------------------------------------------- encoding
def canonical(obj: Any) -> bytes:
    """Canonical JSON: sorted keys, no whitespace, ASCII only. No floats allowed."""
    def check(o):
        if isinstance(o, float):
            raise TypeError("floats are not allowed in signed records; use strings")
        if isinstance(o, dict):
            for v in o.values():
                check(v)
        elif isinstance(o, (list, tuple)):
            for v in o:
                check(v)
    check(obj)
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()


def sha3_256(b: bytes) -> bytes:
    return hashlib.sha3_256(b).digest()


def sha3_512(b: bytes) -> bytes:
    return hashlib.sha3_512(b).digest()


def u64(n: int) -> bytes:
    return int(n).to_bytes(8, "big")


def bits_to_bytes(bits: Iterable[int]) -> bytes:
    """Pack 0/1 values MSB-first. Length must be a multiple of 8."""
    bits = list(bits)
    if len(bits) % 8:
        raise ValueError("bit count must be a multiple of 8")
    out = bytearray()
    for i in range(0, len(bits), 8):
        v = 0
        for b in bits[i:i + 8]:
            v = (v << 1) | (b & 1)
        out.append(v)
    return bytes(out)


def bytes_to_bits(b: bytes) -> list[int]:
    return [(byte >> (7 - k)) & 1 for byte in b for k in range(8)]


def iso(ts: int) -> str:
    return dt.datetime.fromtimestamp(ts, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_iso(s: str) -> int:
    return int(dt.datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=dt.timezone.utc).timestamp())


# ---------------------------------------------------------------- merkle
def leaf_hash(index: int, raw: bytes) -> bytes:
    return sha3_256(b"\x00" + u64(index) + raw)


def node_hash(left: bytes, right: bytes) -> bytes:
    return sha3_256(b"\x01" + left + right)


def merkle_levels(leaves: list[bytes]) -> list[list[bytes]]:
    if not leaves:
        raise ValueError("no leaves")
    levels = [leaves]
    while len(levels[-1]) > 1:
        cur, nxt = levels[-1], []
        for i in range(0, len(cur), 2):
            nxt.append(node_hash(cur[i], cur[i + 1]) if i + 1 < len(cur) else cur[i])
        levels.append(nxt)
    return levels


def merkle_proof(levels: list[list[bytes]], pos: int) -> list[dict]:
    proof = []
    for level in levels[:-1]:
        sib = pos ^ 1
        if sib < len(level):
            proof.append({"s": "L" if sib < pos else "R", "h": level[sib].hex()})
        pos //= 2
    return proof


def merkle_root_from_proof(leaf: bytes, proof: list[dict]) -> bytes:
    h = leaf
    for step in proof:
        sib = bytes.fromhex(step["h"])
        h = node_hash(sib, h) if step["s"] == "L" else node_hash(h, sib)
    return h


# ---------------------------------------------------------------- pulses
def drand_round_at(ts: int) -> int:
    """First drand quicknet round emitted at or after unix time ``ts``."""
    return max(1, (ts - DRAND_GENESIS + DRAND_PERIOD - 1) // DRAND_PERIOD + 1)


def drand_round_time(r: int) -> int:
    return DRAND_GENESIS + (r - 1) * DRAND_PERIOD


def local_random_value(raw: bytes) -> bytes:
    """SHA3-512 conditioning of the raw quantum bits (SP 800-90B vetted conditioner)."""
    return sha3_512(raw)


def output_value(index: int, previous_output: str, local_random: str, drand_randomness: str) -> str:
    return sha3_512(
        OUTPUT_DOMAIN + u64(index) + bytes.fromhex(previous_output) + bytes.fromhex(local_random)
        + bytes.fromhex(drand_randomness)
    ).hex()


def unsigned(record: dict) -> dict:
    return {k: v for k, v in record.items() if k != "signature"}


def key_id(public_key: bytes) -> str:
    return sha3_256(public_key).hex()


# ---------------------------------------------------------------- ML-DSA (FIPS 204)
def mldsa_sign(secret_key: bytes, message: bytes) -> bytes:
    from dilithium_py.ml_dsa import ML_DSA_65
    return ML_DSA_65.sign(secret_key, message)


def mldsa_verify(public_key: bytes, message: bytes, signature: bytes) -> bool:
    from dilithium_py.ml_dsa import ML_DSA_65
    try:
        return bool(ML_DSA_65.verify(public_key, message, signature))
    except Exception:
        return False


def mldsa_keygen() -> tuple[bytes, bytes]:
    from dilithium_py.ml_dsa import ML_DSA_65
    return ML_DSA_65.keygen()


def sign_record(record: dict, secret_key: bytes) -> dict:
    rec = unsigned(record)
    rec["signature"] = mldsa_sign(secret_key, canonical(rec)).hex()
    return rec


def verify_record_signature(record: dict, public_key: bytes) -> bool:
    sig = record.get("signature")
    if not sig:
        return False
    return mldsa_verify(public_key, canonical(unsigned(record)), bytes.fromhex(sig))


# ---------------------------------------------------------------- draws
def normalize_entries(entries: Iterable[str]) -> list[str]:
    return [e.strip() for e in entries if e.strip()]


def entries_hash(entries: Iterable[str]) -> str:
    return sha3_256("\n".join(normalize_entries(entries)).encode("utf-8")).hex()


class DrawStream:
    """Deterministic uniform integers from a seed (SHA3-256 in counter mode)."""

    def __init__(self, seed: bytes):
        self.seed = seed
        self.counter = 0
        self.buf = b""

    def _bytes(self, n: int) -> bytes:
        while len(self.buf) < n:
            self.buf += sha3_256(self.seed + self.counter.to_bytes(4, "big"))
            self.counter += 1
        out, self.buf = self.buf[:n], self.buf[n:]
        return out

    def below(self, n: int) -> int:
        """Uniform integer in [0, n) by rejection sampling on 64-bit words."""
        if n <= 0:
            raise ValueError("n must be positive")
        limit = (1 << 64) - ((1 << 64) % n)
        while True:
            x = int.from_bytes(self._bytes(8), "big")
            if x < limit:
                return x % n


def draw_seed(spec: dict, pulse_output: str) -> bytes:
    return sha3_256(DRAW_DOMAIN + canonical(spec) + bytes.fromhex(pulse_output))


def shuffle(items: list, stream: DrawStream) -> list:
    a = list(items)
    for i in range(len(a) - 1, 0, -1):
        j = stream.below(i + 1)
        a[i], a[j] = a[j], a[i]
    return a


def make_draw_spec(kind: str, pulse_index: int, label: str = "", entries: list[str] | None = None, **params) -> dict:
    spec = {"type": DRAW_TYPE, "kind": kind, "pulse_index": int(pulse_index), "label": label,
            "params": {k: int(v) for k, v in params.items()}}
    if entries is not None:
        ents = normalize_entries(entries)
        spec["entries_sha3"] = entries_hash(ents)
        spec["entries_count"] = len(ents)
    return spec


def run_draw(spec: dict, pulse_output: str, entries: list[str] | None = None) -> dict:
    """Recompute a draw. Same inputs always give the same result."""
    st = DrawStream(draw_seed(spec, pulse_output))
    kind, p = spec["kind"], spec.get("params", {})
    if kind in ("winners", "shuffle"):
        ents = normalize_entries(entries or [])
        if spec.get("entries_sha3") != entries_hash(ents):
            raise ValueError("entries do not match the committed entries_sha3")
        order = shuffle(ents, st)
        if kind == "shuffle":
            return {"order": order}
        k = p.get("winners", 1)
        if not 1 <= k <= len(ents):
            raise ValueError("winners must be between 1 and the number of entries")
        return {"winners": order[:k]}
    if kind == "dice":
        sides, count = p.get("sides", 6), p.get("count", 1)
        return {"rolls": [st.below(sides) + 1 for _ in range(count)]}
    if kind == "lottery":
        pick, maxn = p.get("pick", 6), p.get("max", 49)
        if not 1 <= pick <= maxn:
            raise ValueError("pick must be between 1 and max")
        pool = list(range(1, maxn + 1))
        for i in range(pick):  # partial Fisher-Yates from the front
            j = i + st.below(maxn - i)
            pool[i], pool[j] = pool[j], pool[i]
        return {"numbers": sorted(pool[:pick])}
    if kind == "range":
        lo, hi = p.get("min", 1), p.get("max", 100)
        if hi < lo:
            raise ValueError("max < min")
        return {"value": lo + st.below(hi - lo + 1)}
    raise ValueError(f"unknown draw kind {kind!r}")
