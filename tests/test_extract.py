"""Making a macro out of part of a board, and unpacking one (pijl/extract.py), without a
window: what comes out is checked for being well formed, and for computing exactly
what the board did before (truth tables, and a latch's memory)."""

import itertools
import random

import pytest

from pijl.engine import Engine
from pijl.extract import ExtractError, explode, extract
from pijl.parts.registry import layout_cached
from pijl.project import Project
from pijl.snapshot import MACRO, Snapshot
from pijl.storage import MacroStore


class Geo:
    """Parts drawn as the editor draws them, near enough: 80 wide (IN / OUT 40), a pin
    every 20 down each side, centered."""

    def __init__(self, board: Snapshot, catalog):
        self.board, self.catalog = board, catalog

    def _lay(self, uid):
        kind, _l, _x, _y, props = self.board.parts[uid]
        return layout_cached(self.catalog.get(kind), props, {})

    def rect(self, uid):
        kind, _l, x, y, _p = self.board.parts[uid]
        lay = self._lay(uid)
        w = 40 if kind in ("IN", "OUT") else 80
        cells = max([1, *lay.widths]) if kind in ("IN", "OUT") else 0
        return x, y, w, (max(len(lay.ins), len(lay.outs), cells, 1) + 1) * 20

    def pin(self, uid, is_input, index):
        x, y, w, h = self.rect(uid)
        lay = self._lay(uid)
        n = len(lay.ins if is_input else lay.outs)
        return (x if is_input else x + w, y + h / 2 + ((n - 1) / 2 - index) * 20)


def p(uid, i, is_input):
    return ("p", uid, is_input, i)


def wire(a, b, bends=(), apt=None, bpt=None):
    return (a, b, tuple(bends), apt, bpt)


@pytest.fixture
def eng(tmp_path, monkeypatch):
    monkeypatch.setenv("PIJL_DATA", str(tmp_path / "data"))
    Project.open("x")
    return Engine("x")


def save(eng, id, snap):
    MacroStore(eng.project.macros_dir).save(id, snap, eng.catalog)
    eng.catalog.book.forget()


def well_formed(snap: Snapshot, catalog):
    """What the editor's restore and the circuit count on."""
    feeds: dict = {}
    lays = {u: layout_cached(catalog.get(d[0]), d[4], {}) for u, d in snap.parts.items()}
    for uid, (src, dst, *_r, sp, dp) in sorted(snap.wires.items()):
        for ref, pt in ((src, sp), (dst, dp)):
            if ref[0] == "p":
                _, part, is_in, i = ref
                assert part in snap.parts, (uid, ref)
                assert i < len(lays[part].ins if is_in else lays[part].outs), (uid, ref)
                assert pt is None
                if is_in:
                    feeds[ref] = feeds.get(ref, 0) + 1
            else:
                assert ref[1] == uid or ref[1] in snap.wires, (uid, ref)
                assert ref[1] <= uid, f"wire {uid} hangs off a later wire {ref[1]}"
                assert pt is not None
        if src[0] == "p" and dst[0] == "p":
            assert src[2] != dst[2] and src[1] != dst[1], (uid, src, dst)
    assert all(n == 1 for n in feeds.values()), feeds


def table(eng, id):
    h = eng.harness(id, settle_ticks=0)
    return h.inputs, h.outputs, [
        (tuple(i.values()), tuple(o.values())) for i, o in h.truth_table()
    ]


