"""Deterministic Liberty lookup tables and conservative sequential timing arcs.

All public electrical quantities are SI (seconds, farads, ohms).  Liberty's
units are converted once, at this boundary; no PDK-specific numbers live here.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache
import math
import os
from pathlib import Path
import re
from typing import Any

from ..io import lib


class TimingError(ValueError):
    """An electrical model is missing, inconsistent, or has invalid units."""


_TIME = {"s": 1.0, "ms": 1e-3, "us": 1e-6, "ns": 1e-9,
         "ps": 1e-12, "fs": 1e-15}
_CAP = {"f": 1.0, "mf": 1e-3, "uf": 1e-6, "nf": 1e-9,
        "pf": 1e-12, "ff": 1e-15}


def _unit(value: str | None, table: dict[str, float], what: str) -> float:
    if value is None:
        raise TimingError(f"Liberty has no {what}_unit")
    words = value.replace(" ", "").replace(",", "").replace('"', "").lower()
    match = re.fullmatch(r"([0-9]*\.?[0-9]+(?:e[+-]?[0-9]+)?)?([a-z]+)", words)
    if not match or match.group(2) not in table:
        raise TimingError(f"unsupported Liberty {what} unit {value!r}")
    scale = 1.0 if match.group(1) in (None, "") else _finite(match.group(1), f"Liberty {what} unit scale")
    if scale <= 0:
        raise TimingError(f"Liberty {what} unit scale must be positive")
    return scale * table[match.group(2)]


def _finite(value: Any, what: str) -> float:
    if isinstance(value, bool):
        raise TimingError(f"{what} must be a finite number")
    try:
        result = float(value)
    except (TypeError, ValueError) as exc:
        raise TimingError(f"{what} must be a finite number") from exc
    if not math.isfinite(result):
        raise TimingError(f"{what} must be a finite number")
    return result


def _axis(group: lib.LibertyGroup, name: str) -> tuple[float, ...] | None:
    value = group.get(name)
    if value is None:
        return None
    try:
        axis = tuple(float(item.strip()) for item in value.strip().strip("()").split(","))
    except ValueError as exc:
        raise TimingError(f"invalid Liberty {name}: {value!r}") from exc
    if not axis or any(not math.isfinite(item) for item in axis):
        raise TimingError(f"invalid Liberty {name}")
    if any(b <= a for a, b in zip(axis, axis[1:])):
        raise TimingError(f"Liberty {name} must be strictly increasing")
    return axis


def _rows(group: lib.LibertyGroup) -> tuple[tuple[float, ...], ...]:
    rows: list[tuple[float, ...]] = []
    for attribute in group.attributes:
        if attribute.name != "values":
            continue
        for token in attribute.tokens:
            if not token.quoted:
                continue
            try:
                row = tuple(float(item.strip()) for item in token.text.split(","))
            except ValueError as exc:
                raise TimingError(f"invalid Liberty values row {token.text!r}") from exc
            if not row or any(not math.isfinite(item) for item in row):
                raise TimingError("Liberty values must be finite and nonempty")
            rows.append(row)
    if not rows:
        raise TimingError(f"Liberty {group.kind} table has no values")
    return tuple(rows)


@dataclass(frozen=True, slots=True)
class Lookup:
    """One interpolated table lookup, retaining out-of-range evidence."""
    value: float
    extrapolated: tuple[str, ...]


def interpolate(index_1: tuple[float, ...], values: tuple[tuple[float, ...], ...],
                x: float, index_2: tuple[float, ...] | None = None,
                y: float | None = None) -> Lookup:
    """Linearly interpolate/extrapolate a Liberty scalar/1-D/2-D table.

    Rows correspond to index_1 and columns to index_2.  Extrapolation uses the
    nearest interval and is reported; table entries are never clamped or made
    monotone (some characterized delay tables are intentionally non-monotone).
    """
    x = _finite(x, "table index_1")
    if not index_1 or any(b <= a for a, b in zip(index_1, index_1[1:])):
        raise TimingError("table index_1 must be strictly increasing")
    if len(values) != len(index_1):
        raise TimingError("table row count does not match index_1")
    width = 1 if index_2 is None else len(index_2)
    if any(len(row) != width for row in values):
        raise TimingError("table column count does not match index_2")
    axes = [index_1] + ([] if index_2 is None else [index_2])
    points = [x] + ([] if y is None else [_finite(y, "table index_2")])
    if len(axes) != len(points):
        raise TimingError("wrong number of table coordinates")
    positions: list[tuple[int, float, bool]] = []
    extrapolated: list[str] = []
    for number, (axis, point) in enumerate(zip(axes, points), 1):
        # Unit conversion (not physical extrapolation) can move an exact
        # decimal endpoint by a few ulps.  Snap only at machine precision;
        # genuine out-of-range requests remain visible in every lookup.
        tolerance = 8.0 * math.ulp(max(abs(point), *(abs(item) for item in axis)))
        if abs(point - axis[0]) <= tolerance:
            point = axis[0]
        elif abs(point - axis[-1]) <= tolerance:
            point = axis[-1]
        if len(axis) == 1:
            outside = not math.isclose(point, axis[0], rel_tol=1e-14, abs_tol=tolerance)
            positions.append((0, 0.0, outside))
            if outside:
                extrapolated.append(f"index_{number}")
            continue
        if point <= axis[0]:
            i = 0
        elif point >= axis[-1]:
            i = len(axis) - 2
        else:
            i = next(j for j in range(len(axis) - 1) if axis[j] <= point <= axis[j + 1])
        fraction = (point - axis[i]) / (axis[i + 1] - axis[i])
        outside = point < axis[0] or point > axis[-1]
        positions.append((i, fraction, outside))
        if outside:
            extrapolated.append(f"index_{number}")
    i, u, _ = positions[0]
    if index_2 is None:
        result = values[i][0] * (1.0 - u) + values[i + 1][0] * u
    else:
        j, v, _ = positions[1]
        low = values[i][j] * (1.0 - v) + values[i][j + 1] * v
        high = values[i + 1][j] * (1.0 - v) + values[i + 1][j + 1] * v
        result = low * (1.0 - u) + high * u
    return Lookup(result, tuple(extrapolated))


@dataclass(frozen=True, slots=True)
class Table:
    group: lib.LibertyGroup
    index_1: tuple[float, ...]
    index_2: tuple[float, ...] | None
    values: tuple[tuple[float, ...], ...]

    @classmethod
    def from_group(cls, group: lib.LibertyGroup | None) -> "Table | None":
        if group is None:
            return None
        index_1 = _axis(group, "index_1")
        index_2 = _axis(group, "index_2")
        rows = _rows(group)
        if index_1 is None:
            if index_2 is not None or len(rows) != 1 or len(rows[0]) != 1:
                raise TimingError(f"unsupported scalar table {group.kind}")
            index_1 = (0.0,)
        return cls(group, index_1, index_2, rows)

    def query(self, first: float, second: float | None = None) -> Lookup:
        if self.index_2 is None and second is not None:
            # Scalar setup/hold tables do not depend on either transition.
            if len(self.index_1) == 1:
                return Lookup(self.values[0][0], ())
            raise TimingError(f"table {self.group.kind} has no index_2")
        return interpolate(self.index_1, self.values, first, self.index_2, second)


@dataclass(frozen=True, slots=True)
class Arc:
    cell: str
    output: str
    related_pin: str
    timing_type: str
    sense: str
    conditional: bool
    delay: dict[str, Table]
    transition: dict[str, Table]
    constraint: dict[str, Table]

    @property
    def propagating(self) -> bool:
        return self.timing_type in {"combinational", "combinational_rise",
                                    "combinational_fall", "rising_edge", "falling_edge"}

    @property
    def sequential_launch(self) -> bool:
        return self.timing_type in {"rising_edge", "falling_edge"}


@dataclass(frozen=True, slots=True)
class TimingLibrary:
    path: Path
    name: str
    time_unit_s: float
    capacitance_unit_f: float
    cells: dict[str, lib.LibertyCell]
    arcs: dict[tuple[str, str], tuple[Arc, ...]]
    thresholds: dict[str, Any]
    _pin_groups: dict[tuple[str, str], lib.LibertyGroup] = field(default_factory=dict, init=False, repr=False)

    @classmethod
    def read(cls, path: str | os.PathLike[str]) -> "TimingLibrary":
        source = Path(path)
        document = lib.read(source)
        library = document.library
        time_unit = _unit(library.get("time_unit"), _TIME, "time")
        cap_unit = _unit(library.get("capacitive_load_unit"), _CAP, "capacitance")
        cells = {cell.name: cell for cell in document.cells}
        arcs: dict[tuple[str, str], list[Arc]] = {}
        for cell in document.cells:
            for output, pin in cell.pins.items():
                for group in pin.find("timing"):
                    related = group.get("related_pin")
                    timing_type = group.get("timing_type") or "combinational"
                    if related is None:
                        continue
                    delay = {name: table for name in ("cell_rise", "cell_fall")
                             if (table := Table.from_group(group.first(name))) is not None}
                    transition = {name: table for name in ("rise_transition", "fall_transition")
                                  if (table := Table.from_group(group.first(name))) is not None}
                    constraint = {name: table for name in ("rise_constraint", "fall_constraint")
                                  if (table := Table.from_group(group.first(name))) is not None}
                    arc = Arc(cell.name, output, related, timing_type,
                              group.get("timing_sense") or "unknown",
                              group.get("when") is not None or group.get("sdf_cond") is not None,
                              delay, transition, constraint)
                    arcs.setdefault((cell.name, output), []).append(arc)
        threshold_names = ("input_threshold_pct_rise", "input_threshold_pct_fall",
                           "output_threshold_pct_rise", "output_threshold_pct_fall",
                           "slew_lower_threshold_pct_rise", "slew_upper_threshold_pct_rise",
                           "slew_lower_threshold_pct_fall", "slew_upper_threshold_pct_fall")
        thresholds = {name: _finite(library.get(name), name)
                      for name in threshold_names if library.get(name) is not None}
        missing = sorted(set(threshold_names) - set(thresholds))
        if missing:
            raise TimingError(f"Liberty timing thresholds are missing: {', '.join(missing)}")
        thresholds["delay_threshold_pct"] = 50.0 if {
            thresholds["input_threshold_pct_rise"], thresholds["input_threshold_pct_fall"],
            thresholds["output_threshold_pct_rise"], thresholds["output_threshold_pct_fall"]} == {50.0} else None
        thresholds["source"] = "liberty_library_header"
        # Keep the source token in JSON reports; electrical conversion is done
        # explicitly by output_slew_s and must not depend on JSON string types.
        thresholds["slew_derate_from_library"] = library.get("slew_derate_from_library")
        derate = _finite(thresholds["slew_derate_from_library"],
                         "slew_derate_from_library")
        if not 0.0 < derate <= 1.0:
            raise TimingError("slew_derate_from_library must be in (0, 1]")
        return cls(source, library.name, time_unit, cap_unit, cells,
                   {key: tuple(value) for key, value in arcs.items()}, thresholds)

    def cell(self, name: str) -> lib.LibertyCell:
        try:
            return self.cells[name]
        except KeyError as exc:
            raise TimingError(f"cell {name!r} is absent from {self.path}") from exc

    def pin_group(self, cell: str, pin: str) -> lib.LibertyGroup:
        """Return an immutable parsed pin group without rebuilding cell.pins.

        LibertyCell.pins constructs a dictionary from its raw group sequence
        on each property access. Timing tables are immutable after parsing, so
        cache the (cell, pin) lookup at this model boundary instead.
        """
        key = (cell, pin)
        if key not in self._pin_groups:
            group = self.cell(cell).pins.get(pin)
            if group is None:
                raise TimingError(f"{cell}: no Liberty pin {pin!r}")
            self._pin_groups[key] = group
        return self._pin_groups[key]

    def is_sequential(self, name: str) -> bool:
        return self.cell(name).sequential is not None

    def is_latch(self, name: str) -> bool:
        return self.cell(name).sequential is not None and self.cell(name).sequential.kind == "latch"

    def pin_capacitance(self, cell: str, pin: str) -> float:
        group = self.pin_group(cell, pin)
        value = group.get("capacitance")
        if value is None:
            raise TimingError(f"{cell}.{pin}: Liberty input capacitance is missing")
        return _finite(value, f"{cell}.{pin} capacitance") * self.capacitance_unit_f

    def pin_capacitance_for_transition(self, cell: str, pin: str,
                                       transition: str | None) -> float:
        """Return characterized input capacitance for the receiving edge.

        Liberty rise_capacitance/fall_capacitance refine the scalar pin value;
        an absent edge-specific value deliberately falls back to that scalar.
        """
        if transition not in (None, "rise", "fall"):
            raise TimingError(f"unknown input transition {transition!r}")
        group = self.pin_group(cell, pin)
        if transition is not None:
            value = group.get(f"{transition}_capacitance")
            if value is not None:
                return _finite(value, f"{cell}.{pin} {transition}_capacitance") * self.capacitance_unit_f
        return self.pin_capacitance(cell, pin)

    def output_slew_s(self, transition_table_value_s: float,
                      transition: str | None = None) -> float:
        """Convert a characterized transition to the physical 30--70% report.

        Table indices and constraint lookups remain in Liberty's transition
        domain.  A transition table is measured between the library's slew
        thresholds; apply its derate and the linear threshold-span ratio to
        express that value over 40% of the supply.  For GF180's 30--70%
        characterization the span ratio is exactly one.  IHP's 20--80%
        tables, by contrast, must not be reported as 30--70% merely because
        their derate is one.

        ``transition`` selects edge-specific thresholds when they differ.
        Omitting it is valid only when rise and fall thresholds are identical;
        the ambiguity is rejected rather than silently choosing an edge.
        Primary and clock input slew values are already physical 30--70%.
        """
        value = _finite(transition_table_value_s, "transition table value")
        derate = _finite(self.thresholds.get("slew_derate_from_library"),
                         "slew_derate_from_library")
        if not 0.0 < derate <= 1.0:
            raise TimingError("slew_derate_from_library must be in (0, 1]")
        if transition is None:
            if any(self.thresholds[f"slew_{bound}_threshold_pct_rise"] !=
                   self.thresholds[f"slew_{bound}_threshold_pct_fall"]
                   for bound in ("lower", "upper")):
                raise TimingError("edge-specific Liberty slew thresholds require transition")
            transition = "rise"
        if transition not in ("rise", "fall"):
            raise TimingError(f"unknown output transition {transition!r}")
        lower = _finite(self.thresholds[f"slew_lower_threshold_pct_{transition}"],
                        f"slew_lower_threshold_pct_{transition}")
        upper = _finite(self.thresholds[f"slew_upper_threshold_pct_{transition}"],
                        f"slew_upper_threshold_pct_{transition}")
        if not 0.0 <= lower < upper <= 100.0:
            raise TimingError(f"invalid Liberty {transition} slew thresholds: {lower}, {upper}")
        return value * derate * (70.0 - 30.0) / (upper - lower)

    def table_seconds(self, table: Table, first_s: float,
                      second_s_or_f: float) -> Lookup:
        first = first_s / self.time_unit_s
        second = second_s_or_f / self.time_unit_s
        if table.group.kind in {"cell_rise", "cell_fall", "rise_transition", "fall_transition"}:
            second = second_s_or_f / self.capacitance_unit_f
        result = table.query(first, second)
        return Lookup(result.value * self.time_unit_s, result.extrapolated)


@lru_cache(maxsize=8)
def read_timing_library(path: str | os.PathLike[str]) -> TimingLibrary:
    """Cache immutable parsed models by explicit pinned path (tests stay fast)."""
    return TimingLibrary.read(path)


def load_for_pdk(pdk: Any) -> TimingLibrary:
    if hasattr(pdk, "cell_lib_path"):
        pdk.require()
        return read_timing_library(os.fspath(pdk.cell_lib_path))
    from ..pdk import load
    return load_for_pdk(load(str(pdk)))


__all__ = ["Arc", "Lookup", "Table", "TimingError", "TimingLibrary",
           "interpolate", "load_for_pdk", "read_timing_library"]
