"""History-preserving sequential vectors and independent analog comparison.

The candidate is always this package's switch simulator.  An ngspice result is
an optional, independently generated observation input; it is never used to
initialize state, manufacture missing rows, or convert a mismatch into a pass.
Analog samples describe settled logic levels only, not delay agreement.
"""
from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Mapping, Sequence

from .engine import simulate_events
from .event_order import sequential_event_order
from .netlist import Netlist, flatten

CANDIDATE_SCHEMA = "pijl-silicon-sequential-events/1"
REFERENCE_SCHEMA = "pijl-silicon-independent-transient-observations/1"
COMPARISON_SCHEMA = "pijl-silicon-independent-transient-level-comparison/1"


def sequential_events(
    family: str,
    cell: str,
    events: Sequence[Mapping[str, Any]],
    observations: Mapping[str, str], *,
    sample_offsets_s: Sequence[float],
    event_period_s: float,
    pdk_root: str | Path | None = None,
) -> dict[str, Any]:
    """Run one persistent transistor state and retain explicit sample times.

    The first event is power-up, not a reset invented by this function.  The
    sample offsets are metadata shared with the independent analog reference;
    they do not alter the switch-level fixed-point calculation.
    """
    if not events:
        raise ValueError("at least one sequential event is required")
    if not observations or any(not label or not node for label, node in observations.items()):
        raise ValueError("observations require nonempty labels and node names")
    if not math.isfinite(event_period_s) or event_period_s <= 0:
        raise ValueError("event_period_s must be finite and positive")
    offsets = list(sample_offsets_s)
    if not offsets or any(not math.isfinite(t) or t <= 0 or t >= event_period_s for t in offsets):
        raise ValueError("sample offsets must be finite and strictly inside each event period")
    if any(a >= b for a, b in zip(offsets, offsets[1:])):
        raise ValueError("sample offsets must be strictly increasing")
    graph = flatten(Netlist.load(family, root=pdk_root), cell)
    # This is ordering of the same public primary-input event, not analog
    # history injection.  Use the real cell's Liberty statetable as well as its
    # optional ff/latch fields; replacing these with ngspice observations would
    # make the oracle the implementation.
    from .matrix import generated_parts
    _, parts = generated_parts(family)
    part = next((candidate for candidate in parts
                 if any(variant.cell == cell for variant in candidate.variants)), None)
    event_order = sequential_event_order(part) if part is not None else None
    if any(set(event) - set(graph.inputs) for event in events):
        raise ValueError("sequential events may contain only transistor signal inputs")
    if any("time" in event or "inputs" in event for event in events):
        raise ValueError("use plain input mappings; sample times are explicit offsets")
    missing = sorted(set(observations.values()) - set(graph.nets))
    if missing:
        raise ValueError(f"{cell}: observation nets are absent: {missing}")
    result = simulate_events(graph, events, event_order=event_order)
    rows = []
    for index, (event, snapshot) in enumerate(zip(events, result.events)):
        rows.append({
            "index": index,
            "inputs": dict(snapshot.inputs),
            "converged": snapshot.converged,
            "error": snapshot.error,
            "observed": {
                label: {"value": snapshot.nodes[node].value,
                        "strength": snapshot.nodes[node].strength,
                        "source": snapshot.nodes[node].source}
                for label, node in observations.items()
            },
            "samples": [{"time_s": index * event_period_s + offset}
                        for offset in offsets],
        })
    return {
        "schema": CANDIDATE_SCHEMA,
        "analysis": "persistent-switch-history-not-analog-delay",
        "family": family,
        "cell": cell,
        "inputs": list(graph.inputs),
        "observations": [{"label": label, "node": node}
                         for label, node in observations.items()],
        "event_period_s": event_period_s,
        "sample_offsets_s": offsets,
        "measured": rows,
        "ok": all(row["converged"] for row in rows),
    }


def _reference_level(voltage: float, low_volts: float, high_volts: float) -> str:
    if not math.isfinite(voltage):
        return "X"
    if voltage < low_volts:
        return "0"
    if voltage > high_volts:
        return "1"
    return "X"


