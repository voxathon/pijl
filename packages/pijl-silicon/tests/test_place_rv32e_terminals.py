"""PDK-free regression: signed RV32E v3 expands to single-owner terminals.

route/c4df (evidence/route/rv32e_v3_gf180_seed23_runc4df) stopped with
``terminal ('rv32e/445[0]', 'Q') belongs to nets __place_q_feedback/...
and __port/...``: register expansion added a Q->D hold net beside the
original Q fanout nets, and the signed source names one electrical node
under several aliases (``__port/*``, ``__split/*``).  ``_nets`` now unions
aliases into electrical components.  This test runs the real expansion and
``_nets`` on the signed source without an installed PDK, using the GF180
logical->physical pin maps from ``GENERIC_CELLS``.
"""
from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

from pijl_silicon.place.engine import GENERIC_CELLS, _expand_registers, _nets

ROOT = Path(__file__).resolve().parents[1]


def _expanded():
    source = json.loads((ROOT / "designs/rv32e/v3/generic.json").read_text(encoding="utf-8"))
    expanded = _expand_registers(SimpleNamespace(name="gf180mcu"), source)
    generic = GENERIC_CELLS["gf180mcu"]
    cells = []
    for raw in expanded["cells"]:
        physical = raw.get("physical") or {}
        pin_map = dict(physical.get("pin_map")
                       or generic.get(raw.get("kind"), (None, {}))[1])
        cells.append(SimpleNamespace(name=raw["id"], pin_map=pin_map))
    top = {end["pin"] for net in expanded["nets"]
           for end in net.get("drivers", []) + net.get("loads", []) if "cell" not in end}
    return expanded, cells, [{"name": name} for name in sorted(top)]


def test_signed_rv32e_expands_to_single_owner_terminals():
    expanded, cells, pins = _expanded()
    nets = _nets(expanded, cells, pins)  # raises PlacementError on a shared terminal
    owners = {}
    for net in nets:
        for terminal in net["connections"]:
            assert terminal not in owners, (terminal, owners.get(terminal), net["name"])
            owners[terminal] = net["name"]
    # The c4df terminal: one component holds the register's Q, its own hold
    # D, and the fanout that used to live on separate alias nets.
    q = owners[("rv32e/445[0]", "Q")]
    assert owners[("rv32e/445[0]", "D")] == q
    component = next(net for net in nets if net["name"] == q)
    assert len(component["connections"]) > 2
    # External register data stays on the scan input, never on D.
    assert owners[("rv32e/445[0]", "SI")] != q
