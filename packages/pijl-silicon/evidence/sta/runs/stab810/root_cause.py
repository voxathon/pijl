"""Rebuild selected-input NAND2 path controls from append-only cached evidence.

This is a diagnostic only: it does not rewrite the historical comparisons,
run ngspice/Magic, fit a slew conversion, or change an acceptance threshold.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "sta036f"
SPECS = (
    ("ihp-sg13g2", "A", {"rise": "n16", "fall": "n16"}, "i", "y"),
    ("gf180mcu", "A1", {"rise": "a", "fall": "a"}, "i", "y"),
)


def main() -> None:
    families = {}
    for family, pin, nodes, cell_node, port_node in SPECS:
        directory = ROOT / family
        sta = json.loads((directory / "sta.json").read_text())
        reference = json.loads((directory / "reference.json").read_text())
        comparison = json.loads((directory / "comparison.json").read_text())
        transitions = {}
        for input_edge in ("rise", "fall"):
            output_edge = "fall" if input_edge == "rise" else "rise"
            selected_arc = next(
                arc for arc in sta["arc_delays"]
                if arc.get("cell") and arc["from"] == f"nand2/4.{pin}"
                                and arc["output_transition"] == output_edge)
            measured = reference["references"][input_edge]
            # Both input and output wire delays are on the selected physical
            # path. Use independently measured crossings, not worst-pin data.
            path_delay = (selected_arc["delay_s"] + measured["input_rc_delay_s"]
                          + measured["output_rc_delay_s"])
            output_slew = selected_arc["output_slew_s"]
            worst_path = next(path for path in sta["longest_paths"]
                              if path["endpoint"] == "y"
                              and path["transition"] == output_edge)
            historical = comparison["details"][input_edge]["metrics"]
            slew = abs(measured["crossings_s"][port_node]["70"]
                       - measured["crossings_s"][port_node]["30"])
            cell_slew = abs(measured["crossings_s"][cell_node]["70"]
                            - measured["crossings_s"][cell_node]["30"])
            metrics = {}
            for name, candidate, measured_value in (
                    ("cell_delay_s", selected_arc["delay_s"], measured["cell_delay_s"]),
                    ("path_delay_s", path_delay, measured["path_delay_s"]),
                    ("output_slew_s", output_slew, slew)):
                tolerance = max(5e-12, 0.1 * abs(measured_value))
                metrics[name] = {
                    "candidate_s": candidate, "reference_s": measured_value,
                    "candidate_minus_reference_s": candidate - measured_value,
                    "unchanged_diagnostic_tolerance_s": tolerance,
                    "within_unchanged_tolerance": abs(candidate - measured_value) <= tolerance,
                }
            transitions[input_edge] = {
                "output_transition": output_edge,
                "selected_arc": selected_arc,
                "historical_worst_path": {
                    "arcs": [{"from": arc["from"], "to": arc["to"]}
                             for arc in worst_path["arcs"]],
                    "historical_path_metric": historical["path_delay_s"],
                },
                "selected_path_reconstruction": (
                    "selected cell delay + measured input RC delay + measured output RC delay"),
                "measured_cell_vs_port_slew_s": {
                    "cell": cell_slew, "port": slew,
                    "absolute_difference": abs(cell_slew - slew),
                },
                "metrics": metrics,
            }
        families[family] = {
            "source_artifacts_sha256": {
                name: hashlib.sha256((directory / name).read_bytes()).hexdigest()
                for name in ("sta.json", "reference.json", "comparison.json")
            },
            "selected_input_pin": pin,
            "transitions": transitions,
            "out_of_range_metrics": [
                f"{edge}.{name}" for edge, value in transitions.items()
                for name, metric in value["metrics"].items()
                if not metric["within_unchanged_tolerance"]],
        }
    result = {
        "schema": "pijl-silicon-sta-selected-path-control/1",
        "diagnostic_only": True,
        "tolerances_changed": False,
        "product_changed": False,
        "historical_comparisons_rewritten": False,
        "families": families,
    }
    (Path(__file__).parent / "selected-path-controls.json").write_text(
        json.dumps(result, indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    main()
