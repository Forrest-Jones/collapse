import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { canonicalStr, runDraw, entriesHash, outputValue, leafHash, merkleRootFromProof, hex, verifySig, unhex,
  verifyDrandBLS, drandRoundAt } from '../src/core.js';

const V = JSON.parse(readFileSync(new URL('../../tests/vectors.json', import.meta.url)));

test('canonical JSON matches Python', () => { for (const d of V.draws) assert.equal(canonicalStr(d.spec), d.canonical); });
test('draws match Python', () => {
  for (const d of V.draws) assert.deepEqual(runDraw(d.spec, V.pulse_output, d.spec.entries_sha3 ? V.entries : null), d.result);
});
test('entries hash', () => assert.equal(entriesHash(V.entries), V.entries_sha3));
test('output value', () => { const o = V.output_value; assert.equal(outputValue(o.index, o.prev, o.local, o.drand), o.expect); });
test('merkle proofs', () => {
  for (let i = 0; i < 5; i++) {
    const leaf = leafHash(i, new Uint8Array(V.merkle.raw_len).fill(i));
    assert.equal(hex(merkleRootFromProof(leaf, V.merkle.proofs[i])), V.merkle.root);
  }
});
test('ML-DSA-65 signature made by dilithium-py verifies with noble', () => {
  const pk = unhex(V.mldsa.public_key);
  assert.ok(verifySig(V.mldsa.record, pk));
  assert.ok(!verifySig({ ...V.mldsa.record, n: 2 }, pk));
});
test('drand quicknet BLS round 1000', () => {
  const d = { round: 1000, signature: 'b44679b9a59af2ec876b1a6b1ad52ea9b1615fc3982b19576350f93447cb1125e342b73a8dd2bacbe47e4b6b63ed5e39' };
  assert.ok(verifyDrandBLS(d));
  assert.ok(!verifyDrandBLS({ ...d, round: 1001 }));
  assert.equal(drandRoundAt(1692803367), 1);
});