def compare_transient_levels(
    candidate: Mapping[str, Any],
    reference: Mapping[str, Any], *,
    low_volts: float,
    high_volts: float,
) -> dict[str, Any]:
    """Strictly compare every common sampled logic level, including X rows.

    Reference generation is deliberately outside this module.  This comparator
    rejects missing, duplicate, nonfinite, or wrongly timed observations and
    never compares only events that happen to agree.  Thresholds must be
    supplied explicitly, preserving the same 0.2/0.8 VDD interpretation used
    by the existing independent DC diagnostic when callers choose those values.
    """
    if candidate.get("schema") != CANDIDATE_SCHEMA:
        raise ValueError("candidate is not a persistent sequential event report")
    if reference.get("schema") != REFERENCE_SCHEMA:
        raise ValueError("reference is not an independent transient observation report")
    if reference.get("valid") is not True:
        raise ValueError("reference report is invalid; comparison is unavailable")
    for field in ("family", "cell", "inputs", "observations", "event_period_s", "sample_offsets_s"):
        if candidate.get(field) != reference.get(field):
            raise ValueError(f"candidate/reference {field} differ")
    if not 0.0 <= low_volts < high_volts:
        raise ValueError("transient thresholds must satisfy 0 <= low < high")
    candidate_rows = candidate.get("measured")
    reference_rows = reference.get("measured")
    if not isinstance(candidate_rows, list) or not isinstance(reference_rows, list):
        raise ValueError("candidate/reference measurements must be lists")
    if len(candidate_rows) != len(reference_rows):
        raise ValueError("candidate/reference event counts differ")
    labels = [item["label"] for item in candidate["observations"]]
    offsets = candidate["sample_offsets_s"]
    period = candidate["event_period_s"]
    rows = []
    mismatches = []
    compared = 0
    for index, (switch, analog) in enumerate(zip(candidate_rows, reference_rows)):
        if switch.get("index") != index or analog.get("index") != index:
            raise ValueError(f"event {index}: indices differ")
        if switch.get("inputs") != analog.get("inputs"):
            raise ValueError(f"event {index}: candidate/reference inputs differ")
        samples = analog.get("samples")
        if not isinstance(samples, list) or len(samples) != len(offsets):
            raise ValueError(f"event {index}: wrong analog sample count")
        fields = {label: [] for label in labels}
        for offset, sample in zip(offsets, samples):
            expected_time = index * period + offset
            actual_time = sample.get("time_s")
            if (not isinstance(actual_time, (int, float)) or isinstance(actual_time, bool)
                    or not math.isfinite(actual_time)
                    or not math.isclose(actual_time, expected_time, rel_tol=1e-9, abs_tol=1e-15)):
                raise ValueError(f"event {index}: missing or wrongly timed analog sample")
            volts = sample.get("observed_volts")
            if not isinstance(volts, dict) or set(volts) != set(labels):
                raise ValueError(f"event {index}: analog observation labels differ")
            for label in labels:
                value = volts[label]
                if not isinstance(value, (int, float)) or isinstance(value, bool) or not math.isfinite(value):
                    raise ValueError(f"event {index}: nonfinite analog observation")
                level = _reference_level(value, low_volts, high_volts)
                actual = switch["observed"][label]["value"]
                matches = actual == level
                compared += 1
                if not matches:
                    mismatches.append({"event": index, "time_s": actual_time,
                                       "pin": label, "switch": actual,
                                       "reference_volts": value,
                                       "reference_level": level})
                fields[label].append({"time_s": actual_time, "switch": actual,
                                      "reference_volts": value,
                                      "reference_level": level, "matches": matches})
        rows.append({"index": index, "inputs": switch["inputs"],
                     "converged": switch["converged"], "error": switch["error"],
                     "observations": fields})
    return {
        "schema": COMPARISON_SCHEMA,
        "analysis": "settled-levels-only-not-delay-or-analog-power-up-agreement",
        "family": candidate["family"], "cell": candidate["cell"],
        "thresholds_volts": {"low_below": low_volts, "high_above": high_volts},
        "sample_count": compared,
        "mismatch_count": len(mismatches),
        "mismatches": mismatches,
        "all_levels_match": not mismatches,
        "measured": rows,
    }


def report_json(report: Mapping[str, Any]) -> str:
    return json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n"
