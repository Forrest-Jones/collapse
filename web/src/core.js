// Collapse verifier core. Mirrors collapse/core.py and collapse/verify.py byte-for-byte.
import { sha3_256, sha3_512 } from '@noble/hashes/sha3.js';
import { sha256 } from '@noble/hashes/sha2.js';
import { ml_dsa65 } from '@noble/post-quantum/ml-dsa.js';
import { bls12_381 } from '@noble/curves/bls12-381.js';

export const ZERO_OUTPUT = '00'.repeat(64);
export const DRAND_CHAIN = '52db9ba70e0cc0f6eaf7803dd07447a1f5477735fd3f661792ba94600c84e971';
export const DRAND_GENESIS = 1692803367;
export const DRAND_PERIOD = 3;
export const DRAND_PUBLIC_KEY = '83cf0f2896adee7eb8b5f01fcad3912212c437e0073e911fb90022d3e760183c8c4b450b6a0a6c3ac6a5776a2d1064510d1fec758c921cc22b0e17e63aaf4bcb5ed66304de9cf809bd274ca73bab4af5a6e9c76a4bc09e76eae8991ef5ece45a';
export const DRAND_API = 'https://api.drand.sh';
const enc = new TextEncoder();

export const hex = (b) => Array.from(b, (x) => x.toString(16).padStart(2, '0')).join('');
export function unhex(s) {
  if (s.length % 2) throw new Error('odd hex');
  const out = new Uint8Array(s.length / 2);
  for (let i = 0; i < out.length; i++) out[i] = parseInt(s.substr(i * 2, 2), 16);
  return out;
}
export function concat(...arrs) {
  const n = arrs.reduce((a, b) => a + b.length, 0);
  const out = new Uint8Array(n); let o = 0;
  for (const a of arrs) { out.set(a, o); o += a.length; }
  return out;
}
export function u64(n) { const b = new Uint8Array(8); new DataView(b.buffer).setBigUint64(0, BigInt(n)); return b; }
function u32(n) { const b = new Uint8Array(4); new DataView(b.buffer).setUint32(0, n); return b; }

// Canonical JSON identical to Python json.dumps(sort_keys=True, separators=(',',':'), ensure_ascii=True)
function str(s) {
  return JSON.stringify(s).replace(/[\u0080-\uffff]/g, (c) => '\\u' + c.charCodeAt(0).toString(16).padStart(4, '0'));
}
export function canonicalStr(o) {
  if (o === null) return 'null';
  if (typeof o === 'boolean') return o ? 'true' : 'false';
  if (typeof o === 'number') { if (!Number.isInteger(o)) throw new Error('floats not allowed'); return String(o); }
  if (typeof o === 'string') return str(o);
  if (Array.isArray(o)) return '[' + o.map(canonicalStr).join(',') + ']';
  const keys = Object.keys(o).sort();
  return '{' + keys.map((k) => str(k) + ':' + canonicalStr(o[k])).join(',') + '}';
}
export const canonical = (o) => enc.encode(canonicalStr(o));
export const unsigned = (r) => { const c = { ...r }; delete c.signature; return c; };
export const keyId = (pk) => hex(sha3_256(pk));
export const isoToUnix = (s) => Math.floor(Date.parse(s) / 1000);

export const leafHash = (index, raw) => sha3_256(concat(new Uint8Array([0]), u64(index), raw));
export const nodeHash = (l, r) => sha3_256(concat(new Uint8Array([1]), l, r));
export function merkleRootFromProof(leaf, proof) {
  let h = leaf;
  for (const st of proof) { const s = unhex(st.h); h = st.s === 'L' ? nodeHash(s, h) : nodeHash(h, s); }
  return h;
}
export const drandRoundAt = (ts) => Math.max(1, Math.floor((ts - DRAND_GENESIS + DRAND_PERIOD - 1) / DRAND_PERIOD) + 1);
export function outputValue(index, prev, local, drand) {
  return hex(sha3_512(concat(enc.encode('collapse-pulse-v1'), u64(index), unhex(prev), unhex(local), unhex(drand))));
}
export function verifySig(record, pk) {
  try { return ml_dsa65.verify(unhex(record.signature), canonical(unsigned(record)), pk); } catch { return false; }
}
export function verifyDrandBLS(d) {
  try {
    const S = bls12_381.shortSignatures;
    const m = S.hash(sha256(u64(d.round)), 'BLS_SIG_BLS12381G1_XMD:SHA-256_SSWU_RO_NUL_');
    return S.verify(unhex(d.signature), m, unhex(DRAND_PUBLIC_KEY));
  } catch { return false; }
}
export function longestRun(bytes) {
  let best = 0, cur = 0, prev = -1;
  for (const byte of bytes) for (let k = 7; k >= 0; k--) {
    const b = (byte >> k) & 1; cur = b === prev ? cur + 1 : 1; prev = b; if (cur > best) best = cur;
  }
  return best;
}

export async function verifyBatch(batch, pk, fetchBytes) {
  const errs = [];
  if (batch.public_key_id !== keyId(pk)) errs.push('batch key id mismatch');
  if (!verifySig(batch, pk)) errs.push('batch ML-DSA-65 signature INVALID');
  try {
    const hb = await fetchBytes(batch.health_report);
    if (hex(sha3_256(hb)) !== batch.health_report_sha3_256) errs.push('health report hash mismatch');
  } catch (e) { errs.push('health report unreadable: ' + e); }
  if (batch.raw_bits_per_pulse * parseFloat(batch.h_claimed_per_bit) < 576) errs.push('raw bits below full-entropy requirement');
  return errs;
}