def full_adder() -> Snapshot:
    """a, b, cin -> sum, cout, from two half adders' gates and an OR. The a/b fan-outs
    are trunks with branches (junctions), like boards drawn by hand."""
    parts = {
        1: ("IN", "a", 0.0, 200.0, {}),
        2: ("IN", "b", 0.0, 100.0, {}),
        3: ("IN", "cin", 0.0, 0.0, {}),
        10: ("XOR", "", 200.0, 200.0, {}),
        11: ("AND", "", 200.0, 100.0, {}),
        12: ("XOR", "s", 400.0, 200.0, {}),
        13: ("AND", "", 400.0, 100.0, {}),
        14: ("OR", "", 600.0, 100.0, {}),
        20: ("OUT", "sum", 800.0, 200.0, {}),
        21: ("OUT", "cout", 800.0, 100.0, {}),
    }
    wires = {
        1: wire(p(1, 0, False), p(10, 0, True), [(100, 230)]),
        2: wire(("w", 1), p(11, 0, True), [(100, 130)], (100, 230)),
        3: wire(p(2, 0, False), p(10, 1, True), [(120, 210)]),
        4: wire(("w", 3), p(11, 1, True), [(120, 110)], (120, 210)),
        5: wire(p(10, 0, False), p(12, 0, True)),
        6: wire(("w", 5), p(13, 0, True), [(340, 130)], (340, 220)),
        7: wire(p(3, 0, False), p(12, 1, True), [(360, 20), (360, 210)]),
        8: wire(("w", 7), p(13, 1, True), [(360, 110)], (360, 110)),
        9: wire(p(11, 0, False), p(14, 1, True), [(300, 120), (300, 60), (560, 60)]),
        10: wire(p(13, 0, False), p(14, 0, True)),
        11: wire(p(12, 0, False), p(20, 0, True)),
        12: wire(p(14, 0, False), p(21, 0, True)),
    }
    return Snapshot(parts, wires)


def roundtrip(eng, board, picked, name="part"):
    """Extract `picked` from `board` (saved as "before"), check it, and save the results
    as `name` and "after"; then explode the instance back out into "again"."""
    save(eng, "before", board)
    geo = Geo(board, eng.catalog)
    ex = extract(board, picked, name, eng.catalog, geo)
    well_formed(ex.body, eng.catalog)
    save(eng, name, ex.body)
    well_formed(ex.board, eng.catalog)
    save(eng, "after", ex.board)
    assert table(eng, "after") == table(eng, "before")
    ex2 = explode(ex.board, ex.instance, eng.catalog, Geo(ex.board, eng.catalog))
    well_formed(ex2.board, eng.catalog)
    save(eng, "again", ex2.board)
    assert table(eng, "again") == table(eng, "before")
    assert MACRO + name not in {d[0] for d in ex2.board.parts.values()}
    return ex, ex2


def test_half_adder_out_of_a_full_adder(eng):
    ex, ex2 = roundtrip(eng, full_adder(), {10, 11}, "ha")
    t = eng.catalog.get(MACRO + "ha")
    assert len(t.ins) == 2 and len(t.outs) == 2
    body_kinds = sorted(d[0] for d in ex.body.parts.values())
    assert body_kinds == ["AND", "IN", "IN", "OUT", "OUT", "XOR"]
    # the board: the instance in their place, the rest untouched
    kinds = sorted(d[0] for d in ex.board.parts.values())
    assert kinds.count(MACRO + "ha") == 1 and "XOR" in kinds and kinds.count("AND") == 1
    # pins in the order their wires come from: a above b; the XOR's output above the AND's
    assert t.ins == ("a", "b")
    # exploding gives the same parts back
    assert sorted(d[0] for d in ex2.board.parts.values()) == sorted(
        d[0] for d in full_adder().parts.values()
    )


def test_labels_name_the_pins(eng):
    roundtrip(eng, full_adder(), {12, 13, 14}, "tail")
    t = eng.catalog.get(MACRO + "tail")
    # cin comes from a labeled IN; sum goes to a labeled OUT
    assert "cin" in t.ins and "sum" in t.outs and "cout" in t.outs


def test_every_subset_of_the_full_adder(eng):
    gates = [10, 11, 12, 13, 14]
    for n in range(1, len(gates) + 1):
        for picked in itertools.combinations(gates, n):
            roundtrip(eng, full_adder(), set(picked), "sub")


