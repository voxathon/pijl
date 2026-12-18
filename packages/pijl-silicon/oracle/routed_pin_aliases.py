#!/usr/bin/env python3
"""Independent routed-DEF/LEF pin-alias evidence for a strict netgen result.

This module never edits a netlist, DEF, LEF, PDK or netgen setup file.  It
also never changes netgen's pin table.  An alias is accepted only when a DEF
net explicitly connects exactly one top ``PIN`` and one pin on the expected
standard-cell instance, both names occur in the installed LEF/design contract,
and either that pair exactly explains a two-sided netgen pin-table mismatch or
native netgen already matched every pin.  In the latter case the unchanged
strict comparison is authoritative; an empty ``equate classes`` run is not.

The returned verdict is *alias-aware connectivity evidence*, not strict LVS:
the strict result and all physical labels remain in the caller's report.
"""
from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import Any, Iterable

import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
from layout_verification import paths


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _section(text: str, keyword: str, *, required: bool = True) -> str:
    match = re.search(rf"(?ms)^{re.escape(keyword)}\s+[^\n]*\n(.*?)^END {re.escape(keyword)}\s*$", text)
    if not match:
        if required:
            raise ValueError(f"routed DEF has no complete {keyword} section")
        return ""
    return match.group(1)


def _def_net_records(text: str, keyword: str, *, required: bool = True) -> list[dict[str, Any]]:
    """Read connectivity without assigning geometric or electrical meaning."""
    records = []
    body = _section(text, keyword, required=required)
    if not body and not required:
        return []
    # A semicolon terminates a DEF net.  PARENTHESES are deliberately retained
    # only as connection tokens; all other routing text is ignored.
    for raw in body.split(";"):
        match = re.match(r"\s*-\s+(\S+)(.*)", raw, re.DOTALL)
        if not match:
            if raw.strip():
                raise ValueError(f"unparsed record in DEF {keyword}: {raw.strip()[:80]}")
            continue
        net, tail = match.groups()
        # Connections precede routing/attributes and start at the beginning
        # of their token stream.  Parenthesized route coordinates cannot be
        # mistaken for a connection.
        connections = []
        for conn in re.finditer(r"\(\s*(PIN|\S+)\s+(\S+)\s*\)", tail):
            prefix = tail[:conn.start()]
            if re.search(r"\+\s*[A-Za-z_]", prefix):
                break
            connections.append({"kind": conn.group(1), "pin": conn.group(2)})
        records.append({"net": net, "connections": connections})
    if not records:
        raise ValueError(f"DEF {keyword} contains no nets")
    return records


def parse_routed_def(path: Path) -> dict[str, Any]:
    text = path.read_text(encoding="utf-8")
    design_match = re.search(r"(?m)^DESIGN\s+(\S+)\s*;", text)
    if not design_match:
        raise ValueError("routed DEF has no DESIGN declaration")
    components_body = _section(text, "COMPONENTS")
    components = []
    for raw in components_body.split(";"):
        match = re.match(r"\s*-\s+(\S+)\s+(\S+)(.*)", raw, re.DOTALL)
        if not match:
            if raw.strip():
                raise ValueError(f"unparsed COMPONENTS record: {raw.strip()[:80]}")
            continue
        instance, macro, _ = match.groups()
        components.append({"instance": instance, "macro": macro})
    if not components:
        raise ValueError("routed DEF contains no components")
    pins_body = _section(text, "PINS")
    pins = []
    for raw in pins_body.split(";"):
        match = re.match(r"\s*-\s+(\S+)(.*)", raw, re.DOTALL)
        if not match:
            if raw.strip():
                raise ValueError(f"unparsed PINS record: {raw.strip()[:80]}")
            continue
        pins.append(match.group(1))
    return {
        "design": design_match.group(1), "components": components,
        "top_pins": pins,
        "nets": _def_net_records(text, "NETS"),
        "special_nets": _def_net_records(text, "SPECIALNETS", required=False),
    }


def parse_lef_macros(path: Path) -> dict[str, set[str]]:
    """Return exact MACRO/PIN identifiers from an installed LEF."""
    macros: dict[str, set[str]] = {}
    current = None
    for line in path.read_text(encoding="utf-8").splitlines():
        macro = re.match(r"\s*MACRO\s+(\S+)\s*$", line)
        if macro:
            if current is not None:
                raise ValueError("nested LEF MACRO")
            current = macro.group(1)
            macros[current] = set()
            continue
        if current is not None:
            pin = re.match(r"\s*PIN\s+(\S+)\s*$", line)
            if pin:
                name = pin.group(1)
                if name in macros[current]:
                    raise ValueError(f"duplicate LEF pin {current}/{name}")
                macros[current].add(name)
            if re.match(rf"\s*END\s+{re.escape(current)}\s*$", line):
                current = None
    if current is not None:
        raise ValueError(f"unterminated LEF MACRO {current}")
    return macros


