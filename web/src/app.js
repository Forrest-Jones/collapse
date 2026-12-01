import { verifyPulse, verifyBatch, unhex, runDraw, makeDrawSpec, entriesHash, normalizeEntries, isoToUnix, canonicalStr, ZERO_OUTPUT } from './core.js';

const $ = (s, el = document) => el.querySelector(s);
const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const bust = () => `?t=${Math.floor(Date.now() / 60000)}`;
const getBytes = async (rel) => { const r = await fetch(rel + bust()); if (!r.ok) throw new Error(`${rel}: HTTP ${r.status}`); return new Uint8Array(await r.arrayBuffer()); };
const getJSON = async (rel) => JSON.parse(new TextDecoder().decode(await getBytes(rel)));
let _pk, _batches = {}, _bidx;
const pubkey = async () => (_pk ||= unhex(new TextDecoder().decode(await getBytes('keys/mldsa65.pub')).trim()));
const batch = async (id) => (_batches[id] ||= await getJSON(`batches/${id}.json`));
const batchIndex = async () => (_bidx ||= (await getJSON('batches/index.json')).batches);
const fmtTime = (iso) => { const d = new Date(iso); return `${d.toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' })} <span class="muted">(${iso.replace('T', ' ').replace('Z', ' UTC')})</span>`; };
const short = (h, n = 16) => `${h.slice(0, n)}…${h.slice(-6)}`;

function pulseTime(b, i) { return isoToUnix(b.first_pulse_time) + (i - b.first_index) * b.period_seconds; }
async function nextPulseAfter(ts) {
  for (const b of await batchIndex()) {
    const t0 = isoToUnix(b.first_pulse_time);
    const k = Math.max(0, Math.floor((ts - t0) / b.period_seconds) + 1);
    if (k < b.pulse_count) return { index: b.first_index + k, time: t0 + k * b.period_seconds };
  }
  return null;
}
function countdown(el, target) {
  const tick = () => {
    const s = Math.max(0, target - Math.floor(Date.now() / 1000));
    el.textContent = s ? `${String(Math.floor(s / 3600)).padStart(2, '0')}:${String(Math.floor(s / 60) % 60).padStart(2, '0')}:${String(s % 60).padStart(2, '0')}` : 'due now (publishes within minutes)';
  };
  tick(); setInterval(tick, 1000);
}
function checklist(checks) {
  return `<ul class="checks">${checks.map((c) => `<li class="${c.ok ? 'ok' : 'bad'}">${c.ok ? '✓' : '✗'} ${esc(c.name)}</li>`).join('')}</ul>`;
}
async function verifyOne(p) {
  const b = await batch(p.batch_id);
  let prev = null;
  if (p.index === 0) prev = ZERO_OUTPUT;
  else { try { prev = (await getJSON(`pulses/${p.index - 1}.json`)).output_value; } catch { prev = null; } }
  return verifyPulse(p, b, await pubkey(), prev);
}
function pulseCard(p, checks) {
  const ok = checks && checks.every((c) => c.ok);
  return `<div class="pulse-card">
    <div class="pulse-head"><span class="pill">Pulse #${p.index}</span>${checks ? `<span class="badge ${ok ? 'ok' : 'bad'}">${ok ? `✓ verified in your browser (${checks.length} checks)` : '✗ verification failed'}</span>` : ''}</div>
    <div class="kv"><span>Time</span><b>${fmtTime(p.time)}</b></div>
    <div class="kv"><span>Output value (SHA3-512)</span><code class="hex">${p.output_value}</code></div>
    <div class="kv"><span>Quantum source</span><b>IBM <code>${esc(p.source.backend)}</code> · job <code>${esc(p.source.job_id)}</code> · shots ${p.source.shots[0]}–${p.source.shots[1]}</b></div>
    <div class="kv"><span>Raw qubit bits</span><code class="hex small">${p.raw_hex}</code></div>
    <div class="kv"><span>drand round</span><b><a href="https://api.drand.sh/${p.drand.chain}/public/${p.drand.round}" target="_blank" rel="noopener">${p.drand.round}</a> (League of Entropy quicknet)</b></div>
    <div class="kv"><span>Previous output</span><code class="hex small">${short(p.previous_output, 32)}</code></div>
    <div class="links"><a href="pulses/${p.index}.json" target="_blank">raw JSON</a> · <a href="verify.html?pulse=${p.index}">verify</a> · <a href="draw.html?pulse=${p.index}">draw with this pulse</a></div>
  </div>`;
}

