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
