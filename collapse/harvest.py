"""Harvest raw quantum randomness from an IBM Quantum QPU.

Runs a wide Hadamard+measure circuit (every usable qubit prepared in |+>,
then measured in the Z basis) with SamplerV2 on a real backend, and saves:

* raw bitstrings, packed (one row per shot, one column per measured qubit)
* job metadata: job ID, backend, timestamps, shots, QPU seconds
* a calibration snapshot of the measured qubits (T1, T2, readout error)

Requires the optional ``harvest`` extra (qiskit, qiskit-ibm-runtime) and an
IBM Quantum account saved locally with ``QiskitRuntimeService.save_account``.
The API key is never read, printed or written by this module; qiskit loads
it from the user's own config.

Raw output is written OUTSIDE the repository (default ~/.config/collapse/raw)
because unrevealed randomness must stay secret until its pulse is published.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
from pathlib import Path

import numpy as np

DEFAULT_OUT = Path(os.environ.get("COLLAPSE_HOME", Path.home() / ".config" / "collapse")) / "raw"


def _calibration(backend, qubits):
    snap = {"qubits": {}}
    try:
        props = backend.properties()
        snap["last_update"] = str(props.last_update_date)
        for q in qubits:
            def g(name):
                try:
                    return float(props.qubit_property(q, name)[0])
                except Exception:
                    return None
            try:
                ro = float(props.readout_error(q))
            except Exception:
                ro = None
            snap["qubits"][str(q)] = {"t1_s": g("T1"), "t2_s": g("T2"), "readout_error": ro}
    except Exception as e:  # pragma: no cover - depends on IBM API
        snap["error"] = repr(e)
    return snap


def harvest(backend_name: str | None, shots: int, out: Path, tag: str) -> Path:
    from qiskit import QuantumCircuit
    from qiskit.transpiler import generate_preset_pass_manager
    from qiskit_ibm_runtime import QiskitRuntimeService, SamplerV2

    service = QiskitRuntimeService()
    backend = service.backend(backend_name) if backend_name else service.least_busy(operational=True, simulator=False)
    n = backend.num_qubits
    qc = QuantumCircuit(n)
    qc.h(range(n))
    qc.measure_all()
    pm = generate_preset_pass_manager(optimization_level=1, backend=backend, initial_layout=list(range(n)))
    isa = pm.run(qc)
    layout = isa.layout.final_index_layout() if isa.layout else list(range(n))

    sampler = SamplerV2(mode=backend)
    sampler.options.environment.job_tags = [tag]
    submitted = dt.datetime.now(dt.timezone.utc)
    job = sampler.run([isa], shots=shots)
    print(f"submitted {job.job_id()} to {backend.name} ({n} qubits, {shots} shots)", flush=True)
    res = job.result()
    finished = dt.datetime.now(dt.timezone.utc)

    bitstrings = res[0].data.meas.get_bitstrings()
    # bitstring char -1 is clbit 0 -> reverse so column j == clbit j == virtual qubit j
    arr = np.frombuffer("".join(b[::-1] for b in bitstrings).encode(), dtype=np.uint8).reshape(len(bitstrings), n) - ord("0")
    jid = job.job_id()
    out.mkdir(parents=True, exist_ok=True)
    os.chmod(out, 0o700)
    np.save(out / f"{jid}.npy", arr.astype(np.uint8))

    metrics = {}
    try:
        metrics = job.metrics()
    except Exception as e:  # pragma: no cover
        metrics = {"error": repr(e)}
    meta = {
        "job_id": jid,
        "backend": backend.name,
        "num_qubits": n,
        "physical_qubits": [int(x) for x in layout],
        "shots": len(bitstrings),
        "circuit": "H on every qubit, then measure_all (Z basis)",
        "submitted_utc": submitted.isoformat(),
        "finished_utc": finished.isoformat(),
        "qpu_seconds": (metrics.get("usage") or {}).get("qpu_charge_time_seconds"),
        "metrics": metrics,
        "tag": tag,
        "calibration": _calibration(backend, [int(x) for x in layout]),
        "instance_plan": "IBM Quantum Open Plan",
    }
    (out / f"{jid}.json").write_text(json.dumps(meta, indent=2, default=str))
    print(json.dumps({k: meta[k] for k in ("job_id", "backend", "shots", "qpu_seconds", "finished_utc")}), flush=True)
    return out / f"{jid}.json"


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--backend", default=None, help="backend name (default: least busy real QPU)")
    p.add_argument("--shots", type=int, default=100_000)
    p.add_argument("--out", type=Path, default=DEFAULT_OUT)
    p.add_argument("--tag", default="collapse-beacon")
    a = p.parse_args(argv)
    harvest(a.backend, a.shots, a.out, a.tag)


if __name__ == "__main__":
    main()
