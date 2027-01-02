"""Read-only access to the exact PDK installations pinned in pdks.lock."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

_PACKAGED_LOCK = Path(__file__).resolve().with_name("pdks.lock")
DEFAULT_LOCK = (_PACKAGED_LOCK if _PACKAGED_LOCK.is_file()
                else Path(__file__).resolve().parents[3] / "pdks.lock")


@dataclass(frozen=True)
class Layer:
    name: str
    gds_layer: int
    gds_datatype: int
    purpose: str
    direction: str = "none"
    pitch_um: float | None = None
    width_um: float | None = None
    min_spacing_um: float | None = None
    color: str = "#808080"
    stipple: str = "solid"


@dataclass(frozen=True)
class Pdk:
    name: str
    variant: str
    ciel_hash: str
    pdk_root: Path
    record: dict[str, Any]

    def path(self, key: str) -> Path:
        return self.pdk_root / self.record["files"][key]

    @property
    def cell_lef_path(self) -> Path:
        return self.path("cell_lef")

    @property
    def cell_gds_path(self) -> Path:
        return self.path("cell_gds")

    @property
    def cell_lib_path(self) -> Path:
        return self.path("cell_lib")

    @property
    def tech_lef_path(self) -> Path:
        return self.path("tech_lef")

    @property
    def vendor_def_paths(self) -> tuple[Path, ...]:
        """Installed DEF inputs for the pinned variant and cell library.

        This is an explicit lock-file inventory, not a filesystem glob.  An
        empty tuple means the installation ships no applicable vendor DEF;
        engine-generated placement/routing DEF is a separate test corpus.
        """
        return tuple(self.pdk_root / name
                     for name in self.record["vendor_def_files"])

    @property
    def timing_corner(self) -> str:
        return self.record["typical_corner"]

    @property
    def layers(self) -> tuple[Layer, ...]:
        """Translated layer catalog; empty until the PDK translator lands."""
        return tuple(Layer(**item) for item in self.record.get("layers", ()))

    @property
    def rules(self) -> tuple[Path, ...]:
        return tuple(self.pdk_root / name for name in self.record.get("rules", ()))

    @property
    def oracle(self) -> dict[str, Path]:
        keys = ("magic_tech", "magic_drc", "magic_extract", "magic_rc",
                "magic_gds", "netgen_setup", "ngspice_models", "cell_spice")
        return {key: self.path(key) for key in keys if key in self.record["files"]}

    def gds_layers(self):
        """Source-tracked core GDS ``(layer, datatype)`` identities."""
        from .layers import gds_layers
        return gds_layers(self.name)

    def deck_layers(self, deck=None) -> dict[str, tuple[int, int]]:
        """Resolve deck selectors to exact GDS identities, never layer alone."""
        from .layers import named_layers
        if deck is None:
            return named_layers(self.name)
        required = set()
        for rule in deck.rules:
            for selector in rule.selectors or rule.layers:
                required.update(s.strip() for s in selector.split(",") if s.strip())
        names = {v.name for v in self.gds_layers()}
        missing = sorted(required - names)
        if missing:
            raise ValueError(f"{self.name}: deck layers lack source-backed GDS mappings: {', '.join(missing)}")
        return {name: pair for name, pair in named_layers(self.name).items() if name in required}

    def require(self) -> None:
        """Verify every pinned input, without creating or changing any file."""
        if not self.pdk_root.is_dir():
            raise OSError(f"PDK variant directory not found: {self.pdk_root}")
        for key in self.record["files"]:
            path = self.path(key)
            if not path.exists():
                raise OSError(f"PDK {self.name}: missing {key}: {path}")
        for path in self.vendor_def_paths:
            if not path.is_file():
                raise OSError(f"PDK {self.name}: missing vendor DEF: {path}")


def _lock(lock_path: str | os.PathLike[str] | None = None) -> dict:
    path = Path(lock_path) if lock_path is not None else DEFAULT_LOCK
    with path.open(encoding="utf-8") as stream:
        data = json.load(stream)
    if data.get("schema") != 1:
        raise ValueError(f"unsupported PDK lock schema in {path}")
    return data


def available(lock_path: str | os.PathLike[str] | None = None) -> tuple[str, ...]:
    return tuple(sorted(_lock(lock_path)["pdks"]))


def _design_key(design: str | None) -> str | None:
    if not design:
        return None
    return design.strip().lower().replace("-", "").replace("_", "")


def variant_for(name: str, design: str | None = None,
                lock_path: str | os.PathLike[str] | None = None) -> str:
    """The variant a design uses on ``name``: its lock override, else the default.

    ``design_variants`` in the lock names designs that need another installed
    variant than ``selected_variant`` (RV32E needs gf180mcuD's five metals).
    """
    record = _lock(lock_path)["pdks"].get(name)
    if record is None:
        raise ValueError(f"unknown PDK {name!r}; choose from {', '.join(available(lock_path))}")
    overrides = {_design_key(k): v for k, v in record.get("design_variants", {}).items()}
    return overrides.get(_design_key(design), record["selected_variant"])


def load(name: str, root: str | os.PathLike[str] | None = None,
         lock_path: str | os.PathLike[str] | None = None, *,
         variant: str | None = None, design: str | None = None) -> Pdk:
    """Load a pinned PDK.

    ``variant`` picks another installed variant of the same family (its
    variant-named files come from ``variant_files``); ``design`` picks the
    lock's ``design_variants`` override for that design.  Neither given means
    ``selected_variant``, exactly as before.
    """
    data = _lock(lock_path)
    try:
        record = data["pdks"][name]
    except KeyError as exc:
        raise ValueError(f"unknown PDK {name!r}; choose from {', '.join(available(lock_path))}") from exc
    if variant is None:
        variant = variant_for(name, design, lock_path)
    if variant != record["selected_variant"]:
        if variant not in record.get("installed_variants", ()):
            raise ValueError(f"{name}: variant {variant!r} is not installed; "
                             f"choose from {', '.join(record.get('installed_variants', ()))}")
        overrides = record.get("variant_files", {}).get(variant)
        if overrides is None:
            raise ValueError(f"{name}: variant {variant!r} has no pinned variant_files")
        record = {**record, "selected_variant": variant,
                  "files": {**record["files"], **overrides}}
    base = root or os.environ.get("PIJL_SILICON_PDK_ROOT") or os.environ.get("PDK_ROOT") or data["pdk_root"]
    return Pdk(name=name, variant=record["selected_variant"],
               ciel_hash=record["ciel_hash"], pdk_root=Path(base) / record["selected_variant"],
               record=record)


__all__ = ["DEFAULT_LOCK", "Layer", "Pdk", "available", "load", "variant_for"]
