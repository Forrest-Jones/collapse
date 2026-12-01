"""Generate the static HTML pages in docs/ (run after editing; JS is bundled by `npm run build` in web/)."""
from pathlib import Path

DOCS = Path(__file__).resolve().parent.parent / "docs"
REPO = "https://github.com/Forrest-Jones/collapse"
NAV = [("index.html", "Live beacon"), ("draw.html", "Fair draw"), ("verify.html", "Verify"), ("archive.html", "Archive"), ("how.html", "How it works")]


def page(fname, title, page_id, body, desc="Verifiable quantum randomness from IBM quantum computers, signed with post-quantum ML-DSA."):
    nav = "".join(f'<a href="{h}"{" class=on" if h == fname else ""}>{t}</a>' for h, t in NAV)
    html = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title}</title><meta name="description" content="{desc}">
<meta property="og:title" content="{title}"><meta property="og:description" content="{desc}">
<link rel="icon" href="assets/favicon.svg" type="image/svg+xml"><link rel="stylesheet" href="assets/style.css">
</head><body data-page="{page_id}">
<header class="top"><a class="brand" href="index.html"><img src="assets/favicon.svg" alt="" width="28" height="28"> Collapse</a><nav>{nav}<a href="{REPO}">GitHub</a></nav></header>
<main>{body}</main>
<footer><p>Collapse by Forrest Jones · MIT license · <a href="{REPO}">source</a> · Quantum bits from IBM Quantum hardware via the Open Plan; not affiliated with or endorsed by IBM, NIST or drand.</p></footer>
<script type="module" src="assets/app.js"></script>
</body></html>
"""
    (DOCS / fname).write_text(html)


HOME = """
<section class="hero">
  <p class="eyebrow">Quantum randomness beacon · post-quantum signed</p>
  <h1>Fair draws from <span class="grad">wavefunction collapse</span>.</h1>
  <p class="lede">Every hour Collapse publishes a 512-bit random value distilled from real qubit measurements on IBM quantum computers, mixed with the drand League of Entropy beacon, chained to the previous value, and signed with ML-DSA (FIPS 204). Anyone can recompute every winner, dice roll and shuffle, and check it, right in the browser.</p>
  <div class="cta"><a class="btn" href="draw.html">Run a provably fair draw</a><a class="btn ghost" href="verify.html">Verify the chain</a></div>
  <div class="stats">
    <div><b id="stat-pulses">–</b><span>pulses published</span></div>
    <div><b id="stat-bits">–</b><span>raw qubit bits harvested</span></div>
    <div><b id="stat-reserve">–</b><span>hourly pulses committed in advance</span></div>
    <div><b id="stat-qpu">–</b><span>of IBM QPU time used</span></div>
  </div>
</section>
<section>
  <h2>Latest pulse</h2>
  <div id="latest"><p class="muted">Loading…</p></div>
  <p class="next">Next pulse <b id="next-index"></b> in <b id="next-count">–</b></p>
</section>
<section class="grid3">
  <div class="card"><h3>1 · Measure</h3><p>156 qubits on IBM Heron processors are put in superposition with a Hadamard gate and measured 100,000 times. Each measurement is a fresh quantum coin flip.</p></div>
  <div class="card"><h3>2 · Test &amp; commit</h3><p>NIST SP 800-90B health tests screen every qubit, a conservative min-entropy estimate sets the conditioning ratio, and all future pulses are locked in a signed Merkle root before any are revealed.</p></div>
  <div class="card"><h3>3 · Publish &amp; prove</h3><p>Each hour one slice is revealed, conditioned with SHA3-512, mixed with drand, chained and signed with quantum-safe ML-DSA-65. Draws derive from it deterministically.</p></div>
</section>
<section>
  <h2>Built for draws people argue about</h2>
  <div class="grid3">
    <div class="card"><h3>Sweepstakes &amp; raffles</h3><p>Commit the entrant list's fingerprint, name the future pulse, and publish a link anyone can use to re-run the pick.</p></div>
    <div class="card"><h3>Crypto drops &amp; NFT mints</h3><p>Allowlist winners, trait assignment, or mint order from a public, chained, quantum-seeded value instead of a block hash miners can nudge.</p></div>
    <div class="card"><h3>Games, audits &amp; selection</h3><p>Tournament seeding, loot tables, audit sampling, jury or committee selection: any time "we picked randomly" has to hold up to scrutiny.</p></div>
  </div>
