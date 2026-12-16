#!/usr/bin/env python3
"""Strict, independent comparisons for transistor-sim evidence.

This module never edits a simulator, model deck, PDK or candidate output.  It
defines two explicit contracts and rejects malformed or ambiguous evidence
rather than coercing it:

* logical vectors: ordered input mapping -> binary output state, compared to
  independent ngspice DC operating points;
* sampled waveforms (ns, volts): exactly equal sample times, finite values and
  absolute voltage tolerance, with every error retained.

Candidate validity, external-oracle validity and agreement are separate fields.
A zero process exit, unknown state or missing row is never agreement.
"""
from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

SCHEMA = "pijl-silicon-simulation-agreement/1"


class ContractError(ValueError):
    """Malformed or ambiguous evidence (never a booleans-only failure)."""


def _number(value: Any, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ContractError(f"{label} must be a JSON number, got {type(value).__name__}")
    number = float(value)
    if not math.isfinite(number):
        raise ContractError(f"{label} must be finite, got {value!r}")
    return number


def _json_no_duplicates(text: str, source: str = "JSON") -> Any:
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise ContractError(f"{source}: duplicate JSON key {key!r}")
            result[key] = value
        return result
    try:
        return json.loads(text, object_pairs_hook=pairs)
    except json.JSONDecodeError as exc:
        raise ContractError(f"{source}: invalid JSON: {exc}") from exc


def load_json(path: Path) -> Any:
    return _json_no_duplicates(Path(path).read_text(encoding="utf-8"), str(path))


def logic_level(voltage: Any, vdd: Any, label: str) -> tuple[str | None, float]:
    """Classify one voltage without rounding an indeterminate value to 0/1."""
    value = _number(voltage, label)
    supply = _number(vdd, f"{label}.vdd")
    if supply <= 0:
        raise ContractError("VDD must be positive")
    if value >= 0.9 * supply:
        return "1", value
    if value <= 0.1 * supply:
        return "0", value
    return None, value


def validate_vectors(rows: Any, inputs: tuple[str, ...], output: str, label: str) -> list[dict]:
    """Strict candidate logical-vector schema, preserving row order."""
    if not isinstance(rows, list):
        raise ContractError(f"{label}: vectors must be a JSON array")
    if not rows:
        raise ContractError(f"{label}: at least one vector is required")
    expected_inputs = set(inputs)
    checked = []
    for index, row in enumerate(rows):
        if not isinstance(row, dict):
            raise ContractError(f"{label}[{index}]: row must be an object")
        # Accept explicitly named input/output fields only.  Extra metadata
        # would hide a changed vector unless carried separately.
        if set(row) != {"inputs", "output"}:
            raise ContractError(
                f"{label}[{index}]: expected exactly inputs/output, got {sorted(row)}")
        supplied = row["inputs"]
        if not isinstance(supplied, dict) or set(supplied) != expected_inputs:
            raise ContractError(
                f"{label}[{index}]: inputs must be exactly {sorted(expected_inputs)}, got {supplied!r}")
        clean_inputs = {}
        for pin in inputs:
            state = supplied[pin]
            if type(state) is not str or state not in ("0", "1"):
                raise ContractError(
                    f"{label}[{index}].inputs.{pin}: logical state must be '0' or '1', got {state!r}")
            clean_inputs[pin] = state
        state = row["output"]
        if state not in ("0", "1"):
            raise ContractError(
                f"{label}[{index}].output: output {output!r} must be '0' or '1', got {state!r}")
        checked.append({"inputs": clean_inputs, "output": state})
    return checked


def make_reference_vectors(measured: list[dict], inputs: tuple[str, ...], output: str,
                           vdd: float) -> dict:
    """Turn measured ngspice DC rails into strict logical reference rows."""
    errors: list[str] = []
    valid = isinstance(measured, list) and len(measured) > 0
    rows = []
    if not isinstance(measured, list):
        return {"valid": False, "errors": ["measured vectors must be an array"],
                "vectors": [], "vdd": _number(vdd, "vdd")}
    for index, row in enumerate(measured):
        if not isinstance(row, dict) or set(row) != {"inputs", "output_volts"}:
            errors.append(f"measured[{index}]: expected inputs/output_volts, got {row!r}")
            continue
        supplied = row["inputs"]
        if not isinstance(supplied, dict) or set(supplied) != set(inputs):
            errors.append(f"measured[{index}]: inputs must be exactly {list(inputs)}")
            continue
        clean_inputs = {}
        for pin in inputs:
            bit = supplied[pin]
            if isinstance(bit, bool) or bit not in (0, 1):
                errors.append(f"measured[{index}].inputs.{pin}: expected 0 or 1, got {bit!r}")
                continue
            clean_inputs[pin] = str(bit)
        level, volts = logic_level(row["output_volts"], vdd, f"measured[{index}].output_volts")
        if level is None:
            errors.append(
                f"measured[{index}]: output {volts} V is between 0.1*VDD and 0.9*VDD; indeterminate")
        if len(clean_inputs) != len(inputs):
            continue
        rows.append({"inputs": clean_inputs, "output": level,
                     "output_volts": volts})
    if len(rows) != len(measured):
        valid = False
    return {"valid": valid and not errors, "errors": errors, "vectors": rows,
            "vdd": _number(vdd, "vdd")}


def compare_logical(candidate: Any, reference: Any, inputs: tuple[str, ...], output: str) -> dict:
    """Compare strict candidate rows and strict oracle rows without reordering."""
    candidate_valid = True
    reference_valid = True
    errors: list[str] = []
    mismatches: list[dict] = []
    try:
        candidate_rows = validate_vectors(candidate, inputs, output, "candidate")
    except ContractError as exc:
        candidate_valid = False
        errors.append(f"candidate: {exc}")
        candidate_rows = []
    try:
        if not isinstance(reference, dict) or not isinstance(reference.get("vectors"), list):
            raise ContractError("reference must have a vectors array")
        if type(reference.get("valid")) is not bool:
            raise ContractError("reference valid must be boolean")
        reference_valid = reference["valid"]
        if not reference_valid:
            errors.append("reference: oracle vectors are not valid logical results")
        reference_rows = validate_vectors(
            [{"inputs": row["inputs"], "output": row["output"]}
             for row in reference["vectors"]], inputs, output, "reference")
    except (ContractError, KeyError, TypeError) as exc:
        reference_valid = False
        errors.append(f"reference: {exc}")
        reference_rows = []
    if candidate_valid and reference_valid:
        if len(candidate_rows) != len(reference_rows):
            mismatches.append({"kind": "vector_count", "candidate": len(candidate_rows),
                               "reference": len(reference_rows)})
        for index, (candidate_row, reference_row) in enumerate(zip(candidate_rows, reference_rows)):
            if candidate_row["inputs"] != reference_row["inputs"]:
                mismatches.append({"kind": "inputs", "index": index,
                                   "candidate": candidate_row["inputs"],
                                   "reference": reference_row["inputs"]})
            if candidate_row["output"] != reference_row["output"]:
                mismatches.append({"kind": "output", "index": index,
                                   "candidate": candidate_row["output"],
                                   "reference": reference_row["output"]})
    return {
        "candidate_valid": candidate_valid,
        "oracle_valid": reference_valid,
        "agree": bool(candidate_valid and reference_valid and not mismatches),
        "mismatches": mismatches,
        "errors": errors,
        "candidate": candidate_rows,
        "reference": reference_rows,
    }


def parse_waveform(rows: Any, label: str, *, vdd: float) -> tuple[list[dict], list[str]]:
    """Strict (time_ns, volts) rows, ordered strictly in time; no interpolation."""
    _number(vdd, "vdd")
    errors: list[str] = []
    result: list[dict] = []
    if not isinstance(rows, list) or not rows:
        return [], [f"{label}: waveform must be a non-empty array"]
    previous: float | None = None
    for index, row in enumerate(rows):
        if not isinstance(row, dict) or set(row) != {"time_ns", "volts"}:
            errors.append(f"{label}[{index}]: expected exactly time_ns/volts")
            continue
        try:
            time_ns = _number(row["time_ns"], f"{label}[{index}].time_ns")
            volts = _number(row["volts"], f"{label}[{index}].volts")
        except ContractError as exc:
            errors.append(str(exc))
            continue
        if previous is not None and time_ns <= previous:
            errors.append(
                f"{label}[{index}]: time_ns must be strictly increasing (previous {previous}, got {time_ns})")
            continue
        result.append({"time_ns": time_ns, "volts": volts})
        previous = time_ns
    return result, errors


def waveform_tolerance(vdd: float) -> float:
    """Explicit abs tolerance: 5 mV or 1% VDD, whichever is larger."""
    return max(5e-3, 0.01 * _number(vdd, "vdd"))


def compare_waveform(candidate: Any, reference: Any, *, vdd: float) -> dict:
    """Exact-time, finite, absolute-tolerance waveform comparison.

    No interpolation, decimation, retiming or tolerance widening occurs.  Each
    sample error is retained, including errors above the tolerance.
    """
    errors: list[str] = []
    candidate_valid = True
    oracle_valid = True
    try:
        tolerance = waveform_tolerance(vdd)
    except ContractError as exc:
        return {"candidate_valid": False, "oracle_valid": False, "agree": False,
                "tolerance_volts": None, "errors": [str(exc)], "mismatches": [],
                "max_abs_error_volts": None, "samples": []}
    if not isinstance(reference, dict) or type(reference.get("valid")) is not bool \
            or not isinstance(reference.get("samples"), list):
        return {"candidate_valid": False, "oracle_valid": False, "agree": False,
                "tolerance_volts": tolerance, "errors": ["reference must have valid/samples"],
                "mismatches": [], "max_abs_error_volts": None, "samples": []}
    candidate_rows, candidate_errors = parse_waveform(candidate, "candidate", vdd=vdd)
    reference_rows, reference_errors = parse_waveform(reference["samples"], "reference", vdd=vdd)
    if candidate_errors:
        candidate_valid = False
        errors.extend(candidate_errors)
    oracle_valid = bool(reference["valid"]) and not reference_errors
    if not oracle_valid:
        errors.extend(reference_errors or ["reference: oracle waveforms are not valid"])
    # The reference waveform is restricted to time_ns/volts by parse_waveform.
    if not candidate_valid or not oracle_valid:
        return {"candidate_valid": candidate_valid, "oracle_valid": oracle_valid,
                "agree": False, "tolerance_volts": tolerance, "errors": errors,
                "mismatches": [], "max_abs_error_volts": None, "samples": []}
    mismatches = []
    samples = []
    max_error = 0.0
    if len(candidate_rows) != len(reference_rows):
        mismatches.append({"kind": "sample_count", "candidate": len(candidate_rows),
                           "reference": len(reference_rows)})
        compare_count = min(len(candidate_rows), len(reference_rows))
    else:
        compare_count = len(candidate_rows)
    for index in range(compare_count):
        c, r = candidate_rows[index], reference_rows[index]
        if c["time_ns"] != r["time_ns"]:
            mismatches.append({"kind": "time", "index": index,
                               "candidate": c["time_ns"], "reference": r["time_ns"]})
        error = abs(c["volts"] - r["volts"])
        max_error = max(max_error, error)
        if error > tolerance:
            mismatches.append({"kind": "volts", "index": index, "time_ns": r["time_ns"],
                               "candidate": c["volts"], "reference": r["volts"],
                               "abs_error_volts": error})
        samples.append({"index": index, "time_ns": r["time_ns"],
                        "candidate_volts": c["volts"], "reference_volts": r["volts"],
                        "abs_error_volts": error, "within_tolerance": error <= tolerance})
    return {"candidate_valid": candidate_valid, "oracle_valid": oracle_valid,
            "agree": bool(candidate_valid and oracle_valid and not mismatches),
            "tolerance_volts": tolerance, "errors": errors,
            "mismatches": mismatches, "max_abs_error_volts": max_error,
            "samples": samples}


def assembled_report(*, family: str, cell: str, contract: str,
                     candidate_provenance: dict, oracle_provenance: dict,
                     comparison: dict) -> dict:
    """Stable top-level envelope used by runners and integration."""
    return {
        "schema": SCHEMA,
        "protocol": "pijl-silicon-independent-ngspice-agreement/1",
        "status": "agreement-evidence-not-fixture-or-signoff",
        "family": family, "cell": cell, "contract": contract,
        "candidate_provenance": candidate_provenance,
        "oracle_provenance": oracle_provenance,
        "candidate_valid": comparison.get("candidate_valid"),
        "oracle_valid": comparison.get("oracle_valid"),
        "agree": comparison.get("agree"),
        "errors": comparison.get("errors", []),
        "mismatches": comparison.get("mismatches", []),
        **{key: value for key, value in comparison.items()
           if key not in {"candidate_valid", "oracle_valid", "agree", "errors", "mismatches"}},
    }
