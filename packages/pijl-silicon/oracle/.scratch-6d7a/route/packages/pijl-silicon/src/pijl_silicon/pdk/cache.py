"""Session cache for parsed read-only PDK files (LEF, Liberty, GDS).

Parsing the installed cell-library LEF/Liberty/GDS files is deterministic and
expensive; tests and CLI commands often read the same pinned file repeatedly.
This module caches parsed models in-process, keyed by absolute path, file size
and modification time.  Callers must treat cached models as read-only: the
same object is returned for the same key.  Set ``PIJL_SILICON_PDK_CACHE=0`` to
bypass the cache.  Nothing is written to the repository or to ``$PDK_ROOT``.
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Callable

_CACHE: dict[tuple[str, str, int, int], Any] = {}


def _enabled() -> bool:
    return os.environ.get("PIJL_SILICON_PDK_CACHE", "1") not in {"0", "false", "no"}


def _key(kind: str, path: str | os.PathLike[str]) -> tuple[str, str, int, int]:
    resolved = str(Path(path).resolve())
    info = os.stat(resolved)
    return (kind, resolved, info.st_size, info.st_mtime_ns)


def _cached(kind: str, path: str | os.PathLike[str], reader: Callable[[Path], Any]) -> Any:
    if not _enabled():
        return reader(Path(path))
    key = _key(kind, path)
    if key not in _CACHE:
        _CACHE[key] = reader(Path(path))
    return _CACHE[key]


def read_gds(path: str | os.PathLike[str]):
    """Return the cached parsed GDS library for ``path`` (read-only)."""
    from ..io import gds
    return _cached("gds", path, gds.read)


def read_lef(path: str | os.PathLike[str]):
    """Return the cached parsed LEF library for ``path`` (read-only)."""
    from ..io import lef
    return _cached("lef", path, lef.read)


def read_lib(path: str | os.PathLike[str]):
    """Return the cached parsed Liberty document for ``path`` (read-only)."""
    from ..io import lib
    return _cached("lib", path, lib.read)


def clear() -> None:
    """Drop every cached parsed model (useful in tests and long CLI runs)."""
    _CACHE.clear()


__all__ = ["clear", "read_gds", "read_lef", "read_lib"]