</section>
<section>
  <h2>Quantum sources</h2>
  <div class="table-wrap"><table><thead><tr><th>Batch</th><th>Processor</th><th>IBM job ID</th><th>Data</th><th>Min-entropy claim</th><th>QPU</th></tr></thead><tbody id="sources"></tbody></table></div>
  <p class="muted">Health reports: <a href="batches/b001-health.json">b001</a> · <a href="batches/b002-health.json">b002</a>. How much to trust these, and what this is not: <a href="how.html">trust model</a>.</p>
</section>
"""

DRAW = """
<section class="narrow">
  <h1>Provably fair draw</h1>
  <p class="lede">Two steps. <b>Commit</b>: lock the entrant list and rules to a pulse that hasn't happened yet, and publish the commitment. <b>Reveal</b>: once that pulse is out, anyone recomputes the same result.</p>
  <div class="form">
    <label>Draw type <select id="kind"><option value="winners">Pick winners from a list</option><option value="shuffle">Shuffle a list</option><option value="dice">Roll dice</option><option value="lottery">Lottery numbers</option><option value="range">Random number in a range</option></select></label>
    <label>Pulse index <input id="pulse" type="number" min="0"><small id="pulse-hint" class="muted"></small></label>
    <label>Label (part of the commitment) <input id="label" placeholder="e.g. December giveaway"></label>
    <label data-kinds="winners shuffle">Entries, one per line <textarea id="entries" rows="8" placeholder="alice@example.com&#10;bob&#10;carol"></textarea><small id="ehash" class="muted"></small></label>
    <label data-kinds="winners">Number of winners <input id="winners" type="number" value="1" min="1"></label>
    <div class="row" data-kinds="dice"><label>Sides <input id="sides" type="number" value="6" min="2"></label><label>Dice <input id="count" type="number" value="2" min="1" max="100"></label></div>
    <div class="row" data-kinds="lottery"><label>Pick <input id="pick" type="number" value="6" min="1"></label><label>From 1 to <input id="lmax" type="number" value="49" min="1"></label></div>
    <div class="row" data-kinds="range"><label>Min <input id="rmin" type="number" value="1"></label><label>Max <input id="rmax" type="number" value="100"></label></div>
    <label data-kinds="winners shuffle" class="check"><input type="checkbox" id="share-entries"> Put the entries in the share link (skip for private lists; publish the list separately)</label>
    <div class="cta"><button class="btn" id="commit">1 · Commit</button><button class="btn ghost" id="reveal">2 · Reveal</button></div>
  </div>
  <div id="commit-out" class="out"></div>
  <div id="reveal-out" class="out"></div>
  <details><summary>Rules that make it fair</summary><ul>
    <li>Publish the commitment (fingerprint + spec, or the share link) <i>before</i> the pulse time. The pulse value can't be known by anyone until then: it mixes in a drand round that doesn't exist yet.</li>
    <li>Entries are normalized (trimmed, blank lines dropped) and fingerprinted with SHA3-256. Changing one character changes the fingerprint.</li>
    <li>The seed is SHA3-256("collapse-draw-v1" ‖ spec ‖ pulse output). Numbers come from SHA3-256 in counter mode with rejection sampling (no modulo bias); shuffles are Fisher–Yates.</li>
    <li>The same math ships in the Python CLI (<code>collapse draw</code>) and this page, locked together by shared test vectors.</li>
  </ul></details>
