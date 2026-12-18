"""Independent explicit-X register-file contract and exact read comparator.

This module is an architectural reference, not a transistor-state source.  It
imports no simulator code.  Its power-up bits are the strings ``"X"``; reads
happen on low-clock events before a rising-edge write updates storage.  Exact
string equality is used in both directions: X is never a wildcard.
"""
from __future__ import annotations

from typing import Any, Mapping

CANDIDATE_SCHEMA = "pijl-silicon-mapped-register-file-events/1"

REFERENCE_VERSION = "pijl-silicon-register-file-unknown-state-reference-v1"
COMPARISON_SCHEMA = "pijl-silicon-register-file-explicit-x-comparison/1"
_PORTS = ("rd0", "rd1")
_INPUT_WIDTHS = {"wa": 4, "wd": 8, "we": 1, "ra0": 4, "ra1": 4, "clk": 1}


def _case(row: Mapping[str, Any]) -> dict[str, int]:
    if set(row) != set(_INPUT_WIDTHS):
        raise ValueError("explicit-X reference requires exactly the six packed register-file inputs")
    result = {}
    for name, width in _INPUT_WIDTHS.items():
        value = row[name]
        if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value < (1 << width):
            raise ValueError(f"explicit-X reference input {name} is not an unsigned {width}-bit integer")
        result[name] = value
    return result


def _read(case: Mapping[str, int], words: list[list[str]]) -> dict[str, str]:
    return {f"{port}[{lane}]": words[case[address]][lane]
            for port, address in (("rd0", "ra0"), ("rd1", "ra1"))
            for lane in range(8)}


def expected_reads(events: list[Mapping[str, Any]]) -> dict[tuple[int, str], str]:
    """Return low-clock read expectations without retaining mutable state."""
    words = [["X"] * 8 for _ in range(16)]
    expected: dict[tuple[int, str], str] = {}
    for index, raw in enumerate(events):
        case = _case(raw)
        if case["clk"] == 0:
            expected.update({(index, pin): value
                             for pin, value in _read(case, words).items()})
        elif case["we"]:
            words[case["wa"]] = [str((case["wd"] >> lane) & 1) for lane in range(8)]
    return expected


def pre_write_unknown(candidate: Mapping[str, Any], index: int, pin: str) -> bool:
    """Identify only reads whose independent architectural value is still X.

    This is deliberately narrower than "candidate X in the first two rows".
    A control outside the binary event contract, or a read after that word's
    write, cannot qualify as analog-initialization incompatibility.
    """
    if candidate.get("power_up") != "explicit-X":
        return False
    rows = candidate.get("measured")
    if not isinstance(rows, list) or not 0 <= index < len(rows):
        return False
    try:
        expected = expected_reads([row["inputs"] for row in rows])
    except (KeyError, TypeError, ValueError):
        return False
    return expected.get((index, pin)) == "X"


def compare_exact_reads(candidate: Mapping[str, Any]) -> dict[str, Any]:
    """Compare every low-clock read against the independent explicit-X model."""
    if candidate.get("schema") != CANDIDATE_SCHEMA:
        raise ValueError("candidate is not a mapped register-file event report")
    if candidate.get("design") != "register_file" or candidate.get("power_up") != "explicit-X":
        raise ValueError("candidate lacks the explicit-X register-file power-up contract")
    rows = candidate["measured"]
    expected = expected_reads(candidate["inputs"])
    labels = [f"{port}[{lane}]" for port in _PORTS for lane in range(8)]
    if set(candidate["observations"]) != set(labels):
        raise ValueError("candidate does not expose both eight-bit read ports")
    mismatches = []
    compared = 0
    unknown = 0
    nonconverged = []
    for index, row in enumerate(rows):
        if row.get("index") != index or row.get("inputs") != candidate["inputs"][index]:
            raise ValueError(f"event {index}: candidate index/input identity differs")
        if row.get("converged") is not True:
            nonconverged.append(index)
        case = _case(row["inputs"])
        if case["clk"] != 0:
            continue
        for label in labels:
            wanted_bit = expected[(index, label)]
            actual = row["observed"].get(label)
            compared += 1
            unknown += wanted_bit == "X"
            if actual != wanted_bit:
                port, raw_lane = label[:-1].split("[")
                mismatches.append({
                    "event": index, "pin": label, "expected": wanted_bit,
                    "observed": actual,
                    "read_address": case["ra0" if port == "rd0" else "ra1"],
                    "reason": "exact architectural read mismatch; X is not a wildcard",
                })
    required = sum(_case(row["inputs"])["clk"] == 0 for row in rows) * 16
    if compared != required:
        raise ValueError("candidate architectural read sample count differs")
    return {
        "schema": COMPARISON_SCHEMA,
        "reference": REFERENCE_VERSION,
        "comparison": "exact string equality; X matches only X",
        "read_phase": "clk=0 before each rising-edge write",
        "reset_or_initial_state_injected": False,
        "sample_count": compared,
        "expected_unknown_count": unknown,
        "initialized_or_written_read_count": compared - unknown,
        "mismatch_count": len(mismatches),
        "mismatches": mismatches,
        "nonconverged_events": nonconverged,
        "all_reads_match": not mismatches,
        "ok": compared > 0 and not mismatches and not nonconverged,
    }
