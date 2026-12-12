"""The pijl side of the differential test: `pijl run <macro> -`, one line per vector.

The protocol (see HEADLESS.md, "Streams: lines and raw"):

- one input line = drive the named switches to these levels, then let the circuit run
  until stable (the line stream settles by default -- that is pijl's *fixpoint*, the
  matching notion of "quiescence" for the `#1` on the iverilog side);
- pijl answers one line per input line: ``q=0 qn=1``, the macro's output pins in pin
  order, a level the letter ``0``, ``1``, ``X`` or ``Z``.

The comparison is on that text, after exactly one normalisation (``normalise``):

- whitespace runs collapse to one space and blank lines go;
- the line is lowercased, because pijl prints ``X``/``Z`` and iverilog's ``%b`` prints
  ``x``/``z``, and nothing else about a 4-state level's spelling matters.

Nothing else is folded or tolerated: the pin names must match exactly, the pin order
must match exactly, and a level that differs (0 vs X, say) fails. iverilog's ``%b``
prints ``x`` for *any* unknown bit, so the two sides also agree on "some lane unknown"
without either of them inventing a 0.

Only 0/1 are ever *driven* (``fixtures.py``), so a mismatch can never be blamed on how
a driven X was written down.

`--noise 0`: no power-on noise, so a fresh gate loop is all X on the pijl side, exactly
like a fresh structural netlist in a 4-state SV simulator. Every fixture walks its state
into a known value with its first vectors instead of relying on noise.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]

#: one answer line: `name=level` words, a level one of 0 1 X Z. A pin name is quoted
#: by `pijl run` when it holds a space or `=`, so allow that.
_ANSWER = re.compile(r'^("(?:[^"]*)"|\S+)=([01XZ]+)(?: ("(?:[^"]*)"|\S+)=([01XZ]+))*$')


def pijl_lines(vectors: list[dict[str, object]]) -> list[str]:
    """One line-stream input line per vector.

    A vector is ``{"d": 1, "clk": 0}`` (only the switches named change; the rest keep
    their level, which is 0 at power-on because that is what pijl's IN part powers on
    at). A fixture with no inputs at all gets ``step 0``: a line the stream accepts,
    runs nothing extra, and still answers. (A blank line would be skipped silently.)
    """
    out = []
    for vec in vectors:
        line = " ".join(f"{name}={value}" for name, value in vec.items())
        out.append(line or "step 0")
    return out


def normalise(lines: list[str]) -> list[str]:
    """The one documented normalisation: whitespace and level-letter case."""
    return [" ".join(line.split()).lower() for line in lines if line.strip()]


def env_for(root: Path) -> dict[str, str]:
    """The environment a pijl subprocess gets: headless, this tree's src, this data root."""
    env = dict(os.environ)
    env["PYGLET_HEADLESS"] = "1"
    src = str(REPO / "src")
    env["PYTHONPATH"] = src if not env.get("PYTHONPATH") else src + ":" + env["PYTHONPATH"]
    env["PIJL_DATA"] = str(root)
    return env


def run_pijl(
    project: Path,
    macro: str,
    vectors: list[dict[str, object]],
    env: dict[str, str],
    *extra: str,
) -> tuple[list[str], str]:
    """Drive the vectors through `pijl run <macro> -`; returns (raw answer lines, log).

    The circuit is settled to its fixpoint (no ``--ticks``): a fixed tick count is a
    hand-tuned constant and the whole point of the comparison is that both sides are
    sampled where they have stopped changing.
    """
    lines = pijl_lines(vectors)
    cmd = [
        sys.executable,
        "-m",
        "pijl",
        "-p",
        str(project),
        "run",
        macro,
        "-",
        "--noise",
        "0",
        *extra,
    ]
    proc = subprocess.run(
        cmd,
        input="\n".join(lines) + "\n",
        capture_output=True,
        text=True,
        env=env,
        timeout=180,
    )
    log = f"--- pijl ({' '.join(cmd[3:])}) exit {proc.returncode} ---\n{proc.stdout}{proc.stderr}"
    assert proc.returncode == 0, f"`pijl run` failed ({proc.returncode}), not a settled trace:\n{log}"
    answers = [line for line in proc.stdout.splitlines() if line.strip()]
    assert len(answers) == len(lines), (
        f"`pijl run` answered {len(answers)} lines for {len(lines)} vectors:\n{log}"
    )
    return answers, log


def check_shape(lines: list[str], expected_outputs: list[str], log: str) -> None:
    """Every answer is the macro's output pins, in order, each exactly one level."""
    for n, line in enumerate(lines):
        assert _ANSWER.match(line), f"answer {n} is not `name=level` words: {line!r}\n{log}"
        names = [word.rsplit("=", 1)[0].strip('"') for word in line.split()]
        assert names == expected_outputs, (
            f"answer {n} lists {names}, the macro's outputs are {expected_outputs}\n{log}"
        )
