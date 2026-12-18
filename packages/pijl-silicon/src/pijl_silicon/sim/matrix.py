"""Deterministic own-engine coverage over generated standard-cell families.

This module compares only the switch engine with its independent Liberty
behavioral model. It is not a transistor-model or external-simulator
comparison. Reports contain no timings, host paths, or generated artifacts,
so repeated runs are byte-for-byte comparable.
"""
from __future__ import annotations

from itertools import product
from typing import Any, Iterable, Mapping, Sequence

from ..cells.boolean import parse_expression
from ..cells.lef import read_macros
from ..cells.liberty import load as load_liberty
from ..cells.model import CellPart, build_parts
from ..cells.sequential import SequentialBehavior
from ..pdk import load as load_pdk
from .libcheck import check_cell, check_sequential_cell
from .netlist import Netlist, flatten

MATRIX_SCHEMA = "pijl-silicon-own-engine-family-matrix/1"


def generated_parts(family: str, *, pdk_root: str = "/opt/pdks"):
    """Load the current parts model without accepting hand-authored cells."""
    pdk = load_pdk(family, root=pdk_root)
    lib, cells = load_liberty(pdk.cell_lib_path)
    parts = build_parts(lib.name, cells, read_macros(pdk.cell_lef_path))
    return pdk, parts


def _base(part: CellPart, graph) -> dict[str, Any]:
    variant = part.variants[0]
    return {
        "family": part.family, "kind": part.kind, "cell": variant.cell,
        "drive": variant.drive, "variant_count": len(part.variants),
        "inputs": list(part.inputs), "outputs": list(part.outputs),
        "transistor_count": len(graph.devices),
        "resistor_count": len(graph.resistors),
        "unsupported_devices": [item.model for item in graph.unsupported],
        "pdk_valid": True,
    }


def _select_parts(parts, families: Iterable[str] | None, *, sequential: bool):
    """Select exact generated names without changing source/report ordering.

    Unknown, wrong-mode, duplicate, or explicitly empty selections are input
    errors.  In particular, a typo must never become zero-family coverage.
    """
    if families is None:
        return list(parts), None
    requested = tuple(families)
    if not requested or len(set(requested)) != len(requested):
        raise ValueError("family selection must be nonempty and contain no duplicates")
    eligible = [part for part in parts if bool(part.sequential) == sequential]
    by_name = {part.family: part for part in eligible}
    missing = [name for name in requested if name not in by_name]
    if missing:
        raise ValueError("unknown or wrong-mode generated families: "
                         + ", ".join(missing))
    wanted = set(requested)
    return [part for part in eligible if part.family in wanted], list(requested)


def combinational_family_matrix(family: str, *, pdk_root: str = "/opt/pdks",
                                parts=None, families: Iterable[str] | None = None) -> dict[str, Any]:
    """Exhaust every binary input vector of every combinational family.

    The minimum-drive generated variant is one representative of the family;
    drive siblings are counted but are not silently represented as coverage.
    """
    pdk, loaded = generated_parts(family, pdk_root=pdk_root)
    parts = loaded if parts is None else parts
    if families is None:
        # A complete matrix checks every family against its own behavior.
        # Sequential families are not zero-vector combinational failures.
        selected, requested = list(parts), None
    else:
        selected, requested = _select_parts(parts, families, sequential=False)
    netlist = Netlist.load(family, root=pdk_root)
    families = []
    for part in selected:
        report = _base(part, flatten(netlist, part.variants[0].cell))
        if not report["unsupported_devices"]:
            try:
                if part.sequential:
                    cases = [_checked_case(family, part, case, pdk_root)
                             for case in _sequential_cases(part)]
                    report.update(
                        initialization_vector_count=sum(case["initialization_vector_count"] for case in cases),
                        case_count=len(cases), cases=cases,
                        vector_count=sum(case["vector_count"] for case in cases),
                        errors=[{"case": case["case"], **error}
                                for case in cases for error in case["errors"]],
                        status="pass" if cases and all(case["ok"] for case in cases) else "fail")
                else:
                    checked = check_cell(family, part.variants[0].cell, pdk_root=pdk_root)
                    report.update(vector_count=checked["vector_count"],
                                  vectors=checked["vectors"], errors=checked["errors"],
                                  status="pass" if checked["ok"] else "fail")
            except Exception as exc:
                report.update(vector_count=0, errors=[{"kind": "engine-error", "message": str(exc)}],
                              status="fail")
        else:
            report.update(vector_count=0, errors=[{"kind": "model-data",
                              "message": "PDK transistor model invalid or devices unsupported"}],
                          status="fail")
        report["ok"] = report["status"] == "pass"
        families.append(report)
    return _summary(family, pdk.ciel_hash, "combinational", families, len(parts),
                    requested=requested)


