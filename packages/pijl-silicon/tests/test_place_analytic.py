"""Analytic placer (B2B global + Abacus + window reorder), PDK-free."""
import numpy as np
import pytest

from pijl_silicon.place.analytic import _problem, analytic_cells, legalize
from pijl_silicon.place.model import Cell, Placement, PlacedCell, Row, hpwl, validity

SW, SH = 100, 1000


def _chain_placement(n_cells=60, rows=6, sites=80, seed=0):
    rng = np.random.default_rng(seed)
    cells = []
    for i in range(n_cells):
        width = SW * int(rng.integers(2, 6))
        cells.append(Cell(f"c{i:03d}", "logic", "M", width, SH, {}))
    row_objs = tuple(Row(f"ROW_{r}", "core", SW, (r + 1) * SH, sites,
                         "FS" if r % 2 else "N") for r in range(rows))
    # Random legal start: fill rows left to right in a shuffled order.
    order = rng.permutation(n_cells)
    offsets = [SW] * rows
    placed = []
    for k, i in enumerate(order):
        r = k % rows
        c = cells[i]
        y = row_objs[r].y + (SH if row_objs[r].orientation == "FS" else 0)
        placed.append(PlacedCell(c, offsets[r], y, row_objs[r].orientation))
        offsets[r] += c.width
    die = (0, 0, (sites + 2) * SW, (rows + 2) * SH)
    pins = ({"name": "a", "direction": "INPUT", "x": 0, "y": 3000},
            {"name": "z", "direction": "OUTPUT", "x": die[2], "y": 4000})
    nets = [{"name": "n_in", "connections": [("PIN", "a"), (cells[0].name, "A")]},
            {"name": "n_out", "connections": [(cells[-1].name, "Z"), ("PIN", "z")]}]
    for i in range(n_cells - 1):
        nets.append({"name": f"n{i:03d}", "connections": [(cells[i].name, "Z"), (cells[i + 1].name, "A")]})
    for i in range(0, n_cells - 5, 5):   # a few 3-pin nets
        nets.append({"name": f"m{i:03d}", "connections": [(cells[i].name, "B"), (cells[i + 3].name, "B"),
                                                         (cells[i + 5].name, "C")]})
    return Placement("chain", "synthetic", 0, 1000, SW, SH, die, row_objs,
                     tuple(sorted(placed, key=lambda p: p.cell.name)), pins, tuple(nets), {}, ())


def test_analytic_is_legal_and_shorter_than_random():
    start = _chain_placement()
    assert validity(start)["valid"]
    cells, stats = analytic_cells(start, seed=3)
    result = Placement(**{**{f: getattr(start, f) for f in start.__slots__}, "cells": cells})
    report = validity(result)
    assert report["valid"], report["errors"][:3]
    assert sorted(p.cell.name for p in cells) == sorted(p.cell.name for p in start.cells)
    assert hpwl(result) < 0.5 * hpwl(start)
    assert stats["detailed_hpwl_um"] <= stats["legal_hpwl_um"] + 1e-9


def test_analytic_is_deterministic():
    start = _chain_placement(seed=4)
    first, _ = analytic_cells(start, seed=1)
    second, _ = analytic_cells(start, seed=1)
    assert first == second


def test_abacus_packs_a_full_row_without_overlap():
    start = _chain_placement(n_cells=8, rows=1, sites=60)
    problem = _problem(start, 64)
    width = problem.widths.sum()
    # Every cell wants the same spot: Abacus must spread them along the row.
    x = np.full(len(problem.names), 2000.0)
    y = np.full(len(problem.names), problem.rows_y[0] + SH / 2)
    rows, lefts = legalize(problem, x, y)
    order = np.argsort(lefts)
    ends = lefts[order] + problem.widths[order]
    assert np.all(lefts[order][1:] >= ends[:-1] - 1e-9)
    assert np.all((lefts - problem.rows_x0[0]) % SW == 0)
    assert ends.max() - lefts.min() == pytest.approx(width)


def test_legalize_refuses_when_rows_are_over_capacity():
    start = _chain_placement(n_cells=30, rows=1, sites=200)
    problem = _problem(start, 64)
    problem.rows_x1 = problem.rows_x0 + 10 * SW
    with pytest.raises(ValueError, match="no row has room"):
        legalize(problem, np.zeros(30), np.zeros(30))


