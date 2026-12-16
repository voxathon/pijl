"""Source-backed gf180mcuD rules used by the pure-Python DRC checker.

Values below are copied from gf180mcuD-drc.tech (Magic scalefactor 50;
its integer rule values are nanometres, area values are nm^2), not invented
from the standard-cell library.  Unsupported Magic forms remain explicit so
the caller cannot accidentally claim full PDK DRC coverage.
"""
from __future__ import annotations

from .engine import Deck, Rule, parse_deck

# Magic's layer aliases are expanded at this boundary to the names emitted by
# the GDS adapter.  A selector ending in a wildcard is kept as a wildcard.
GF180MCU_ALIASES = {
    "allnwell": ("nwell", "rnwell"),
    "allpoly": ("poly", "rpoly", "npoly", "ppoly", "hires", "mvhires"),
    "allm1": ("m1", "rm1"),
    "allm2": ("m2", "rm2"),
    "allm3": ("m3", "rm3"),
    "allm4": ("m4", "rm4", "mimcap"),
    "allm5": ("m5", "rm5"),
}

# Rules implemented by the current checker.  Each line has the same order as
# the Magic source; unsupported expressions are represented by unsupported().
_RULE_TEXT = """
rule NW.1a width nwell 860 "N-well width < %d (NW.1a)"
rule NW.2a spacing nwell nwell 600 touching_ok "N-well spacing < %d (NW.2a)"
rule DN.1 width dnwell 1700 "Deep N-well width < %d (DN.1)"
rule DN.2a spacing dnwell dnwell 2500 touching_ok "Deep N-well spacing < %d (DN.2a)"
rule DF.1a_lv width comp 220 "Diffusion width < %d (DF.1a)"
rule DF.1a_mv width comp_mv 300 "Diffusion width < %d (DF.1a)"
rule DF.9_lv area comp 202500 220 "Diffusion minimum area < %a (DF.9)"
rule DF.9_mv area comp_mv 202500 300 "Diffusion minimum area < %a (DF.9)"
rule PL.1 width poly 180 "Poly width < %d (PL.1)"
rule PL.3a spacing poly poly 240 touching_ok "Poly spacing < %d (PL.3a)"
rule CO.1 width contact 220 "Contact width < %d (CO.1)"
rule CO.2 spacing contact contact 250 touching_ok "Contact spacing < %d (CO.2)"
rule CO.3 surround contact poly 65 absence_illegal "Poly overlap of contact < %d (CO.3)"
rule CO.4 surround contact comp 65 absence_illegal "Diffusion overlap of contact < %d (CO.4)"
rule M1.1 width m1 230 "Metal1 width < %d (M1.1)"
rule M1.2 spacing m1 m1 230 touching_ok "Metal1 spacing < %d (M1.2a)"
rule M1.4 area m1 144400 230 "Metal1 minimum area < %a (M1.4)"
rule V1.1 width via1 260 "Via1 width < %d (V1.1)"
rule V1.2 spacing via1 via1 260 touching_ok "Via1 spacing < %d (V1.2a)"
rule V1.3i surround via1 m1 60 40 directional "Metal1 overlap of Via1 < %d in one direction (V1.3i - V1.3)"
rule V1.3 surround via1 m1 60 40 "Metal1 overlap of Via1 < %d (V1.3 - V1.3i)"
rule V1.4i surround via1 m2 60 40 directional "Metal2 overlap of Via1 < %d in one direction (V1.4i - V1.4)"
rule V1.4 surround via1 m2 60 40 "Metal2 overlap of Via1 < %d (V1.4 - V1.4i)"
rule M2.1 width m2 280 "Metal2 width < %d (M2.1)"
rule M2.2 spacing m2 m2 280 touching_ok "Metal2 spacing < %d (M2.2a)"
rule M2.4 area m2 144400 280 "Metal2 minimum area < %a (M2.4)"
rule V2.1 width via2 260 "Via2 width < %d (V2.1)"
rule V2.2 spacing via2 via2 260 touching_ok "Via2 spacing < %d (V2.2a)"
rule V2.3i surround via2 m2 60 40 directional "Metal2 overlap of Via2 < %d in one direction (V2.3i - V2.3)"
rule V2.3 surround via2 m2 60 40 "Metal2 overlap of Via2 < %d (V2.3 - V2.3i)"
rule V2.4i surround via2 m3 60 40 directional "Metal3 overlap of Via2 < %d in one direction (V2.4i - V2.4)"
rule V2.4 surround via2 m3 60 40 "Metal3 overlap of Via2 < %d (V2.4 - V2.4i)"
rule M3.1 width m3 280 "Metal3 width < %d (M3.1)"
rule M3.2 spacing m3 m3 280 touching_ok "Metal3 spacing < %d (M3.2a)"
rule M3.4 area m3 144400 280 "Metal3 minimum area < %a (M3.4)"
rule V3.1 width via3 260 "Via3 width < %d (V3.1)"
rule V3.2 spacing via3 via3 260 touching_ok "Via3 spacing < %d (V3.2a)"
rule V3.3i surround via3 m3 60 40 directional "Metal3 overlap of Via3 < %d in one direction (V3.3i - V3.3)"
rule V3.3 surround via3 m3 60 40 "Metal3 overlap of Via3 < %d (V3.3 - V3.3i)"
rule V3.4i surround via3 m4 60 40 directional "Metal4 overlap of Via3 < %d in one direction (V3.4i - V3.4)"
rule V3.4 surround via3 m4 60 40 "Metal4 overlap of Via3 < %d (V3.4 - V3.4i)"
rule M4.1 width m4 280 "Metal4 width < %d (M4.1)"
rule M4.2 spacing m4 m4 280 touching_ok "Metal4 spacing < %d (M4.2a)"
rule M4.4 area m4 144400 280 "Metal4 minimum area < %a (M4.4)"
rule V4.1 width via4 260 "Via4 width < %d (V4.1 + 2 * V4.4)"
rule V4.2 spacing via4 via4 260 touching_ok "Via4 spacing < %d (V4.2a - 2 * V4.4)"
rule V4.3i surround via4 m4 60 40 directional "Metal4 overlap of Via4 < %d in one direction (V4.3i - V4.3)"
rule V4.3 surround via4 m4 60 40 "Metal4 overlap of Via4 < %d (V4.3 - V4.3i)"
rule V4.4i surround via4 m5 60 40 directional "Metal5 overlap of Via4 < %d in one direction (V4.4i - V4.4)"
rule V4.4 surround via4 m5 60 40 "Metal5 overlap of Via4 < %d (V4.4 - V4.4i)"
rule MT.1 width m5 440 "Metal5 width < %d (MT.1)"
rule MT.2a spacing m5 m5 460 touching_ok "Metal5 spacing < %d (MT.2a)"
rule MT.4 area m5 526500 440 "Metal5 minimum area < %a (MT.4)"
"""


def deck() -> Deck:
    return parse_deck(_RULE_TEXT, "gf180mcuD.magic.core")


# Stable alias for users looking for a PDK-specific rule deck.
GF180MCU_DECK = deck()

__all__ = ["deck", "GF180MCU_DECK", "GF180MCU_ALIASES"]
