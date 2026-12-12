"""Where iverilog is, when it is anywhere (see .github/workflows/tests.yml for CI).

Lookup order, so the same tests work in CI (apt install → on PATH) and in a sandbox
where nothing may be installed (`apt-get download iverilog` + `dpkg-deb -x` into the
cache, per tools/fetch_iverilog.sh):

1. `$PIJL_IVERILOG_BIN`, a directory holding `iverilog` and `vvp`;
2. `iverilog` / `vvp` on PATH;
3. `$XDG_CACHE_HOME/pijl-iverilog/usr/bin` (the extracted package).

An extracted package also needs `-B <prefix>/usr/lib/<triplet>/ivl` (its driver lives
there, not where iverilog looks by default); a distro install on PATH does not.
"""

from __future__ import annotations

import os
import shutil
from pathlib import Path


class Toolchain:
    """`iverilog` and `vvp`, and the `-B` flag when they need one."""

    def __init__(self, iverilog: Path, vvp: Path, flags: tuple[str, ...] = ()) -> None:
        self.iverilog = iverilog
        self.vvp = vvp
        self.flags = flags

    def __repr__(self) -> str:
        return f"Toolchain({self.iverilog}{' ' + ' '.join(self.flags) if self.flags else ''})"


def _pair(folder: Path) -> Toolchain | None:
    iverilog, vvp = folder / "iverilog", folder / "vvp"
    if not (iverilog.is_file() and os.access(iverilog, os.X_OK)):
        return None
    if not (vvp.is_file() and os.access(vvp, os.X_OK)):
        return None
    flags: tuple[str, ...] = ()
    lib = folder.parent / "lib"
    if lib.is_dir():  # an extracted package: find usr/lib/<anything>/ivl
        for ivl in sorted(lib.glob("*/ivl")):
            if (ivl / "ivlpp").exists() or any(ivl.glob("ivl*")):
                flags = ("-B", str(ivl))
                break
    return Toolchain(iverilog, vvp, flags)


def find() -> Toolchain | None:
    """The toolchain, or None (the caller skips: `no iverilog and fetching it failed`)."""
    env = os.environ.get("PIJL_IVERILOG_BIN")
    if env:
        got = _pair(Path(env))
        if got is not None:
            return got
    iverilog, vvp = shutil.which("iverilog"), shutil.which("vvp")
    if iverilog and vvp:
        return Toolchain(Path(iverilog), Path(vvp))
    cache = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache")
    got = _pair(cache / "pijl-iverilog" / "usr" / "bin")
    if got is not None:
        return got
    return None


def why_not() -> str:
    """A skip reason that says what was tried, so a silent skip can't hide a bug."""
    return (
        "no iverilog found: $PIJL_IVERILOG_BIN unset/unusable, `iverilog` not on PATH, "
        "and no extracted package at $XDG_CACHE_HOME/pijl-iverilog/usr/bin "
        "(CI installs it with `apt-get install iverilog`; see tools/fetch_iverilog.sh)"
    )
