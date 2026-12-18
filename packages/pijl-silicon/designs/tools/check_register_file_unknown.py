#!/usr/bin/env python3
"""Append-only unknown-power-up reference for the existing register-file v3.

This is a bounded transistor-simulation/read-reference diagnostic, not a score,
IRSIM comparison, whole-design proof, or replacement for the zero-initialized
v1 architectural model.  Every expected bit is compared exactly: X matches only
X and is never a wildcard.  No reset or initial transistor state is injected.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT.parent
sys.path.insert(0, str(PACKAGE / "src"))
sys.path.insert(0, str(ROOT / "tools"))

from build_ladder import register_file_vectors  # noqa: E402

FAMILIES = ("gf180mcu", "sky130", "ihp-sg13g2")
REFERENCE_VERSION = "pijl-silicon-register-file-unknown-state-reference-v1"


class UnknownStateRegisterFile:
    """16 x 8 plain-Python reference with explicit per-bit power-up X state."""

    def __init__(self) -> None:
        self.words = [["X"] * 8 for _ in range(16)]

    def read(self, case: dict[str, int]) -> dict[str, list[str]]:
        return {
            "rd0": list(self.words[case["ra0"]]),
            "rd1": list(self.words[case["ra1"]]),
        }

    def edge(self, case: dict[str, int]) -> None:
        if case["we"]:
            self.words[case["wa"]] = [
                str((case["wd"] >> lane) & 1) for lane in range(8)
            ]


def mismatch(cycle: int, port: str, lane: int, address: int,
             expected: str, observed: str) -> dict[str, object]:
    return {
        "cycle": cycle,
        "port": port,
        "lane": lane,
        "address": address,
        "expected": expected,
        "observed": observed,
    }


def compare_read(cycle: int, port: str, address: int, expected: list[str],
                 row: dict[str, object]) -> list[dict[str, object]]:
    """Return every unequal read bit; do not discard or coerce unknown values."""
    errors = []
    for lane, expected_bit in enumerate(expected):
        output_name = f"{port}[{lane}]"
        if output_name not in row["outputs"]:
            raise AssertionError(f"missing transistor output {output_name}")
        observed_bit = row["outputs"][output_name]
        if observed_bit not in {"0", "1", "X", "Z"}:
            raise AssertionError(
                f"invalid transistor value at {output_name}: {observed_bit!r}")
        if observed_bit != expected_bit:
            errors.append(mismatch(
                cycle, port, lane, address, expected_bit, observed_bit))
    return errors


def self_test() -> dict[str, object]:
    """Exercise known writes and both directions of X/binary disagreement."""
    reference = UnknownStateRegisterFile()
    initial = reference.read({"ra0": 0, "ra1": 15})
    assert initial == {"rd0": ["X"] * 8, "rd1": ["X"] * 8}
    reference.edge({"we": 1, "wa": 3, "wd": 0xA5})
    assert reference.read({"ra0": 3, "ra1": 3})["rd0"] == list("10100101")
    assert reference.read({"ra0": 4, "ra1": 4})["rd0"] == ["X"] * 8

    def row(**outputs: str) -> dict[str, object]:
        return {"outputs": outputs}

    # Equal X is exact agreement, but neither X=0 nor X=1 is agreement.
    assert compare_read(0, "rd0", 0, ["X"], row(**{"rd0[0]": "X"})) == []
    x_versus_zero = compare_read(
        0, "rd0", 0, ["X"], row(**{"rd0[0]": "0"}))
    zero_versus_x = compare_read(
        0, "rd0", 0, ["0"], row(**{"rd0[0]": "X"}))
    x_versus_one = compare_read(
        0, "rd0", 0, ["X"], row(**{"rd0[0]": "1"}))
    assert len(x_versus_zero) == len(zero_versus_x) == len(x_versus_one) == 1
    assert compare_read(0, "rd0", 0, ["1"], row(**{"rd0[0]": "0"}))
    return {
        "reference_version": REFERENCE_VERSION,
        "initial_bits": 128,
        "initial_unknown_bits": 128,
        "write_pattern": "wd=0xa5 at wa=3 produces lanes 0..7 = 10100101",
        "negative_controls": {
            "expected_X_observed_0": len(x_versus_zero),
            "expected_0_observed_X": len(zero_versus_x),
            "expected_X_observed_1": len(x_versus_one),
            "expected_1_observed_0": 1,
        },
        "ok": True,
    }


def run_family(family: str, random_count: int) -> dict[str, object]:
    from pijl_silicon.sim.mapped import MappedDesignSimulator

    artifact = ROOT / "register_file" / "v3" / f"{family}.json"
    simulator = MappedDesignSimulator(artifact, pdk_root="/opt/pdks")
    reference = UnknownStateRegisterFile()
    errors: list[dict[str, object]] = []
    expected_values: Counter[str] = Counter()
    observed_values: Counter[str] = Counter()
    address_observations: Counter[int] = Counter()
    written_addresses: set[int] = set()
    nonconverged: list[dict[str, int]] = []
    observations = 0
    cases = register_file_vectors(random_count)
    for cycle, case in enumerate(cases):
        for clock in (0, 1):
            event = dict(case, clk=clock)
            row = simulator.step(event)
            if row["converged"] is not True:
                nonconverged.append({"cycle": cycle, "clock": clock})
            if clock == 0:
                expected = reference.read(event)
                for port, address_input in (("rd0", "ra0"), ("rd1", "ra1")):
                    address = event[address_input]
                    address_observations[address] += 1
                    expected_values.update(expected[port])
                    observed_values.update(
                        row["outputs"][f"{port}[{lane}]"] for lane in range(8))
                    errors.extend(compare_read(
                        cycle, port, address, expected[port], row))
                    observations += 8
            else:
                reference.edge(event)
                if event["we"]:
                    written_addresses.add(event["wa"])

    # All state remains explicit in the reference.  These diagnostics distinguish
    # reads of written words from reads whose expected value is still unknown.
    unknown_expected = expected_values["X"]
    unknown_address_reads = sum(
        count for address, count in address_observations.items()
        if address not in written_addresses) * 8
    return {
        "pdk": family,
        "design_artifact": str(artifact.relative_to(PACKAGE)),
        "design_sha256": hashlib.sha256(artifact.read_bytes()).hexdigest(),
        "stimulus": {
            "source": "designs/tools/build_ladder.py:register_file_vectors",
            "random_count": random_count,
            "seed": 0,
            "cycles": len(cases),
            "read_phase": "clk=0 before each rising-edge reference write",
        },
        "reference": REFERENCE_VERSION,
        "comparison": "exact string equality per scalar output; X is not a wildcard",
        "reset_or_initial_state_injected": False,
        "observations": observations,
        "converged_events": 2 * len(cases) - len(nonconverged),
        "nonconverged_events": nonconverged,
        "expected_value_histogram": dict(sorted(expected_values.items())),
        "observed_value_histogram": dict(sorted(observed_values.items())),
        "written_addresses": sorted(written_addresses),
        "never_written_addresses": sorted(set(range(16)) - written_addresses),
        "read_bit_observations_on_never_written_addresses": unknown_address_reads,
        "expected_unknown_read_bits": unknown_expected,
        "mismatch_count": len(errors),
        "mismatches": errors,
        "ok": observations == 16 * len(cases) and not errors and not nonconverged,
        "scope": (
            "bounded existing-stimulus transistor reads versus an explicit-X "
            "architectural reference; not whole-design, IRSIM, stage, or parity proof"
        ),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--family", action="append", choices=FAMILIES,
                        help="run only this PDK (repeatable; default: all three)")
    parser.add_argument("--random-count", type=int, default=2,
                        help="existing seeded random suffix length (default: 2)")
    parser.add_argument("--self-test", action="store_true",
                        help="run reference and exact-comparator controls only")
    parser.add_argument("--output", type=Path,
                        help="write a new JSON report; refuses to overwrite")
    args = parser.parse_args()
    if args.random_count < 0:
        parser.error("--random-count must be nonnegative")
    if args.self_test:
        report: dict[str, object] = self_test()
    else:
        families = args.family or list(FAMILIES)
        reports = [run_family(family, args.random_count) for family in families]
        report = {
            "format": "pijl-silicon-register-file-unknown-state-read-report",
            "version": 1,
            "reference_version": REFERENCE_VERSION,
            "families": reports,
            "ok": all(item["ok"] for item in reports),
            "claim": "bounded exact read comparison only; no parity or stage claim",
        }
    text = json.dumps(report, indent=2, sort_keys=True) + "\n"
    if args.output:
        if args.output.exists():
            parser.error(f"append-only output already exists: {args.output}")
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text, encoding="utf-8", newline="\n")
    sys.stdout.write(text)
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
