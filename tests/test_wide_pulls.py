"""PULLUP / PULLDOWN with a width: every lane of a bus pulled, each on its own, and
exported to SV as a pull per lane (checked in iverilog against pijl)."""

import numpy as np
import pytest

from pijl.logic import ONE, ZERO, Logic, ints
from pijl.parts import builtin_registry
from pijl.sim import Circuit


@pytest.fixture
def c():
    return Circuit(builtin_registry())


def add(c, kind, **props):
    return c.add_parts([c.registry.get(kind)], [None], props=[props])[0]


def lanes(pin):
    return np.asarray(pin.state.codes).tolist()


@pytest.mark.parametrize("kind, want", [("PULLDOWN", 0), ("PULLUP", 0xFF)])
def test_a_floating_bus_reads_the_pull(c, kind, want):
    p = add(c, kind, width=8)
    led = add(c, "OUT", width=8)
    c.connect(p.outputs[0], led.inputs[0])
    c.run_until_stable(20)
    v, known = ints(led.inputs[0].state)
    assert known and int(v) == want


def test_a_strong_driver_wins_on_its_lanes_only(c):
    """Lanes 0-3 driven (an IN through a merging SPLIT), lanes 4-7 left floating:
    a PULLUP on the bus shows only on 4-7."""
    sw = add(c, "IN", width=4)
    merge = add(c, "SPLIT", width=8, pattern="4", flip=True)
    p = add(c, "PULLUP", width=8)
    led = add(c, "OUT", width=8)
    c.connect(sw.outputs[0], merge.inputs[0])  # (lanes 0-3; 4-7's pin left floating)
    c.connect(merge.outputs[0], p.inputs[0])
    c.connect(p.outputs[0], led.inputs[0])
    for v in (0b0000, 0b1010, 0b0101):
        sw.outputs[0].state = v
        c.run_until_stable(20)
        got, known = ints(led.inputs[0].state)
        assert known and int(got) == 0xF0 | v, (v, lanes(led.inputs[0]))


def test_one_lane_is_unchanged(c):
    p = add(c, "PULLUP")
    c.run_until_stable(20)
    assert p.outputs[0].state is ONE
    p = add(c, "PULLDOWN")
    c.run_until_stable(20)
    assert p.outputs[0].state is ZERO
