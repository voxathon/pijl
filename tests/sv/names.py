"""`test_weird_names`: the port-name contract, checked against hardcoded expected names.

The exporter's own sanitizer is never imported here -- the expected names below are typed
out from the contract (`docs/sv-export.md`, "#sv" pinned text), so an exporter that
quietly renames things fails this test instead of agreeing with itself:

- an ugly label is sanitized: every character outside ``[A-Za-z0-9_]`` becomes ``_``, and
  runs of ``_`` collapse (`my d!` -> ``my_d``);
- a SystemVerilog reserved word gets a trailing ``_`` (`wire` -> ``wire_``,
  ``logic`` -> ``logic_``);
- an empty label (and a numeric one: `3`, `9`) falls back to the numbered pin name --
  ``in1``, ``in2``, ... for inputs, ``out1``, ``out2``, ... for outputs, numbered per
  side in pin order -- and that numbered name is sanitized like any other, so a pin
  labelled `9` becomes ``p_9`` (no identifier may start with a digit or an underscore);
- an n-lane pin is ``[n-1:0]`` with lane 0 = bit 0;
- ports are the input pins top to bottom, then the output pins top to bottom.

The module is compiled by real iverilog in `tests/test_sv_export.py`, so the whole file
has to be legal SystemVerilog, not just present.
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

from . import exporter, toolchain

TOP = "9 weird Names!"

#: (direction, name, width) in the order the fixture places the pins (`fixtures.sanitize`).
EXPECTED_PORTS: list[tuple[str, str, int]] = [
    ("input", "my_d", 1),  # label `my d!`
    ("input", "wire_", 1),  # label `wire` (reserved)
    ("input", "in3", 1),  # empty label: 3rd input pin by position
    ("input", "in4", 1),  # label `9`: reserved-free fallback, sanitized
    ("input", "bus", 2),  # 2 lanes
    ("output", "out1", 1),  # empty label: 1st output pin by position
    ("output", "p_5", 1),  # label `~5` (neither a clean identifier nor a plain number)
    ("output", "out_y", 2),  # label `out y`, 2 lanes
    ("output", "q_out", 1),  # label `q out`
    ("output", "logic_", 1),  # label `logic` (reserved)
]

#: The top module name: the title `9 weird Names!` -> `m_9_weird_names` (lowercased,
#: everything outside [A-Za-z0-9_] turned into `_`, runs collapsed, `m_` prefixed because
#: it would otherwise start with a digit).
EXPECTED_TOP = "m_9_weird_names"

_PORT = re.compile(r"^\s*(input|output)\s+logic\s*(?:\[(\d+):0\]\s*)?([A-Za-z_][A-Za-z0-9_]*)\s*$")


def ports_of(text: str, module: str) -> list[tuple[str, str, int]]:
    """The header of `module`, as (direction, name, width) -- ANSI header only, as pinned."""
    body = text.split(f"module {module}", 1)
    assert len(body) == 2, f"the export has no `module {module}`:\n{text}"
    header = body[1].split(");", 1)[0]
    out: list[tuple[str, str, int]] = []
    for line in header.splitlines():
        got = _PORT.match(line.strip().rstrip(","))
        if got:
            direction, lanes, name = got.groups()
            out.append((direction, name, int(lanes) + 1 if lanes else 1))
    return out


def check(tmp_path: Path, top: str = TOP, expected_top: str = EXPECTED_TOP) -> str:
    """Export `top`, assert the first line/the top module/the port list, compile it in
    iverilog. Returns the exported text (for the failure message, if any)."""
    from . import fixtures, harness

    dot = toolchain.find()
    assert dot is not None, toolchain.why_not()

    root = Path(tmp_path) / "data"
    project = fixtures.build(root)
    env = harness.env_for(root)
    exp = exporter.get(
        project, top, Path(tmp_path) / "weird.sv", root, env, harness.REPO, prefer_cli=True
    )

    assert exp.text.splitlines()[0].strip() == f"// pijl export-sv top={expected_top}", (
        f"first line is not `// pijl export-sv top={expected_top}`:\n" + exp.text.splitlines()[0]
    )
    assert exp.top == expected_top, f"top module is {exp.top!r}, expected {expected_top!r}"
    modules = [m for m in re.findall(r"^module\s+([A-Za-z_][A-Za-z0-9_]*)", exp.text, re.M)]
    assert modules[-1] == expected_top, f"the top module must be last, got modules {modules}"

    got = ports_of(exp.text, expected_top)
    assert got == EXPECTED_PORTS, (
        "port list is not the pinned one:\n"
        f"  expected {EXPECTED_PORTS}\n  got      {got}\n--- export ---\n{exp.text}"
    )
    return exp.text


def compiles(dot, workdir: Path, text: str) -> str:
    """Elaborate the export with real iverilog (a port list nobody can compile is no
    port list). Returns the compiler log."""
    workdir.mkdir(parents=True, exist_ok=True)
    sv = workdir / "weird.sv"
    sv.write_text(text, encoding="utf-8")
    got = subprocess.run(
        [str(dot.iverilog), *dot.flags, "-g2012", "-o", str(workdir / "weird.vvp"), str(sv)],
        capture_output=True,
        text=True,
        timeout=180,
    )
    log = f"--- iverilog ---\n{got.stdout}{got.stderr}"
    assert got.returncode == 0, f"iverilog refused the export:\n{log}\n--- export ---\n{text}"
    return log