def subcircuit_ports(text: str, cell: str) -> list[str]:
    """Read a SPICE declaration, including continuation lines, verbatim."""
    lines = text.splitlines()
    for index, line in enumerate(lines):
        match = re.match(rf"\s*\.subckt\s+{re.escape(cell)}(?:\s+(.*?))?\s*$", line,
                         re.IGNORECASE)
        if not match:
            continue
        declaration = match.group(1) or ""
        while re.search(r"\+\s*$", declaration):
            declaration = declaration[:-1].rstrip()
            index += 1
            if index >= len(lines):
                raise ValueError(f"unterminated .subckt declaration for {cell}")
            continuation = re.match(r"\s*\+\s?(.*)", lines[index])
            if not continuation:
                raise ValueError(f"bad .subckt continuation for {cell}")
            declaration += " " + continuation.group(1)
        ports = declaration.split()
        if len(set(ports)) != len(ports):
            raise ValueError(f"duplicate physical ports in {cell}: {ports}")
        return ports
    raise ValueError(f"netlist has no .subckt declaration for {cell}")


def alias_bindings(def_data: dict[str, Any], *, design: str, child: str,
                   lef_macros: dict[str, set[str]]) -> list[dict[str, str]]:
    if def_data["design"] != design:
        raise ValueError(f"DEF DESIGN {def_data['design']!r} != requested {design!r}")
    expected = [c for c in def_data["components"] if c["macro"] == child]
    if len(expected) != 1:
        raise ValueError(f"DEF must contain exactly one {child} instance")
    instance = expected[0]["instance"]
    if child not in lef_macros:
        raise ValueError(f"installed LEF has no macro {child}")
    child_pins = lef_macros[child]
    top_pins = set(def_data["top_pins"])
    if len(top_pins) != len(def_data["top_pins"]):
        raise ValueError("duplicate DEF top PIN")
    bindings = []
    for record in def_data["nets"] + def_data["special_nets"]:
        connections = record["connections"]
        top = [c for c in connections if c["kind"] == "PIN"]
        internal = [c for c in connections if c["kind"] == instance]
        other_components = [c for c in connections if c["kind"] != "PIN" and c["kind"] != instance]
        if not top and not internal:
            continue
        # Alias evidence is deliberately restricted to a two-terminal
        # top/expected-child binding.  Arbitrary multi-instance nets are not
        # proof that two different names denote the same logical port.
        if len(top) != 1 or len(internal) != 1 or other_components or len(connections) != 2:
            continue
        logical, physical = top[0]["pin"], internal[0]["pin"]
        if logical not in top_pins:
            raise ValueError(f"DEF net {record['net']} references undeclared PIN {logical}")
        if physical not in child_pins:
            raise ValueError(f"DEF net {record['net']} references non-LEF pin {child}/{physical}")
        bindings.append({"reference": logical, "layout": physical,
                         "net": record["net"], "instance": instance, "macro": child})
    return bindings


def _wrapper_child_bindings(netlist: str, design: str, child: str) -> list[tuple[str, str]]:
    """Read the independent logical wrapper's positional child instance map."""
    child_ports = subcircuit_ports(netlist, child)
    lines = netlist.splitlines()
    body = []
    in_design = False
    for line in lines:
        declaration = re.match(rf"\s*\.subckt\s+{re.escape(design)}(?:\s|$)", line,
                               re.IGNORECASE)
        if declaration:
            if in_design:
                raise ValueError(f"nested logical wrapper {design}")
            in_design = True
            continue
        if in_design and re.match(r"\s*\.ends(?:\s|$)", line, re.IGNORECASE):
            in_design = False
            continue
        if in_design:
            body.append(line)
    if in_design:
        raise ValueError(f"unterminated logical wrapper {design}")
    logical = []
    for line in body:
        fields = line.split()
        if not fields or line.lstrip().startswith("*"):
            continue
        if fields[-1].lower() == child.lower():
            if not fields[0].lower().startswith("x"):
                raise ValueError("logical child connection is not a subcircuit instance")
            logical.append(fields[1:-1])
    if len(logical) != 1:
        raise ValueError(f"expected exactly one logical {child} instance in {design}")
    if len(logical[0]) != len(child_ports):
        raise ValueError("logical child instance and declaration have different pin counts")
    top_ports = set(subcircuit_ports(netlist, design))
    # ``alias_bindings`` records explicit DEF top-PIN/child-pin nets.  Rails
    # and body nets in SPECIALNETS are not signal aliases, so this expected
    # map must make the same explicit-DEF distinction.
    return [(port, pin) for port, pin in zip(logical[0], child_ports)
            if port in top_ports]


