"""Persistent own-engine mapped register-file events and strict level comparison.

The independent ngspice runner is separate: it never supplies state or expected
values to :class:`MappedDesignSimulator`.  Power-up X is preserved and compared
as a real observation.  Analog operating-point initialization is separately
identified as a contract incompatibility; it is never converted to X.
"""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
from typing import Any, Mapping, Sequence

from .mapped import MappedDesignSimulator
from .register_file_contract import compare_exact_reads, pre_write_unknown

SCHEMA = "pijl-silicon-mapped-register-file-events/1"
COMPARISON_SCHEMA = "pijl-silicon-mapped-register-file-ngspice-comparison/1"


def candidate_events(document_path: str | Path, events: Sequence[Mapping[str, Any]], *,
                     pdk_root: str | Path = "/opt/pdks", event_period_s: float = 10e-9,
                     sample_offset_s: float = 5e-9) -> dict[str, Any]:
    """Run exactly one persistent own-engine design and retain every output."""
    path = Path(document_path)
    document = json.loads(path.read_text())
    simulator = MappedDesignSimulator(document, pdk_root=pdk_root)
    # Output order is the mapped design's scalar output-net order, shared with
    # the independent deck generator through these labels (not through state).
    labels = [raw["pin"] for net in document["nets"] for raw in net.get("loads", ())
              if "cell" not in raw]
    rows = []
    for index, event in enumerate(events):
        result = simulator.step(event)
        rows.append({"index": index, "inputs": dict(event),
                     "converged": result["converged"],
                     "observed": {label: result["outputs"][label] for label in labels},
                     "sample_time_s": index * event_period_s + sample_offset_s})
    return {"schema": SCHEMA, "family": document["pdk"], "design": document["name"],
            "design_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            "cell_count": len(document["cells"]),
            "inputs": [dict(event) for event in events],
            "observations": labels, "event_period_s": event_period_s,
            "sample_offset_s": sample_offset_s, "measured": rows,
            "power_up": "explicit-X",
            "ok": all(row["converged"] for row in rows)}


def compare_levels(candidate: Mapping[str, Any], reference: Mapping[str, Any]) -> dict[str, Any]:
    """Compare all events at the common 0.2/0.8 VDD thresholds, including X."""
    if candidate.get("schema") != SCHEMA or reference.get("valid") is not True:
        raise ValueError("valid own-engine candidate and independent reference are required")
    for field in ("family", "design", "observations", "inputs", "event_period_s", "sample_offset_s"):
        if candidate.get(field) != reference.get(field):
            raise ValueError(f"candidate/reference {field} differ")
    if len(candidate["measured"]) != len(reference["measured"]):
        raise ValueError("event count differs")
    low = 0.2 * reference["supply_volts"]
    high = 0.8 * reference["supply_volts"]
    mismatches = []
    incompatible = []
    unresolved = []
    compared = 0
    for index, (switch, analog) in enumerate(zip(candidate["measured"], reference["measured"])):
        if switch["index"] != index or analog["index"] != index or switch["inputs"] != analog["inputs"]:
            raise ValueError(f"event {index}: indices/inputs differ")
        if not math.isclose(switch["sample_time_s"], index * candidate["event_period_s"] + candidate["sample_offset_s"], rel_tol=1e-12, abs_tol=1e-18):
            raise ValueError(f"event {index}: sample time differs")
        for label in candidate["observations"]:
            actual = switch["observed"][label]
            voltage = analog["observed_volts"][label]
            expected = "0" if voltage < low else "1" if voltage > high else "X"
            compared += 1
            if actual != expected:
                mismatch = {"event": index, "pin": label, "switch": actual,
                            "reference_volts": voltage, "reference_level": expected}
                # Classification is independent of the strict raw comparison.
                # A deterministic binary analog level never becomes expected X.
                initialization = reference.get("analog_initialization") or {}
                initialized = (
                    initialization.get("kind") == "ngspice-transient-operating-point"
                    and initialization.get("transient_uic") is False
                    and initialization.get("node_initial_conditions_injected") is False
                )
                reason = "analog initialization is not an explicit-X power-up contract"
                if actual == "X" and initialized and pre_write_unknown(candidate, index, label):
                    mismatch["classification"] = "contract_incompatibility"
                    mismatch["reason"] = reason
                    incompatible.append(mismatch)
                else:
                    mismatch["classification"] = "unresolved_mismatch"
                    mismatch["reason"] = reason if actual == "X" else "switch/analog level mismatch"
                    unresolved.append(mismatch)
                mismatches.append(mismatch)
    all_incompatible = not unresolved
    return {"schema": COMPARISON_SCHEMA,
            "analysis": "settled-levels-only-not-delay-waveform-or-analog-power-up-agreement",
            "thresholds_volts": {"low_below": low, "high_above": high},
            "sample_count": compared, "mismatch_count": len(mismatches),
            "mismatches": mismatches, "all_levels_match": not mismatches,
            "raw_comparison_preserved": True,
            "contract_incompatibility_count": len(incompatible),
            "contract_incompatibilities": incompatible,
            "unresolved_mismatch_count": len(unresolved),
            "unresolved_mismatches": unresolved,
            "all_differences_classified_as_contract_incompatible": all_incompatible,
            "compatible_settled_levels_match": not unresolved and compared > 0,
            "analog_power_up_parity_claimed": False,
            "all_candidate_events_converged": candidate["ok"]}


def compare_files(design: str | Path, events_path: str | Path, *,
                  pdk_root: str | Path = "/opt/pdks", ngspice: str = "ngspice",
                  timeout_s: float = 300.0, evidence: Path | None = None) -> dict[str, Any]:
    """Run own engine first, then generate independent measurements and compare."""
    # Imported lazily so this candidate module itself has no oracle dependency.
    from .register_file_ngspice import reference
    events = json.loads(Path(events_path).read_text())
    candidate = candidate_events(design, events, pdk_root=pdk_root)
    independent = reference(json.loads(Path(design).read_text()), events,
                            root=pdk_root, executable=ngspice,
                            timeout_s=timeout_s, evidence=evidence)
    comparison = compare_levels(candidate, independent) if independent["valid"] else None
    architectural = compare_exact_reads(candidate)
    agree = bool(
        independent["valid"] and architectural["ok"] and comparison
        and comparison["all_candidate_events_converged"]
        and comparison["all_differences_classified_as_contract_incompatible"]
    )
    return {"schema": "pijl-silicon-register-file-independent-envelope/1",
            "family": candidate["family"], "design": candidate["design"],
            "reference_valid": independent["valid"],
            "agree": agree,
            "candidate": candidate, "reference": independent,
            "comparison": comparison,
            "architectural_comparison": architectural,
            "comparison_error": None if comparison else "independent reference invalid"}


def main(argv: list[str] | None = None) -> int:
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("design", type=Path)
    parser.add_argument("events", type=Path)
    parser.add_argument("--pdk-root", type=Path, default=Path("/opt/pdks"))
    parser.add_argument("--ngspice", default="ngspice")
    parser.add_argument("--timeout", type=float, default=300.0)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--evidence", type=Path)
    args = parser.parse_args(argv)
    report = compare_files(args.design, args.events, pdk_root=args.pdk_root,
                           ngspice=args.ngspice, timeout_s=args.timeout,
                           evidence=args.evidence)
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n")
    print(json.dumps({key: report[key] for key in ("schema", "family", "design", "reference_valid", "agree")}, sort_keys=True))
    return 0 if report["reference_valid"] and report["agree"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