def test_ports_cant_be_picked(eng):
    with pytest.raises(ExtractError, match="IN and OUT"):
        extract(full_adder(), {1, 10}, "x", eng.catalog, Geo(full_adder(), eng.catalog))
    with pytest.raises(ExtractError):
        extract(full_adder(), set(), "x", eng.catalog, Geo(full_adder(), eng.catalog))


def sr_latch() -> Snapshot:
    """Active-low set / reset NAND latch, its feedback wires bent around."""
    parts = {
        1: ("IN", "s", 0.0, 100.0, {}),
        2: ("IN", "r", 0.0, 0.0, {}),
        3: ("NAND", "", 100.0, 100.0, {}),
        4: ("NAND", "", 100.0, 0.0, {}),
        5: ("OUT", "q", 300.0, 100.0, {}),
        6: ("OUT", "nq", 300.0, 0.0, {}),
        7: ("NOT", "", 200.0, 200.0, {}),
        8: ("OUT", "notq", 400.0, 200.0, {}),
    }
    wires = {
        1: wire(p(1, 0, False), p(3, 0, True)),
        2: wire(p(2, 0, False), p(4, 1, True)),
        3: wire(p(3, 0, False), p(5, 0, True)),
        4: wire(("w", 3), p(4, 0, True), [(200, 60)], (200, 120)),
        5: wire(p(4, 0, False), p(6, 0, True)),
        6: wire(("w", 5), p(3, 1, True), [(220, 80)], (220, 20)),
        7: wire(p(3, 0, False), p(7, 0, True)),
        8: wire(p(7, 0, False), p(8, 0, True)),
    }
    return Snapshot(parts, wires)


def run(eng, id, seq):
    h = eng.harness(id, settle_ticks=0)
    out = []
    for s, r in seq:
        h.set(s=s, r=r)
        h.settle()
        out.append(tuple(h.read().values()))
    return out


def test_a_latch_keeps_its_memory(eng):
    seq = [(1, 0), (1, 1), (0, 1), (1, 1), (1, 0), (1, 1), (0, 1)]
    for picked in ({3, 4}, {3}, {4, 7}, {3, 4, 7}):
        board = sr_latch()
        save(eng, "before", board)
        want = run(eng, "before", seq)
        ex = extract(board, picked, "core", eng.catalog, Geo(board, eng.catalog))
        well_formed(ex.body, eng.catalog)
        save(eng, "core", ex.body)
        well_formed(ex.board, eng.catalog)
        save(eng, "after", ex.board)
        assert run(eng, "after", seq) == want, picked
        ex2 = explode(ex.board, ex.instance, eng.catalog, Geo(ex.board, eng.catalog))
        well_formed(ex2.board, eng.catalog)
        save(eng, "again", ex2.board)
        assert run(eng, "again", seq) == want, picked


def test_buses_keep_their_width(eng):
    """A 4-lane bus into a SPLIT, two of its lanes through NOTs."""
    parts = {
        1: ("IN", "d", 0.0, 0.0, {"width": 4}),
        2: ("SPLIT", "", 100.0, 0.0, {"width": 4}),
        3: ("NOT", "", 300.0, 100.0, {}),
        4: ("NOT", "", 300.0, 0.0, {}),
        5: ("OUT", "y0", 500.0, 100.0, {}),
        6: ("OUT", "y2", 500.0, 0.0, {}),
    }
    board = Snapshot(
        parts,
        {
            1: wire(p(1, 0, False), p(2, 0, True)),
            2: wire(p(2, 0, False), p(3, 0, True)),
            3: wire(p(2, 2, False), p(4, 0, True)),
            4: wire(p(3, 0, False), p(5, 0, True)),
            5: wire(p(4, 0, False), p(6, 0, True)),
        },
        wire_widths={1: 4},
    )
    well_formed(board, eng.catalog)
    ex, _ = roundtrip(eng, board, {2, 3, 4}, "bus")
    t = eng.catalog.get(MACRO + "bus")
    assert t.layout({})["widths"][0] == 4 and t.ins == ("d",)
    assert set(ex.body.wire_widths.values()) == {4}
    roundtrip(eng, board, {2}, "split")
    roundtrip(eng, board, {3, 4}, "nots")