def evaluate_aliases(*, def_path: Path, lef_path: Path, design: str, child: str,
                     reference_ports: Iterable[str], physical_ports: Iterable[str],
                     mismatch_rows: list[dict[str, str]], strict_result: dict[str, Any],
                     negative_result: dict[str, Any], unique_match: bool = True,
                     netgen_result: dict[str, Any] | None = None,
                     logical_netlist: str | None = None) -> dict[str, Any]:
    """Return a fail-closed alias verdict and all source provenance."""
    reference_ports = list(reference_ports)
    physical_ports = list(physical_ports)
    report: dict[str, Any] = {
        "schema": "pijl-silicon-routed-pin-aliases/v1",
        "kind": "independent-alias-aware-connectivity-not-strict-lvs",
        "def": {"path": str(def_path), "sha256": sha256(def_path)},
        "lef": {"path": str(lef_path), "sha256": sha256(lef_path)},
        "reference_ports": reference_ports,
        "physical_ports": physical_ports,
        "physical_ports_preserved": True,
        "strict_mismatch_rows": list(mismatch_rows),
        "unique_match": unique_match,
        "valid": False,
    }
    try:
        def_data = parse_routed_def(def_path)
        lef_macros = parse_lef_macros(lef_path)
        bindings = alias_bindings(def_data, design=design, child=child, lef_macros=lef_macros)
        report["def_summary"] = {
            "design": def_data["design"], "components": def_data["components"],
            "top_pins": def_data["top_pins"],
        }
        report["bindings"] = bindings
        report["binding_valid"] = False
        report["unexplained_mismatch_rows"] = list(mismatch_rows)
        binding_pairs = [(b["reference"], b["layout"]) for b in bindings]
        mismatch_pairs = [(r["reference"], r["layout"]) for r in mismatch_rows]
        if len(binding_pairs) != len(set(binding_pairs)):
            raise ValueError("duplicate DEF top/child pin binding")
        if (len({left for left, _ in binding_pairs}) != len(binding_pairs)
                or len({right for _, right in binding_pairs}) != len(binding_pairs)):
            raise ValueError("DEF top/child pin bindings are not one-to-one")
        native_zero_mismatch = strict_result.get("valid") is True and not mismatch_rows
        expected_pairs = None
        if logical_netlist is not None:
            # Only explicit PINS participate in this mapping; supply/well
            # connections in SPECIALNETS intentionally have no DEF alias row.
            explicit_top_ports = set(def_data["top_pins"])
            expected_pairs = [(left, right) for left, right in _wrapper_child_bindings(
                logical_netlist, design, child) if left in explicit_top_ports]
            if native_zero_mismatch and set(binding_pairs) != set(expected_pairs):
                raise ValueError(
                    f"DEF bindings {binding_pairs!r} do not exactly explain independent "
                    f"logical wrapper mapping {expected_pairs!r}")
        if len(mismatch_pairs) != len(set(mismatch_pairs)):
            raise ValueError("duplicate netgen pin mismatch row")
        report["unexplained_mismatch_rows"] = [
            row for row in mismatch_rows
            if (row["reference"], row["layout"]) not in set(binding_pairs)]
        # A native strict match has no pin mismatch rows for the DEF pairs to
        # explain.  Still validate every pair above and retain them as source
        # evidence, but do not manufacture mismatch rows or run empty equates.
        if not native_zero_mismatch and set(binding_pairs) != set(mismatch_pairs):
            raise ValueError(
                f"DEF bindings {binding_pairs!r} do not exactly explain netgen mismatches {mismatch_pairs!r}")
        if set(reference_ports) != set(physical_ports):
            # Different names are expected, but every port must be accounted
            # for by exact spelling or one validated alias; no dropped labels.
            unmatched_reference = set(reference_ports) - set(physical_ports)
            unmatched_physical = set(physical_ports) - set(reference_ports)
            if ({r for r, _ in mismatch_pairs} != unmatched_reference
                    or {l for _, l in mismatch_pairs} != unmatched_physical):
                raise ValueError("reference/physical top-port sets differ beyond explicit mismatches")
        if len(reference_ports) != len(physical_ports):
            raise ValueError("reference and physical top-port counts differ")
        if expected_pairs is not None and set(binding_pairs) != set(expected_pairs):
            raise ValueError(
                f"DEF bindings {binding_pairs!r} do not exactly explain independent "
                f"logical wrapper mapping {expected_pairs!r}")
        required_topology = (
            strict_result.get("returncode") == 0
            and strict_result.get("comparison_log_present") is True
            and strict_result.get("lvs_done") is True
            and strict_result.get("circuits_match_uniquely") is True
            and strict_result.get("netlists_match_uniquely") is True
            and not strict_result.get("missing_pin_reported")
            and not strict_result.get("not_checked_reported")
            and not (native_zero_mismatch and strict_result.get("pin_mismatch_reported"))
            and (native_zero_mismatch or (
                strict_result.get("pin_mismatch_reported") is True
                and bool(mismatch_rows)))
        )
        negative_ok = (
            negative_result.get("returncode") == 0
            and negative_result.get("valid") is False
            and negative_result.get("mismatch_valid") is True
            and not negative_result.get("not_checked_reported")
        )
        report["binding_valid"] = True
        report["topology_matched_except_names"] = required_topology
        report["top_removed_device_detected"] = negative_ok
        report["native_strict_match_used"] = native_zero_mismatch
        # A contradictory native pin-mismatch marker is not a clean native
        # match even if no row survived parsing; keep that evidence RED.
        native_strict_match = native_zero_mismatch and required_topology
        report["strict_match_without_pin_mismatch"] = native_strict_match
        netgen_ok = (native_strict_match and netgen_result is None) or (netgen_result is not None
                     and netgen_result.get("valid") is True
                     and netgen_result.get("returncode") == 0
                     and netgen_result.get("aliases") == [{"reference": b["reference"], "layout": b["layout"]} for b in bindings]
                     and netgen_result.get("cell") == design
                     and netgen_result.get("all_equates_succeeded") is True
                     and netgen_result.get("verify_completed") is True
                     and netgen_result.get("verify_equivalent") == "1")
        report["netgen_alias_comparison"] = netgen_result
        report["netgen_alias_comparison_valid"] = netgen_ok
        report["valid"] = bool(unique_match and required_topology and negative_ok and netgen_ok)
        if not unique_match:
            report["failure"] = "unique_match is required; duplicate physical-port evidence stays RED"
        elif not required_topology:
            report["failure"] = "strict netgen topology is not a completed unique match apart from pin labels"
        elif not negative_ok:
            report["failure"] = "logical-top removed-device negative was not detected"
        elif not netgen_ok:
            report["failure"] = "strict native match or explicit netgen alias equates/final verification did not complete"
    except (OSError, UnicodeError, ValueError) as error:
        report["failure"] = f"{type(error).__name__}: {error}"
    return report