def test_spread_tracks_spaces_ports_evenly_and_skips_used():
    from pijl_silicon.place.engine import _spread_tracks
    used = {50}
    picks = _spread_tracks(list(range(100)), used, 4)
    assert picks == [12, 37, 62, 87]
    assert used == {50, 12, 37, 62, 87}
    # a taken spot moves to the next free track
    assert _spread_tracks([0, 1, 2, 3], {1}, 3) == [0, 2, 3]
    assert len(set(_spread_tracks(list(range(10)), set(), 10))) == 10


def test_edge_sites_never_shrink_a_row_below_the_widest_cell():
    """half_adder on GF180: 19-site rows, a 12-site xor2.  Four reserved
    sites at each end would leave 11 and the xor2 could go nowhere."""
    start = _chain_placement(n_cells=3, rows=3, sites=19, seed=0)
    wide = Cell("c000", "logic", "M", 12 * SW, SH, {})
    start = Placement(**{**{f: getattr(start, f) for f in start.__slots__},
                         "cells": tuple(PlacedCell(wide, SW, p.y, p.orientation)
                                        if p.cell.name == "c000" else p
                                        for p in start.cells)})
    problem = _problem(start, 64, edge_sites=4)
    assert min(problem.rows_x1 - problem.rows_x0) >= 12 * SW
    cells, stats = analytic_cells(start, seed=1)
    result = Placement(**{**{f: getattr(start, f) for f in start.__slots__}, "cells": cells})
    assert validity(result)["valid"]
    assert stats["edge_sites"] == 3


def test_gf180_full_adder_spread_ports_keep_off_supply_rail_lines():
    """Spread evenly, full_adder's three inputs landed exactly on the row
    boundaries (y = 7840, 23520, 39200: rail lines) and could not route."""
    import json
    from pathlib import Path
    from pijl_silicon.pdk import load
    from pijl_silicon.place import place

    root = Path(__file__).parents[1]
    netlist = json.loads((root / "designs/full_adder/v2/gf180mcu.json").read_text())
    result = place(load("gf180mcu"), netlist, seed=1, placer="analytic")
    rails = {r.y for r in result.rows} | {r.y + result.site_height for r in result.rows}
    assert not [p["name"] for p in result.pins if p["y"] in rails]
    assert validity(result)["valid"]


def test_order_pins_by_cells_permutes_each_side_by_where_cells_sit():
    from pijl_silicon.place.engine import _order_pins_by_cells
    start = _chain_placement(n_cells=4, rows=4, sites=20, seed=0)
    low, high = sorted(start.cells, key=lambda p: p.y)[0], sorted(start.cells, key=lambda p: p.y)[-1]
    pins = ({"name": "p0", "direction": "INPUT", "x": 0, "y": 1000},
            {"name": "p1", "direction": "INPUT", "x": 0, "y": 4000},
            {"name": "z", "direction": "OUTPUT", "x": start.die_area[2], "y": 2000})
    # p0 drives the highest cell and p1 the lowest: they should trade tracks.
    nets = ({"name": "a", "connections": [("PIN", "p0"), (high.cell.name, "A")]},
            {"name": "b", "connections": [("PIN", "p1"), (low.cell.name, "A")]},
            {"name": "c", "connections": [("PIN", "z"), (low.cell.name, "Z")]})
    placement = Placement(**{**{f: getattr(start, f) for f in start.__slots__},
                             "pins": pins, "nets": nets})
    ordered = {p["name"]: (p["x"], p["y"]) for p in _order_pins_by_cells(placement)}
    assert ordered == {"p0": (0, 4000), "p1": (0, 1000), "z": (start.die_area[2], 2000)}