def _control_pair(part: CellPart, expression_text: str,
                  base: Mapping[str, bool | int]) -> tuple[dict, dict]:
    """Return inactive/active assignments without vendor pin-name special cases."""
    expression = parse_expression(expression_text)
    controls = sorted(expression.names() & set(part.inputs))
    if not controls:
        raise ValueError(f"{part.family}: control expression has no primary input")
    inactive = active = None
    for values in product((False, True), repeat=len(controls)):
        candidate = dict(base)
        candidate.update(zip(controls, values))
        if expression.evaluate(candidate):
            active = candidate
        else:
            inactive = candidate
    if inactive is None or active is None:
        raise ValueError(f"{part.family}: control is not controllable")
    return inactive, active


def _zero_capture_clock_pair(part: CellPart, base: Mapping[str, bool | int]):
    """Find a real clock edge that captures zero independently of old state."""
    memory = part.memory
    assert memory is not None and memory.kind == "ff" and memory.next_state
    expression = parse_expression(memory.next_state)
    clock = parse_expression(memory.clocked_on)
    asynchronous = {name for _, item in _async_expressions(part) for name in item.names()}
    # The clock participates in the search: _async_base deliberately starts
    # from its inactive value, which must be toggled to form a capture edge.
    variable = [name for name in part.inputs if name not in asynchronous]
    states = [dict(zip(memory.state, values))
              for values in product((False, True), repeat=len(memory.state))]
    for values in product((False, True), repeat=len(variable)):
        active = dict(base)
        active.update(zip(variable, values))
        if not clock.evaluate(active):
            continue
        if any(expression.evaluate(active | state) for state in states):
            continue
        inactive, active = _control_pair(part, memory.clocked_on, active)
        return inactive, active
    raise ValueError(f"{part.family}: no binary zero-capture initialization vector")


def _async_expressions(part: CellPart) -> list[tuple[str, Any]]:
    if part.memory is None:
        return []
    return [(kind, parse_expression(text)) for kind in ("clear", "preset")
            if (text := getattr(part.memory, kind))]


def _async_base(part: CellPart, asserted: str | None = None) -> dict[str, bool]:
    """Choose the first lexicographic input with the requested async state."""
    controls = _async_expressions(part)
    for values in product((False, True), repeat=len(part.inputs)):
        candidate = dict(zip(part.inputs, values))
        results = {kind: expression.evaluate(candidate) for kind, expression in controls}
        if all(value == (kind == asserted) for kind, value in results.items()):
            return candidate
    raise ValueError(f"{part.family}: no input assignment for async {asserted or 'inactive'}")


def _table_event(part: CellPart, row, base: Mapping[str, bool | int]) -> dict:
    table = part.state_table
    event = dict(base)
    for name, value in zip(table.inputs, row.current[:len(table.inputs)]):
        if value not in ("-", "N"):
            event[name] = value == "1"
    return event