// ---------------------------------------------------------------- pages
async function home() {
  const slot = $('#latest');
  try {
    const p = await getJSON('pulses/latest.json');
    slot.innerHTML = pulseCard(p) + '<p class="muted">Verifying signature, Merkle commitment, drand BLS and output…</p>';
    const checks = await verifyOne(p);
    slot.innerHTML = pulseCard(p, checks);
  } catch (e) {
    slot.innerHTML = `<div class="pulse-card"><p>The first pulse publishes at the top of the hour.</p></div>`;
  }
  const bl = await batchIndex();
  const n = await nextPulseAfter(Math.floor(Date.now() / 1000) - 1);
  if (n) { $('#next-index').textContent = `#${n.index}`; countdown($('#next-count'), n.time); }
  const idx = await getJSON('pulses/index.json').catch(() => ({ count: 0 }));
  $('#stat-pulses').textContent = idx.count.toLocaleString();
  $('#stat-bits').textContent = (bl.reduce((a, b) => a + b.raw_bits_harvested, 0) / 1e6).toFixed(1) + 'M';
  $('#stat-qpu').textContent = bl.reduce((a, b) => a + b.qpu_charge_seconds, 0) + ' s';
  $('#stat-reserve').textContent = bl.reduce((a, b) => a + b.pulse_count, 0).toLocaleString();
  $('#sources').innerHTML = bl.map((b) => `<tr><td><code>${b.batch_id}</code></td><td>IBM <code>${b.backend}</code></td><td><code>${b.job_id}</code></td><td>${b.qubits_accepted}/${b.qubits_measured} qubits × ${b.shots.toLocaleString()} shots</td><td>${b.h_claimed_per_bit} bits/bit</td><td>${b.qpu_charge_seconds}s</td></tr>`).join('');
}

async function archive() {
  const idx = await getJSON('pulses/index.json');
  const rows = idx.pulses.slice().reverse();
  const per = 50; let page = 0;
  const render = () => {
    $('#archive').innerHTML = rows.slice(page * per, page * per + per).map((p) => `<tr><td><a href="verify.html?pulse=${p.index}">#${p.index}</a></td><td>${fmtTime(p.time)}</td><td><code>${short(p.output_value, 24)}</code></td><td><code>${esc(p.backend)}</code><br><code class="small">${esc(p.job_id)}</code></td><td><a href="pulses/${p.index}.json">JSON</a></td></tr>`).join('');
    $('#pager').textContent = `Page ${page + 1} of ${Math.max(1, Math.ceil(rows.length / per))} · ${rows.length} pulses`;
  };
  $('#prev').onclick = () => { if (page > 0) { page--; render(); } };
  $('#next').onclick = () => { if ((page + 1) * per < rows.length) { page++; render(); } };
  render();
}

