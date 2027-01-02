"""Drop constant cells that drive nothing before placement.

A generic netlist can carry constant cells (``CONST``, mapped to tie cells)
whose outputs have no load at all: RV32E's has 27 constant 0s.  Placed,
each becomes a tie cell with a floating output.  Those cells are identical
and connected to nothing but the supplies, so LVS cannot tell them apart:
netgen reports the routed RV32E as matching "with 4 symmetries", which is
not a unique match.  They do nothing, so they are left out.

Only constants are dropped.  Other logic whose outputs go nowhere keeps its
inputs, which tell its copies apart, and it is the design's to remove.
"""
from __future__ import annotations

import copy


def _is_constant(cell: dict) -> bool:
    return cell.get("kind") == "CONST" or cell.get("source_generic_kind") == "CONST"


def drop_unused_constants(netlist: dict) -> tuple[dict, list[str]]:
    """Return ``netlist`` without its unloaded constant cells, and their ids.

    A constant cell is unloaded when no net it drives has a load (a cell
    pin or a top-level port).  Those nets go too: their only member is the
    dropped driver.  The input is not modified; with nothing to drop it is
    returned as it is.
    """
    cells = netlist.get("cells", ())
    constants = {cell["id"] for cell in cells if _is_constant(cell)}
    if not constants:
        return netlist, []
    loaded = set()
    driven = {}
    for net in netlist.get("nets", ()):
        owners = {end["cell"] for end in net.get("drivers", ()) if "cell" in end}
        for owner in owners & constants:
            driven.setdefault(owner, []).append(net)
            if net.get("loads"):
                loaded.add(owner)
        # A constant that appears as a load is used as such.
        loaded.update(end["cell"] for end in net.get("loads", ())
                      if end.get("cell") in constants)
    dead = sorted(constants - loaded)
    if not dead:
        return netlist, []
    gone = set(dead)
    pruned = copy.copy(netlist)
    pruned["cells"] = [cell for cell in cells if cell["id"] not in gone]
    pruned["nets"] = [net for net in netlist.get("nets", ())
                      if not ({end.get("cell") for end in net.get("drivers", ())} & gone
                              and not net.get("loads"))]
    return pruned, dead
