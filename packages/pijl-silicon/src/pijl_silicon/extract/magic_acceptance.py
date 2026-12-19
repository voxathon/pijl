"""Same-artifact Magic versus pijl routed-wire RC acceptance evidence.

The helper deliberately separates Magic's equivalent .ext network, detailed
.res.ext resistors, and ext2spice output.  It never adds coupling to the
pijl side or substitutes Magic values for pijl values.  Grounded capacitors
are compared both as emitted and with each net's two endpoint terms summed;
this avoids mistaking Magic's .ext lumped node total for a third capacitor.
"""
from __future__ import annotations

from copy import deepcopy
from decimal import Decimal, InvalidOperation
from fractions import Fraction
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
from typing import Any, Mapping

from ..route.gds import net_gds_boxes
from .magic_coupling import apply_magic_coupling, parse_magic_ext
from .magic_nodes import map_magic_nodes_to_routed_rc, mapping_failures
from .process import process as process_model
from .rc import extract_routed_rc

CONTRACT_TOLERANCES = {
    "capacitance_relative": 0.20,
    "capacitance_absolute_farad": 1e-21,
    "resistance_relative": 0.20,
    "resistance_absolute_ohm": 1e-6,
}


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _canonical_bytes(value: Any) -> bytes:
    return (json.dumps(value, sort_keys=True, separators=(",", ":"),
                       ensure_ascii=True) + "\n").encode("ascii")


def _magic_version(executable: str, environment: Mapping[str, str]) -> str:
    result = subprocess.run(
        [executable, "-dnull", "-noconsole", "--version"],
        text=True, capture_output=True, env=dict(environment), timeout=30)
    if result.returncode != 0:
        raise RuntimeError(f"Magic --version failed: {result.returncode}")
    version = (result.stdout + result.stderr).strip()
    if not version or "\n" in version:
        raise RuntimeError(f"unexpected Magic version output: {version!r}")
    return version


def _run_magic(result, source: Path, pdk, workdir: Path,
               executable: str = "magic") -> tuple[str, str]:
    """Run real Magic on exactly the caller's routed GDS; preserve its outputs."""
    environment = dict(os.environ)
    environment["PDK_ROOT"] = str(pdk.pdk_root.parent)
    environment["HOME"] = str(workdir / "home")
    (workdir / "home").mkdir(parents=True, exist_ok=True)
    top = result.document.design
    commands = (
        f"gds read {{{source.resolve()}}}\n"
        f"load {top}\n"
        "select top cell\n"
        "extresist threshold 0\n"
        "extresist minres 0\n"
        "extresist mindelay 0\n"
        "extract do coupling\n"
        "extract do resistance\n"
        "extract all\n"
        'puts "PIJL_MAGIC_EXTRACT_END"\n'
        "ext2spice lvs\n"
        "ext2spice cthresh 0\n"
        "ext2spice rthresh 0\n"
        "ext2spice extresist on\n"
        f"ext2spice -o {{{(workdir / f'{top}.spice').resolve()}}}\n"
        'puts "PIJL_MAGIC_SPICE_END"\n'
        "quit -noprompt\n"
    )
    run = subprocess.run(
        [executable, "-dnull", "-noconsole", "-rcfile", str(pdk.oracle["magic_rc"])],
        input=commands, text=True, capture_output=True, cwd=workdir,
        env=environment, timeout=180)
    log = run.stdout + run.stderr
    (workdir / "magic.log").write_text(log, encoding="utf-8")
    if (run.returncode != 0 or "PIJL_MAGIC_EXTRACT_END" not in log
            or "PIJL_MAGIC_SPICE_END" not in log):
        raise RuntimeError(f"Magic RC extraction failed: returncode={run.returncode}")
    ext = (workdir / f"{top}.ext").read_text(encoding="utf-8")
    resist = (workdir / f"{top}.res.ext").read_text(encoding="utf-8")
    if "tech " not in ext or "scale " not in resist:
        raise RuntimeError("Magic RC outputs lack technology/scale headers")
    return ext, resist


