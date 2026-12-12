"""Where iverilog is, when it is anywhere (CI installs it; the sandbox has it in the cache).

Lookup order, so the same tests work in CI (`apt-get install iverilog` -> on PATH) and in
a sandbox where nothing may be installed (`apt-get download iverilog` + `dpkg-deb -x`
into the cache, which is what tools/fetch_iverilog.sh does):

1. ``$PIJL_IVERILOG_BIN``: a directory holding ``iverilog`` and ``vvp``;
2. ``iverilog`` / ``vvp`` on PATH (a distro package; needs no ``-B``);
3. ``$XDG_CACHE_HOME/iv/usr/bin`` (an extracted package);
4. ``$XDG_CACHE_HOME/pijl-iverilog/usr/bin`` (an extracted package, the fetch script's
   default prefix);
5. last resort: run ``sh tools/fetch_iverilog.sh`` once (it downloads and extracts a real
   iverilog .deb into the cache and self-verifies it), then look again at 1 and 3/4.

An extracted package also needs ``-B <prefix>/usr/lib/<triplet>/ivl``: its compiler
driver lives there, not where ``iverilog`` looks by default. A distro install on PATH
does not need it, so it gets no flag.

Only if *every* step fails does the caller skip -- and then `why_not()` prints every path
that was tried, so a skip can never quietly hide a working compiler.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
FETCH = REPO / "tools" / "fetch_iverilog.sh"


class Toolchain:
    """`iverilog` and `vvp`, the `-B` flag they need, and where they came from."""

    def __init__(self, iverilog: Path, vvp: Path, flags: tuple[str, ...] = (), source: str = "") -> None:
        self.iverilog = iverilog
        self.vvp = vvp
        self.flags = flags
        self.source = source

    def __repr__(self) -> str:
        return f"Toolchain({self.iverilog}{' ' + ' '.join(self.flags) if self.flags else ''})"

    def version(self) -> str:
        """`iverilog -V`'s first line (`Icarus Verilog version 12.0 (stable)`)."""
        got = subprocess.run(
            [str(self.iverilog), *self.flags, "-V"],
            capture_output=True,
            text=True,
            timeout=60,
        )
        return (got.stdout or got.stderr).splitlines()[0] if (got.stdout or got.stderr) else ""


def _pair(folder: Path, source: str) -> Toolchain | None:
    """`folder` as a toolchain, or None if it doesn't hold a working iverilog + vvp."""
    iverilog, vvp = Path(folder) / "iverilog", Path(folder) / "vvp"
    if not (iverilog.is_file() and os.access(iverilog, os.X_OK)):
        return None
    if not (vvp.is_file() and os.access(vvp, os.X_OK)):
        return None
    flags: tuple[str, ...] = ()
    lib = Path(folder).parent / "lib"
    if lib.is_dir():  # an extracted package: find usr/lib/<triplet>/ivl
        for ivl in sorted(lib.glob("*/ivl")):
            if (ivl / "ivlpp").exists() or any(ivl.glob("ivl*")):
                flags = ("-B", str(ivl))
                break
    return Toolchain(iverilog, vvp, flags, source)


def cache_bins() -> list[Path]:
    """The two extracted-package bin directories, in lookup order."""
    cache = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache")
    return [cache / "iv" / "usr" / "bin", cache / "pijl-iverilog" / "usr" / "bin"]


def candidates() -> list[tuple[str, Path | None]]:
    """Every place tried, in order, as (what, folder); a None folder is PATH."""
    out: list[tuple[str, Path | None]] = []
    env = os.environ.get("PIJL_IVERILOG_BIN")
    out.append((f"$PIJL_IVERILOG_BIN={env or '(unset)'}", Path(env) if env else None))
    out.append(("PATH (shutil.which)", None))
    for folder in cache_bins():
        out.append((str(folder), folder))
    return out


def _find_once() -> tuple[Toolchain | None, list[str]]:
    tried: list[str] = []
    env = os.environ.get("PIJL_IVERILOG_BIN")
    if env:
        got = _pair(Path(env), "$PIJL_IVERILOG_BIN")
        tried.append(f"$PIJL_IVERILOG_BIN={env}: {'works' if got else 'no iverilog+vvp there'}")
        if got is not None:
            return got, tried
    iverilog, vvp = shutil.which("iverilog"), shutil.which("vvp")
    if iverilog and vvp:
        tried.append(f"PATH: {iverilog}")
        return Toolchain(Path(iverilog), Path(vvp), (), "PATH"), tried
    tried.append("PATH: `iverilog` and `vvp` not found")
    for folder in cache_bins():
        got = _pair(folder, str(folder))
        tried.append(f"{folder}: {'works' if got else 'no iverilog+vvp there'}")
        if got is not None:
            return got, tried
    return None, tried


_found: Toolchain | None = None
_tried: list[str] = []
_done = False


def find(fetch: bool = True, fresh: bool = False) -> Toolchain | None:
    """The toolchain, or None. Runs tools/fetch_iverilog.sh once before giving up."""
    global _found, _tried, _done
    if _done and not fresh:
        return _found
    got, tried = _find_once()
    if got is None and fetch and FETCH.is_file():
        tried.append(f"running `sh {FETCH}`")
        try:
            done = subprocess.run(
                ["sh", str(FETCH)],
                capture_output=True,
                text=True,
                timeout=300,
                cwd=str(REPO),
            )
            tail = (done.stdout or done.stderr).strip().splitlines()[-1:]
            tried.append(f"tools/fetch_iverilog.sh exit {done.returncode}: {' '.join(tail)}")
        except (OSError, subprocess.SubprocessError) as e:
            tried.append(f"tools/fetch_iverilog.sh failed: {e}")
        got, more = _find_once()
        tried += [f"(after fetch) {line}" for line in more]
    _found, _tried, _done = got, tried, True
    return got


def why_not() -> str:
    """A skip reason that prints every path tried, so a silent skip can't hide a bug."""
    return "no working iverilog. Tried:\n  " + "\n  ".join(_tried or ["(nothing)"]) + "\n" + (
        f"CI installs it with `apt-get install iverilog`; here: `sh {FETCH}`."
    )


if __name__ == "__main__":  # `python tests/sv/toolchain.py` says what the tests will use
    got = find()
    print(got if got is not None else why_not())
    if got is not None:
        print(got.version(), "|", got.source, "|", " ".join(got.flags) or "(no -B)")
    sys.exit(0 if got is not None else 1)
