"""Verify the real, published beacon data in docs/ (signatures, commitments, chain)."""
from pathlib import Path

import pytest

from collapse.keys import public_key
from collapse.verify import verify_all

DOCS = Path(__file__).resolve().parent.parent / "docs"


@pytest.mark.skipif(not (DOCS / "pulses" / "index.json").exists(), reason="no pulses yet")
def test_published_chain_verifies():
    r = verify_all(str(DOCS), public_key(DOCS / "keys" / "mldsa65.pub"))
    assert r["ok"], r