def _sequential_case(part: CellPart, asserted: str | None = None) -> dict[str, Any]:
    """Build one initialized functional or asynchronous-control history."""
    base = _async_base(part, asserted)
    initial_state = dict.fromkeys(SequentialBehavior(part).state_names, False)
    if part.memory is not None and part.memory.kind == "ff":
        inactive, active = _control_pair(part, part.memory.clocked_on, base)
        if asserted is None:
            inactive, active = _zero_capture_clock_pair(part, base)
        initialization = [inactive, active]
        previous = inactive
        if asserted is None:
            other = dict(base)
            controlled = set(parse_expression(part.memory.clocked_on).names())
            controlled.update(name for _, expression in _async_expressions(part)
                              for name in expression.names())
            for name in part.inputs:
                if name not in controlled:
                    other[name] = not base[name]
            other_inactive, other_active = _control_pair(
                part, part.memory.clocked_on, other)
            events = [other_inactive, other_active, inactive, active]
        else:
            events = [inactive, active, inactive]
    elif part.memory is not None:
        inactive, active = _control_pair(part, part.memory.enable, base)
        initialization = [active, inactive]
        previous = active
        if asserted is None:
            other = dict(base)
            controlled = set(parse_expression(part.memory.enable).names())
            controlled.update(name for _, expression in _async_expressions(part)
                              for name in expression.names())
            for name in part.inputs:
                if name not in controlled:
                    other[name] = not base[name]
            other_inactive, other_active = _control_pair(part, part.memory.enable, other)
            events = [other_inactive, other_active, inactive, active]
        else:
            events = [inactive, active, inactive]
    else:
        table = part.state_table
        behavior = SequentialBehavior(part)
        zero = dict.fromkeys(table.state, False)
        binary_rows = [row for row in table.rows
                       if all(value in ("0", "1") for value in row.next_state)]
        if not binary_rows:
            raise ValueError(f"{part.family}: no binary initialization row")
        one_state = {name: value == "1" for name, value in zip(table.state, binary_rows[0].next_state)}
        hold_rows = [row for row in table.rows if row.next_state == tuple("N" for _ in table.state)]
        if not binary_rows or not hold_rows:
            raise ValueError(f"{part.family}: state table lacks binary initialization/hold rows")
        initialize = _table_event(part, binary_rows[0], base)
        if behavior.step(initialize, zero, initialize) != one_state:
            raise ValueError(f"{part.family}: first binary state-table row does not initialize zero")
        initialization = [initialize]
        previous = initialize
        if len(binary_rows) < 2:
            raise ValueError(f"{part.family}: state table lacks a second binary state")
        one = _table_event(part, binary_rows[1], base)
        hold = _table_event(part, hold_rows[0], base)
        events = [one, hold, initialize, hold]
    return {
        "case": "function" if asserted is None else f"async-{asserted}",
        "initialization": initialization, "initial_state": initial_state,
        "previous_inputs": previous, "events": events,
    }


def _sequential_cases(part: CellPart) -> list[dict[str, Any]]:
    """Cover function and each asynchronous control for one generated family."""
    return [_sequential_case(part)] + [
        _sequential_case(part, kind) for kind, _ in _async_expressions(part)]


def _checked_case(family: str, part: CellPart, case: Mapping[str, Any],
                  pdk_root: str) -> dict[str, Any]:
    checked = check_sequential_cell(
        family, part.variants[0].cell, case["events"],
        initial_state=case["initial_state"], previous_inputs=case["previous_inputs"],
        initial_events=case["initialization"], pdk_root=pdk_root)
    return {"case": case["case"], "ok": checked["ok"],
            "initialization_vector_count": checked["initialization_vector_count"],
            "vector_count": checked["vector_count"],
            "initialization": checked["initialization"],
            "vectors": checked["vectors"], "errors": checked["errors"]}


