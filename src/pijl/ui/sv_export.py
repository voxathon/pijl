"""The editor's side of `pijl export-sv` (see export_sv.py and docs/sv-export.md):
making an export of a saved macro, summing it up for the dialog, and deciding where
the file goes. No GL here, so the tests can use it directly; the dialog itself is
Editor._export_sv_dialog.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from types import SimpleNamespace

EXPORTS = "exports"  # the folder in the project an export goes to by default
_TOP = re.compile(r"^// pijl export-sv top=(\w+)")


@dataclass(frozen=True)
class Export:
    """One export of a macro, made from what's saved on disk."""

    text: str
    top: str  # the top module's name (the first line of the file says it too)
    modules: int
    assigns: int
    unmapped: list[str]  # the parts the export has no SystemVerilog for, as it says them
    # {line number, from 0: (macro id, part uid)}: which part each line came from
    origins: dict[int, tuple[str, int]] = field(default_factory=dict)

    @property
    def summary(self) -> str:
        """One line for the dialog: what's in the file."""
        mods = f"{self.modules} module{'' if self.modules == 1 else 's'}"
        return f"{mods}, {self.assigns} assigns, top module {self.top}"

    @property
    def warning(self) -> str:
        """What the export couldn't keep, or "" (see the unsupported-part limit)."""
        if not self.unmapped:
            return ""
        kinds = sorted({u.split()[0] for u in self.unmapped})
        n = len(self.unmapped)
        return (f"{n} part{'' if n == 1 else 's'} with no SystemVerilog ({', '.join(kinds)}): "
                "their outputs read z")


def make(project_path: Path, macro_id: str) -> Export:
    """Export macro `macro_id` of the project at `project_path`, as saved on disk."""
    from ..engine import Engine
    from ..export_sv import export_sv

    engine = Engine(Path(project_path))
    return parse(export_sv(engine, engine.macro(macro_id)))


def live(catalog, board, id: str | None, title: str | None = None) -> Export:
    """Export the board on screen as it is now, unsaved: `board` is its Snapshot (the
    editor's history.current), `catalog` the editor's, `id` its macro id (None for an
    untitled board). Raises what MacroType does for a board it can't build (a part
    of a kind that's gone: KeyError)."""
    from ..export_sv import export_sv
    from ..macros import MacroType

    name = id or "untitled"
    top = MacroType(name, board, catalog, title or name)
    origins: dict[int, tuple[str, int]] = {}
    text = export_sv(SimpleNamespace(catalog=catalog), top, origins=origins)
    ex = parse(text)
    return Export(ex.text, ex.top, ex.modules, ex.assigns, ex.unmapped, origins)


def parse(text: str) -> Export:
    """Sum up an export's text (it says its own top module on the first line)."""
    first = text.split("\n", 1)[0]
    m = _TOP.match(first)
    top = m.group(1) if m else ""
    lines = [line.strip() for line in text.splitlines()]
    # "// unmapped part CUSTOM u3: ..." / "// unmapped macro m u7: ..." -> "CUSTOM u3"
    unmapped = [line.split(":")[0].split(None, 3)[-1] for line in lines
                if line.startswith("// unmapped ")]
    return Export(
        text=text,
        top=top,
        modules=sum(1 for line in lines if line.startswith("module ")),
        assigns=sum(1 for line in lines if line.startswith("assign ")),
        unmapped=unmapped,
    )


def default_name(export: Export) -> str:
    return f"{export.top or 'export'}.sv"


def target(project_path: Path, typed: str) -> Path:
    """Where a name typed in the dialog writes: a bare name goes in the project's
    exports folder, a relative path is taken from there too, an absolute one is used
    as it is. ".sv" is added when the name has no extension. ValueError if empty."""
    name = typed.strip().strip('"')
    if not name:
        raise ValueError("give the file a name")
    p = Path(name).expanduser()
    if not p.suffix:
        p = p.with_suffix(".sv")
    return p if p.is_absolute() else Path(project_path) / EXPORTS / p


def shown(project_path: Path, path: Path) -> str:
    """A written file's path as the notice says it: from the project folder if it's
    inside it, else in full."""
    try:
        return path.relative_to(project_path).as_posix()
    except ValueError:
        return str(path)