def analyze_def_pin_aliases(def_path: Path, design: str, child: str,
                            reference: Path, physical: Path, raw_log: str,
                            *, pdk_root: Path, strict_result: dict[str, Any] | None = None,
                            negative_result: dict[str, Any] | None = None,
                            unique_match: bool = True,
                            netgen_result: dict[str, Any] | None = None) -> dict[str, Any]:
    """Analyze source evidence; never invent comparison or negative statuses."""
    reference_ports = subcircuit_ports(reference.read_text(encoding="utf-8"), design)
    physical_ports = subcircuit_ports(physical.read_text(encoding="utf-8"), design)
    mismatch_rows = [{"reference": a.strip(), "layout": b.strip()}
                     for a, b in re.findall(r"(?m)^(.+?)\s+\|(.+?)\s+\*\*Mismatch\*\*\s*$", raw_log)]
    if strict_result is None:
        strict_result = {
            "returncode": 0, "comparison_log_present": True,
            "lvs_done": "LVS Done" in raw_log,
            "circuits_match_uniquely": "Circuits match uniquely" in raw_log,
            "netlists_match_uniquely": "Netlists match uniquely" in raw_log,
            "pin_mismatch_reported": bool(mismatch_rows),
            "missing_pin_reported": "Missing pin" in raw_log,
            "not_checked_reported": "not checked" in raw_log,
        }
    if negative_result is None:
        negative_result = {"valid": False, "mismatch_valid": False,
                           "not_checked_reported": True}
    report = evaluate_aliases(
        def_path=def_path, lef_path=paths(pdk_root, "gf180mcu")["reference"].parent.parent
        / "lef" / "gf180mcu_fd_sc_mcu7t5v0.lef", design=design, child=child,
        reference_ports=reference_ports, physical_ports=physical_ports,
        mismatch_rows=mismatch_rows, strict_result=strict_result,
        negative_result=negative_result, unique_match=unique_match,
        netgen_result=netgen_result,
        logical_netlist=reference.read_text(encoding="utf-8"))
    report["layout_pin_labels"] = physical_ports
    report["reference_pin_labels"] = reference_ports
    report["alias_bindings"] = report.get("bindings", [])
    report.setdefault("binding_valid", False)
    report.setdefault("unexplained_mismatch_rows", mismatch_rows)
    return report