</section>
"""

VERIFY = """
<section class="narrow">
  <h1>Verify</h1>
  <p class="lede">Everything below runs in your browser with open-source code (<a href="https://github.com/paulmillr/noble-post-quantum">noble-post-quantum</a> for ML-DSA, <a href="https://github.com/paulmillr/noble-curves">noble-curves</a> for drand BLS). No trust in this page's server is needed beyond delivering the files; you can also run the <a href="https://github.com/Forrest-Jones/collapse#verify-it-yourself">CLI verifiers</a>.</p>
  <div class="form"><div class="row"><label>Pulse index <input id="pulse" type="number" min="0"></label><button class="btn" id="go">Verify pulse</button><button class="btn ghost" id="chain">Verify entire chain</button></div>
  <label>…or paste a pulse JSON <textarea id="paste" rows="4" placeholder='{"type":"collapse.pulse.v1", ...}'></textarea></label><button class="btn ghost" id="pasted">Verify pasted pulse</button></div>
  <div id="result" class="out"></div>
  <h2>What each check proves</h2>
  <ul class="explain">
    <li><b>ML-DSA-65 signature</b>: the pulse was signed by the Collapse key published at <a href="keys/mldsa65.pub">keys/mldsa65.pub</a> (key id in every record) and not altered since. ML-DSA is NIST's post-quantum signature standard (FIPS 204).</li>
    <li><b>Chain link</b>: each pulse embeds the previous output, so history can't be rewritten without breaking every later pulse.</li>
    <li><b>Committed schedule + Merkle proof</b>: the raw qubit bits for every future pulse were locked into a signed Merkle root at harvest time, so they can't be swapped or cherry-picked later.</li>
    <li><b>Health</b>: the revealed raw bits pass the repetition count test, and the batch's signed SP 800-90B health report is hash-checked.</li>
    <li><b>drand</b>: the mixed-in League of Entropy randomness is the genuine BLS-signed round for the pulse time, which didn't exist before then.</li>
    <li><b>IBM job</b>: the raw bits are tied to a specific IBM Quantum job ID and backend. See <a href="how.html#ibm">what that does and doesn't prove</a>.</li>
  </ul>
</section>
"""

ARCHIVE = """
<section>
  <h1>Pulse archive</h1>
  <p class="lede">Every pulse ever published. Raw files live in <a href="https://github.com/Forrest-Jones/collapse/tree/main/docs/pulses">docs/pulses/</a> with full git history.</p>
  <div class="table-wrap"><table><thead><tr><th>Pulse</th><th>Time</th><th>Output</th><th>Quantum source</th><th></th></tr></thead><tbody id="archive"></tbody></table></div>
  <div class="cta"><button class="btn ghost" id="prev">← Newer</button><span id="pager" class="muted"></span><button class="btn ghost" id="next">Older →</button></div>