async function verifyPage() {
  const q = new URLSearchParams(location.search);
  const out = $('#result');
  const one = async (i) => {
    out.innerHTML = '<p class="muted">Checking…</p>';
    try {
      const p = await getJSON(`pulses/${i}.json`);
      { const c = await verifyOne(p); out.innerHTML = pulseCard(p, c) + checklist(c); }
    } catch (e) { out.innerHTML = `<p class="bad">${esc(e.message)}</p>`; }
  };
  $('#go').onclick = () => one(parseInt($('#pulse').value, 10));
  $('#chain').onclick = async () => {
    const idx = (await getJSON('pulses/index.json')).pulses;
    const pk = await pubkey();
    let prev = ZERO_OUTPUT, bad = 0; const seen = {};
    const log = [];
    out.innerHTML = '<p class="muted">Walking the chain…</p>';
    for (const [k, e] of idx.entries()) {
      const p = await getJSON(`pulses/${e.index}.json`);
      if (!seen[p.batch_id]) {
        const be = await verifyBatch(await batch(p.batch_id), pk, getBytes);
        seen[p.batch_id] = 1; log.push(`<li class="${be.length ? 'bad' : 'ok'}">${be.length ? '✗' : '✓'} Batch ${p.batch_id} commitment, ML-DSA signature, health report hash${be.length ? ': ' + esc(be.join('; ')) : ''}</li>`); bad += be.length;
      }
      const checks = verifyPulse(p, await batch(p.batch_id), pk, prev);
      const f = checks.filter((c) => !c.ok);
      if (e.index !== k) f.push({ name: 'index gap' });
      bad += f.length; prev = p.output_value;
      log.push(`<li class="${f.length ? 'bad' : 'ok'}">${f.length ? '✗' : '✓'} Pulse #${p.index}${f.length ? ': ' + esc(f.map((c) => c.name).join('; ')) : ''}</li>`);
      out.innerHTML = `<p>${k + 1}/${idx.length} checked…</p>`;
    }
    out.innerHTML = `<div class="badge ${bad ? 'bad' : 'ok'} big">${bad ? `✗ ${bad} problem(s)` : `✓ Entire chain verified: ${idx.length} pulses`}</div><ul class="checks">${log.join('')}</ul>`;
  };
  $('#pasted').onclick = async () => {
    try {
      const p = JSON.parse($('#paste').value);
      { const c = await verifyOne(p); out.innerHTML = pulseCard(p, c) + checklist(c); }
    } catch (e) { out.innerHTML = `<p class="bad">${esc(e.message)}</p>`; }
  };
  const latest = await getJSON('pulses/latest.json').catch(() => null);
  if (latest) $('#pulse').value = latest.index;
  if (q.get('pulse')) { $('#pulse').value = q.get('pulse'); one(parseInt(q.get('pulse'), 10)); }
}

function b64u(s) { return btoa(unescape(encodeURIComponent(s))).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, ''); }
function unb64u(s) { return decodeURIComponent(escape(atob(s.replace(/-/g, '+').replace(/_/g, '/')))); }

