# Collapse: fair draws from wavefunction collapse

[![CI](https://github.com/Forrest-Jones/collapse/actions/workflows/ci.yml/badge.svg)](https://github.com/Forrest-Jones/collapse/actions/workflows/ci.yml)
[![Beacon](https://github.com/Forrest-Jones/collapse/actions/workflows/beacon.yml/badge.svg)](https://github.com/Forrest-Jones/collapse/actions/workflows/beacon.yml)

**Live:** https://forrest-jones.github.io/collapse/

Collapse is a public randomness beacon and fair-draw toolkit. Its entropy comes from real qubit measurements on IBM quantum computers. Every hour it publishes a 512-bit value with these properties:

- **Quantum-sourced.** It is distilled from Hadamard-and-measure runs on 156-qubit IBM Heron processors (`ibm_kingston`, `ibm_marrakesh`). Each pulse names the IBM job ID its bits came from.
- **Health-tested.** Every qubit is screened with NIST SP 800-90B tests. A conservative min-entropy claim sets how many raw bits go into each SHA3-512 conditioning step.
- **Committed in advance.** The raw bits for all ~45,000 future pulses are locked into a signed Merkle root at harvest time, so nothing can be cherry-picked later.
- **Unpredictable to the operator too.** Each output mixes in the [drand](https://drand.love) League of Entropy round for that moment.
- **Chained and post-quantum signed.** Each pulse embeds the previous output and is signed with **ML-DSA-65 (NIST FIPS 204)**.
- **Recomputable.** Winners, shuffles, dice, lottery numbers and ranges come deterministically from a pulse. Anyone can re-run them with the Python CLI, the Node CLI, or in the browser.

## Use cases

| Who | What they get |
|---|---|
| Sweepstakes, giveaways, raffles | Commit the entrant list's fingerprint, name a future pulse, then publish a link anyone can use to re-run the pick |
| Crypto drops, NFT mints, allowlists | Winner selection, trait assignment or mint order from a public, chained, quantum-seeded value |
| Games and esports | Tournament seeding, brackets, loot tables and map picks that players can audit |
| Audits and compliance | Random sampling of transactions, records or inspections with a documented, reproducible seed |
| Civic and committee selection | Juries, panels or lotteries where "we picked randomly" has to hold up |

## How a draw works

1. **Commit.** Open the [draw page](https://forrest-jones.github.io/collapse/draw.html) or the CLI. Pick the draw type and a pulse that hasn't happened yet (the page suggests the next safe one). Publish the commitment: the entries fingerprint (SHA3-256) plus the draw spec, or the share link.
2. **Reveal.** When the pulse publishes, anyone recomputes the result:
   `seed = SHA3-256("collapse-draw-v1" || canonical(spec) || pulse.output_value)`.
   Integers come from SHA3-256 in counter mode with 64-bit rejection sampling, so there is no modulo bias. Shuffles use Fisher–Yates.

```bash
pip install git+https://github.com/Forrest-Jones/collapse
collapse commit entrants.txt                         # fingerprint to publish beforehand
collapse draw winners --pulse 42 --winners 3 --label "December giveaway" --entries entrants.txt
collapse draw dice --pulse 42 --sides 20 --count 2
collapse draw lottery --pulse 42 --pick 6 --max 49
```

## Verify it yourself

```bash
collapse verify                         # whole chain from the live site, key pinned by id
collapse verify --source docs --online  # local copy; also re-fetches every drand round
node web/verify-cli.mjs                 # Node verifier, includes drand BLS signature checks
```

The [verify page](https://forrest-jones.github.io/collapse/verify.html) runs the same checks in your browser. It uses [noble-post-quantum](https://github.com/paulmillr/noble-post-quantum) for ML-DSA and [noble-curves](https://github.com/paulmillr/noble-curves) for BLS.

Each pulse check covers:
- the ML-DSA-65 signature and key id
- the link to the previous output
- the time against the committed schedule
- the Merkle proof of the raw bits against the signed batch root
- the repetition count test on the revealed bits
- `local_random_value == SHA3-512(raw)`
- the drand round for that time and its BLS signature
- the recomputed `output_value`

Each batch check covers its ML-DSA signature, the health report hash, and the entropy accounting.

## The data so far

| Batch | Processor | IBM job ID | Shots × qubits | Accepted qubits | QPU time | Min-entropy claim (bits/bit) | Pulses committed |
|---|---|---|---|---|---|---|---|
| b001 | `ibm_kingston` | `dc73j35hdvas73btc9jg` | 100,000 × 156 | 149 | 28 s | 0.922 (stream MCV 0.996, Markov 0.998) | 23,572 (hourly from 2026-12-01 04:00 UTC) |
| b002 | `ibm_marrakesh` | `dc73jpeq4uuc73acgqkg` | 100,000 × 156 | 138 | 29 s | 0.903 (stream MCV 0.986, Markov 0.987) | 21,561 (follows b001) |

The two jobs harvested 31.2 million raw bits with 57 seconds of IBM Open Plan QPU time. Qubits below 0.9 bits of min-entropy per bit were discarded, mostly because of readout bias toward 0. RCT and APT ran at α = 2⁻²⁰. A few 632-bit slices had a run at or above the RCT cutoff, which is the expected false-alarm rate on ~10⁷ samples. Those slices were dropped before commitment. Full reports are in [`docs/batches/`](docs/batches).

## Pulse format

Collapse pulses follow the spirit of the NIST Beacon 2.0 format. Every field is canonical JSON: sorted keys, no floats.

```text
index, time, batch_id
source        IBM job_id, backend, stream bit offset, shot range
raw_hex       revealed raw qubit bits (632 or 640 bits)
merkle_proof  path to the batch's signed Merkle root
health        repetition count on the revealed bits
local_random_value = SHA3-512(raw)
drand         quicknet round, randomness, BLS signature
previous_output
output_value = SHA3-512("collapse-pulse-v1" || u64(index) || previous_output || local_random_value || drand.randomness)
public_key_id = SHA3-256(ML-DSA-65 public key)
signature     ML-DSA-65 over every other field
```

`output_value` excludes the signature, so ML-DSA's randomized signing can't be used to grind outputs.

## Trust model and what this is *not*

**You trust IBM's hardware and job records, and you trust that the operator harvested honestly.** The signature proves who published a pulse and that it hasn't been altered. It does not prove the bits came from a quantum computer. IBM job details and results are visible only to the account owner, in the IBM Quantum Platform workloads view or through `QiskitRuntimeService().job(job_id)`. For outsiders the job ID is an audit pointer, not a proof.

Two things limit what a dishonest operator could do:
- The bits are committed before use, so they can't be cherry-picked.
- Every output mixes in drand, which nobody can predict before its round.

So **as long as either the quantum source or drand is honest, nobody can predict an output before its time, including the operator.** Skipping a pulse would be obvious, because the schedule is fixed and the outputs are hash-chained.

**This is not device-independent certified randomness.** M. Liu et al., "Certified randomness using a trapped-ion quantum processor," *Nature* **640**, 343–348 (2025), [doi:10.1038/s41586-025-08737-1](https://doi.org/10.1038/s41586-025-08737-1), is a JPMorganChase, Quantinuum, Argonne, Oak Ridge and UT Austin collaboration. In it, a client sent hard-to-simulate random circuits to an untrusted 56-qubit Quantinuum H2-1. It checked the returned samples with cross-entropy benchmarking against supercomputer runs and with response-time limits. That certified 71,313 bits of entropy against a restricted adversary model. Collapse's Hadamard circuit is trivial to simulate classically, so its outputs cannot prove their quantum origin. The health tests are a subset of SP 800-90B estimators, not a formal entropy-source validation.

## How it compares

| | Entropy source | Public verification | Post-quantum signatures | Notes |
|---|---|---|---|---|
| **Collapse** | IBM superconducting qubits, mixed with drand | Chain, ML-DSA signature, Merkle pre-commitment, health tests, drand BLS, in-browser | Yes (ML-DSA-65) | Open source and free. Includes draw tooling. Trusts one operator plus IBM |
| [NIST Randomness Beacon 2.0](https://csrc.nist.gov/projects/interoperable-randomness-beacons) | Two or more hardware RNGs hashed together | Hash chain, RSA signatures, precommitment | No (RSA) | A pulse every 60 s. Trusts NIST |
| [drand / League of Entropy](https://drand.love) | Threshold BLS across many independent operators | Strong: no single party can bias or predict it | No (BLS12-381) | The gold standard for trust minimization. Collapse mixes it in |
| [RANDOM.ORG](https://www.random.org) | Atmospheric noise | Signed API results, no public chain | No | Free tier plus paid plans |
| [Quantinuum Quantum Origin](https://www.quantinuum.com/products-solutions/quantum-origin) | Quantum-computer-seeded randomness extractor | Vendor validation, not a public beacon | n/a | Commercial product for on-prem RNG and key generation |

## Repository layout

```text
collapse/           Python package: harvest (IBM), health (SP 800-90B), batch (commit), publish, verify, cli
web/src/core.js     browser/Node verifier and draw engine (mirrors collapse/core.py)
web/verify-cli.mjs  Node CLI verifier
docs/               GitHub Pages site, pulses/, batches/, keys/mldsa65.pub
pool/               AES-256-GCM-encrypted committed raw bits for future pulses
tests/              pytest suite and cross-implementation vectors
tools/build_site.py generates the HTML pages
```

### Operating it

- `collapse harvest --shots 100000` runs on the operator's machine with an IBM Quantum account saved through `QiskitRuntimeService.save_account`. It needs the `[harvest]` extra.
- `collapse batch ...` commits a new batch.
- The hourly **Beacon** workflow runs `collapse publish` from the encrypted pool. It uses two repository secrets, the ML-DSA signing key and the pool key, and makes no QPU calls.

Secrets, raw harvests and the IBM credential never enter the repo.

## License

MIT © Forrest Jones. Quantum data comes from IBM Quantum hardware under the IBM Quantum Open Plan. Not affiliated with or endorsed by IBM, NIST, Quantinuum, or the drand project.
