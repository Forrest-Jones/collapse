"""collapse: quantum randomness beacon CLI."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .core import make_draw_spec, run_draw, canonical
from .keys import PUBLIC_KEY_PATH, public_key

SITE = "https://forrest-jones.github.io/collapse"


def _load_pulse(base: str, index: str):
    from .verify import Source
    src = Source(base)
    if index == "latest":
        return src.json("pulses/latest.json")
    return src.json(f"pulses/{int(index)}.json")


def main(argv=None):
    ap = argparse.ArgumentParser(prog="collapse", description="Verifiable quantum randomness beacon")
    sub = ap.add_subparsers(dest="cmd", required=True)

    v = sub.add_parser("verify", help="verify the whole chain (signatures, Merkle commitments, health, drand, outputs)")
    v.add_argument("--source", default=SITE, help="site URL or local docs/ directory")
    v.add_argument("--pubkey", type=Path, default=None, help="public key file (default: fetched from source and checked against the pinned key id)")
    v.add_argument("--online", action="store_true", help="also re-fetch each drand round from the drand network")
    v.add_argument("--pulse", type=int, action="append", help="only check these pulse indices (chain still walked)")

    d = sub.add_parser("draw", help="recompute a verifiable draw from a pulse")
    d.add_argument("kind", choices=["winners", "shuffle", "dice", "lottery", "range"])
    d.add_argument("--pulse", required=True, help="pulse index (or 'latest' for testing only)")
    d.add_argument("--label", default="")
    d.add_argument("--entries", type=Path, help="text file, one entry per line (winners/shuffle)")
    d.add_argument("--winners", type=int)
    d.add_argument("--sides", type=int); d.add_argument("--count", type=int)
    d.add_argument("--pick", type=int); d.add_argument("--max", type=int); d.add_argument("--min", type=int)
    d.add_argument("--source", default=SITE)

    c = sub.add_parser("commit", help="hash an entries list so it can be published before the pulse")
    c.add_argument("entries", type=Path)

    sub.add_parser("keygen", help="create the ML-DSA-65 signing key (off-repo) and pool key")
    b = sub.add_parser("batch", help="build a committed batch from a raw harvest")
    b.add_argument("--raw", type=Path, required=True); b.add_argument("--meta", type=Path, required=True)
    b.add_argument("--id", required=True); b.add_argument("--first-index", type=int, required=True)
    b.add_argument("--first-time", type=int, required=True); b.add_argument("--period", type=int, default=3600)
    b.add_argument("--created", type=int, required=True)
    p = sub.add_parser("publish", help="publish all pulses that are due")
    p.add_argument("--limit", type=int, default=1000)
    h = sub.add_parser("harvest", help="run a harvest job on IBM Quantum hardware (needs [harvest] extra)")
    h.add_argument("rest", nargs=argparse.REMAINDER)

    a = ap.parse_args(argv)
    if a.cmd == "verify":
        from .verify import verify_all
        from .core import PINNED_KEY_ID, key_id
        from .verify import Source
        pk = public_key(a.pubkey) if a.pubkey else bytes.fromhex(Source(a.source).raw("keys/mldsa65.pub").decode().strip())
        if not a.pubkey and key_id(pk) != PINNED_KEY_ID:
            print(json.dumps({"ok": False, "error": "public key does not match pinned key id"}))
            sys.exit(1)
        r = verify_all(a.source, pk, a.online, a.pulse)
        print(json.dumps(r, indent=1))
        sys.exit(0 if r["ok"] else 1)
    if a.cmd == "commit":
        from .core import entries_hash, normalize_entries
        ents = normalize_entries(a.entries.read_text(encoding="utf-8").splitlines())
        print(json.dumps({"entries_sha3": entries_hash(ents), "entries_count": len(ents)}))
    elif a.cmd == "draw":
        pulse = _load_pulse(a.source, a.pulse)
        entries = a.entries.read_text(encoding="utf-8").splitlines() if a.entries else None
        params = {k: getattr(a, k) for k in ("winners", "sides", "count", "pick", "max", "min") if getattr(a, k) is not None}
        spec = make_draw_spec(a.kind, pulse["index"], a.label, entries if a.kind in ("winners", "shuffle") else None, **params)
        res = run_draw(spec, pulse["output_value"], entries)
        print(json.dumps({"spec": spec, "pulse_output": pulse["output_value"], "result": res}, indent=1))
    elif a.cmd == "keygen":
        from .keys import keygen
        keygen()
    elif a.cmd == "batch":
        from .batch import build_batch
        r = build_batch(a.raw, a.meta, a.id, a.first_index, a.first_time, a.period, a.created)
        print(json.dumps({k: r[k] for k in ("batch_id", "pulse_count", "merkle_root", "first_pulse_time", "h_claimed_per_bit")}))
    elif a.cmd == "publish":
        from .publish import publish_due
        print(json.dumps({"published": publish_due(limit=a.limit)}))
    elif a.cmd == "harvest":
        from .harvest import main as hm
        hm(a.rest)


if __name__ == "__main__":
    main()
