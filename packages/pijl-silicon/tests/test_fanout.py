"""Fanout buffering (place/fanout.py)."""
from types import SimpleNamespace

import numpy as np
import pytest

from pijl_silicon.place.fanout import buffer_fanout
from pijl_silicon.place.model import Cell, Placement, PlacedCell, Row

GENERIC = SimpleNamespace(name="gf180mcu")


def _design(n_loads, *, seed=0, reg_width=0):
    """One input fanning out to ``n_loads`` NOT gates scattered over a die."""
    rng = np.random.default_rng(seed)
    cells = [{"id": f"g{i:03d}", "kind": "NOT", "pins": {"ins": ["a"], "outs": ["out"]}}
             for i in range(n_loads)]
    loads = [{"cell": f"g{i:03d}", "lane": 0, "pin": "a"} for i in range(n_loads)]
    nets = [{"name": "fan", "drivers": [{"pin": "x"}], "loads": loads}]
    nets += [{"name": f"o{i:03d}", "drivers": [{"cell": f"g{i:03d}", "lane": 0, "pin": "out"}],
              "loads": []} for i in range(n_loads)]
    if reg_width:
        cells.append({"id": "r", "kind": "REG", "width": reg_width,
                      "pins": {"ins": ["d", "en", "clk"], "outs": ["q"]}})
        loads.append({"cell": "r", "lane": 0, "pin": "en"})
    netlist = {"format": "pijl-silicon-cell-netlist", "version": 1, "name": "fan",
               "pdk": "generic", "inputs": [{"name": "x", "width": 1}], "outputs": [],
               "cells": cells, "nets": nets}
    placed = []
    for i in range(n_loads):
        cell = Cell(f"g{i:03d}", "NOT", "M", 100, 1000, {})
        placed.append(PlacedCell(cell, int(rng.integers(0, 100)) * 100,
                                 int(rng.integers(0, 100)) * 1000, "N"))
    for lane in range(reg_width):
        cell = Cell(f"r[{lane}]", "REG", "M", 100, 1000, {})
        placed.append(PlacedCell(cell, 5000 + 100 * lane, 50000, "N"))
    placement = Placement("fan", "gf180mcu", 0, 1000, 100, 1000, (0, 0, 10000, 100000),
                          (Row("ROW_0", "core", 0, 0, 100),), tuple(placed),
                          ({"name": "x", "direction": "INPUT", "x": 0, "y": 50000},),
                          (), {}, ())
    return netlist, placement


def _reached(netlist, net_name):
    """Original loads reached from ``net_name`` through buffers only."""
    drives = {}
    for net in netlist["nets"]:
        for driver in net["drivers"]:
            if "cell" in driver:
                drives[driver["cell"]] = net
    by_name = {net["name"]: net for net in netlist["nets"]}
    kinds = {cell["id"]: cell["kind"] for cell in netlist["cells"]}
    found, stack = [], [by_name[net_name]]
    while stack:
        for end in stack.pop()["loads"]:
            if kinds.get(end.get("cell")) == "BUF":
                stack.append(drives[end["cell"]])
            else:
                found.append((end["cell"], end["pin"], end.get("lane", 0)))
    return sorted(found)


def test_every_load_stays_on_its_driver_through_buffers():
    netlist, placement = _design(300)
    buffered, stats = buffer_fanout(netlist, placement, 16, GENERIC)
    assert _reached(buffered, "fan") == _reached(netlist, "fan")
    assert max(len(net["loads"]) for net in buffered["nets"]) <= 16
    assert stats["buffered_nets"] == 1 and stats["largest_net"] == 300
    buffers = [cell for cell in buffered["cells"] if cell["kind"] == "BUF"]
    assert len(buffers) == stats["buffers"] >= 300 // 16
    # Each buffer drives exactly one net and is driven by exactly one.
    driven = [d["cell"] for net in buffered["nets"] for d in net["drivers"] if "cell" in d]
    fed = [e["cell"] for net in buffered["nets"] for e in net["loads"]]
    for cell in buffers:
        assert driven.count(cell["id"]) == 1 and fed.count(cell["id"]) == 1
    # The original cells and the small nets are untouched.
    assert buffered["cells"][:300] == netlist["cells"]


