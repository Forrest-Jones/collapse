#!/usr/bin/env node
// Node CLI verifier (includes full drand BLS check). Usage: node verify-cli.mjs [siteUrl|docsDir]
import { readFile } from 'node:fs/promises';
import { verifyBatch, verifyPulse, unhex, ZERO_OUTPUT } from './src/core.js';
const base = (process.argv[2] || 'https://forrest-jones.github.io/collapse').replace(/\/$/, '');
const remote = base.startsWith('http');
const bytes = async (rel) => remote ? new Uint8Array(await (await fetch(`${base}/${rel}`)).arrayBuffer()) : new Uint8Array(await readFile(`${base}/${rel}`));
const json = async (rel) => JSON.parse(new TextDecoder().decode(await bytes(rel)));
const pk = unhex(new TextDecoder().decode(await bytes('keys/mldsa65.pub')).trim());
const idx = (await json('pulses/index.json')).pulses;
const batches = {}; let prev = null, bad = 0;
for (const [k, e] of idx.entries()) {
  const p = await json(`pulses/${e.index}.json`);
  if (e.index !== k) { console.log(`#${e.index}: index gap`); bad++; }
  if (k === 0 && p.previous_output !== ZERO_OUTPUT) { console.log('genesis previous_output not zero'); bad++; }
  if (!batches[p.batch_id]) {
    batches[p.batch_id] = await json(`batches/${p.batch_id}.json`);
    const be = await verifyBatch(batches[p.batch_id], pk, bytes);
    console.log(`batch ${p.batch_id}: ${be.length ? 'FAIL ' + be.join('; ') : 'ok'}`); bad += be.length;
  }
  const checks = verifyPulse(p, batches[p.batch_id], pk, prev);
  const fails = checks.filter((c) => !c.ok);
  console.log(`pulse ${p.index} ${p.time} ${fails.length ? 'FAIL ' + fails.map((c) => c.name).join('; ') : `ok (${checks.length} checks)`}`);
  bad += fails.length; prev = p.output_value;
}
console.log(bad ? `FAILED (${bad})` : `ALL OK: ${idx.length} pulses`);
process.exit(bad ? 1 : 0);
