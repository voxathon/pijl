"""Acceptance test for `pijl export-sv`: the exported netlist must simulate, in a real
SystemVerilog simulator, exactly like the pijl engine runs the same macro.

Every test here is differential (`tests/sv/differential.py`): build a fixture with pijl's
own project API, drive a scripted 0/1 input sequence through `pijl run <macro> -` and
through the exported SV under iverilog, and require the two traces to be the same text.

These pass rather than skip in CI: `.github/workflows/tests.yml` installs iverilog, and
`tests/sv/toolchain.py` also finds an extracted package in `$XDG_CACHE_HOME` (or fetches
one with `tools/fetch_iverilog.sh`).
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from sv import differential, names, toolchain  # noqa: E402

TOOL = toolchain.find()
needs_iverilog = pytest.mark.skipif(TOOL is None, reason=toolchain.why_not())


@needs_iverilog
def test_d_latch(tmp_path):
    """Stateful: `q` follows `d` while `en` is high and holds it while `en` is low."""
    differential.case(tmp_path, "d_latch")


@needs_iverilog
def test_dff(tmp_path):
    """Two `d latch` macros back to back, so the export has to nest modules."""
    differential.case(tmp_path, "dff")


@needs_iverilog
def test_4bit_counter(tmp_path):
    """A synchronous 4-bit counter: four nested macros plus a pile of gates."""
    differential.case(tmp_path, "counter4")


@needs_iverilog
def test_adder(tmp_path):
    """Purely combinational: a 4-bit ripple-carry adder, no state at all."""
    differential.case(tmp_path, "adder4")


@needs_iverilog
def test_combinational_loop(tmp_path):
    """A two-inverter ring: the export keeps the loop, and both sides report X."""
    # A combinational loop is exported as the same gate loop; both sides report "no
    # stable level", but pijl says Z where iverilog says x, so X == Z here.
    differential.case(tmp_path, "ring", unknowns_equal=True)


@needs_iverilog
def test_sanitization(tmp_path):
    """Port names come from the pin labels, sanitized: ugly, reserved, empty, numeric, and
    a 2-lane bus. The expected names are hardcoded in tests/sv/names.py from the contract,
    never imported from the exporter's sanitizer."""
    text = names.check(tmp_path)
    names.compiles(TOOL, tmp_path / "build", text)
