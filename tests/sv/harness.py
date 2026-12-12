"""Running one fixture's vectors through pijl and through the exported SystemVerilog.

Both sides get the *same* vectors, one per line / one per testbench step, and both
sides answer one text line per vector. The comparison is on that text, after the
normalisation described in `parse_outputs`: nothing else is allowed to differ.

The protocol (and why it is this one):

- one vector = the switches set to these values, then the circuit settles. On the pijl
  side that is one line of `pijl run <macro> -` (a bare `name=0 name=1`, which drives
  those inputs and settles); on the SV side it is `assign`-ing the inputs and waiting
  `#1`, which is enough for a netlist of zero-delay continuous assignments.
- only 0/1 are ever driven, so a difference can't be blamed on how X/Z were written
  down. Outputs may still be X (`x` in iverilog), and then both sides must say so:
  `X` in pijl, `x` in iverilog, normalised to `x`.
- the vectors start by driving the circuit into a known state (see fixtures.py), so
  power-on noise never has to be reproduced: both sides power on all-X and are then
  driven identically. pijl runs with `--noise 0` for exactly that reason.
"""

from __future__ import annotations

import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

_VECTOR_LINE = re.compile(r"^(?P<name>\"[^\"]*\"|\S+)=(?P<value>[01XZx z]+)$")


def pijl_lines(vectors: list[dict[str, int]]) -> list[str]:
    """One line-stream input line per vector, all on one line (`a=1 b=0`)."""
    return [" ".join(f"{k}={v}" for k, v in vec.items()) for vec in vectors]


def parse_outputs(line: str) -> dict[str, str]:
    """`q=0 qn=1` -> {"q": "0", "qn": "1"}; levels folded to lowercase.

    The documented normalisation: a *value* is compared as its level letter, with pijl's
    `X`/`Z` and iverilog's `x`/`z` the same thing (lowercased). Nothing else is folded:
    a bus stays the lane string pijl prints (most significant lane first, see HEADLESS),
    and pin names are compared exactly, as written by each side.
    """
    out: dict[str, str] = {}
    for word in line.split():
        name, _, value = word.rpartition("=")
        if not name:
            raise ValueError(f"not an output word: {word!r} (in {line!r})")
        name = name.strip('"')
        if any(c not in "01xz" for c in value.lower()):
            raise ValueError(f"not a level: {value!r} (in {line!r})")
        out[name] = value.lower()
    return out


def run_pijl(
    project: Path, macro: str, vectors: list[dict[str, int]], env: dict[str, str]
) -> list[dict[str, str]]:
    """Drive `vectors` through `pijl run <macro> -` and return one dict per vector."""
    lines = pijl_lines(vectors)
    proc = subprocess.run(
        [sys.executable, "-m", "pijl", "-p", str(project), "run", macro, "-", "--noise", "0"],
        input="\n".join(lines) + "\n",
        capture_output=True,
        text=True,
        env=env,
        timeout=120,
    )
    if proc.returncode not in (0, 3):
        raise AssertionError(f"pijl run failed ({proc.returncode}):\n{proc.stderr}")
    got = [parse_outputs(line) for line in proc.stdout.splitlines() if line.strip()]
    assert len(got) == len(lines), (len(got), len(lines), proc.stderr)
    return got


def export_sv(
    project: Path, macro: str, out: Path, env: dict[str, str], *extra: str
) -> str:
    """Write the macro's SystemVerilog to `out`; returns the exported text."""
    proc = subprocess.run(
        [sys.executable, "-m", "pijl", "-p", str(project), "export-sv", macro, "-o", str(out), *extra],
        capture_output=True,
        text=True,
        env=env,
        timeout=120,
    )
    if proc.returncode != 0:
        raise AssertionError(f"pijl export-sv failed ({proc.returncode}):\n{proc.stderr}")
    return out.read_text(encoding="utf-8")


@dataclass
class Sim:
    """Compile + run one testbench with the toolchain from `toolchain.find()`."""

    tool: object
    workdir: Path

    def run(self, tb: str, sv: str) -> list[str]:
        """$display lines from the testbench, stdout only."""
        tb_path = self.workdir / "tb.sv"
        sv_path = self.workdir / "dut.sv"
        tb_path.write_text(tb, encoding="utf-8")
        sv_path.write_text(sv, encoding="utf-8")
        vvp = self.workdir / "sim.vvp"
        cc = subprocess.run(
            [
                str(self.tool.iverilog),  # type: ignore[attr-defined]
                *self.tool.flags,  # type: ignore[attr-defined]
                "-g2012",
                "-o",
                str(vvp),
                str(tb_path),
                str(sv_path),
            ],
            capture_output=True,
            text=True,
            timeout=120,
        )
        assert cc.returncode == 0, f"iverilog refused the export:\n{cc.stdout}\n{cc.stderr}\n{sv}"
        run = subprocess.run(
            [str(self.tool.vvp), str(vvp)],  # type: ignore[attr-defined]
            capture_output=True,
            text=True,
            timeout=120,
        )
        assert run.returncode == 0, f"vvp failed:\n{run.stdout}\n{run.stderr}"
        return [line for line in run.stdout.splitlines() if line.strip()]
