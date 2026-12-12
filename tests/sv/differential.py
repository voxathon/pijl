"""One fixture, driven twice: through `pijl run` and through the exported SV in iverilog.

The fixture (`tests/sv/fixtures.py`) says which switches to drive and when; it says
nothing about what the answers should be. Both sides are asked the same questions:

- pijl: one line-stream line per vector, answered when the circuit reaches its fixpoint;
- iverilog: the exported netlist, driven by a generated testbench, sampled after `#1`
  (every net in the export is a zero-delay continuous assign, so one time step is all the
  delta cycles it can ever need -- no per-fixture settle constant anywhere).

The two answer lists are then compared as text (`harness.normalise`): same pin names, same
order, same 0/1/X levels. Agreement is the acceptance test.
"""

from __future__ import annotations

from pathlib import Path

from . import exporter, fixtures, harness, testbench, toolchain

REPO = harness.REPO


def unknown(level: str) -> str:
    """X and Z both mean "no stable level" here: pijl reports an undriven/fighting net as
    Z, a 4-state SV simulator reports it as x, and the export has no way to keep pijl's
    X/Z distinction (docs/sv-export.md: "loops stay loops, values may be x"). Only the
    loop fixture compares with that one licence; everything else is exact."""
    return "?" if level.lower() in ("x", "z") else level


def _loosen(lines: list[str]) -> list[str]:
    return [" ".join(f"{word.rsplit('=', 1)[0]}={unknown(word.rsplit('=', 1)[1])}" for word in line.split())
            for line in lines]


def case(tmp_path: Path, name: str, unknowns_equal: bool = False) -> list[str]:
    """Run fixture `name` on both sides and assert the traces are identical. Returns pijl's.

    `unknowns_equal`: treat X and Z as the same "no stable level" answer (combinational
    loops only -- see `unknown`). 0/1 must still match exactly.
    """
    tool = toolchain.find()
    assert tool is not None, toolchain.why_not()

    root = Path(tmp_path) / "data"
    project = fixtures.build(root)
    fixture = {f.name: f for f in fixtures.FIXTURES}[name]
    env = harness.env_for(root)

    # ---- pijl side
    answers, piji_log = harness.run_pijl(project, fixture.top, fixture.vectors, env)

    # ---- export (through the CLI: that is the documented interface)
    exp = exporter.get(
        project,
        fixture.top,
        Path(tmp_path) / f"{name}.sv",
        root,
        env,
        REPO,
        prefer_cli=True,
    )

    # ---- the contract: the export's port names are the fixture's pin labels, inputs
    # first then outputs, and the outputs are what `pijl run` prints.
    pairs = exporter.parse_ports(exp.text, exp.top)
    in_names = [n for d, n in pairs if d == "input"]
    out_names = [n for d, n in pairs if d == "output"]
    harness.check_shape(answers, out_names, piji_log)
    driven = {key for vec in fixture.vectors for key in vec}
    unknown = sorted(driven - set(in_names))
    assert not unknown, (
        f"fixture drives {unknown}, the export's top module {exp.top} has inputs {in_names}\n"
        f"--- export ---\n{exp.text}"
    )

    # ---- iverilog side: same vectors, same printed port order
    ports = [(n, 1, "input") for n in in_names] + [(n, 1, "output") for n in out_names]
    tb_text, _ = testbench.make_tb(exp.top, ports, fixture.vectors, out_names)
    sim_lines, sim_log = testbench.run(tool, Path(tmp_path) / "build", tb_text, exp.text, stem=name)

    # ---- the acceptance comparison
    kept, sival = harness.normalise(answers), harness.normalise(sim_lines)
    if unknowns_equal:
        kept, sival = _loosen(kept), _loosen(sival)
    assert kept == sival, _report(fixture.top, fixture.vectors, kept, sival, piji_log, sim_log, tb_text)
    return kept


def _report(
    top: str,
    vectors: list[dict[str, object]],
    piji: list[str],
    sival: list[str],
    piji_log: str,
    sim_log: str,
    tb_text: str,
) -> str:
    """Both traces side by side, plus the first differing vector, for a readable failure."""
    width = max((len(v) for v in piji + sival), default=0)
    rows = [f"vec {n:>2} | {'pijl':<{width}} | iverilog" for n in range(max(len(piji), len(sival)))]
    first = None
    for n in range(max(len(piji), len(sival))):
        a = piji[n] if n < len(piji) else "<missing>"
        b = sival[n] if n < len(sival) else "<missing>"
        rows.append(f"vec {n:>2} | {a:<{width}} | {b}")
        if first is None and a != b:
            first = n
    what = f"first difference at vector {first}: {vectors[first]}" if first is not None else "different lengths"
    return (
        f"pijl and the exported SystemVerilog disagree on macro {top!r} ({what})\n"
        + "\n".join(rows)
        + f"\n--- testbench ---\n{tb_text}\n{piji_log}\n{sim_log}"
    )