def test_gf180_ripple8_edge_pins_follow_their_cells(monkeypatch):
    """Spread in name order, a[k] and b[k] sat half the left edge apart from
    each other and from bit k's cells; ripple8 then did not route."""
    import json
    from pathlib import Path
    from pijl_silicon.pdk import load
    from pijl_silicon.place import place

    root = Path(__file__).parents[1]
    netlist = json.loads((root / "designs/ripple_adder_8/v2/gf180mcu.json").read_text())
    pdk = load("gf180mcu")
    # On GF180's 3 metals ripple8's inputs are split west/south by default;
    # this test is about the order along one edge, so keep them all west.
    monkeypatch.setenv("PIJL_SPLIT_INPUTS", "0")
    monkeypatch.setenv("PIJL_PIN_ORDER", "0")
    by_name = place(pdk, netlist, seed=1, placer="analytic")
    monkeypatch.setenv("PIJL_PIN_ORDER", "1")
    ordered = place(pdk, netlist, seed=1, placer="analytic")
    assert validity(ordered)["valid"]
    assert hpwl(ordered) < 0.9 * hpwl(by_name)
    # The same tracks, given to different ports.
    side = lambda result: sorted(p["y"] for p in result.pins if p["x"] == 0)
    assert side(ordered) == side(by_name)
    assert [p["name"] for p in sorted(ordered.pins, key=lambda p: (p["x"], p["y"]))] != \
        [p["name"] for p in sorted(by_name.pins, key=lambda p: (p["x"], p["y"]))]


def test_gf180_ripple8_split_inputs_put_the_low_half_on_the_south_edge():
    """17 inputs on the west edge cannot all reach the core on GF180's three
    metals; split_inputs moves the half whose cells sit lowest south."""
    import json
    from pathlib import Path
    from pijl_silicon.pdk import load
    from pijl_silicon.place import place

    root = Path(__file__).parents[1]
    netlist = json.loads((root / "designs/ripple_adder_8/v2/gf180mcu.json").read_text())
    pdk = load("gf180mcu")
    plain = place(pdk, netlist, seed=1, placer="analytic",
                  analytic_options={"split_inputs": False})
    split = place(pdk, netlist, seed=1, placer="analytic",
                  analytic_options={"split_inputs": True})
    assert validity(split)["valid"]
    x0, y0, x1, y1 = split.die_area
    south = sorted((p for p in split.pins if p["y"] == y0), key=lambda p: p["x"])
    west = [p for p in split.pins if p["x"] == x0]
    assert len(south) == 8 and len(west) == 9
    assert all(p["direction"] == "INPUT" and p["layer"] == "Metal2" for p in south)
    assert all(p["x"] % 1120 == 0 and x0 + 4 * 1120 <= p["x"] <= x1 - 4 * 1120 for p in south)
    assert all(b["x"] - a["x"] >= 2 * 1120 for a, b in zip(south, south[1:]))
    assert sorted(split.metrics["analytic"]["south_inputs"]) == sorted(p["name"] for p in south)
    # The cells do not move; only the pins do.
    assert [(c.cell.name, c.x, c.y) for c in split.cells] == \
        [(c.cell.name, c.x, c.y) for c in plain.cells]
    placed_def = split.dumps_def()
    assert all(f"- {p['name']} + NET" in placed_def for p in south)
    assert placed_def.count("LAYER Metal2") == 8
    assert not any(p.get("layer") for p in plain.pins)


def test_gf180_south_edge_input_gets_a_metal2_port_label(tmp_path):
    from pathlib import Path
    import json
    from pijl_silicon.io import gds
    from pijl_silicon.pdk import load
    from pijl_silicon.place import place
    from pijl_silicon.route import route
    from pijl_silicon.route.gds import write_routed_gds

    root = Path(__file__).parents[1]
    netlist = json.loads((root / "designs/nand2/v1/generic.json").read_text())
    pdk = load("gf180mcu")
    placed = place(pdk, netlist, seed=1, placer="analytic",
                   analytic_options={"split_inputs": True})
    south = [p["name"] for p in placed.pins if p["y"] == placed.die_area[1]]
    assert south == ["a"]
    path = tmp_path / "nand2.gds"
    write_routed_gds(route(placed.def_document(), pdk, seed=1), path, pdk)
    library = gds.read(path)
    top = next(s for s in library.structures if s.name == placed.design)
    texts = {(el.first(gds.STRING).values()[0], el.layer) for el in top.elements
             if el.kind == gds.TEXT}
    assert ("a", 36) in texts      # Metal2 port text
    assert ("b", 34) in texts      # the west input keeps Metal1