def sequential_family_matrix(family: str, *, pdk_root: str = "/opt/pdks",
                             parts=None, families: Iterable[str] | None = None) -> dict[str, Any]:
    """Run explicit deterministic histories for every generated sequential family.

    Drive siblings are counted, with the minimum-drive cell as representative.
    Initialization/output mismatches, X/Z and nonconvergence are retained as
    failures; no case is skipped or initialized from the Liberty state.
    """
    pdk, loaded = generated_parts(family, pdk_root=pdk_root)
    parts = loaded if parts is None else parts
    selected, requested = ((list(parts), None) if families is None else
                           _select_parts(parts, families, sequential=True))
    netlist = Netlist.load(family, root=pdk_root)
    families = []
    for part in selected:
        report = _base(part, flatten(netlist, part.variants[0].cell))
        report.update(initialization_vector_count=0, case_count=0,
                      vector_count=0, cases=[], errors=[])
        if report["unsupported_devices"]:
            report["errors"].append({"kind": "model-data",
                "message": "PDK transistor model invalid or devices unsupported"})
        else:
            try:
                if not part.sequential:
                    checked = check_cell(family, part.variants[0].cell, pdk_root=pdk_root)
                    report["vector_count"] = checked["vector_count"]
                    report["vectors"] = checked["vectors"]
                    report["errors"].extend(checked["errors"])
                else:
                    for case in _sequential_cases(part):
                        checked = _checked_case(family, part, case, pdk_root)
                        report["cases"].append(checked)
                        report["case_count"] += 1
                        report["initialization_vector_count"] += checked["initialization_vector_count"]
                        report["vector_count"] += checked["vector_count"]
                        report["errors"].extend({"case": case["case"], **error}
                                                for error in checked["errors"])
            except Exception as exc:
                report["errors"].append({"kind": "engine-error", "message": str(exc)})
        report["ok"] = (not report["errors"] and
                        (not part.sequential or
                         (bool(report["cases"]) and all(case["ok"] for case in report["cases"]))))
        report["status"] = "pass" if report["ok"] else "fail"
        families.append(report)
    return _summary(family, pdk.ciel_hash, "sequential", families, len(parts),
                    requested=requested)


def _summary(family: str, ciel_hash: str, mode: str, families: list[dict[str, Any]],
             part_count: int, *, requested: Sequence[str] | None = None) -> dict[str, Any]:
    report = {
        "schema": MATRIX_SCHEMA, "pdk": family, "ciel_hash": ciel_hash,
        "mode": mode, "selection": "minimum-drive-per-generated-family",
        "reference": "independent-Liberty-behavior-only",
        "external_oracle": None, "irsim_agreement_claimed": False,
        "generated_part_count": part_count, "family_count": len(families),
        "pass_count": sum(item["ok"] for item in families),
        "fail_count": sum(not item["ok"] for item in families),
        "skip_count": 0, "families": families,
    }
    if requested is not None:
        # Selection metadata is emitted only for bounded runs so complete-matrix
        # reports retain their exact established schema and canonical hashes.
        report["selected"] = True
        report["requested_families"] = list(requested)
    report["summary"] = {
        "families": len(families),
        "passed_families": report["pass_count"],
        "failed_families": report["fail_count"],
        "vectors": sum(item.get("vector_count", 0) for item in families),
        "initialization_vectors": sum(item.get("initialization_vector_count", 0)
                                      for item in families),
        "skipped": 0,
    }
    return report


def run_family_matrix(family: str, *, pdk_root: str = "/opt/pdks",
                      mode: str = "combinational",
                      families: Iterable[str] | None = None) -> dict[str, Any]:
    """Run a complete or exact-name bounded own-engine/Liberty matrix."""
    if mode == "combinational":
        return combinational_family_matrix(family, pdk_root=pdk_root, families=families)
    if mode == "sequential":
        return sequential_family_matrix(family, pdk_root=pdk_root, families=families)
    raise ValueError("matrix mode must be 'combinational' or 'sequential'")
