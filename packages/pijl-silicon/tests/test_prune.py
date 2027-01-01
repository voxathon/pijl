import copy
import json
from pathlib import Path

from pijl_silicon.place.prune import drop_unused_constants

DESIGNS = Path(__file__).resolve().parents[1] / "designs"


def _netlist():
    return {
        "cells": [
            {"id": "used", "kind": "CONST", "pins": {"ins": [], "outs": ["out"]}, "value": 0},
            {"id": "dead", "kind": "CONST", "pins": {"ins": [], "outs": ["out"]}, "value": 0},
            {"id": "to_port", "kind": "CONST", "pins": {"ins": [], "outs": ["out"]}, "value": 1},
            {"id": "tie", "kind": "gf180mcu_fd_sc_mcu7t5v0__tiel", "source_generic_kind": "CONST",
             "pins": {"ins": [], "outs": ["ZN"]}},
            {"id": "gate", "kind": "NOT", "pins": {"ins": ["a"], "outs": ["out"]}},
            {"id": "idle", "kind": "NOT", "pins": {"ins": ["a"], "outs": ["out"]}},
        ],
        "nets": [
            {"name": "u", "drivers": [{"cell": "used", "pin": "out"}],
             "loads": [{"cell": "gate", "pin": "a"}, {"cell": "idle", "pin": "a"}]},
            {"name": "d", "drivers": [{"cell": "dead", "pin": "out"}], "loads": []},
            {"name": "p", "drivers": [{"cell": "to_port", "pin": "out"}], "loads": [{"pin": "y"}]},
            {"name": "t", "drivers": [{"cell": "tie", "pin": "ZN"}], "loads": []},
            {"name": "g", "drivers": [{"cell": "gate", "pin": "out"}], "loads": [{"pin": "z"}]},
        ],
    }


def test_only_constants_that_drive_nothing_are_dropped():
    netlist = _netlist()
    before = copy.deepcopy(netlist)
    pruned, dead = drop_unused_constants(netlist)
    assert dead == ["dead", "tie"]
    assert [c["id"] for c in pruned["cells"]] == ["used", "to_port", "gate", "idle"]
    assert [n["name"] for n in pruned["nets"]] == ["u", "p", "g"]
    # Logic whose output goes nowhere ("idle") is not a constant: it stays.
    assert netlist == before


def test_a_netlist_with_nothing_to_drop_comes_back_as_it_is():
    netlist = _netlist()
    netlist["cells"] = [c for c in netlist["cells"] if c["id"] not in {"dead", "tie"}]
    netlist["nets"] = [n for n in netlist["nets"] if n["name"] not in {"d", "t"}]
    pruned, dead = drop_unused_constants(netlist)
    assert pruned is netlist and dead == []


def test_rv32e_has_27_unused_constants_and_no_other_design_has_any():
    found = {}
    for path in sorted(DESIGNS.glob("*/v*/*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict) and "cells" in data and "nets" in data:
            _, dead = drop_unused_constants(data)
            if dead:
                found[str(path.relative_to(DESIGNS))] = len(dead)
    assert found == {"rv32e/v3/generic.json": 27}


def test_placement_leaves_out_an_unused_constant_and_reports_the_netlist_placed():
    from pijl_silicon import pdk as pdk_module
    from pijl_silicon.place import place
    from pijl_silicon.place.model import validity

    netlist = json.loads((DESIGNS / "decoder/v1/generic.json").read_text(encoding="utf-8"))
    netlist["cells"].append({"id": "decoder/dead", "kind": "CONST",
                             "pins": {"ins": [], "outs": ["out"]}, "value": 0})
    netlist["nets"].append({"name": "decoder/dead_out",
                            "drivers": [{"cell": "decoder/dead", "lane": 0, "pin": "out"}],
                            "loads": []})
    silicon = pdk_module.load("gf180mcu", variant="gf180mcuD")
    result = place(silicon, netlist, drop_unused_constants=True)
    assert validity(result)["valid"]
    assert "decoder/dead" not in {c.cell.name for c in result.cells}
    assert "decoder/dead" not in {c["id"] for c in result.source_netlist["cells"]}
    assert result.metrics["unused_constants_dropped"] == 1
    # Without unused constants nothing changes: no source netlist is attached.
    plain = json.loads((DESIGNS / "decoder/v1/generic.json").read_text(encoding="utf-8"))
    assert place(silicon, plain, drop_unused_constants=True).source_netlist is None
    # Off (the default), the constant is placed as before.
    kept = place(silicon, netlist)
    assert "decoder/dead" in {c.cell.name for c in kept.cells}