</section>
"""

HOW = """
<section class="narrow prose">
  <h1>How it works, and how far to trust it</h1>
  <h2>The pipeline</h2>
  <ol>
    <li><b>Harvest.</b> A circuit applies a Hadamard gate to all 156 qubits of an IBM Heron processor and measures them; 100,000 shots per job. Two jobs so far (<code>ibm_kingston</code>, <code>ibm_marrakesh</code>) used 57 seconds of QPU time on IBM's free Open Plan and produced 31.2 million raw bits. The raw data, job metadata and a calibration snapshot (T1, T2, readout error) are kept offline until revealed.</li>
    <li><b>Health tests.</b> Each qubit's stream is screened with the NIST SP 800-90B repetition count test and adaptive proportion test (α = 2<sup>-20</sup>) and a most-common-value min-entropy estimate. Qubits below 0.9 bits of min-entropy per bit are discarded (7 on kingston, 18 on marrakesh, mostly from readout bias). The accepted stream gets a conservative claim: the minimum of the worst accepted qubit's MCV estimate and the whole-stream MCV and Markov estimates (0.922 and 0.903 bits/bit). This is a subset of 90B's estimators, not a formal validation.</li>
    <li><b>Conditioning.</b> Each pulse takes enough raw bits that bits × claimed min-entropy ≥ 512 + 64 (632 or 640 bits) and hashes them with SHA3-512, a 90B "vetted conditioning component". Slices that trip a health alarm are discarded before commitment.</li>
    <li><b>Commitment.</b> All slices are hashed into a Merkle tree. The root, the hourly schedule, the IBM job ID and the health report hash are signed with ML-DSA-65 and published <i>before</i> any pulse from the batch. The operator can't later swap, reorder or cherry-pick bits.</li>
    <li><b>Pulse.</b> At each scheduled hour one slice is revealed with its Merkle proof. <code>output = SHA3-512("collapse-pulse-v1" ‖ index ‖ previous_output ‖ SHA3-512(raw) ‖ drand_randomness)</code>, where drand is the League of Entropy quicknet round at that time. The record is signed with ML-DSA-65. The output excludes the signature, so ML-DSA's randomized signing can't be used to grind outputs. A GitHub Action publishes due pulses from the committed pool; no QPU calls happen in CI.</li>
  </ol>
  <h2 id="trust">Trust model, plainly</h2>
  <p>You are trusting that <b>IBM's hardware and job records are genuine</b> and that <b>the operator (Forrest Jones) ran the harvest honestly</b>, i.e. that the committed bits really are the measurement results of the cited jobs. The signature proves who published a pulse and that it hasn't changed; it does not prove where the bits came from.</p>
  <p>What limits the damage if that trust is misplaced: the bits were committed before use (no cherry-picking), and every output mixes in drand, which the operator can't predict or control. So <b>a draw's outcome is unpredictable to everyone, including the operator, until the pulse time, as long as either the quantum source or drand is honest</b>. The operator could, in principle, refuse to publish a pulse; the fixed schedule and the hash chain make any gap obvious.</p>
  <h2 id="ibm">About the IBM job IDs</h2>
  <p>Each pulse names the IBM Quantum job and backend its bits came from, and the batch records the job's timestamps and QPU charge. Job details and results are visible to the account owner on the IBM Quantum Platform (quantum.cloud.ibm.com → Workloads, searchable by job ID) and through <code>QiskitRuntimeService().job(job_id)</code>. They are not publicly viewable by third parties, so for outsiders the job ID is an audit pointer and not a proof. An auditor given access can match the raw bits to the job result.</p>
  <h2 id="not">What this is not</h2>
  <p>This is <b>not device-independent certified randomness</b>. In March 2025, a team from JPMorganChase, Quantinuum, Argonne and Oak Ridge national laboratories and UT Austin published in <i>Nature</i> a protocol in which a client sends hard-to-simulate random circuits to an untrusted 56-qubit Quantinuum H2-1 trapped-ion computer and verifies the samples with cross-entropy benchmarking against supercomputer runs and response-time limits, certifying 71,313 bits of entropy against a restricted adversary model (M. Liu et al., "Certified randomness using a trapped-ion quantum processor," <i>Nature</i> 640, 343–348 (2025), <a href="https://doi.org/10.1038/s41586-025-08737-1">doi:10.1038/s41586-025-08737-1</a>). Collapse does none of that: a Hadamard-and-measure circuit is trivial to simulate, so its outputs can't prove they came from a quantum computer. Collapse is a transparent, auditable, quantum-sourced beacon with honest documentation, built on a free plan.</p>
  <h2>How it compares</h2>
  <div class="table-wrap"><table><thead><tr><th></th><th>Entropy source</th><th>Publicly verifiable</th><th>Post-quantum signatures</th><th>Cost</th></tr></thead><tbody>
    <tr><td><b>Collapse</b></td><td>IBM superconducting qubits + drand mix</td><td>Chain, signature, Merkle commitment, health tests, drand BLS, in-browser</td><td>ML-DSA-65 (FIPS 204)</td><td>Free, open source</td></tr>
    <tr><td><a href="https://csrc.nist.gov/projects/interoperable-randomness-beacons">NIST Randomness Beacon</a></td><td>Two or more hardware RNGs hashed together (Intel CPU RNG + HSM RNG)</td><td>Hash chain, RSA signatures, precommitment; a pulse every 60 s</td><td>No (RSA)</td><td>Free public service</td></tr>
    <tr><td><a href="https://drand.love">drand</a> (League of Entropy)</td><td>Threshold BLS across many independent operators</td><td>Yes, strongly (no single trusted party)</td><td>No (BLS12-381)</td><td>Free public service</td></tr>
    <tr><td><a href="https://www.random.org">RANDOM.ORG</a></td><td>Atmospheric noise</td><td>Signed results via its API; no public chain</td><td>No</td><td>Free tier and paid plans</td></tr>
    <tr><td><a href="https://www.quantinuum.com/products-solutions/quantum-origin">Quantinuum Quantum Origin</a></td><td>Quantum-seeded extractor for on-prem RNGs</td><td>Vendor-validated; not a public beacon</td><td>n/a (feeds key generation)</td><td>Commercial</td></tr>
  </tbody></table></div>
  <p class="muted">drand is the gold standard for trust minimization because no single operator can bias it. Collapse's pitch is different: quantum-sourced entropy, post-quantum signatures, and draw tooling on top, while borrowing drand's unpredictability.</p>
</section>
"""

if __name__ == "__main__":
    page("index.html", "Collapse · verifiable quantum randomness beacon", "home", HOME)
    page("draw.html", "Fair draw · Collapse", "draw", DRAW)
    page("verify.html", "Verify · Collapse", "verify", VERIFY)
    page("archive.html", "Pulse archive · Collapse", "archive", ARCHIVE)
    page("how.html", "How it works & trust model · Collapse", "how", HOW)
    print("built pages")
