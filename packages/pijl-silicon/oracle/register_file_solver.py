#!/usr/bin/env python3
"""Run the independent mapped register-file deck with explicit IHP solver settings.

This is an oracle execution adapter, not a simulator comparator.  The deck
builder and strict parser remain the independent implementations in
``pijl_silicon.sim.register_file_ngspice``; no candidate engine state or result
is read here.  Only IHP needs the adapter: ngspice 44.2's default Sparse 1.3
solver stalls in dynamic gmin stepping on the 1080-cell register file, while
the installed KLU build completes.  KLU still diagnoses a singular OSDI
internal node at the default 1e-12 S gmin.  The standard, smaller 1e-13 S gmin
is explicit so that warning remains a failure rather than being filtered.

No model, PDK, connectivity, event, initialization, observation, threshold or
level-comparison rule is changed.  In particular this retains ordinary
operating-point initialization (no uic/.ic), so POWERUP-UNDEFINED eligibility
is still decided separately from design/write history.

Example:
  PDK_ROOT=/opt/pdks PYTHONPATH=src python3 oracle/register_file_solver.py \
    designs/register_file/v3/ihp-sg13g2.json events.json \
    --report /tmp/ihp-reference.json --evidence /tmp/ihp-reference
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
from typing import Any, Mapping, Sequence

from pijl_silicon.sim.register_file_ngspice import (
    SCHEMA, _variant, make_deck as make_unadapted_deck, parse_output,
)

# These are numerical solver controls, not model or accuracy/tolerance changes.
# Keep both visible in the deck and metadata; never suppress ngspice warnings.
IHP_OPTIONS = (".option klu", ".option gmin=1e-13")


def make_deck(document: Mapping[str, Any], events: Sequence[Mapping[str, Any]], *,
              root: str | Path = "/opt/pdks", event_period_s: float = 10e-9,
              sample_offset_s: float = 5e-9, edge_s: float = 1e-12,
              osdi_root: str | Path = "/opt/ihp-osdi") -> tuple[str, dict[str, Any]]:
    """Return the unchanged independent deck plus explicit IHP solver controls."""
    deck, metadata = make_unadapted_deck(
        document, events, root=root, event_period_s=event_period_s,
        sample_offset_s=sample_offset_s, edge_s=edge_s, osdi_root=osdi_root)
    metadata = dict(metadata)
    metadata["unadapted_deck_sha256"] = hashlib.sha256(deck.encode()).hexdigest()
    if metadata["family"] == "ihp-sg13g2":
        anchor = ".control\nset noaskquit\n"
        if deck.count(anchor) != 1:
            raise ValueError("independent deck control anchor is absent or ambiguous")
        deck = deck.replace(anchor, anchor + "\n".join(IHP_OPTIONS) + "\n", 1)
        metadata["ngspice_solver"] = {
            "linear_solver": "KLU", "gmin_siemens": 1e-13,
            "reason": "Sparse 1.3 timeout; default gmin singular OSDI internal node",
        }
    else:
        metadata["ngspice_solver"] = {"linear_solver": "ngspice default"}
    return deck, metadata


def reference(document: Mapping[str, Any], events: Sequence[Mapping[str, Any]], *,
              root: str | Path = "/opt/pdks", executable: str = "ngspice",
              timeout_s: float = 300.0, evidence: Path | None = None,
              osdi_root: str | Path = "/opt/ihp-osdi") -> dict[str, Any]:
    """Execute the adapted deck and retain the original fail-closed parser."""
    started = time.monotonic()
    deck, metadata = make_deck(document, events, root=root, osdi_root=osdi_root)
    family = metadata["family"]
    variant = _variant(Path(root), family)
    cwd = variant if family == "gf180mcu" else None
    command = [executable, "-b"]
    returncode: int | None = None
    timed_out = False
    errors: list[str] = []
    text = ""
    with tempfile.TemporaryDirectory(prefix="pijl-oracle-mapped-ngspice-") as temporary:
        path = Path(temporary) / "reference.cir"
        path.write_text(deck, encoding="utf-8")
        command.append(str(path))
        try:
            run = subprocess.run(command, cwd=cwd, env=os.environ.copy(), text=True,
                                 stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                 timeout=timeout_s, check=False)
            text, returncode = run.stdout, run.returncode
        except subprocess.TimeoutExpired as exc:
            timed_out = True
            raw = exc.stdout or ""
            text = raw.decode(errors="replace") if isinstance(raw, bytes) else raw
            errors = [f"ngspice exceeded {timeout_s} s; no observations are valid"]
        except OSError as exc:
            errors = [f"{type(exc).__name__}: {exc}"]
        if returncode is not None and not timed_out:
            parsed = parse_output(text, metadata)
            errors += parsed["errors"]
            if returncode != 0:
                errors.append(f"ngspice exit status {returncode}")
        else:
            parsed = {"measured": []}
        if evidence:
            evidence.mkdir(parents=True, exist_ok=True)
            (evidence / "reference.cir").write_text(deck, encoding="utf-8")
            (evidence / "ngspice.stdout.txt").write_text(text, encoding="utf-8")
            (evidence / "command.json").write_text(json.dumps(
                {"command": command, "cwd": str(cwd), "timeout_s": timeout_s}, indent=2) + "\n",
                encoding="utf-8")
    return {**metadata, "schema": SCHEMA,
            "valid": returncode == 0 and not timed_out and not errors,
            "errors": errors, "measured": parsed["measured"], "command": command,
            "cwd": str(cwd), "returncode": returncode, "timed_out": timed_out,
            "elapsed_s": time.monotonic() - started,
            "deck_sha256": hashlib.sha256(deck.encode()).hexdigest(),
            "output_sha256": hashlib.sha256(text.encode()).hexdigest(),
            "output_tail": text[-50000:]}


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("design", type=Path)
    parser.add_argument("events", type=Path, help="JSON array of complete input mappings")
    parser.add_argument("--pdk-root", type=Path,
                        default=Path(os.environ.get("PDK_ROOT", "/opt/pdks")))
    parser.add_argument("--ngspice", default=shutil.which("ngspice") or "ngspice")
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--evidence", type=Path)
    parser.add_argument("--timeout", type=float, default=300.0)
    args = parser.parse_args(argv)
    report = reference(json.loads(args.design.read_text()),
                       json.loads(args.events.read_text()), root=args.pdk_root,
                       executable=args.ngspice, timeout_s=args.timeout,
                       evidence=args.evidence)
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2, sort_keys=True,
                                      allow_nan=False) + "\n")
    print(json.dumps({key: report[key] for key in
                      ("family", "design", "valid", "errors", "elapsed_s",
                       "deck_sha256", "output_sha256")}, sort_keys=True))
    return 0 if report["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
