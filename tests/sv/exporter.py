"""Getting the SystemVerilog out of pijl, and reading back what it says about itself.

The acceptance path is the command line:

    pijl -p <project> export-sv <macro> -o out.sv

The contract (`#sv`, orchestrator wake 7, pinned): the top module is named on the command
line; the file's first line is exactly ``// pijl export-sv top=<module_name>``; the top
module is the last module in the file; the ports are the macro's input pins (top to
bottom) then its output pins, named from the pin labels with lane 0 = bit 0.

Everything else here is a fallback for a tree where the subcommand hasn't landed yet: the
exporter's library entry point, driven in-process. When both are missing the test fails
with the list of what was tried -- an absent exporter is not something to skip past
silently, but it *is* worth being able to test the module before the CLI is wired up.
"""

from __future__ import annotations

import importlib
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

TOP_LINE = re.compile(r"^// pijl export-sv top=([A-Za-z_][A-Za-z0-9_]*)\s*$")
_MODULE = re.compile(r"\bmodule\s+([A-Za-z_][A-Za-z0-9_]*)\s*(?:\(([^;]*?)\))?\s*;", re.S)
_COMMENTS = re.compile(r"//[^\n]*")


@dataclass
class Export:
    """The exported text, its top module, and how the test got it."""

    text: str
    top: str
    how: str


def clean_port_name(item: str) -> tuple[str, str]:
    """("input logic [3:0] d[3]", "d") -> ("input", "d") for one port-list item."""
    body = _COMMENTS.sub(" ", item)
    words = re.findall(r"[A-Za-z_][A-Za-z0-9_]*", body)
    direction = next((w for w in words if w in ("input", "output", "inout")), "")
    return (direction, words[-1] if words else "")


def parse_ports(text: str, module: str) -> list[tuple[str, str]]:
    """The module's ports as (direction, name), in the order the header declares them.

    Handles the ANSI header the contract asks for (``module m (input logic a, output b);``)
    and, for robustness, a non-ANSI body (``module m; input a; output b;``).
    """
    body = _COMMENTS.sub("", text)
    for match in _MODULE.finditer(body):
        if match.group(1) != module:
            continue
        header = match.group(2)
        if header and header.strip():
            ports = [clean_port_name(item) for item in header.split(",")]
            ports = [(d, n) for d, n in ports if n]
            if ports and all(d for d, _n in ports):
                return ports
        # no directions in the header: the declarations are in the body
        rest = body[match.end() :]
        end = re.search(r"\bendmodule\b", rest)
        chunk = rest[: end.start()] if end else rest
        ports = []
        for decl in re.finditer(r"^\s*(input|output|inout)\b([^;]*);", chunk, re.M):
            names = re.findall(r"[A-Za-z_][A-Za-z0-9_]*", decl.group(2))
            names = [n for n in names if n not in ("logic", "wire", "reg", "bit", "signed", "unsigned")]
            ports += [(decl.group(1), n) for n in names[-1:]]
        return ports
    raise AssertionError(f"the export has no module {module!r}:\n{text}")


def top_module(text: str) -> str:
    """The top's name from the first line; failing that, the last module in the file."""
    first = text.splitlines()[0] if text.splitlines() else ""
    got = TOP_LINE.match(first)
    if got:
        return got.group(1)
    mods = re.findall(r"\bmodule\s+([A-Za-z_][A-Za-z0-9_]*)", _COMMENTS.sub("", text))
    if not mods:
        raise AssertionError(
            "the export's first line is not `// pijl export-sv top=<module>` and it has no module:\n"
            + text[:2000]
        )
    return mods[-1]


def _env(base: dict[str, str], repo: Path) -> dict[str, str]:
    env = dict(base)
    env["PYGLET_HEADLESS"] = "1"
    src = str(repo / "src")
    env["PYTHONPATH"] = src if not env.get("PYTHONPATH") else src + ":" + env["PYTHONPATH"]
    return env


def via_cli(project: Path, macro: str, out: Path, data: Path | None, base_env: dict[str, str]) -> Export:
    """`pijl export-sv <macro> -o out.sv`; raises AssertionError on any failure."""
    cmd = [sys.executable, "-m", "pijl"]
    if data is not None:
        cmd += ["--data", str(data)]
    cmd += ["-p", str(project), "export-sv", macro, "-o", str(out)]
    proc = subprocess.run(cmd, capture_output=True, text=True, env=base_env, timeout=120)
    if proc.returncode != 0 or not out.is_file():
        raise AssertionError(
            f"`pijl export-sv` failed ({proc.returncode}):\n{proc.stdout}\n{proc.stderr}"
        )
    text = out.read_text(encoding="utf-8")
    return Export(text=text, top=top_module(text), how="cli")


def via_library(project: Path, macro: str, base_env: dict[str, str], repo: Path) -> Export | None:
    """The exporter as a library, for a tree where the subcommand isn't there yet.

    Tries, in order: ``pijl.export_sv.export_sv(engine, macro)``,
    ``pijl.export_sv.export(engine, macro)``, ``pijl.export_sv.Exporter(engine).export(...)``.
    Returns None if the module isn't there at all (a different signature is reported).
    """
    import os

    old = dict(os.environ)
    os.environ.update(_env(base_env, repo))
    try:
        try:
            mod = importlib.import_module("pijl.export_sv")
        except ImportError:
            return None
        from pijl.engine import Engine

        engine = Engine(project)
        got = None
        for fn_name in ("export_sv", "export"):
            fn = getattr(mod, fn_name, None)
            if callable(fn):
                try:
                    got = fn(engine, macro)
                except TypeError:
                    continue
                if got is not None:
                    how = f"library: {fn_name}()"
                    break
        if got is None:
            cls = getattr(mod, "Exporter", None)
            if cls is not None:
                got = cls(engine).export(engine.macro(macro))
                how = "library: Exporter().export()"
        if got is None:
            return None
    finally:
        os.environ.clear()
        os.environ.update(old)
    text = got if isinstance(got, str) else getattr(got, "text", None)
    if not isinstance(text, str):
        raise AssertionError(f"pijl.export_sv returned {type(got)!r}, not SV text")
    return Export(text=text, top=top_module(text), how=how)


def get(
    project: Path,
    macro: str,
    out: Path,
    data: Path | None,
    env: dict[str, str],
    repo: Path,
    prefer_cli: bool = True,
) -> Export:
    """The export, through the CLI if it is wired up, else through the library."""
    tried: list[str] = []
    order = ("cli", "library") if prefer_cli else ("library", "cli")
    for which in order:
        try:
            if which == "cli":
                tried.append("`pijl export-sv` (cli)")
                return via_cli(project, macro, out, data, env)
            tried.append("pijl.export_sv (library)")
            got = via_library(project, macro, env, repo)
            if got is not None:
                return got
            tried[-1] += ": no pijl/export_sv.py"
        except AssertionError as e:
            tried.append(f"  {e}")
    raise AssertionError("no SystemVerilog exporter:\n  " + "\n  ".join(tried))
