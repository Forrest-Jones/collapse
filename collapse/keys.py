"""Key handling. Secrets live outside the repo (~/.config/collapse) or in CI env vars."""
from __future__ import annotations

import os
from pathlib import Path

HOME = Path(os.environ.get("COLLAPSE_HOME", Path.home() / ".config" / "collapse"))
REPO = Path(__file__).resolve().parent.parent
PUBLIC_KEY_PATH = REPO / "docs" / "keys" / "mldsa65.pub"


def _secret(env: str, filename: str) -> bytes:
    v = os.environ.get(env)
    if v:
        return bytes.fromhex(v.strip())
    p = HOME / filename
    if not p.exists():
        raise SystemExit(f"missing secret: set {env} or create {p}")
    return bytes.fromhex(p.read_text().strip())


def signing_key() -> bytes:
    return _secret("COLLAPSE_MLDSA_SK", "mldsa65.sk")


def pool_key() -> bytes:
    return _secret("COLLAPSE_POOL_KEY", "pool.key")


def public_key(path: Path | None = None) -> bytes:
    import collapse.keys as k
    return bytes.fromhex(Path(path or k.PUBLIC_KEY_PATH).read_text().strip())


def keygen() -> None:
    from .core import mldsa_keygen, key_id
    HOME.mkdir(parents=True, exist_ok=True)
    os.chmod(HOME, 0o700)
    sk_path, pk_path = HOME / "mldsa65.sk", HOME / "pool.key"
    if (HOME / "mldsa65.sk").exists():
        raise SystemExit("signing key already exists; refusing to overwrite")
    pk, sk = mldsa_keygen()
    old = os.umask(0o077)
    try:
        sk_path.write_text(sk.hex())
        if not pk_path.exists():
            pk_path.write_text(os.urandom(32).hex())
    finally:
        os.umask(old)
    PUBLIC_KEY_PATH.parent.mkdir(parents=True, exist_ok=True)
    PUBLIC_KEY_PATH.write_text(pk.hex() + "\n")
    print("public key id", key_id(pk))