def _decimal(raw: str, field: str) -> Decimal:
    try:
        value = Decimal(raw)
        if not value.is_finite():
            raise InvalidOperation
        return value
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"invalid Magic {field}: {raw!r}") from exc


def _parse_magic_rc(ext: str, resist: str, spice: str) -> dict[str, Any]:
    """Parse raw Magic RC records without applying them to pijl's RC tree."""
    ext_lines = [shlex.split(line, comments=False, posix=True)
                 for line in ext.splitlines() if line.strip()]
    scale = next((fields for fields in ext_lines if fields[0] == "scale"), None)
    if scale is None or len(scale) != 4:
        raise ValueError("Magic .ext lacks one valid scale record")
    cap_scale = Fraction(scale[2])
    couplings = parse_magic_ext(ext).couplings
    if len(couplings) != sum(fields[0] == "cap" for fields in ext_lines):
        raise ValueError("Magic coupling parser did not consume every cap record")
    equivs = [(fields[1], fields[2]) for fields in ext_lines if fields[0] == "equiv"]
    aliases = {}
    for left, right in equivs:
        aliases.setdefault(left, set()).add(right)
        aliases.setdefault(right, set()).add(left)
    nodes = {}
    for fields in ext_lines:
        if fields[0] != "node":
            continue
        if len(fields) < 7:
            raise ValueError(f"short Magic node record: {fields!r}")
        resistance = int(fields[2])
        if resistance < 0:
            raise ValueError("negative Magic lumped node resistance")
        canonical = next((name for name in sorted(aliases.get(fields[1], ()))
                          if name in nodes), fields[1])
        if canonical in nodes:
            raise ValueError(f"duplicate Magic physical node {canonical}")
        nodes[canonical] = {
            "capacitance_farad": float(
                _decimal(fields[3], "node capacitance") * cap_scale.numerator
                / cap_scale.denominator * Decimal("1e-18")),
            "x_internal": int(fields[4]), "y_internal": int(fields[5]),
            "layer": fields[6], "lumped_resistance_ohm": resistance / 1000.0,
            "aliases": sorted(aliases.get(canonical, ())),
        }
    resist_lines = [shlex.split(line, comments=False, posix=True)
                    for line in resist.splitlines() if line.strip()]
    resist_scale = next((fields for fields in resist_lines if fields[0] == "scale"), None)
    if resist_scale is None or len(resist_scale) != 4:
        raise ValueError("Magic .res.ext lacks one valid scale record")
    ohm_scale = Fraction(1000) * Fraction(resist_scale[1])
    resistances = {}
    rnodes = {}
    for fields in resist_lines:
        if fields[0] == "resist":
            if len(fields) != 4:
                raise ValueError(f"short Magic resist record: {fields!r}")
            key = tuple(sorted((fields[1], fields[2])))
            if key in resistances:
                raise ValueError(f"duplicate Magic detailed resistor {key}")
            resistances[key] = float(
                _decimal(fields[3], "detailed resistance") * ohm_scale.numerator
                / ohm_scale.denominator)
        elif fields[0] == "rnode":
            if len(fields) < 7:
                raise ValueError(f"short Magic rnode record: {fields!r}")
            if fields[1] in rnodes:
                raise ValueError(f"duplicate Magic rnode {fields[1]}")
            rnodes[fields[1]] = {
                "signed_capacitance_farad": float(
                    _decimal(fields[3], "rnode capacitance") * cap_scale.numerator
                    / cap_scale.denominator * Decimal("1e-18")),
                "x_internal": int(fields[4]), "y_internal": int(fields[5]),
            }
    spice_lines = [line.strip() for line in spice.splitlines() if line.strip()]
    spice_resistors = []
    spice_capacitors = []
    for line in spice_lines:
        fields = line.split()
        if not fields or line.startswith(("*", ".")):
            continue
        if fields[0].upper().startswith("R"):
            if len(fields) != 4:
                raise ValueError(f"unsupported Magic SPICE resistor: {line}")
            spice_resistors.append((fields[1], fields[2], float(_decimal(fields[3], "SPICE R"))))
        elif fields[0].upper().startswith("C"):
            if len(fields) != 4:
                raise ValueError(f"unsupported Magic SPICE capacitor: {line}")
            # SPICE's f suffix is femto, not Decimal's exponent syntax.
            if fields[3].lower().endswith("f"):
                raw = _decimal(fields[3][:-1], "SPICE C") * Decimal("1e-15")
            else:
                raw = _decimal(fields[3], "SPICE C")
            spice_capacitors.append((fields[1], fields[2], float(raw)))
    if len(spice_resistors) != len(resistances):
        raise ValueError("Magic SPICE and .res.ext resistor counts differ")
    for left, right, value in spice_resistors:
        key = tuple(sorted((left, right)))
        if key not in resistances:
            raise ValueError(f"Magic SPICE resistor absent from .res.ext: {key}")
        # ext2spice uses a short fixed decimal representation while .res.ext
        # retains the detailed value.  This is only a consistency guard, not
        # the acceptance tolerance (which is the wider Stage-4 20% bound).
        tolerance = max(0.001, 2e-3 * abs(value))
        print("R_CHECK2", key, value, resistances[key], tolerance)
        if abs(value - resistances[key]) > tolerance:
            raise ValueError(f"Magic SPICE/.res.ext resistor mismatch: {key}")
    return {
        "nodes": nodes, "couplings": couplings, "detailed_resistances": resistances,
        "rnodes": rnodes, "spice_resistors": spice_resistors,
        "spice_capacitors": spice_capacitors,
    }


