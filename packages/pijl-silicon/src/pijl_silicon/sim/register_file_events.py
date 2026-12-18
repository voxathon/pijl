"""Persistent own-engine register-file events and tri-state ngspice comparison.

The independent ngspice runner never supplies state or expected values to the
pijl simulator. Raw level mismatches remain visible. Under binding directive
841f18ad74, an actual pijl X read from a storage bit before any write/reset/
initialising event is POWERUP-UNDEFINED: neither AGREE nor RED. Eligibility is
computed independently from stimulus/design history, never from either value.
"""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
from typing import Any, Mapping, Sequence

from .mapped import MappedDesignSimulator
from .register_file_contract import (
    DIRECTIVE_REASON,
    DIRECTIVE_SHA,
    compare_exact_reads,
    powerup_undefined_eligibility,
)

SCHEMA = "pijl-silicon-mapped-register-file-events/1"
COMPARISON_SCHEMA = "pijl-silicon-mapped-register-file-ngspice-comparison/2"
ENVELOPE_SCHEMA = "pijl-silicon-register-file-independent-envelope/2"
CLASS_AGREE = "AGREE"
CLASS_POWERUP_UNDEFINED = "POWERUP-UNDEFINED"
CLASS_RED = "RED"


def candidate_events(document_path: str | Path, events: Sequence[Mapping[str, Any]], *,
                     pdk_root: str | Path = "/opt/pdks", event_period_s: float = 10e-9,
                     sample_offset_s: float = 5e-9) -> dict[str, Any]:
    """Run exactly one persistent own-engine design and retain every output."""
    path = Path(document_path)
    document = json.loads(path.read_text())
    simulator = MappedDesignSimulator(document, pdk_root=pdk_root)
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
    """Compare settled levels, retaining raw mismatches and tri-state dispositions.

    ``AGREE`` means exact switch/analog level agreement only.
    ``POWERUP-UNDEFINED`` is compatible with any analog value but is not agree.
    Every other mismatch is ``RED``. Architectural X-after-initialisation and
    wrong binary power-up values are separately rejected by compare_exact_reads.
    """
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
    powerup_undefined = []
    red = []
    dispositions = []
    agree_count = 0
    eligibility_error = None
    try:
        eligible = powerup_undefined_eligibility(candidate)
    except (KeyError, TypeError, ValueError) as exc:
        eligible = {}
        eligibility_error = f"{type(exc).__name__}: {exc}"
    for index, (switch, analog) in enumerate(zip(candidate["measured"], reference["measured"])):
        if switch["index"] != index or analog["index"] != index or switch["inputs"] != analog["inputs"]:
            raise ValueError(f"event {index}: indices/inputs differ")
        if not math.isclose(switch["sample_time_s"], index * candidate["event_period_s"] + candidate["sample_offset_s"], rel_tol=1e-12, abs_tol=1e-18):
            raise ValueError(f"event {index}: sample time differs")
        for label in candidate["observations"]:
            actual = switch["observed"][label]
            voltage = analog["observed_volts"][label]
            expected = "0" if voltage < low else "1" if voltage > high else "X"
            raw_mismatch = actual != expected
            entry = {"event": index, "pin": label, "switch": actual,
                     "reference_volts": voltage, "reference_level": expected,
                     "raw_level_mismatch": raw_mismatch}
            if actual == "X" and (index, label) in eligible:
                classification = CLASS_POWERUP_UNDEFINED
                reason = DIRECTIVE_REASON
                entry["history"] = dict(eligible[(index, label)])
            elif not raw_mismatch:
                classification = CLASS_AGREE
                reason = "exact switch/analog settled-level agreement"
                agree_count += 1
            else:
                classification = CLASS_RED
                reason = ("X is not POWERUP-UNDEFINED after a write/reset/initialising event"
                          if actual == "X" else "switch/analog binary or unknown level mismatch")
            entry["classification"] = classification
            entry["reason"] = reason
            entry["directive_sha256"] = DIRECTIVE_SHA if classification == CLASS_POWERUP_UNDEFINED else None
            dispositions.append(entry)
            if classification == CLASS_POWERUP_UNDEFINED:
                powerup_undefined.append(entry)
            if raw_mismatch:
                mismatches.append(entry)
                if classification == CLASS_RED:
                    red.append(entry)
    return {
        "schema": COMPARISON_SCHEMA,
        "analysis": "settled-levels-only-not-delay-waveform-or-analog-power-up-agreement",
        "directive_sha256": DIRECTIVE_SHA,
        "directive_reason": DIRECTIVE_REASON,
        "disposition": "NEW directive-841f18ad74 entries; original RED evidence 79bbca3d47 is unchanged",
        "original_red_evidence_commit": "79bbca3d476a5447b1f510582cb1d202ff6f8e92",
        "eligibility_source": "stimulus and design write/reset/initialising history only; never values or analog initialization metadata",
        "eligibility_error": eligibility_error,
        "thresholds_volts": {"low_below": low, "high_above": high},
        "sample_count": len(dispositions),
        "agree_count": agree_count,
        "powerup_undefined_count": len(powerup_undefined),
        "red_count": len(red),
        "dispositions": dispositions,
        "powerup_undefined": powerup_undefined,
        "red": red,
        "mismatch_count": len(mismatches),
        "mismatches": mismatches,
        "all_levels_match": not mismatches,
        "raw_comparison_preserved": True,
        "analog_power_up_parity_claimed": False,
        "all_candidate_events_converged": candidate["ok"],
        "ok": not red and candidate["ok"] and bool(dispositions),
    }


def compare_files(design: str | Path, events_path: str | Path, *,
                  pdk_root: str | Path = "/opt/pdks", ngspice: str = "ngspice",
                  timeout_s: float = 300.0, evidence: Path | None = None) -> dict[str, Any]:
    """Run own engine first, then generate independent measurements and compare."""
    from .register_file_ngspice import reference
    events = json.loads(Path(events_path).read_text())
    candidate = candidate_events(design, events, pdk_root=pdk_root)
    independent = reference(json.loads(Path(design).read_text()), events,
                            root=pdk_root, executable=ngspice,
                            timeout_s=timeout_s, evidence=evidence)
    comparison = compare_levels(candidate, independent) if independent["valid"] else None
    architectural = compare_exact_reads(candidate)
    # ``agree`` deliberately excludes POWERUP-UNDEFINED. ``ok`` means the
    # bounded comparison has no RED and no architectural/convergence failure.
    agree = bool(independent["valid"] and comparison and comparison["all_levels_match"]
                 and architectural["ok"] and candidate["ok"])
    ok = bool(independent["valid"] and comparison and comparison["ok"]
              and architectural["ok"])
    return {"schema": ENVELOPE_SCHEMA,
            "family": candidate["family"], "design": candidate["design"],
            "directive_sha256": DIRECTIVE_SHA,
            "reference_valid": independent["valid"],
            "agree": agree,
            "ok": ok,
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
    print(json.dumps({key: report[key] for key in
                      ("schema", "family", "design", "reference_valid", "agree", "ok")},
                     sort_keys=True))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
