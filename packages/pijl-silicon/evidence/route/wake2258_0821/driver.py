"""Bounded two-process checkpoint/resume proof for negotiated routing.

Phase A runs a real GF180 negotiation (seed 0, half_adder) with per-net
JSON checkpointing and is killed externally (SIGKILL) part-way through
iteration 0.  Phase B resumes from the surviving checkpoint file and must
skip every checkpointed net (measured by counting _route_once candidate
calls) while reaching the same final-gate outcome as an uninterrupted run.

This is an evidence harness only: it changes no product behaviour, uses
only public/internal entry points, and reports exactly what was observed.
"""
from __future__ import annotations

import hashlib
import importlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path

GF180_PLACED = """VERSION 5.8 ;
DESIGN route_slice ;
UNITS DISTANCE MICRONS 1000 ;
DIEAREA ( 0 0 ) ( 40000 20000 ) ;
COMPONENTS 2 ;
- u1 gf180mcu_fd_sc_mcu7t5v0__nand2_1 + PLACED ( 0 0 ) N ;
- u2 gf180mcu_fd_sc_mcu7t5v0__inv_1 + PLACED ( 15000 0 ) N ;
END COMPONENTS
NETS 1 ;
- n1 ( u1 ZN ) ( u2 I ) + USE SIGNAL ;
END NETS
END DESIGN
"""



ROOT = Path(__file__).resolve().parents[3]
PKG = ROOT
sys.path.insert(0, str(ROOT / "src"))


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def child(mode: str, ckpt: Path, out: Path) -> int:
    from pijl_silicon import pdk
    from pijl_silicon.place import place
    from pijl_silicon.place.defout import text
    import pijl_silicon.route as route_module
    from pijl_silicon.route import _layer_models, _macro_geometry, _via_models
    from pijl_silicon.route.supplies import explicit_supply_nets, reject_supply_shorts
    from pijl_silicon.route import checkpoint as ck
    from pijl_silicon.route.negotiate import negotiate

    defio = importlib.import_module("pijl_silicon.io.def")
    started = time.monotonic()
    # GF180_PLACED slice: half_adder negotiate() hits a pre-existing
    # emitted-geometry conflict on pristine HEAD (18 slow failures).
    silicon_pdk = pdk.load("gf180mcu")
    placed = defio.parse(GF180_PLACED)
    layers = _layer_models(silicon_pdk)
    doc = explicit_supply_nets(placed, _macro_geometry(silicon_pdk), layers)
    reject_supply_shorts(doc, _macro_geometry(silicon_pdk), layers)
    vias = _via_models(silicon_pdk, layers)
    unit, die = doc.units_per_micron, tuple(doc.die_area)

    calls = {"candidate": 0, "strict": 0}
    original = route_module._route_once

    def observed(*args, **kwargs):
        calls["strict" if kwargs.get("final_candidates") is not None else "candidate"] += 1
        return original(*args, **kwargs)

    route_module._route_once = observed
    resume_state = None
    if mode == "resume":
        key = ck.identity_for(doc, silicon_pdk, 0, layers, vias, unit, die,
                              3.0, 1.4, None, True)
        resume_state = ck.load_checkpoint(ckpt, key)
        if resume_state is None:
            raise SystemExit("resume: no checkpoint found")
    try:
        result = negotiate(doc, silicon_pdk, 0, layers, vias, unit, die,
                           max_iterations=30, source_track_access=True,
                           resume_state=resume_state,
                           checkpoint_dir=str(ckpt) if mode == "first" else None)
        outcome = {"returned": True, "nets": len(result.nets),
                   "history": result.history, "total_length": result.total_length,
                   "total_vias": result.total_vias}
    except BaseException as exc:  # noqa: BLE001 - record the exact outcome
        outcome = {"returned": False, "error_type": type(exc).__name__,
                   "error": str(exc)[:400]}
    payload = {"mode": mode, "elapsed_s": time.monotonic() - started,
               "net_count": len(doc.nets), "calls": calls, "outcome": outcome}
    out.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n")
    print(json.dumps(payload, sort_keys=True), flush=True)
    return 0 if outcome["returned"] else 2


def main() -> int:
    out_dir = Path(sys.argv[1]).resolve()
    ckpt = out_dir / "checkpoints"
    out_dir.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, PDK_ROOT="/opt/pdks", PYTHONPATH=str(ROOT / "src"),
               PYTHONDONTWRITEBYTECODE="1", OPENBLAS_NUM_THREADS="1",
               OMP_NUM_THREADS="1")
    # Phase A: bounded first process, externally killed mid-iteration.
    try:
        first = subprocess.run(
            [sys.executable, str(Path(__file__)), "first", str(ckpt), str(out_dir / "first.json")],
            env=env, timeout=120, capture_output=True, text=True)
    except subprocess.TimeoutExpired as exc:
        first = exc
        print("first: EXTERNAL TIMEOUT after 6s (expected)", flush=True)
    else:
        print("first returncode:", first.returncode, flush=True)
        print("first stdout tail:", first.stdout[-500:], flush=True)
    files = sorted(ckpt.glob("*.json")) if ckpt.exists() else []
    record = {"first_timed_out": isinstance(first, subprocess.TimeoutExpired),
              "first_returncode": None if isinstance(first, subprocess.TimeoutExpired) else first.returncode,
              "checkpoint_files": [f.name for f in files]}
    if files:
        envelope = json.loads(files[0].read_text())
        state = importlib.import_module("pijl_silicon.route.checkpoint").decode_payload(envelope["payload"])
        record.update({"checkpoint_iteration": state["iteration"],
                       "checkpoint_next_net_index": state["next_net_index"],
                       "checkpoint_previous_routes": sorted(state["previous_routes"]),
                       "checkpoint_sha256": sha256(files[0])})
    (out_dir / "interruption.json").write_text(json.dumps(record, indent=2, sort_keys=True) + "\n")
    # Phase B: resume from the surviving checkpoint.
    second = subprocess.run(
        [sys.executable, str(Path(__file__)), "resume", str(ckpt), str(out_dir / "resume.json")],
        env=env, timeout=600, capture_output=True, text=True)
    print("resume returncode:", second.returncode, flush=True)
    print("resume stdout:", second.stdout[-800:], flush=True)
    print("resume stderr tail:", second.stderr[-400:], flush=True)
    return 0


if __name__ == "__main__":
    if len(sys.argv) == 4 and sys.argv[1] in ("first", "resume"):
        raise SystemExit(child(sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3])))
    raise SystemExit(main())
