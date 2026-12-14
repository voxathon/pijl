"""SPLIT's Pull (up / down): every lane pulled like a PULLUP / PULLDOWN of priority 0,
so a lane nothing drives reads the pull instead of Z. The engine adds a weak pin per
lane that's never evaluated (Layout.pull), so each case runs on every engine config,
and inside a macro (collapsed or not)."""

import itertools

import numpy as np
import pytest

from pijl.logic import ONE, ZERO, Logic, ints
from pijl.macros import Catalog
from pijl.parts import builtin_registry, fresh_props
from pijl.parts.contract import layout_of
from pijl.sim import Circuit
from pijl.sim.config import OPTIONS, EngineConfig
from pijl.snapshot import Snapshot

CONFIGS = [EngineConfig(**dict(zip(OPTIONS, combo))) for combo in itertools.product(*OPTIONS.values())]


def board(config, catalog=None):
    return Circuit(catalog or builtin_registry(), settle_ticks=0, config=config)


def add(c, kind, **props):
    t = c.registry.get(kind)
    return c.add_parts([t], [None], props=[fresh_props(t) | props])[0]


def value(pin):
    v, known = ints(pin.state)
    return int(v) if known else None


def lanes(pin):
    return np.asarray(pin.state.codes).tolist()


def merger(c, pull, width=8, pattern="4"):
    """An IN (pattern's first piece wide) into a merging SPLIT, the rest of its pins left
    empty, the bus into an OUT."""
    first = int(pattern.split(",")[0])
    sw = add(c, "IN", width=first)
    s = add(c, "SPLIT", width=width, pattern=pattern, flip=True, pull=pull)
    led = add(c, "OUT", width=width)
    c.connect(sw.outputs[0], s.inputs[0])
    c.connect(s.outputs[0], led.inputs[0])
    return sw, s, led


@pytest.mark.parametrize("config", CONFIGS, ids=str)
@pytest.mark.parametrize("pull, fill", [("down", 0x00), ("up", 0xF0)])
def test_empty_pins_read_the_pull_driven_ones_what_drives_them(config, pull, fill):
    c = board(config)
    sw, _s, led = merger(c, pull)
    for v in (0b0000, 0b1010, 0b0101, 0b1111):
        sw.outputs[0].state = v
        assert c.run_until_stable(20) is not None
        assert value(led.inputs[0]) == fill | v, (pull, v, lanes(led.inputs[0]))


@pytest.mark.parametrize("config", CONFIGS, ids=str)
def test_no_pull_leaves_them_floating(config):
    c = board(config)
    sw, _s, led = merger(c, "none")
    sw.outputs[0].state = 0b0110
    c.run_until_stable(20)
    assert lanes(led.inputs[0])[4:] == [0, 0, 0, 0]  # (Z)


@pytest.mark.parametrize("config", CONFIGS, ids=str)
def test_a_splitter_pulls_a_floating_bus(config):
    """Not flipped: nothing on the bus, so every piece reads the pull."""
    c = board(config)
    s = add(c, "SPLIT", width=8, pattern="4,4", pull="up")
    a, b = add(c, "OUT", width=4), add(c, "OUT", width=4)
    c.connect(s.outputs[0], a.inputs[0])
    c.connect(s.outputs[1], b.inputs[0])
    c.run_until_stable(20)
    assert value(a.inputs[0]) == value(b.inputs[0]) == 0xF


@pytest.mark.parametrize("config", CONFIGS, ids=str)
def test_it_ranks_with_pull_parts_by_priority(config):
    """The SPLIT's pull is priority 0: an equal PULLUP that disagrees fights (X), a
    higher one wins."""
    c = board(config)
    s = add(c, "SPLIT", width=1, pattern="", pull="down")
    up = add(c, "PULLUP")
    led = add(c, "OUT")
    c.connect(s.outputs[0], up.inputs[0])
    c.connect(up.outputs[0], led.inputs[0])
    c.run_until_stable(20)
    assert led.inputs[0].state not in (ONE, ZERO)  # (X: a fight)
    c.set_setting([up], "priority", 1)
    c.run_until_stable(20)
    assert led.inputs[0].state is ONE


@pytest.mark.parametrize("config", CONFIGS, ids=str)
def test_removing_it_takes_the_pull_away(config):
    c = board(config)
    sw, s, led = merger(c, "up")
    c.run_until_stable(20)
    assert value(led.inputs[0]) == 0xF0
    c.remove_part(s)
    c.run_until_stable(20)
    assert lanes(led.inputs[0]) == [0] * 8  # (nothing on it: Z)


def _macro_catalog() -> Catalog:
    """macro:pad -- a 4-lane `a` into a merging SPLIT pulled down, out as an 8-lane `q`:
    zero extension, with nothing wired to the top pin."""
    parts = {
        1: ("IN", "a", 0, 0, {"width": 4}),
        2: ("SPLIT", "", 100, 0, {"width": 8, "pattern": "4", "flip": True, "pull": "down"}),
        3: ("OUT", "q", 200, 0, {"width": 8}),
    }
    wires = {
        1: (("p", 1, False, 0), ("p", 2, True, 0), (), None, None),
        2: (("p", 2, False, 0), ("p", 3, True, 0), (), None, None),
    }
    snap = Snapshot(parts, wires, wire_widths={1: 4, 2: 8})
    return Catalog(builtin_registry(), lambda name: snap)


@pytest.mark.parametrize("config", CONFIGS, ids=str)
def test_inside_a_macro(config):
    """Two instances (the second is stamped from the first's blueprint)."""
    c = board(config, _macro_catalog())
    for v in (0b1001, 0b0110):
        m = c.add_part("macro:pad")
        sw, led = add(c, "IN", width=4), add(c, "OUT", width=8)
        c.connect(sw.outputs[0], m.inputs[0])
        c.connect(m.outputs[0], led.inputs[0])
        sw.outputs[0].state = v
        c.run_until_stable(40)
        assert value(led.inputs[0]) == v, (v, lanes(led.inputs[0]))


def test_the_layout_says_it_and_checks_it():
    t = builtin_registry().get("SPLIT")
    assert layout_of(t, fresh_props(t)).pull is None
    assert layout_of(t, fresh_props(t) | {"pull": "down"}).pull == "down"

    class Bad(type(t)):
        def layout(self, props):
            return {**super().layout(props), "pull": "sideways"}

    with pytest.raises(ValueError, match="pull"):
        layout_of(Bad(), {})