def test_gf180_inputs_split_by_themselves_only_where_the_west_edge_is_crowded(monkeypatch):
    """West inputs per track, against 0.06 per routing layer: ripple8 (0.22)
    splits on 3 metals but not on 5; ripple4 (0.14) never splits."""
    import json
    from pathlib import Path
    from pijl_silicon.pdk import load
    from pijl_silicon.place import place

    monkeypatch.delenv("PIJL_SPLIT_INPUTS", raising=False)
    root = Path(__file__).parents[1]

    def south(design, variant, **kwargs):
        netlist = json.loads((root / f"designs/{design}/v2/gf180mcu.json").read_text())
        result = place(load("gf180mcu", variant=variant), netlist, seed=1,
                       placer="analytic", **kwargs)
        return sorted(p["name"] for p in result.pins if p["y"] == result.die_area[1])

    assert len(south("ripple_adder_8", "gf180mcuA")) == 8
    assert south("ripple_adder_8", "gf180mcuD") == []
    assert south("ripple_adder_4", "gf180mcuA") == []
    # The environment still forces it either way.
    monkeypatch.setenv("PIJL_SPLIT_INPUTS", "0")
    assert south("ripple_adder_8", "gf180mcuA") == []
    monkeypatch.setenv("PIJL_SPLIT_INPUTS", "1")
    assert len(south("ripple_adder_4", "gf180mcuA")) == 4
    # An explicit option wins over the environment.
    assert south("ripple_adder_4", "gf180mcuA",
                 analytic_options={"split_inputs": False}) == []


    netlist = json.loads((root / "designs/mux_tree/v3/gf180mcu.json").read_text())
    result = place(load("gf180mcu"), netlist, seed=1, placer="analytic")
    assert validity(result)["valid"]
    assert result.metrics["analytic"]["edge_sites"] == 2


def test_gf180_mux_tree_gives_back_row_halo_when_cells_do_not_pack():
    """mux_tree's 8-site cells did not pack into 18-site rows once three
    sites at each end were kept empty; the halo now shrinks until they do."""
    import json
    from pathlib import Path
    from pijl_silicon.pdk import load
    from pijl_silicon.place import place

    root = Path(__file__).parents[1]
    netlist = json.loads((root / "designs/mux_tree/v3/gf180mcu.json").read_text())
    result = place(load("gf180mcu"), netlist, seed=1, placer="analytic")
    assert validity(result)["valid"]
    assert result.metrics["analytic"]["edge_sites"] == 2


def test_gf180_crowded_east_outputs_split_onto_the_north_edge(monkeypatch):
    """ripple32 has 33 outputs on a narrow die's east edge; on GF180's three
    metals the half whose cells sit highest move north, on Metal2, beside
    their cells.  On five metals the east edge is not crowded."""
    import json
    from pathlib import Path
    from pijl_silicon.pdk import load
    from pijl_silicon.place import place

    monkeypatch.delenv("PIJL_SPLIT_OUTPUTS", raising=False)
    root = Path(__file__).parents[1]
    netlist = json.loads((root / "designs/ripple_adder_32/v2/gf180mcu.json").read_text())
    three = place(load("gf180mcu", variant="gf180mcuA"), netlist, seed=1, placer="analytic")
    assert validity(three)["valid"]
    x0, y0, x1, y1 = three.die_area
    north = [p for p in three.pins if p["y"] == y1 and p["x"] not in (x0, x1)]
    east = [p for p in three.pins if p["x"] == x1]
    assert len(north) == 16 and len(east) == 17
    assert all(p["direction"] == "OUTPUT" and p["layer"] == "Metal2" for p in north)
    assert sorted(p["name"] for p in north) == three.metrics["analytic"]["north_outputs"]
    xs = sorted(p["x"] for p in north)
    assert all(b - a >= 2 * 1120 for a, b in zip(xs, xs[1:]))
    # The outputs that moved are the ones whose cells sit highest.
    from pijl_silicon.place.model import positions
    xy = positions(three)
    def cell_y(pin):
        ys = [xy[c][1] for net in three.nets for c, t in net["connections"]
              if (("PIN", pin["name"]) in net["connections"]) and c != "PIN"]
        return sum(ys) / len(ys)
    assert min(cell_y(p) for p in north) >= max(cell_y(p) for p in east)

    five = place(load("gf180mcu", variant="gf180mcuD"), netlist, seed=1, placer="analytic")
    assert "north_outputs" not in five.metrics["analytic"]
    monkeypatch.setenv("PIJL_SPLIT_OUTPUTS", "0")
    off = place(load("gf180mcu", variant="gf180mcuA"), netlist, seed=1, placer="analytic")
    assert not any(p["y"] == y1 and p["x"] not in (x0, x1) for p in off.pins)