def random_board(rng: random.Random, gates: int):
    """Random combinational logic: each gate's inputs from IN ports or earlier gates,
    with fan-outs drawn as branches (junctions) as often as pin-to-pin wires."""
    parts = {i + 1: ("IN", f"i{i}", 0.0, 100.0 * i, {}) for i in range(3)}
    wires: dict = {}
    sources = [(u, None) for u in parts]  # (part, its first wire: branch off it)
    kinds = ["AND", "OR", "XOR", "NAND", "NOT"]
    for g in range(gates):
        uid = 10 + g
        kind = rng.choice(kinds)
        parts[uid] = (kind, "", 200.0 + 100 * g, 50.0 * rng.randrange(6), {})
        for i in range(1 if kind == "NOT" else 2):
            k = rng.randrange(len(sources))
            src, first = sources[k]
            w = len(wires) + 1
            if first is not None and rng.random() < 0.5:
                wires[w] = wire(("w", first), p(uid, i, True), [(150.0 + g, 10.0 * w)], (1.0, 2.0))
            else:
                wires[w] = wire(p(src, 0, False), p(uid, i, True), [(150.0 + g, 10.0 * w)])
                if first is None:
                    sources[k] = (src, w)
        sources.append((uid, None))
    outs = [u for u in parts if u >= 10][-2:]
    for j, u in enumerate(outs):
        parts[100 + j] = ("OUT", f"o{j}", 2000.0, 100.0 * j, {})
        wires[len(wires) + 1] = wire(p(u, 0, False), p(100 + j, 0, True))
    return Snapshot(parts, wires)


def test_random_boards(eng):
    rng = random.Random(7)
    for _ in range(40):
        board = random_board(rng, rng.randrange(2, 8))
        gates = [u for u, d in board.parts.items() if d[0] not in ("IN", "OUT")]
        picked = set(rng.sample(gates, rng.randrange(1, len(gates) + 1)))
        roundtrip(eng, board, picked, "rnd")


def test_explode_refuses_what_isnt_a_macro(eng):
    board = full_adder()
    with pytest.raises(ExtractError):
        explode(board, 10, eng.catalog, Geo(board, eng.catalog))


def chaos_board(rng: random.Random, steps: int) -> Snapshot:
    """Random acyclic logic drawn every way the editor allows: pin-to-pin wires,
    branches off wires (and off branches), shared buses (a free-floating spine that
    tri-state buffers drive and gates read from), and dangling stubs."""
    parts: dict = {}
    wires: dict = {}
    nets: list[dict] = []  # {"pin": driver pin or None, "wires": [uids]}

    def new_wire(a, b, apt=None, bpt=None):
        uid = len(wires) + 1
        if a == "self":
            a, apt = ("w", uid), (1.0, uid * 1.0)
        if b == "self":
            b, bpt = ("w", uid), (2.0, uid * 1.0)
        wires[uid] = wire(a, b, [(rng.randrange(50) * 10.0, rng.randrange(50) * 10.0)], apt, bpt)
        return uid

    def read(net, pin):
        """Wire input `pin` to `net`."""
        if net["wires"] and (net["pin"] is None or rng.random() < 0.6):
            on = rng.choice(net["wires"])
            net["wires"].append(new_wire(("w", on), pin, (3.0, 4.0)))
        else:
            net["wires"].append(new_wire(net["pin"], pin))

    for i in range(4):
        parts[i + 1] = ("IN", f"i{i}", 0.0, 100.0 * i, {})
        nets.append({"pin": p(i + 1, 0, False), "wires": []})
    uid = 10
    for _ in range(steps):
        if rng.random() < 0.25:  # a bus
            spine = new_wire("self", "self")
            bus = {"pin": None, "wires": [spine]}
            for _ in range(rng.randrange(1, 4)):
                parts[uid] = ("TRI", "", 100.0 * uid, 0.0, {})
                for k in (0, 1):
                    read(rng.choice(nets), p(uid, k, True))
                bus["wires"].append(
                    new_wire(p(uid, 0, False), ("w", rng.choice(bus["wires"])), None, (5.0, 6.0))
                )
                uid += 1
            nets.append(bus)
        else:
            kind = rng.choice(["AND", "OR", "XOR", "NAND", "NOT", "BUF"])
            parts[uid] = (kind, rng.choice(["", "", f"g{uid}"]), 100.0 * uid, 50.0 * rng.randrange(8), {})
            for k in range(1 if kind in ("NOT", "BUF") else 2):
                read(rng.choice(nets), p(uid, k, True))
            nets.append({"pin": p(uid, 0, False), "wires": []})
            uid += 1
        if rng.random() < 0.2:  # a stub hanging off some wire
            net = rng.choice(nets)
            if net["wires"]:
                net["wires"].append(new_wire(("w", rng.choice(net["wires"])), "self", (7.0, 8.0)))
    for j, net in enumerate(rng.sample(nets[4:], min(3, len(nets) - 4))):
        parts[100 + j] = ("OUT", f"o{j}", 5000.0, 100.0 * j, {})
        read(net, p(100 + j, 0, True))
    return Snapshot(parts, wires)


