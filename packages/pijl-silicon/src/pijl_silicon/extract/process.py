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
    via_contact_resistance_mohm: Mapping[str, float] | None = None
    via_aliases: Mapping[str, str] | None = None
    # Magic defaultsidewall is pairwise edge coupling, not a substrate term.
    # Values are aF/um^2 and um respectively, as written in the installed deck.
    sidewall_cap_af_um2: Mapping[str, float] | None = None
    sidewall_offset_um: Mapping[str, float] | None = None
    # Explicit top-to-bottom defaultoverlap projected-area terms (aF/um^2).
    interlayer_overlap_attofarad: Mapping[str, Mapping[str, float]] | None = None

    def __post_init__(self):
        if self.via_aliases is None:
            object.__setattr__(self, "via_aliases", {})
        if self.interlayer_overlap_attofarad is None:
            object.__setattr__(self, "interlayer_overlap_attofarad", {})


def _gf180() -> Process:
    # Raw identities from the pinned gf180mcuA-GDS.tech cifinput/cifoutput.
    raw = {
        "nwell": (21, 0), "pwell": (204, 0), "comp": (22, 0),
        "dualgate": (55, 0), "poly": (30, 0), "nplus": (32, 0),
        "pplus": (31, 0), "contact": (33, 0), "m1": (34, 0),
        "via1": (35, 0), "m2": (36, 0), "via2": (38, 0),
        "m3": (42, 0), "via3": (40, 0), "m4": (46, 0),
        "via4": (41, 0), "m5": (81, 0), "via5": (82, 0),
        "v5def": (112, 1),
    }
    return Process(
        "gf180mcu", raw, {"m1": (10,), "nwell": (10,), "pwell": (10,)},
        (MOSModel("poly", "comp", "nplus", "pwell", "nmos", "nfet_05v0", "nfet_03v3"),
         MOSModel("poly", "comp", "pplus", "nwell", "pmos", "pfet_05v0", "pfet_03v3")),
        "m1", "poly", "contact", "v5def", {"m1": 0.090, "m2": 0.090, "m3": 0.010},
        {"m1": 29.304, "m2": 15.016, "m3": 10.094, "poly": 110.670},
        {"m1": 40.002, "m2": 33.938, "m3": 30.707, "poly": 50.695},
        "gf180mcuA-extract.tech variants () nominal",
        {"m2c": 4500.0, "m3c": 4500.0},
        {"Via1": "m2c", "Via2": "m3c"},
        sidewall_cap_af_um2={"m1": 33.896, "m2": 45.790, "m3": 54.507},
        sidewall_offset_um={"m1": 0.034, "m2": 0.116, "m3": 0.188},
        # Exact nominal deck entry:
        # defaultoverlap allm2 metal2 allm1 metal1 59.027
        interlayer_overlap_attofarad={"m2": {"m1": 59.027}},
    )


def _sky130() -> Process:
    raw = {"li1": (67, 20), "met1": (68, 20), "via": (68, 44),
           "met2": (69, 20), "via1": (69, 44), "met3": (70, 20)}
    return Process(
        "sky130", raw, {"met1": (0,)}, (), "met1", "poly", "licon", None,
        {"li1": 12.8, "m1": 0.125, "m2": 0.125, "m3": 0.047},
        {"li1": 36.888, "m1": 26.009, "m2": 18.430, "m3": 13.292, "poly": 105.860},
        {"li1": 35.149, "m1": 36.253, "m2": 32.926, "m3": 36.470, "poly": 47.175},
        "sky130A-extract.tech variants () nominal",
        {"mcon": 9300.0, "m2c": 4500.0, "m3c": 3410.0},
        {"mcon": "mcon", "via": "m2c", "via1": "m3c"},
        sidewall_cap_af_um2={"li1": 18.194, "m1": 45.560, "m2": 50.040, "m3": 84.000},
        sidewall_offset_um={"li1": 0.038, "m1": 0.268, "m2": 0.308, "m3": 0.488},
    )


def _ihp() -> Process:
    raw = {"metal1": (8, 0), "via1": (19, 0), "metal2": (10, 0),
           "via2": (29, 0), "metal3": (30, 0), "via3": (49, 0),
           "metal4": (50, 0), "via4": (66, 0), "metal5": (67, 0),
           "via5": (125, 0), "metal6": (126, 0), "via6": (133, 0),
           "metal7": (134, 0)}
    return Process(
        "ihp-sg13g2", raw, {"metal1": (0,)}, (), "metal1", "gatpoly", "cont", None,
        {"m1": 0.110, "m2": 0.088, "m3": 0.088, "m4": 0.088, "m5": 0.088,
         "m6": 0.018, "m7": 0.011},
        {"m1": 35.015, "m2": 18.180, "m3": 11.994, "m4": 8.948, "m5": 7.136,
         "m6": 5.649, "m7": 3.233, "poly": 87.433},
        {"m1": 39.585, "m2": 34.798, "m3": 31.352, "m4": 29.083, "m5": 27.527,
         "m6": 37.383, "m7": 31.175, "poly": 44.537},
        "ihp-sg13g2-extract.tech variants () nominal",
        {"via1": 9000.0, "via2": 9000.0, "via3": 9000.0, "via4": 9000.0,
         "via5": 2200.0, "via6": 1100.0},
        {"Via1": "via1", "Via2": "via2", "Via3": "via3", "Via4": "via4",
         "TopVia1": "via5", "TopVia2": "via6"},
        sidewall_cap_af_um2={"m1": 28.735, "m2": 40.981, "m3": 37.679,
                             "m4": 49.526, "m5": 53.129, "m6": 162.172,
                             "m7": 227.323},
        sidewall_offset_um={"m1": -0.057, "m2": -0.033, "m3": -0.045,
                            "m4": 0.004, "m5": 0.021, "m6": 0.343,
                            "m7": 1.893},
    )


PROCESSES = {"gf180mcu": _gf180, "sky130": _sky130, "ihp-sg13g2": _ihp}


def process(family: str) -> Process:
    try:
        return PROCESSES[family]()
    except KeyError as exc:
        raise NotImplementedError(f"physical extraction model is not implemented for {family}") from exc
