"""CONST (parts/templates/wiring/const.py): a fixed value, typed like a Python number,
cut to its width, driven strongly, exported as `assign out = W'hV;`."""

import pytest

from pijl.logic import ONE, ZERO, ints
from pijl.parts import builtin_registry
from pijl.sim import Circuit


@pytest.fixture
def c():
    return Circuit(builtin_registry())


def const(c, **props):
    return c.add_parts([c.registry.get("CONST")], [None], props=[props])[0]


def value(pin) -> int:
    v, known = ints(pin.state)
    assert known, pin.state
    return int(v)


@pytest.mark.parametrize(
    "width, text, want",
    [
        (8, "0x5A", 0x5A),
        (8, "90", 90),
        (8, "0b0101_1010", 0x5A),
        (8, "0o132", 0x5A),
        (4, "-1", 0xF),  # two's complement
        (4, "0x1F", 0xF),  # bits past the width are dropped
        (64, "-1", 2**64 - 1),  # the widest bus, every lane on
        (64, "0xDEAD_BEEF_CAFE_F00D", 0xDEADBEEFCAFEF00D),
    ],
)
def test_it_drives_its_value_cut_to_its_width(c, width, text, want):
    k = const(c, width=width, value=text)
    c.step()
    assert value(k.outputs[0]) == want


def test_one_lane(c):
    hi, lo = const(c, value="1"), const(c, value="0")
    c.step()
    assert hi.outputs[0].state == ONE and lo.outputs[0].state == ZERO


def test_a_new_value_shows_on_the_next_step(c):
    k = const(c, width=8, value="1")
    c.step()
    c.set_setting([k], "value", "0xFF")
    c.step()
    assert value(k.outputs[0]) == 0xFF


@pytest.mark.parametrize("bad", ["", "abc", "0xZZ", "1.5", "042", "0x"])
def test_a_value_that_isnt_a_number_is_refused(c, bad):
    k = const(c, width=8, value="3")
    with pytest.raises(ValueError):
        c.set_setting([k], "value", bad)


def test_sv():
    t = builtin_registry().get("CONST")
    assert t.sv({"width": 8, "value": "0x5A"}, [], ["{n8, n7, n6, n5, n4, n3, n2, n1}"], "u1") == [
        "assign {n8, n7, n6, n5, n4, n3, n2, n1} = 8'h5a;"
    ]
    assert t.sv({"width": 4, "value": "-1"}, [], ["q"], "u2") == ["assign q = 4'hf;"]
    assert t.sv({}, [], ["q"], "u3") == ["assign q = 1'h0;"]  # (the defaults)
