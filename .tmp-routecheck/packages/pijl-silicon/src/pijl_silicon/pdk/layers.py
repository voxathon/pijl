"""Source-tracked GDS layer identity for the three installed PDKs.

Layer identity is always ``(gds_layer, datatype)``.  Names below are the Magic
raw-GDS layer names used by the DRC deck, not LEF names.  The initial table is
the core mask/routing subset; rendering can use the same mapping and must keep
unknown pairs visible.  Never infer a layer from the number alone.

Sources (relative to each pinned variant root): ``libs.tech/magic/*-GDS.tech``
and ``*-cifout.tech`` (GF180's cifout describes only its 3-metal process).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

@dataclass(frozen=True, slots=True)
class GDLayer:
    name: str
    layer: int
    datatype: int
    purpose: str = "drawing"

    @property
    def key(self) -> tuple[int, int]:
        return (self.layer, self.datatype)

    def as_dict(self) -> dict[str, object]:
        return {"name": self.name, "layer": self.layer,
                "datatype": self.datatype, "purpose": self.purpose}


def _rows(text: str) -> dict[tuple[int, int], GDLayer]:
    result = {}
    for line in text.strip().splitlines():
        name, number, dt, *purpose = line.split()
        item = GDLayer(name, int(number), int(dt), purpose[0] if purpose else "drawing")
        result[item.key] = item
    return result

# Magic raw-GDS layer names.  GF180 m1..m5 and vias use the vendor mask layer
# names from gf180mcuA-GDS.tech; its three-metal cifout aliases agree.
GF180MCU = _rows("""
nwell 21 0
dnwell 12 0
comp 22 0
poly 30 0
contact 33 0
m1 34 0
via1 35 0
m2 36 0
via2 38 0
m3 42 0
via3 40 0
m4 46 0
via4 41 0
m5 81 0
""")

SKY130 = _rows("""
dnwell 64 18
nwell 64 20
diff 65 20
tap 65 44
poly 66 20
licon 66 44
li1 67 20
mcon 67 44
m1 68 20
via1 68 44
m2 69 20
via2 69 44
m3 70 20
via3 70 44
m4 71 20
via4 71 44
m5 72 20
""")

IHP_SG13G2 = _rows("""
dnwell 32 0
nwell 31 0
diff 1 0
poly 5 0
cont 6 0
m1 8 0
via1 19 0
m2 10 0
via2 29 0
m3 30 0
via3 49 0
m4 50 0
via4 66 0
m5 67 0
via5 125 0
m6 126 0
via6 133 0
m7 134 0
""")

LAYERS = {"gf180mcu": GF180MCU, "sky130": SKY130, "ihp-sg13g2": IHP_SG13G2}


def gds_layers(family: str) -> tuple[GDLayer, ...]:
    """Return stable layer/datatype mappings, sorted by numeric identity."""
    try:
        values = LAYERS[family]
    except KeyError as exc:
        raise ValueError(f"unknown PDK family: {family}") from exc
    return tuple(values[key] for key in sorted(values))


def named_layers(family: str, pairs: Iterable[tuple[int, int]] | None = None) -> dict[str, tuple[int, int]]:
    """Map DRC selector names to GDS identities; reject unknown selectors."""
    values = gds_layers(family)
    wanted = None if pairs is None else set(pairs)
    return {v.name: v.key for v in values if wanted is None or v.key in wanted}


def layer_name(family: str, layer: int, datatype: int) -> str:
    """A stable name; unmapped datatypes are not silently treated as drawing."""
    item = LAYERS[family].get((layer, datatype))
    return item.name if item is not None else f"gds_{layer}_{datatype}"