export function verifyPulse(p, batch, pk, prevOutput, opts = {}) {
  const checks = [];
  const add = (name, ok) => checks.push({ name, ok: !!ok });
  const i = p.index;
  add('ML-DSA-65 (FIPS 204) signature', p.public_key_id === keyId(pk) && verifySig(p, pk));
  if (prevOutput != null) add('Chain link to previous pulse', p.previous_output === prevOutput);
  const tExp = isoToUnix(batch.first_pulse_time) + (i - batch.first_index) * batch.period_seconds;
  add('Time matches committed schedule', isoToUnix(p.time) === tExp && p.batch_id === batch.batch_id);
  const raw = unhex(p.raw_hex);
  add('Raw bits size meets entropy claim', raw.length * 8 === batch.raw_bits_per_pulse && p.raw_bits === batch.raw_bits_per_pulse);
  add('IBM job matches committed batch', p.source.job_id === batch.source.job_id && p.source.backend === batch.source.backend);
  add('Merkle proof reaches committed root', hex(merkleRootFromProof(leafHash(i, raw), p.merkle_proof)) === batch.merkle_root);
  const lr = longestRun(raw);
  add('Repetition count test on raw bits', lr < batch.rct_cutoff && lr === p.health.rct_longest_run);
  add('local_random_value = SHA3-512(raw)', hex(sha3_512(raw)) === p.local_random_value);
  const d = p.drand;
  add('drand round matches pulse time', d.chain === DRAND_CHAIN && d.round === drandRoundAt(isoToUnix(p.time)));
  add('drand randomness = SHA-256(signature)', hex(sha256(unhex(d.signature))) === d.randomness);
  if (opts.bls !== false) add('drand BLS signature (League of Entropy)', verifyDrandBLS(d));
  add('output_value recomputed', outputValue(i, p.previous_output, p.local_random_value, d.randomness) === p.output_value);
  return checks;
}

// ------------------------------------------------------------- draws
export const normalizeEntries = (lines) => lines.map((s) => s.trim()).filter((s) => s.length);
export const entriesHash = (lines) => hex(sha3_256(enc.encode(normalizeEntries(lines).join('\n'))));

export class DrawStream {
  constructor(seed) { this.seed = seed; this.counter = 0; this.buf = new Uint8Array(0); }
  bytes(n) {
    while (this.buf.length < n) { this.buf = concat(this.buf, sha3_256(concat(this.seed, u32(this.counter)))); this.counter++; }
    const out = this.buf.slice(0, n); this.buf = this.buf.slice(n); return out;
  }
  below(n) {
    if (n <= 0) throw new Error('n must be positive');
    const N = BigInt(n), M = 1n << 64n, limit = M - (M % N);
    for (;;) {
      const x = new DataView(this.bytes(8).buffer).getBigUint64(0);
      if (x < limit) return Number(x % N);
    }
  }
}
export const drawSeed = (spec, pulseOutput) => sha3_256(concat(enc.encode('collapse-draw-v1'), canonical(spec), unhex(pulseOutput)));
function shuffle(items, st) {
  const a = items.slice();
  for (let i = a.length - 1; i > 0; i--) { const j = st.below(i + 1); [a[i], a[j]] = [a[j], a[i]]; }
  return a;
}
export function makeDrawSpec(kind, pulseIndex, label = '', entries = null, params = {}) {
  const p = {};
  for (const [k, v] of Object.entries(params)) p[k] = Math.trunc(Number(v));
  const spec = { type: 'collapse.draw.v1', kind, pulse_index: Number(pulseIndex), label, params: p };
  if (entries) { const e = normalizeEntries(entries); spec.entries_sha3 = entriesHash(e); spec.entries_count = e.length; }
  return spec;
}
export function runDraw(spec, pulseOutput, entries = null) {
  const st = new DrawStream(drawSeed(spec, pulseOutput));
  const p = spec.params || {};
  const g = (k, d) => (p[k] === undefined ? d : p[k]);
  switch (spec.kind) {
    case 'winners': case 'shuffle': {
      const e = normalizeEntries(entries || []);
      if (spec.entries_sha3 !== entriesHash(e)) throw new Error('entries do not match the committed entries_sha3');
      const order = shuffle(e, st);
      if (spec.kind === 'shuffle') return { order };
      const k = g('winners', 1);
      if (k < 1 || k > e.length) throw new Error('winners must be between 1 and the number of entries');
      return { winners: order.slice(0, k) };
    }
    case 'dice': { const s = g('sides', 6), c = g('count', 1); return { rolls: Array.from({ length: c }, () => st.below(s) + 1) }; }
    case 'lottery': {
      const pick = g('pick', 6), max = g('max', 49);
      if (pick < 1 || pick > max) throw new Error('pick must be between 1 and max');
      const pool = Array.from({ length: max }, (_, i) => i + 1);
      for (let i = 0; i < pick; i++) { const j = i + st.below(max - i); [pool[i], pool[j]] = [pool[j], pool[i]]; }
      return { numbers: pool.slice(0, pick).sort((a, b) => a - b) };
    }
    case 'range': { const lo = g('min', 1), hi = g('max', 100); if (hi < lo) throw new Error('max < min'); return { value: lo + st.below(hi - lo + 1) }; }
    default: throw new Error('unknown draw kind ' + spec.kind);
  }
}
