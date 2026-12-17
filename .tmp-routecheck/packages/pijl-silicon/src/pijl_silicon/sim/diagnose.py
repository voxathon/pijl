"""Small, explicit real-cell switch diagnostics for independent oracle review.

This module deliberately does not import or execute an oracle.  The reference
voltages and simulator logic observations remain separate inputs to a report;
an independent DC operating point is not claimed to establish sequential truth.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Mapping, Sequence

from .engine import SwitchSimulator
from .netlist import Netlist, flatten

SCHEMA = "pijl-silicon-real-cell-dc-diagnosis/1"


def real_cell_dc_report(pdk: str, cell: str,
                        vectors: Sequence[Mapping[str, bool | int | str]],
                        observations: Mapping[str, str], *,
                        root: str | Path | None = None) -> dict[str, Any]:
    """Run named real cells, retaining named internal switch observations.

    Every mapping is an independent fresh simulator run.  Internal observations
    use flattened cell-local net names (for example ``net5`` in GF180 ``latq``),
    never hierarchical oracle names.  No analog-to-logic conversion is performed.
    """
    if not vectors:
        raise ValueError("at least one vector is required")
    if not observations or any(not label or not node for label, node in observations.items()):
        raise ValueError("observations require nonempty labels and net names")
    if len(observations) != len(set(observations)):
        raise ValueError("observation labels must be unique")
    netlist = Netlist.load(pdk, root=root)
    graph = flatten(netlist, cell)
    missing = sorted(set(observations.values()) - set(graph.nets))
    if missing:
        raise ValueError(f"{cell}: observation nets are absent: {missing}")
    rows = []
    for index, vector in enumerate(vectors):
        result = SwitchSimulator(graph).run([vector])
        if len(result) != 1:  # defensive: input/event counts are observable
            raise ValueError(f"vector {index}: expected one settled event")
        snapshot = result[0]
        row = {
            "index": index,
            "inputs": dict(snapshot.inputs),
            "converged": snapshot.converged,
            "error": snapshot.error,
            "observed": {
                label: {
                    "value": snapshot.nodes[node].value,
                    "strength": snapshot.nodes[node].strength,
                    "source": snapshot.nodes[node].source,
                }
                for label, node in observations.items()
            },
        }
        rows.append(row)
    return {
        "schema": SCHEMA,
        "family": pdk,
        "cell": cell,
        "analysis": "independent-fresh-dc-runs-not-sequential-or-dynamic-truth",
        "observations": [{"label": label, "node": node}
                         for label, node in observations.items()],
        "measured": rows,
    }


def compare_independent_dc(candidate: Mapping[str, Any],
                           reference: Mapping[str, Any], *,
                           low_volts: float = 0.3,
                           high_volts: float = 1.5) -> dict[str, Any]:
    """Compare explicit switch values with independently measured DC voltages.

    Voltage thresholds are caller-supplied analysis choices, not PDK timing
    parameters.  Intermediate voltages and switch X/Z states become ``X`` and
    mismatches are retained; agreement is labelled ``bounded-dc-level`` only.
    The two reports must have the same cell, inputs and observation labels.
    """
    if candidate.get("cell") != reference.get("cell"):
        raise ValueError("candidate/reference cells differ")
    if reference.get("analysis") != "independent-dc-operating-points-not-sequential-or-dynamic-truth":
        raise ValueError("reference is not an independent DC observation report")
    if candidate.get("analysis") != "independent-fresh-dc-runs-not-sequential-or-dynamic-truth":
        raise ValueError("candidate is not an independent fresh-run DC report")
    if not 0.0 <= low_volts < high_volts:
        raise ValueError("DC thresholds must satisfy 0 <= low < high")
    candidate_rows = candidate.get("measured")
    reference_rows = reference.get("measured")
    if not isinstance(candidate_rows, list) or not isinstance(reference_rows, list):
        raise ValueError("candidate/reference measurements must be lists")
    if len(candidate_rows) != len(reference_rows):
        raise ValueError("candidate/reference vector counts differ")
    if not reference.get("valid"):
        raise ValueError("reference report is invalid; comparison is unavailable")
    labels = [item["label"] for item in reference.get("observations", [])]
    if labels != [item["label"] for item in candidate.get("observations", [])]:
        raise ValueError("candidate/reference observation order differs")
    rows = []
    mismatch_count = 0
    for index, (switch, analog) in enumerate(zip(candidate_rows, reference_rows)):
        if switch.get("inputs") != {key: str(value) for key, value in analog.get("inputs", {}).items()}:
            raise ValueError(f"vector {index}: candidate/reference inputs differ")
        fields = {}
        for label in labels:
            state = switch["observed"][label]
            voltage = analog["observed_volts"][label]
            if voltage < low_volts:
                level = "0"
            elif voltage > high_volts:
                level = "1"
            else:
                level = "X"
            actual = state["value"]
            matches = actual == level
            mismatch_count += not matches
            fields[label] = {"switch": actual, "reference_volts": voltage,
                             "reference_level": level, "matches": matches,
                             "source": state["source"], "strength": state["strength"]}
        rows.append({"index": index, "inputs": analog["inputs"],
                     "converged": switch["converged"], "observations": fields})
    return {
        "schema": "pijl-silicon-independent-dc-level-comparison/1",
        "analysis": "bounded-dc-level-only-not-sequential-switch-or-irsim-agreement",
        "cell": candidate["cell"],
        "family": candidate.get("family"),
        "thresholds_volts": {"low_below": low_volts, "high_above": high_volts},
        "mismatch_count": mismatch_count,
        "all_levels_match": mismatch_count == 0,
        "measured": rows,
    }


def report_json(report: Mapping[str, Any]) -> str:
    return json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n"