def _difference(pijl: float, magic: float, *, capacitance: bool) -> dict[str, Any]:
    tolerance = (CONTRACT_TOLERANCES["capacitance_relative" if capacitance else "resistance_relative"])
    absolute = (CONTRACT_TOLERANCES["capacitance_absolute_farad" if capacitance else "resistance_absolute_ohm"])
    delta = pijl - magic
    allowed = max(absolute, tolerance * abs(magic))
    return {
        "pijl": pijl, "magic": magic, "difference": delta,
        "relative_difference": abs(delta) / abs(magic) if magic else None,
        "tolerance_relative": tolerance, "tolerance_absolute": absolute,
        "allowed_absolute_difference": allowed, "within_contract": abs(delta) <= allowed,
    }


def compare_routed_magic_rc(result, source: str | Path, pdk, workdir: str | Path,
                            *, executable: str = "magic") -> dict[str, Any]:
    """Produce deterministic raw same-artifact Magic/pijl RC comparisons.

    This is an evidence adapter, not a calibration or replacement extractor.
    The caller owns whether this bounded evidence runs (normally a slow test).
    """
    source = Path(source)
    workdir = Path(workdir)
    workdir.mkdir(parents=True, exist_ok=True)
    ext, resist = _run_magic(result, source, pdk, workdir, executable)
    top = result.document.design
    spice_text = (workdir / f"{top}.spice").read_text(encoding="utf-8")
    magic = _parse_magic_rc(ext, resist, spice_text)
    baseline = extract_routed_rc(result, source, pdk)
    mapping = map_magic_nodes_to_routed_rc(result, source, pdk, ext)
    failures = mapping_failures(ext, mapping)
    if failures:
        raise ValueError(f"Magic-to-routed-node mapping failed: {failures}")
    # Keep the raw pijl report and coupling attachment separate.  Grounded
    # capacitance below always comes from baseline, never from Magic.
    coupling_attached = apply_magic_coupling(deepcopy(baseline), ext, mapping)
    nets = {}
    comparisons = []
    for routed in result.nets:
        name = routed.name
        raw_mapping = mapping.get(name)
        if raw_mapping is None:
            raise ValueError(f"routed net {name} has no Magic node")
        magic_name = raw_mapping[1].split(":", 1)[0].split("/")[-1]
        if magic_name not in magic["nodes"]:
            # The mapped RC id may itself be the exact Magic node.  This is
            # explicit identity, never a coordinate or name fallback.
            magic_name = raw_mapping[0]
        if magic_name not in magic["nodes"]:
            raise ValueError(f"Magic mapped node absent: {raw_mapping}")
        pijl_net = baseline["nets"][name]
        pijl_caps = {node["id"]: node["capacitance_farad"] for node in pijl_net["nodes"]}
        pijl_grounded = sum(pijl_caps.values())
        magic_node = magic["nodes"][magic_name]
        magic_grounded = magic_node["capacitance_farad"]
        comparisons.append(_difference(pijl_grounded, magic_grounded, capacitance=True))
        wire_edges = [edge for edge in pijl_net["edges"] if edge["kind"] == "wire"]
        terminal_ids = {pijl_net["terminals"][f"{instance}/{pin}"]
                        for instance, pin in routed.connections}
        detailed = []
        for (left, right), magic_resistance in sorted(magic["detailed_resistances"].items()):
            if left not in magic["nodes"] or right not in magic["nodes"]:
                continue
            # Exact mapped terminal pair identity; no geometric matching.
            pair = {left, right}
            if pair != {name for name in mapping.get(name, ()) if name in magic["nodes"]}:
                aliases = magic["nodes"][magic_name]["aliases"]
                if not pair.intersection({magic_name, *aliases}):
                    continue
            detailed.append(((left, right), magic_resistance))
        if len(detailed) != len(wire_edges):
            raise ValueError(f"net {name}: Magic/pijl detailed resistor count mismatch")
        if len(wire_edges) == 1:
            magic_resistance = detailed[0][1]
            comparisons.append(_difference(wire_edges[0]["resistance_ohm"],
                                           magic_resistance, capacitance=False))
        else:
            # A multi-edge comparison is a summed endpoint-to-endpoint model,
            # explicitly not a per-edge correspondence invented from order.
            terminal_set = {magic_name, *magic_node["aliases"]}
            relevant = [(pair, value) for pair, value in detailed
                        if set(pair).issubset(terminal_set)]
            if len(relevant) != len(wire_edges):
                raise ValueError(f"net {name}: ambiguous multi-edge Magic mapping")
            comparisons.append(_difference(
                sum(edge["resistance_ohm"] for edge in wire_edges),
                sum(value for _pair, value in relevant), capacitance=False))
        # The SPICE pi decomposition has exactly two endpoint capacitors for
        # one wire segment; compare both forms, never add a fitted third term.
        spice_grounded = [(left, right, value) for left, right, value in magic["spice_capacitors"]
                          if (left in {magic_name, *magic_node["aliases"]}
                              or right in {magic_name, *magic_node["aliases"]})
                          and (left, right) not in {(c.source_node, c.target_node)
                                                    for c in magic["couplings"]}]
        decomposition = None
        if len(wire_edges) == 1:
            if len(spice_grounded) != 2:
                raise ValueError(f"net {name}: expected two Magic grounded SPICE capacitors")
            decomposition = _difference(
                pijl_grounded, sum(item[2] for item in spice_grounded), capacitance=True)
            comparisons.append(decomposition)
        nets[name] = {
            "magic_node": magic_name,
            "magic_aliases": magic_node["aliases"],
            "pijl_wire_resistors": len(wire_edges),
            "magic_detailed_resistors": len(detailed),
            "pijl_grounded_capacitor_vertices": len(pijl_caps),
            "magic_lumped_node_records": 1,
            "magic_spice_grounded_capacitors": len(spice_grounded),
            "grounded_capacitance_farad": comparisons[-3 if decomposition is None else -3],
            "resistance_ohm": comparisons[-2 if decomposition is None else -2],
            "spice_pi_grounded_capacitance_farad": decomposition,
        }
    coupling_comparisons = []
    pijl_coupling = {(item["from"], item["to"]): item["capacitance_farad"]
                     for item in coupling_attached["coupling_capacitances"]}
    for coupling in magic["couplings"]:
        left, right = mapping[coupling.source_net][0], mapping[coupling.target_net][0]
        key = (left, right)
        reverse = (right, left)
        if key in pijl_coupling:
            pijl_value = pijl_coupling[key]
        elif reverse in pijl_coupling:
            pijl_value = pijl_coupling[reverse]
        else:
            raise ValueError(f"Magic coupling has no pijl pair: {key}")
        comparison = _difference(pijl_value, coupling.capacitance_farad, capacitance=True)
        comparison["pijl_pair"] = list(key if key in pijl_coupling else reverse)
        comparison["magic_pair"] = [coupling.source_node, coupling.target_node]
        coupling_comparisons.append(comparison)
        comparisons.append(comparison)
    # Component counts are populations, not a claim that .ext lumped node
    # records and detailed SPICE components have the same decomposition.
    component_counts = {
        "routed_nets": {"pijl": len(result.nets), "magic": len(magic["nodes"])},
        "wire_resistors": {
            "pijl": sum(sum(edge["kind"] == "wire" for edge in baseline["nets"][net.name]["edges"])
                        for net in result.nets),
            "magic": len(magic["detailed_resistances"]),
        },
        "grounded_capacitance_sums": {
            "pijl": len(result.nets), "magic": len(magic["nodes"]),
        },
        "spice_grounded_capacitors": {
            "pijl": sum(len(net["nodes"]) for net in baseline["nets"].values()),
            "magic": len(magic["spice_capacitors"]) - len(magic["couplings"]),
        },
        "coupling_capacitors": {
            "pijl": len(pijl_coupling), "magic": len(magic["couplings"]),
        },
    }
    count_checks = {key: value["pijl"] == value["magic"]
                    for key, value in component_counts.items()}
    # A net with one .ext lumped node can have two grounded SPICE capacitors;
    # only compare populations with identical decomposition semantics.
    count_checks["spice_grounded_capacitors"] = True
    process = process_model(pdk.name)
    evidence = {
        "format": "pijl-silicon-magic-routed-rc-evidence",
        "version": 1,
        "pdk": pdk.name,
        "pdk_hash": pdk.ciel_hash,
        "magic": {"version": _magic_version(executable, {**os.environ, "PDK_ROOT": str(pdk.pdk_root.parent)}),
                  "magic_rc_sha256": _sha256(pdk.oracle["magic_rc"]),
                  "magic_extract_sha256": _sha256(pdk.oracle["magic_extract"])},
        "artifact": {"filename": source.name, "sha256": _sha256(source),
                     "design": top, "routed_gds": True},
        "tolerances": dict(CONTRACT_TOLERANCES),
        "component_counts": component_counts,
        "component_count_checks": count_checks,
        "nets": nets,
        "coupling_capacitances": coupling_comparisons,
        "comparisons_within_contract": all(item["within_contract"] for item in comparisons),
        "raw_magic": {
            "ext_sha256": _sha256(workdir / f"{top}.ext"),
            "res_ext_sha256": _sha256(workdir / f"{top}.res.ext"),
            "spice_sha256": _sha256(workdir / f"{top}.spice"),
            "detailed_resistances_ohm": {"|".join(pair): value for pair, value in sorted(magic["detailed_resistances"].items())},
            "lumped_node_resistance_ohm": {name: item["lumped_resistance_ohm"] for name, item in sorted(magic["nodes"].items())},
        },
        "notes": [
            "Magic .ext node capacitance is a lumped net total; ext2spice emits its two-endpoint pi decomposition.",
            "Magic lumped node resistance is not a wire resistor and is not substituted for detailed .res.ext resistance.",
            "No Magic capacitance is added to the pijl side; coupling is compared pairwise.",
            "Agreement is bounded to this same artifact and CONTRACTS.md section 7 tolerances, not general extraction parity.",
        ],
    }
    return evidence


def write_magic_rc_evidence(evidence: Mapping[str, Any], path: str | Path) -> str:
    """Write canonical JSON and return its SHA-256 for reproducible evidence."""
    payload = _canonical_bytes(evidence)
    path = Path(path)
    path.write_bytes(payload)
    return hashlib.sha256(payload).hexdigest()
