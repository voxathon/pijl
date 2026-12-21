"""Deterministic public-mapper controls for real constant-output cells.

Run from packages/pijl-silicon with PDK_ROOT=/opt/pdks and
PYTHONPATH=src:designs/tools.  This checks mapping and logical validation only;
it makes no simulation, physical-flow, benchmark, stage or score claim.
"""
from __future__ import annotations

from collections import Counter
import copy
import hashlib
import json
from pathlib import Path
import sys

import pytest

from map_cells import LOGICAL, _check_functions, check_structure, dumps, mapped
from pijl_silicon.cells.boolean import parse_expression
from pijl_silicon.cells.liberty import load as load_liberty
from pijl_silicon.pdk import load as load_pdk

ROOT = Path(__file__).resolve().parents[1]


def generic_constants() -> dict:
    return {
        "format": "pijl-silicon-cell-netlist",
        "version": 1,
        "name": "constant-polarity-controls",
        "pdk": "generic",
        "inputs": [{"name": "in", "width": 1}],
        "outputs": [{"name": "low", "width": 1}, {"name": "high", "width": 1}],
        "cells": [
            {"id": "lo", "kind": "CONST", "value": 0,
             "pins": {"ins": [], "outs": ["out"]}},
            {"id": "hi", "kind": "CONST", "value": 1,
             "pins": {"ins": [], "outs": ["out"]}},
            {"id": "inverter", "kind": "NOT", "pins": {"ins": ["a"], "outs": ["out"]}},
        ],
        "nets": [
            {"name": "zero", "drivers": [{"cell": "lo", "pin": "out"}],
             "loads": [{"pin": "low"}, {"cell": "inverter", "pin": "a"}]},
            {"name": "one", "drivers": [{"cell": "hi", "pin": "out"}],
             "loads": [{"pin": "high"}]},
            {"name": "input", "drivers": [{"pin": "in"}], "loads": []},
            {"name": "inverted_zero", "drivers": [{"cell": "inverter", "pin": "out"}],
             "loads": []},
        ],
    }


def test_gf180_public_constant_polarities_and_connectivity():
    source = generic_constants()
    original = copy.deepcopy(source)
    doc = mapped(source, "gf180mcu")
    assert source == original
    assert dumps(doc) == dumps(mapped(copy.deepcopy(source), "gf180mcu"))
    by_id = {cell["id"]: cell for cell in doc["cells"]}
    expected = {
        "lo": (0, "gf180mcu_fd_sc_mcu7t5v0__tiel", "tiel", "ZN", 1),
        "hi": (1, "gf180mcu_fd_sc_mcu7t5v0__tieh", "tieh", "Z", 1),
    }
    for name, (value, macro, family, output, drive) in expected.items():
        cell = by_id[name]
        assert cell["kind"] == cell["cell"] == macro
        assert cell["value"] == value
        assert cell["pins"] == {"ins": [], "outs": [output]}
        assert cell["physical"] == {"family": family, "drive": drive,
                                   "pin_map": {"out": output}}
    zero = next(net for net in doc["nets"] if net["name"] == "zero")
    one = next(net for net in doc["nets"] if net["name"] == "one")
    assert zero["drivers"] == [{"cell": "lo", "pin": "ZN"}]
    assert zero["loads"] == [{"pin": "low"}, {"cell": "inverter", "pin": "I"}]
    assert one["drivers"] == [{"cell": "hi", "pin": "Z"}]
    assert one["loads"] == [{"pin": "high"}]
    assert all("out" not in end.get("pin", "")
               for net in doc["nets"] for side in ("drivers", "loads")
               for end in net[side] if "cell" in end)
    check_structure(doc, source, "gf180mcu")
    assert _check_functions(doc, "gf180mcu") == 4


def test_gf180_public_constant_defaults_to_zero_and_rejects_invalid_value():
    source = generic_constants()
    del source["cells"][0]["value"]
    doc = mapped(source, "gf180mcu")
    low = next(cell for cell in doc["cells"] if cell["id"] == "lo")
    assert low["value"] == 0
    assert low["kind"] == "gf180mcu_fd_sc_mcu7t5v0__tiel"
    for invalid in (2, -1, "1", None):
        source = generic_constants()
        source["cells"][0]["value"] = invalid
        with pytest.raises(ValueError, match="CONST value must be 0 or 1"):
            mapped(source, "gf180mcu")


@pytest.mark.slow
def test_signed_rv32e_v3_public_gf180_map_smoke():
    path = ROOT / "rv32e/v3/generic.json"
    original_bytes = path.read_bytes()
    assert hashlib.sha256(original_bytes).hexdigest() == (
        "49735e8d45a121e56fa00539d45bbecd1ef06a09fee1303c24f6ffed399d7784")
    source = json.loads(original_bytes)
    original = copy.deepcopy(source)
    constants = [cell for cell in source["cells"] if cell["kind"] == "CONST"]
    assert len(source["cells"]) == 17934
    assert Counter(cell.get("value", 0) for cell in constants) == {0: 230, 1: 1}
    doc = mapped(source, "gf180mcu")
    assert source == original
    assert path.read_bytes() == original_bytes
    assert len(doc["cells"]) == 18431
    assert Counter(cell["source_generic_kind"] for cell in doc["cells"]) == {
        "AND": 8625, "CONST": 231, "NOT": 3897,
        "OR": 4263, "REG": 513, "XOR": 902,
    }
    by_id = {cell["id"]: cell for cell in doc["cells"]}
    for raw in constants:
        cell = by_id[raw["id"]]
        value = raw.get("value", 0)
        assert cell["source_generic_kind"] == "CONST"
        assert cell["value"] == value
        assert cell["kind"] == (
            "gf180mcu_fd_sc_mcu7t5v0__tiel" if value == 0
            else "gf180mcu_fd_sc_mcu7t5v0__tieh")
        assert cell["physical"]["pin_map"] == {"out": "ZN" if value == 0 else "Z"}
    reset_inverters = [cell for cell in doc["cells"]
                       if cell["id"].startswith("__place_reset_inv/")]
    assert len(reset_inverters) == 1
    assert reset_inverters[0]["source_generic_kind"] == "NOT"
    reset_registers = [cell for cell in doc["cells"]
                       if cell["source_generic_kind"] == "REG"]
    assert len(reset_registers) == 513
    assert all("RN" in cell["pins"]["ins"] for cell in reset_registers)
    assert all(cell["physical"]["pin_map"]["rst"] == "RN"
               for cell in reset_registers)
    check_structure(doc, source, "gf180mcu")
    assert _check_functions(doc, "gf180mcu") == 67289