async function drawPage() {
  const kind = $('#kind');
  const show = () => { document.querySelectorAll('[data-kinds]').forEach((el) => { el.hidden = !el.dataset.kinds.split(' ').includes(kind.value); }); };
  kind.onchange = show; show();
  const q = new URLSearchParams(location.search);
  const n = await nextPulseAfter(Math.floor(Date.now() / 1000) + 300);
  if (n) { $('#pulse').value = n.index; $('#pulse-hint').textContent = `Next safe pulse: #${n.index} at ${new Date(n.time * 1000).toLocaleString()}`; }
  if (q.get('pulse')) $('#pulse').value = q.get('pulse');
  const params = () => {
    const P = {}; const get = (id) => $('#' + id).value;
    if (kind.value === 'winners') P.winners = get('winners');
    if (kind.value === 'dice') { P.sides = get('sides'); P.count = get('count'); }
    if (kind.value === 'lottery') { P.pick = get('pick'); P.max = get('lmax'); }
    if (kind.value === 'range') { P.min = get('rmin'); P.max = get('rmax'); }
    return P;
  };
  const entries = () => $('#entries').value.split('\n');
  const needsEntries = () => ['winners', 'shuffle'].includes(kind.value);
  const build = () => makeDrawSpec(kind.value, $('#pulse').value, $('#label').value, needsEntries() ? entries() : null, params());
  $('#commit').onclick = () => {
    const spec = build();
    const link = `${location.origin}${location.pathname}#spec=${b64u(canonicalStr(spec))}${needsEntries() && $('#share-entries').checked ? '&entries=' + b64u(normalizeEntries(entries()).join('\n')) : ''}`;
    $('#commit-out').innerHTML = `<p><b>Publish this before pulse #${spec.pulse_index}</b> (post it, tweet it, email it). It locks the list and the rules before anyone can know the randomness.</p>
      ${spec.entries_sha3 ? `<div class="kv"><span>Entries fingerprint (SHA3-256, ${spec.entries_count} entries)</span><code class="hex">${spec.entries_sha3}</code></div>` : ''}
      <div class="kv"><span>Draw spec</span><code class="hex small">${esc(canonicalStr(spec))}</code></div>
      <div class="kv"><span>Share link</span><input readonly value="${esc(link)}" onclick="this.select()"></div>`;
  };
  const reveal = async (spec, ents) => {
    const out = $('#reveal-out');
    try {
      const p = await getJSON(`pulses/${spec.pulse_index}.json`).catch(() => null);
      if (!p) {
        const t = (await batchIndex()).map((b) => (spec.pulse_index >= b.first_index && spec.pulse_index < b.first_index + b.pulse_count ? pulseTime(b, spec.pulse_index) : null)).find((x) => x);
        out.innerHTML = `<p>Pulse #${spec.pulse_index} is not published yet${t ? `; due ${new Date(t * 1000).toLocaleString()} (<span id="cd"></span>)` : ''}. Nobody, including the operator, can know its value until then because it mixes in drand round randomness that doesn't exist yet.</p>`;
        if (t) countdown($('#cd'), t);
        return;
      }
      const checks = await verifyOne(p);
      const res = runDraw(spec, p.output_value, ents);
      const ok = checks.every((c) => c.ok);
      const body = res.winners ? `<ol class="result">${res.winners.map((w) => `<li>${esc(w)}</li>`).join('')}</ol>`
        : res.order ? `<ol class="result">${res.order.map((w) => `<li>${esc(w)}</li>`).join('')}</ol>`
        : res.rolls ? `<div class="dice">${res.rolls.map((r) => `<span>${r}</span>`).join('')}</div>`
        : res.numbers ? `<div class="dice">${res.numbers.map((r) => `<span>${r}</span>`).join('')}</div>`
        : `<div class="dice"><span>${res.value}</span></div>`;
      out.innerHTML = `<h3>${esc(spec.label || 'Result')}</h3>${body}<div class="badge ${ok ? 'ok' : 'bad'}">${ok ? '✓ pulse verified' : '✗ pulse failed verification'}</div>
        <p class="muted">Recompute anywhere: <code>collapse draw ${spec.kind} --pulse ${spec.pulse_index}${spec.label ? ` --label "${esc(spec.label)}"` : ''}${Object.entries(spec.params).map(([k, v]) => ` --${k} ${v}`).join('')}${spec.entries_sha3 ? ' --entries list.txt' : ''}</code></p>${checklist(checks)}`;
    } catch (e) { out.innerHTML = `<p class="bad">${esc(e.message)}</p>`; }
  };
  $('#reveal').onclick = () => reveal(build(), needsEntries() ? entries() : null);
  const h = new URLSearchParams(location.hash.slice(1));
  if (h.get('spec')) {
    const spec = JSON.parse(unb64u(h.get('spec')));
    const ents = h.get('entries') ? unb64u(h.get('entries')).split('\n') : null;
    kind.value = spec.kind; show(); $('#pulse').value = spec.pulse_index; $('#label').value = spec.label;
    for (const [k, v] of Object.entries(spec.params)) { const id = { max: spec.kind === 'lottery' ? 'lmax' : 'rmax', min: 'rmin' }[k] || k; if ($('#' + id)) $('#' + id).value = v; }
    if (ents) $('#entries').value = ents.join('\n');
    if (spec.entries_sha3 && !ents) $('#reveal-out').innerHTML = `<p>This draw committed to ${spec.entries_count} entries (fingerprint <code>${short(spec.entries_sha3)}</code>). Paste the published list above and press Reveal.</p>`;
    else reveal(spec, ents);
  }
  $('#entries').oninput = () => { const e = normalizeEntries(entries()); $('#ehash').textContent = e.length ? `${e.length} entries · fingerprint ${short(entriesHash(e))}` : ''; };
}

const pages = { home, archive, verify: verifyPage, draw: drawPage };
const page = document.body.dataset.page;
if (pages[page]) pages[page]().catch((e) => console.error(e));