def test_groups_are_local():
    netlist, placement = _design(256, seed=3)
    buffered, _ = buffer_fanout(netlist, placement, 16, GENERIC)
    where = {p.cell.name: (p.x, p.y) for p in placement.cells}
    leaf_spans = []
    for net in buffered["nets"]:
        points = [where[e["cell"]] for e in net["loads"] if e["cell"] in where]
        if net["name"].startswith("fan/") and len(points) > 1:
            xs, ys = zip(*points)
            leaf_spans.append((max(xs) - min(xs)) + (max(ys) - min(ys)) / 10)
    # The die is 10,000 x 100,000 (x10 down-weighted); a group spans far less.
    assert leaf_spans and max(leaf_spans) < 0.6 * (10000 + 10000)


def test_a_bused_register_load_weighs_its_lanes_and_stays_whole():
    netlist, placement = _design(10, reg_width=8)
    buffered, stats = buffer_fanout(netlist, placement, 6, GENERIC)
    assert stats["largest_net"] == 18
    assert _reached(buffered, "fan") == _reached(netlist, "fan")
    holders = [net for net in buffered["nets"]
               if any(e.get("cell") == "r" for e in net["loads"])]
    assert len(holders) == 1
    # Heavier than the limit, the bused load gets a buffer of its own on a
    # split net, so its lanes make one local net after register expansion.
    assert holders[0]["loads"] == [{"cell": "r", "lane": 0, "pin": "en"}]
    assert holders[0]["drivers"][0]["cell"].startswith("__fanout/fan/")


def test_small_nets_and_clock_nets_are_left_alone():
    netlist, placement = _design(20)
    netlist["nets"][0]["loads"][0]["pin"] = "clk"
    buffered, stats = buffer_fanout(netlist, placement, 4, GENERIC)
    assert buffered["nets"] == netlist["nets"] or \
        sorted(buffered["nets"], key=lambda n: n["name"]) == \
        sorted(netlist["nets"], key=lambda n: n["name"])
    assert stats["buffers"] == 0 and stats["skipped_clock_nets"] == 1


def test_limit_must_be_at_least_two():
    netlist, placement = _design(5)
    with pytest.raises(ValueError):
        buffer_fanout(netlist, placement, 1, GENERIC)


def test_place_with_fanout_returns_the_buffered_mapped_netlist():
    import json
    from pathlib import Path
    from pijl_silicon import pdk as pdk_module
    from pijl_silicon.place import place
    from pijl_silicon.place.model import validity

    design = Path(__file__).resolve().parents[1] / "designs/decoder/v3/gf180mcu.json"
    netlist = json.loads(design.read_text(encoding="utf-8"))
    silicon = pdk_module.load("gf180mcu", variant="gf180mcuD")
    result = place(silicon, netlist, fanout=2)
    assert validity(result)["valid"]
    buffered = result.source_netlist
    assert max(len(net["loads"]) for net in buffered["nets"]) <= 2
    buffers = [c for c in buffered["cells"] if c.get("source_generic_kind") == "BUF"]
    assert len(buffers) == result.metrics["fanout"]["buffers"] > 0
    assert all(c["cell"].endswith("__buf_1") for c in buffers)
    assert {c.cell.name for c in result.cells} >= {c["id"] for c in buffered["cells"]}


def test_nets_sharing_a_driver_are_counted_and_buffered_as_one():
    """One wire held as many one-load nets (RV32E's editor export) is one
    physical net; it gets buffered like a single net with all the loads."""
    netlist, placement = _design(40)
    fan = netlist["nets"][0]
    netlist["nets"][0:1] = [{"name": f"fan{i:03d}", "drivers": list(fan["drivers"]),
                             "loads": [load]} for i, load in enumerate(fan["loads"])]
    buffered, stats = buffer_fanout(netlist, placement, 8, GENERIC)
    assert stats["buffers"] > 0 and stats["merged_nets"] == 39
    assert stats["largest_after"] <= 8
    assert _reached(buffered, "fan000") == sorted(
        (load["cell"], load["pin"], load.get("lane", 0)) for load in fan["loads"])
    names = {net["name"] for net in buffered["nets"]}
    assert not names & {f"fan{i:03d}" for i in range(1, 40)}


def test_clock_nets_are_buffered_when_asked():
    netlist, placement = _design(20)
    for load in netlist["nets"][0]["loads"]:
        load["pin"] = "clk"
    plain, plain_stats = buffer_fanout(netlist, placement, 4, GENERIC)
    assert plain_stats["buffers"] == 0 and plain_stats["skipped_clock_nets"] == 1
    buffered, stats = buffer_fanout(netlist, placement, 4, GENERIC, clocks=True)
    assert stats["buffers"] > 0 and stats["buffered_clock_nets"] == 1
    assert stats["largest_after"] <= 4
    assert _reached(buffered, "fan") == sorted(
        (load["cell"], load["pin"], 0) for load in netlist["nets"][0]["loads"])