def test_chaos_boards(eng):
    rng = random.Random(11)
    for _ in range(150):
        board = chaos_board(rng, rng.randrange(2, 9))
        gates = [u for u, d in board.parts.items() if d[0] not in ("IN", "OUT")]
        picked = set(rng.sample(gates, rng.randrange(1, len(gates) + 1)))
        try:
            roundtrip(eng, board, picked, "chaos")
        except ExtractError as e:
            assert "both sides" in str(e)


def test_explode_a_macro_with_a_wire_straight_through_and_a_pin_left_open(eng):
    body = Snapshot(
        {
            1: ("IN", "a", 0.0, 100.0, {}),
            2: ("IN", "unused", 0.0, 0.0, {}),
            3: ("OUT", "y", 200.0, 100.0, {}),
            4: ("NOT", "", 100.0, 0.0, {}),
            5: ("OUT", "ny", 200.0, 0.0, {}),
        },
        {1: wire(p(1, 0, False), p(3, 0, True)), 2: wire(("w", 1), p(4, 0, True), (), (50, 120)),
         3: wire(p(4, 0, False), p(5, 0, True))},
    )
    save(eng, "thru", body)
    board = Snapshot(
        {
            1: ("IN", "x", 0.0, 0.0, {}),
            2: ("IN", "z", 0.0, 100.0, {}),
            3: (MACRO + "thru", "", 100.0, 0.0, {}),
            4: ("OUT", "o", 300.0, 0.0, {}),
            5: ("OUT", "no", 300.0, 100.0, {}),
        },
        {1: wire(p(1, 0, False), p(3, 0, True)), 2: wire(p(3, 0, False), p(4, 0, True)),
         3: wire(p(3, 1, False), p(5, 0, True))},
    )
    save(eng, "before", board)
    ex = explode(board, 3, eng.catalog, Geo(board, eng.catalog))
    well_formed(ex.board, eng.catalog)
    save(eng, "again", ex.board)
    assert table(eng, "again") == table(eng, "before")
    assert sorted(d[0] for d in ex.board.parts.values()) == ["IN", "IN", "NOT", "OUT", "OUT"]


def test_macros_inside_the_selection_stay_macros(eng):
    ex0, _ = roundtrip(eng, full_adder(), {10, 11}, "ha")
    board = ex0.board  # a full adder with a placed "ha" on it
    picked = {ex0.instance, 13}
    save(eng, "before", board)
    ex = extract(board, picked, "outer", eng.catalog, Geo(board, eng.catalog))
    save(eng, "outer", ex.body)
    save(eng, "after", ex.board)
    well_formed(ex.board, eng.catalog)
    assert table(eng, "after") == table(eng, "before")
    assert MACRO + "ha" in {d[0] for d in ex.body.parts.values()}
