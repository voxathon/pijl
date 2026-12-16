"""Pinned-PDK physical extraction models.

Only nominal process constants are used.  Model coverage is explicit: a
missing mask or parasitic interaction is never silently replaced by zero.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping


@dataclass(frozen=True, slots=True)
class MOSModel:
    gate: str
    diffusion: str
    implant: str
    bulk: str
    kind: str
    high_voltage_model: str
    low_voltage_model: str


@dataclass(frozen=True, slots=True)
class Process:
    family: str
    layers: Mapping[str, tuple[int, int]]
    text_datatypes: Mapping[str, tuple[int, ...]]
    mos: tuple[MOSModel, ...]
    metal: str
    poly: str
    contact: str
    high_voltage: str | None
    sheet_resistance_ohm: Mapping[str, float]
    area_cap_af_um2: Mapping[str, float]
    perimeter_cap_af_um: Mapping[str, float]
    source: str


def _gf180() -> Process:
    # Raw identities from the pinned gf180mcuA-GDS.tech cifinput/cifoutput.
    raw = {
        "nwell": (21, 0), "pwell": (204, 0), "comp": (22, 0),
        "dualgate": (55, 0), "poly": (30, 0), "nplus": (32, 0),
        "pplus": (31, 0), "contact": (33, 0), "m1": (34, 0),
        "via1": (35, 0), "m2": (36, 0), "via2": (38, 0),
        "m3": (42, 0), "v5def": (112, 1),
    }
    return Process(
        "gf180mcu", raw, {"m1": (10,), "nwell": (10,), "pwell": (10,)},
        (MOSModel("poly", "comp", "nplus", "pwell", "nmos", "nfet_05v0", "nfet_03v3"),
         MOSModel("poly", "comp", "pplus", "nwell", "pmos", "pfet_05v0", "pfet_03v3")),
        "m1", "poly", "contact", "v5def", {"m1": 0.090, "m2": 0.090, "m3": 0.010},
        {"m1": 29.304, "m2": 15.016, "m3": 10.094},
        {"m1": 40.002, "m2": 33.938, "m3": 30.707},
        "gf180mcuA-extract.tech variants () nominal",
    )


PROCESSES = {"gf180mcu": _gf180}


def process(family: str) -> Process:
    try:
        return PROCESSES[family]()
    except KeyError as exc:
        raise NotImplementedError(f"physical extraction model is not implemented for {family}") from exc
