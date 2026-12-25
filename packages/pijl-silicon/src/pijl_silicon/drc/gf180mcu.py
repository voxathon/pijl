"""Source-backed gf180mcuD rules used by the pure-Python DRC checker.

Values below are copied from gf180mcuD-drc.tech (Magic scalefactor 50;
its integer rule values are nanometres, area values are nm^2), not invented
from the standard-cell library.  Unsupported Magic forms remain explicit so
the caller cannot accidentally claim full PDK DRC coverage.
"""
from __future__ import annotations

from .engine import Deck, Rule, parse_deck, dump_deck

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
rule DF.1a_lv width alldifflv 220 "Diffusion width < %d (DF.1a)"
rule DF.1a_mv width alldiffmv 300 "Diffusion width < %d (DF.1a)"
rule DF.9_lv area alldifflv 202500 220 "Diffusion minimum area < %a (DF.9)"
rule DF.9_mv area alldiffmv 202500 300 "Diffusion minimum area < %a (DF.9)"
rule PL.1 width poly 180 "Poly width < %d (PL.1)"
rule PL.3a spacing poly poly 240 touching_ok "Poly spacing < %d (PL.3a)"
rule CO.1 width allcont 220 "Contact width < %d (CO.1)"
rule CO.2 spacing (ndc,nsc,pdc,psc,ndic,pdic,pc)/m1 (ndc,nsc,pdc,psc,ndic,pdic,pc)/m1 240 touching_ok "Diffusion contact spacing < %d (CO.2a - 2 * CO.6)"
rule CO.3 surround pc/a *poly 65 absence_illegal "Poly overlap of contact < %d (CO.3)"
rule CO.4 surround ndc/a *ndiff 65 absence_illegal "N-Diffusion overlap of contact < %d (CO.4)"
rule CO.4#2 surround nsc/a *nsd 65 absence_illegal "N-Diffusion overlap of contact < %d (CO.4)"
rule CO.4#3 surround pdc/a *pdiff 65 absence_illegal "P-Diffusion overlap of contact < %d (CO.4)"
rule CO.4#4 surround psc/a *psd 65 absence_illegal "P-Diffusion overlap of contact < %d (CO.4)"
rule CO.4#5 surround ndic/a *ndiode 65 absence_illegal "N-Diffusion overlap of contact < %d (CO.4)"
rule CO.4#6 surround pdic/a *pdiode 65 absence_illegal "P-Diffusion overlap of contact < %d (CO.4)"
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
    result = parse_deck(_RULE_TEXT, "gf180mcuD.magic.core")
    # The installed Magic translator's established flattened spelling is also
    # what the shared contact-plane resolver consumes.  Keep the curated rule
    # identical to magic.235; no alternate selector or engine behavior.
    if any(rule.name == "CO.2" for rule in result.rules):
        text = dump_deck(result).replace(
            "(ndc,nsc,pdc,psc,ndic,pdic,pc)/m1",
            "ndc,nsc,pdc,psc,ndic,pdic,pc/m1")
        result = parse_deck(text, "gf180mcuD.magic.core")
    return result


_MAGIC_TRANSLATION = {'deck': {'name': 'gf180mcuD',
          'rules': [{'name': 'NW.1a',
                     'kind': 'width',
                     'layers': ['allnwell'],
                     'value': 860,
                     'value2': 0,
                     'qualifier': '',
                     'message': 'N-well width < %d (NW.1a)',
                     'selectors': []},
                    {'name': 'NW.2a',
                     'kind': 'spacing',
                     'layers': ['allnwell', 'allnwell'],
                     'value': 600,
                     'value2': 0,
                     'qualifier': 'touching_ok',
                     'message': 'N-well spacing < %d (NW.2a)',
                     'selectors': []},
                    {'name': 'NW.2b',
                     'kind': 'spacing',
                     'layers': ['rnw', 'allnwell'],
                     'value': 1400,
                     'value2': 0,
                     'qualifier': 'touching_ok',
                     'message': 'N-well resistor spacing < %d (NW.2b)',
                     'selectors': []},
                    {'name': 'NW.1b',
                     'kind': 'width',
                     'layers': ['rnw'],
                     'value': 2000,
                     'value2': 0,
                     'qualifier': '',
                     'message': 'N-well resistor width < %d (NW.1b)',
                     'selectors': []},
                    {'name': 'DN.1',
                     'kind': 'width',
                     'layers': ['dnwell'],
                     'value': 1700,
                     'value2': 0,
                     'qualifier': '',
                     'message': 'Deep N-well width < %d (DN.1)',
                     'selectors': []},
                    {'name': 'DN.2a',
                     'kind': 'spacing',
                     'layers': ['dnwell', 'dnwell'],
                     'value': 2500,
                     'value2': 0,
                     'qualifier': 'touching_ok',
                     'message': 'Deep N-well spacing < %d (DN.2a)',
                     'selectors': []},
                    {'name': 'DF.1a',
                     'kind': 'width',
                     'layers': ['alldifflv'],
                     'value': 220,
                     'value2': 0,
                     'qualifier': '',
                     'message': 'Diffusion width < %d (DF.1a)',
                     'selectors': []},
                    {'name': 'DF.1a#2',
                     'kind': 'width',
                     'layers': ['alldiffmv'],
                     'value': 300,
                     'value2': 0,
                     'qualifier': '',
                     'message': 'Diffusion width < %d (DF.1a)',
                     'selectors': []},
                    {'name': 'DF.9',
                     'kind': 'area',
                     'layers': ['alldifflv'],
                     'value': 202500,
                     'value2': 220,
                     'qualifier': '',
                     'message': 'Diffusion minimum area < %a (DF.9)',
                     'selectors': []},
                    {'name': 'DF.9#2',
                     'kind': 'area',
                     'layers': ['alldiffmv'],
                     'value': 202500,
                     'value2': 300,
                     'qualifier': '',
                     'message': 'Diffusion minimum area < %a (DF.9)',
                     'selectors': []},
                    {'name': 'DF.3a',
                     'kind': 'spacing',
                     'layers': ['alldifflv,nvar,pvar', 'alldifflv,nvar,pvar'],
                     'value': 280,
                     'value2': 0,
                     'qualifier': 'touching_ok',
                     'message': 'Diffusion spacing < %d (DF.3a)',
                     'selectors': []},
                    {'name': 'DF.3a#2',
                     'kind': 'spacing',
                     'layers': ['alldiffmv,mvnvar,mvpvar', 'alldiffmv,mvnvar,mvpvar'],
                     'value': 360,
                     'value2': 0,
                     'qualifier': 'touching_ok',
                     'message': 'Diffusion spacing < %d (DF.3a)',
                     'selectors': []},
                    {'name': 'DF.3a#3',
                     'kind': 'spacing',
                     'layers': ['*mvpdiff,mvpvar,*srammvpdiff', '*mvnsd'],
                     'value': 360,
                     'value2': 0,
                     'qualifier': 'touching_ok',
                     'message': 'Diffusion spacing to tap < %d (DF.3a)',
                     'selectors': []},
                    {'name': 'DF.3a#4',
                     'kind': 'spacing',
                     'layers': ['*mvndiff,mvnvar,*srammvndiff', '*mvpsd'],
                     'value': 360,
                     'value2': 0,
                     'qualifier': 'touching_ok',
                     'message': 'Diffusion spacing to tap < %d (DF.3a)',
                     'selectors': []},
                    {'name': 'magic.85',
                     'kind': 'spacing',
                     'layers': ['*mvpdiff,mvpvar,*srammvpdiff', '*nsd'],
                     'value': 480,
                     'value2': 0,
                     'qualifier': 'touching_illegal',
                     'message': '5/6V Diffusion spacing to 3.3V tap < %d (DV.6 + DV.3)',
                     'selectors': []},
                    {'name': 'magic.87',
                     'kind': 'spacing',
                     'layers': ['*mvndiff,mvnvar,*srammvndiff', '*psd'],
                     'value': 480,
                     'value2': 0,
                     'qualifier': 'touching_illegal',
                     'message': '5/6V Diffusion spacing to 3.3V tap < %d (DV.6 + DV.3)',
                     'selectors': []},
                    {'name': 'DF.8',
                     'kind': 'spacing',
                     'layers': ['*ndiff,*ndiode,nfet,nnfet,ncap/a', 'allnwell'],
                     'value': 430,
                     'value2': 0,
                     'qualifier': 'touching_illegal',
                     'message': 'N-Diffusion spacing to N-well < %d (DF.8)',
                     'selectors': []},
                    {'name': 'DF.8#2',
                     'kind': 'spacing',
                     'layers': ['*mvndiff,*mvndiode,hvnfet,mvnfet,mvncap,mvnnfet/a', 'allnwell'],
                     'value': 600,
                     'value2': 0,
                     'qualifier': 'touching_illegal',
                     'message': 'N-Diffusion spacing to N-well < %d (DF.8)',
                     'selectors': []},
                    {'name': 'S.DF.8_MV',
                     'kind': 'spacing',
                     'layers': ['*srammvndiff,srammvnfet', 'allnwell'],
                     'value': 450,
                     'value2': 0,
                     'qualifier': 'touching_illegal',
                     'message': 'N-Diffusion spacing to N-well in 5V SRAM < %d (S.DF.8_MV)',
                     'selectors': []},
                    {'name': 'S.DF.16_LV',
                     'kind': 'spacing',
                     'layers': ['*sramndiff,sramnfet', 'allnwell'],
                     'value': 400,
                     'value2': 0,
                     'qualifier': 'touching_illegal',
                     'message': 'N-Diffusion spacing to N-well in 3.3V SRAM < %d (S.DF.16_LV)',
                     'selectors': []},
                    {'name': 'DF.5',
                     'kind': 'spacing',
                     'layers': ['*psd', 'allnwell'],
                     'value': 120,
                     'value2': 0,
                     'qualifier': 'touching_illegal',
                     'message': 'P-Ohmic spacing to N-well < %d (DF.5)',
                     'selectors': []},
                    {'name': 'DF.5#2',
                     'kind': 'spacing',
                     'layers': ['*mvpsd', 'allnwell'],
                     'value': 160,
                     'value2': 0,
                     'qualifier': 'touching_illegal',
                     'message': 'P-Ohmic spacing to N-well < %d (DF.5)',
                     'selectors': []},
                    {'name': 'magic.145',
                     'kind': 'spacing',
                     'layers': ['*ndiff,*mvndiff', '*pdiff,*mvpdiff'],
                     'value': 320,
                     'value2': 0,
                     'qualifier': 'touching_illegal',
                     'message': 'N-Diffusion to P-Diffusion spacing < %d (NP/PP.5b + NP/PP.3a/b)',
                     'selectors': []},
                    {'name': 'magic.147',
                     'kind': 'spacing',
                     'layers': ['*nsd,*mvnsd', '*psd,*mvpsd'],
                     'value': 320,
                     'value2': 0,
                     'qualifier': 'touching_illegal',
                     'message': 'N-Ohmic to P-Ohmic spacing < %d (NP/PP.5b + NP/PP.3a/b)',
                     'selectors': []},
                    {'name': 'magic.174',
                     'kind': 'spacing',
                     'layers': ['*nndiode,*mvnndiode', '*psd,*mvpsd'],
                     'value': 610,
                     'value2': 0,
                     'qualifier': 'touching_illegal',
                     'message': 'NAT Diffusion spacing to TAP diffusion < %d (NAT.5 + NAT.6)',
                     'selectors': []},
                    {'name': 'PL.1',
                     'kind': 'width',
                     'layers': ['allpoly'],
                     'value': 180,
                     'value2': 0,
                     'qualifier': '',
                     'message': 'Poly width < %d (PL.1)',
                     'selectors': []},
                    {'name': 'DPF.1',
                     'kind': 'width',
                     'layers': ['fillpoly'],
                     'value': 5600,
                     'value2': 0,
                     'qualifier': '',
                     'message': 'Poly fill width < %d (DPF.1)',
                     'selectors': []},
                    {'name': 'PL.3a',
                     'kind': 'spacing',
                     'layers': ['allpoly', 'allpoly'],
                     'value': 240,
                     'value2': 0,
                     'qualifier': 'touching_ok',
                     'message': 'Poly spacing < %d (PL.3a)',
                     'selectors': []},
                    {'name': 'DPF.5',
                     'kind': 'spacing',
                     'layers': ['allpoly', 'fillpoly'],
                     'value': 5000,
                     'value2': 0,
                     'qualifier': 'touching_illegal',
                     'message': 'Poly fill spacing to poly < %d (DPF.5)',
                     'selectors': []},
                    {'name': 'DPF.2b',
                     'kind': 'spacing',
                     'layers': ['fillpoly', 'fillpoly'],
                     'value': 1100,
                     'value2': 0,
                     'qualifier': 'touching_ok',
                     'message': 'Poly fill spacing < %d (DPF.2b)',
                     'selectors': []},
                    {'name': 'DF.6',
                     'kind': 'overhang',
                     'layers': ['*ndiff,rndiff', 'nfet,nnfet,ncap'],
                     'value': 230,
                     'value2': 0,
                     'qualifier': '',
                     'message': 'N-Diffusion overhang of nmos < %d (DF.6)',
                     'selectors': []},
                    {'name': 'DF.6#2',
                     'kind': 'overhang',
                     'layers': ['*mvndiff,mvrndiff', 'hvnfet,mvnfet,mvncap,mvnnfet'],
                     'value': 230,
                     'value2': 0,
                     'qualifier': '',
                     'message': 'N-Diffusion overhang of nmos < %d (DF.6)',
                     'selectors': []},
                    {'name': 'DF.6#3',
                     'kind': 'overhang',
                     'layers': ['*srammvndiff', 'srammvnfet'],
                     'value': 230,
                     'value2': 0,
                     'qualifier': '',
                     'message': 'N-Diffusion overhang of nmos < %d (DF.6)',
                     'selectors': []},
                    {'name': 'DF.6#4',
                     'kind': 'overhang',
                     'layers': ['*pdiff,rpdiff', 'pfet,pcap'],
                     'value': 230,
                     'value2': 0,
                     'qualifier': '',
                     'message': 'P-Diffusion overhang of pmos < %d (DF.6)',
                     'selectors': []},
                    {'name': 'DF.6#5',
                     'kind': 'overhang',
                     'layers': ['*mvpdiff,mvrpdiff', 'hvpfet,mvpfet,mvpcap'],
                     'value': 230,
                     'value2': 0,
                     'qualifier': '',
                     'message': 'P-Diffusion overhang of pmos < %d (DF.6)',
                     'selectors': []},
                    {'name': 'DF.6#6',
                     'kind': 'overhang',
                     'layers': ['*srammvpdiff', 'srammvpfet'],
                     'value': 230,
                     'value2': 0,
                     'qualifier': '',
                     'message': 'P-Diffusion overhang of pmos < %d (DF.6)',
                     'selectors': []},
                    {'name': 'PL.4',
                     'kind': 'overhang',
                     'layers': ['*poly', 'allfetsnonnat', 'allactivenonfet/a'],
                     'value': 220,
                     'value2': 0,
                     'qualifier': '',
                     'message': 'Poly overhang of transistor < %d (PL.4)',
                     'selectors': []},
                    {'name': 'NAT.6',
                     'kind': 'overhang',
                     'layers': ['*poly', 'nnfet,mvnnfet'],
                     'value': 350,
                     'value2': 0,
                     'qualifier': '',
                     'message': 'Poly overhang of NAT transistor < %d (NAT.6)',
                     'selectors': []},
                    {'name': 'PRES/LRES.2',
                     'kind': 'spacing',
                     'layers': ['allpolysblkres', 'allpolysblkres'],
                     'value': 400,
                     'value2': 0,
                     'qualifier': 'touching_ok',
                     'message': 'Poly resistor spacing < %d (PRES/LRES.2)',
                     'selectors': []},
                    {'name': 'PRES/LRES.4',
                     'kind': 'spacing',
                     'layers': ['allpolysblkres', 'allpolynonres'],
                     'value': 600,
                     'value2': 0,
                     'qualifier': 'touching_ok',
                     'message': 'Poly resistor spacing to unrelated poly < %d (PRES/LRES.4)',
                     'selectors': []},
                    {'name': 'PRES/LRES.3',
                     'kind': 'spacing',
                     'layers': ['allpolysblkres', 'allactive,allactiveres'],
                     'value': 600,
                     'value2': 0,
                     'qualifier': 'touching_illegal',
                     'message': 'Poly resistor spacing to diffusion < %d (PRES/LRES.3)',
                     'selectors': []},
                    {'name': 'NDRES.2',
                     'kind': 'spacing',
                     'layers': ['allactiveres', 'allactiveres'],
                     'value': 400,
                     'value2': 0,
                     'qualifier': 'touching_ok',
                     'message': 'Diffusion resistor spacing < %d (NDRES.2)',
                     'selectors': []},
                    {'name': 'NDRES.3',
                     'kind': 'spacing',
                     'layers': ['allactiveres', 'allactive'],
                     'value': 440,
                     'value2': 0,
                     'qualifier': 'touching_ok',
                     'message': 'Diffusion resistor spacing to unrelated diffusion < %d (NDRES.3)',
                     'selectors': []},
                    {'name': 'NDRES.4',
                     'kind': 'spacing',
                     'layers': ['allactiveres', 'allpoly'],
                     'value': 430,
                     'value2': 0,
                     'qualifier': 'touching_ok',
                     'message': 'Diffusion resistor spacing to unrelated poly < %d (NDRES.4)',
                     'selectors': []},
                    {'name': 'magic.233',
                     'kind': 'width',
                     'layers': ['ndc,nsc,pdc,psc,ndic,pdic,pc/m1'],
                     'value': 230,
                     'value2': 0,
                     'qualifier': '',
                     'message': 'Diffusion contact width < %d (CO.1 + 2 * CO.6)',
                     'selectors': []},
                    {'name': 'magic.235',
                     'kind': 'spacing',
                     'layers': ['ndc,nsc,pdc,psc,ndic,pdic,pc/m1', 'ndc,nsc,pdc,psc,ndic,pdic,pc/m1'],
                     'value': 240,
                     'value2': 0,
                     'qualifier': 'touching_ok',
                     'message': 'Diffusion contact spacing < %d (CO.2a - 2 * CO.6)',
                     'selectors': []},
                    {'name': 'CO.6',
                     'kind': 'surround',
                     'layers': ['ndc,nsc,pdc,psc,ndic,pdic,pc/m1', '*m1'],
                     'value': 55,
                     'value2': 35,
                     'qualifier': 'directional',
                     'message': 'Metal1 overlap of contact < %d in one direction (CO.6)',
                     'selectors': []},
                    {'name': 'CO.4',
                     'kind': 'surround',
                     'layers': ['ndc/a', '*ndiff'],
                     'value': 65,
                     'value2': 0,
                     'qualifier': 'absence_illegal',
                     'message': 'N-Diffusion overlap of contact < %d (CO.4)',
                     'selectors': []},
                    {'name': 'CO.4#2',
                     'kind': 'surround',
                     'layers': ['nsc/a', '*nsd'],
                     'value': 65,
                     'value2': 0,
                     'qualifier': 'absence_illegal',
                     'message': 'N-Diffusion overlap of contact < %d (CO.4)',
                     'selectors': []},
                    {'name': 'CO.4#3',
                     'kind': 'surround',
                     'layers': ['pdc/a', '*pdiff'],
                     'value': 65,
                     'value2': 0,
                     'qualifier': 'absence_illegal',
                     'message': 'P-Diffusion overlap of contact < %d (CO.4)',
                     'selectors': []},
                    {'name': 'CO.4#4',
                     'kind': 'surround',
                     'layers': ['psc/a', '*psd'],
                     'value': 65,
                     'value2': 0,
                     'qualifier': 'absence_illegal',
                     'message': 'P-Diffusion overlap of contact < %d (CO.4)',
                     'selectors': []},
                    {'name': 'CO.4#5',
                     'kind': 'surround',
                     'layers': ['ndic/a', '*ndiode'],
                     'value': 65,
                     'value2': 0,
                     'qualifier': 'absence_illegal',
                     'message': 'N-Diffusion overlap of contact < %d (CO.4)',
                     'selectors': []},
                    {'name': 'CO.4#6',
                     'kind': 'surround',
                     'layers': ['pdic/a', '*pdiode'],
                     'value': 65,
                     'value2': 0,
                     'qualifier': 'absence_illegal',
                     'message': 'P-Diffusion overlap of contact < %d (CO.4)',
                     'selectors': []},
                    {'name': 'CO.3',
                     'kind': 'surround',
                     'layers': ['pc/a', '*poly'],
                     'value': 65,
                     'value2': 0,
                     'qualifier': 'absence_illegal',
                     'message': 'Poly overlap of contact < %d (CO.3)',
                     'selectors': []},
                    {'name': 'magic.254',
                     'kind': 'width',
                     'layers': ['mvndc,mvnsc,mvpdc,mvpsc,mvndic,mvnndic,mvpdic/m1'],
                     'value': 230,
                     'value2': 0,
                     'qualifier': '',
                     'message': 'MV Diffusion contact width < %d (CO.1 + 2 * CO.6)',
                     'selectors': []},
                    {'name': 'magic.256',
                     'kind': 'spacing',
                     'layers': ['mvndc,mvnsc,mvpdc,mvpsc,mvndic,mvnndic,mvpdic/m1',
                                'mvndc,mvnsc,mvpdc,mvpsc,mvndic,mvnndic,mvpdic/m1'],
                     'value': 240,
                     'value2': 0,
                     'qualifier': 'touching_ok',
                     'message': 'Diffusion contact spacing < %d (CO.2a - 2 * CO.6)',
                     'selectors': []},
                    {'name': 'CO.6#2',
                     'kind': 'surround',
                     'layers': ['mvndc,mvnsc,mvpdc,mvpsc,mvndic,mvnndic,mvpdic/m1', '*m1'],
                     'value': 55,
                     'value2': 35,
                     'qualifier': 'directional',
                     'message': 'Metal1 overlap of contact < %d in one direction (CO.6)',
                     'selectors': []},
                    {'name': 'CO.4#7',
                     'kind': 'surround',
                     'layers': ['mvndc/a', '*mvndiff'],
                     'value': 65,
                     'value2': 0,
                     'qualifier': 'absence_illegal',
                     'message': 'MV N-Diffusion overlap of contact < %d (CO.4)',
                     'selectors': []},
                    {'name': 'CO.4#8',
                     'kind': 'surround',
                     'layers': ['mvnsc/a', '*mvnsd'],
                     'value': 65,
                     'value2': 0,
                     'qualifier': 'absence_illegal',
                     'message': 'MV N-Diffusion overlap of contact < %d (CO.4)',
                     'selectors': []},
                    {'name': 'CO.4#9',
                     'kind': 'surround',
                     'layers': ['mvpdc/a', '*mvpdiff'],
                     'value': 65,
                     'value2': 0,
                     'qualifier': 'absence_illegal',
                     'message': 'MV P-Diffusion overlap of contact < %d (CO.4)',
                     'selectors': []},
                    {'name': 'CO.4#10',
                     'kind': 'surround',
                     'layers': ['mvpsc/a', '*mvpsd'],
                     'value': 65,
                     'value2': 0,
                     'qualifier': 'absence_illegal',
                     'message': 'MV P-Diffusion overlap of contact < %d (CO.4)',
                     'selectors': []},
                    {'name': 'CO.4#11',
                     'kind': 'surround',
                     'layers': ['mvndic/a', '*mvndiode'],
                     'value': 65,
                     'value2': 0,
                     'qualifier': 'absence_illegal',
                     'message': 'MV N-Diffusion overlap of contact < %d (CO.4)',
                     'selectors': []},
                    {'name': 'CO.4#12',
                     'kind': 'surround',
                     'layers': ['mvnndic/a', '*mvnndiode'],
                     'value': 65,
                     'value2': 0,
                     'qualifier': 'absence_illegal',
                     'message': 'MV NAT N-Diffusion overlap of contact < %d (CO.4)',
                     'selectors': []},
                    {'name': 'CO.4#13',
                     'kind': 'surround',
                     'layers': ['mvpdic/a', '*mvpdiode'],
                     'value': 65,
                     'value2': 0,
                     'qualifier': 'absence_illegal',
                     'message': 'MV P-Diffusion overlap of contact < %d (CO.4)',
                     'selectors': []},
                    {'name': 'S.CO.4_MV',
                     'kind': 'surround',
                     'layers': ['srammvndc', '*srammvndiff'],
                     'value': 35,
                     'value2': 0,
                     'qualifier': 'absence_illegal',
                     'message': 'MV N-Diffusion overlap of contact in 5V SRAM < %d (S.CO.4_MV)',
                     'selectors': []},
                    {'name': 'S.CO.4_MV#2',
                     'kind': 'surround',
                     'layers': ['srammvpdc/a', '*srammvpdiff'],
                     'value': 35,
                     'value2': 0,
                     'qualifier': 'absence_illegal',
                     'message': 'MV P-Diffusion overlap of contact in 5V SRAM < %d (S.CO.4_MV)',
                     'selectors': []},
                    {'name': 'S.CO.3_LV',
                     'kind': 'surround',
                     'layers': ['sramndc', '*sramndiff'],
                     'value': 35,
                     'value2': 0,
                     'qualifier': 'absence_illegal',
                     'message': 'MV N-Diffusion overlap of contact in 3.3V SRAM < %d (S.CO.3_LV)',
                     'selectors': []},
                    {'name': 'S.CO.3_LV#2',
                     'kind': 'surround',
                     'layers': ['srampdc/a', '*srampdiff'],
                     'value': 35,
                     'value2': 0,
                     'qualifier': 'absence_illegal',
                     'message': 'MV P-Diffusion overlap of contact in 3.3V SRAM < %d (S.CO.3_LV)',
                     'selectors': []},
                    {'name': 'magic.285',
                     'kind': 'spacing',
                     'layers': ['allpdiffcont', 'allndiffcont'],
                     'value': 240,
                     'value2': 0,
                     'qualifier': 'touching_illegal',
                     'message': 'Diffusion contact spacing < %d (CO.2a - 2 * CO.6)',
                     'selectors': []},
                    {'name': 'magic.287',
                     'kind': 'spacing',
                     'layers': ['allndiffcont', 'allndiffcont'],
                     'value': 240,
                     'value2': 0,
                     'qualifier': 'touching_ok',
                     'message': 'Diffusion contact spacing < %d (CO.2a - 2 * CO.6)',
                     'selectors': []},
                    {'name': 'magic.289',
                     'kind': 'spacing',
                     'layers': ['allpdiffcont', 'allpdiffcont'],
                     'value': 240,
                     'value2': 0,
                     'qualifier': 'touching_ok',
                     'message': 'Diffusion contact spacing < %d (CO.2a - 2 * CO.6)',
                     'selectors': []},
                    {'name': 'magic.291',
                     'kind': 'spacing',
                     'layers': ['pc', 'pc'],
                     'value': 240,
                     'value2': 0,
                     'qualifier': 'touching_ok',
                     'message': 'Poly contact spacing < %d (CO.2a - 2 * CO.6)',
                     'selectors': []},
                    {'name': 'magic.292',
                     'kind': 'spacing',
                     'layers': ['pc', 'alldiff'],
                     'value': 165,
                     'value2': 0,
                     'qualifier': 'touching_illegal',
                     'message': 'Poly contact spacing to diffusion < %d (CO.8 - CO.6)',
                     'selectors': []},
                    {'name': 'magic.294',
                     'kind': 'spacing',
                     'layers': ['allpdiffcont,allndiffcont', 'allpoly'],
                     'value': 145,
                     'value2': 0,
                     'qualifier': 'touching_illegal',
                     'message': 'Diffusion contact spacing to poly < %d (CO.7 - CO.6)',
                     'selectors': []},
                    {'name': 'M1.1',
                     'kind': 'width',
                     'layers': ['*m1,rm1'],
                     'value': 230,
                     'value2': 0,
                     'qualifier': '',
                     'message': 'Metal1 width < %d (M1.1)',
                     'selectors': []},
                    {'name': 'M1.2a',
                     'kind': 'spacing',
                     'layers': ['allm1,obsm1', 'allm1,obsm1'],
                     'value': 230,
                     'value2': 0,
                     'qualifier': 'touching_ok',
                     'message': 'Metal1 spacing < %d (M1.2a)',
                     'selectors': []},
                    {'name': 'M1.3',
                     'kind': 'area',
                     'layers': ['allm1,obsm1'],
                     'value': 144400,
                     'value2': 230,
                     'qualifier': '',
                     'message': 'Metal1 minimum area < %a (M1.3)',
                     'selectors': []},
                    {'name': 'V1.1',
                     'kind': 'width',
                     'layers': ['v1/m1'],
                     'value': 260,
                     'value2': 0,
                     'qualifier': '',
                     'message': 'Via1 width < %d (V1.1)',
                     'selectors': []},
                    {'name': 'V1.2a',
                     'kind': 'spacing',
                     'layers': ['v1', 'v1'],
                     'value': 260,
                     'value2': 0,
                     'qualifier': 'touching_ok',
                     'message': 'Via1 spacing < %d (V1.2a)',
                     'selectors': []},
                    {'name': 'V1.3',
                     'kind': 'surround',
                     'layers': ['v1/m1', '*m1'],
                     'value': 60,
                     'value2': 40,
                     'qualifier': 'directional',
                     'message': 'Metal1 overlap of Via1 < %d in one direction (V1.3)',
                     'selectors': []},
                    {'name': 'V1.4',
                     'kind': 'surround',
                     'layers': ['v1/m2', '*m2'],
                     'value': 10,
                     'value2': 0,
                     'qualifier': 'absence_illegal',
                     'message': 'Metal2 overlap of Via1 < %d (V1.4)',
                     'selectors': []},
                    {'name': 'V1.4i',
                     'kind': 'surround',
                     'layers': ['v1/m2', '*m2'],
                     'value': 60,
                     'value2': 40,
                     'qualifier': 'directional',
                     'message': 'Metal2 overlap of Via1 < %d in one direction (V1.4i)',
                     'selectors': []},
                    {'name': 'M2.1',
                     'kind': 'width',
                     'layers': ['*m2,rm2'],
                     'value': 280,
                     'value2': 0,
                     'qualifier': '',
                     'message': 'Metal2 width < %d (M2.1)',
                     'selectors': []},
                    {'name': 'M2.2a',
                     'kind': 'spacing',
                     'layers': ['allm2,obsm2', 'allm2,obsm2'],
                     'value': 280,
                     'value2': 0,
                     'qualifier': 'touching_ok',
                     'message': 'Metal2 spacing < %d (M2.2a)',
                     'selectors': []},
                    {'name': 'M2.3',
                     'kind': 'area',
                     'layers': ['allm2,obsm2'],
                     'value': 144400,
                     'value2': 280,
                     'qualifier': '',
                     'message': 'Metal2 minimum area < %a (M2.3)',
                     'selectors': []},
                    {'name': 'magic.356',
                     'kind': 'width',
                     'layers': ['v2/m2'],
                     'value': 280,
                     'value2': 0,
                     'qualifier': '',
                     'message': 'Via2 width < %d (V2.1 + 2 * V2.3)',
                     'selectors': []},
                    {'name': 'magic.357',
                     'kind': 'spacing',
                     'layers': ['v2', 'v2'],
                     'value': 240,
                     'value2': 0,
                     'qualifier': 'touching_ok',
                     'message': 'Via2 spacing < %d (V2.2a - 2 * V2.3)',
                     'selectors': []},
                    {'name': 'magic.358',
                     'kind': 'surround',
                     'layers': ['v2/m2', '*m2'],
                     'value': 50,
                     'value2': 30,
                     'qualifier': 'directional',
                     'message': 'Metal2 overlap of Via2 < %d in one direction (V2.3i - V2.3)',
                     'selectors': []},
                    {'name': 'magic.367',
                     'kind': 'surround',
                     'layers': ['v2/m3', '*m3'],
                     'value': 50,
                     'value2': 30,
                     'qualifier': 'directional',
                     'message': 'Metal3 overlap of Via2 < %d in one direction (V2.4i - V2.4)',
                     'selectors': []},
                    {'name': 'M3.1',
                     'kind': 'width',
                     'layers': ['*m3,rm3'],
                     'value': 280,
                     'value2': 0,
                     'qualifier': '',
                     'message': 'Metal3 width < %d (M3.1)',
                     'selectors': []},
                    {'name': 'M3.2a',
                     'kind': 'spacing',
                     'layers': ['allm3,obsm3', 'allm3,obsm3'],
                     'value': 280,
                     'value2': 0,
                     'qualifier': 'touching_ok',
                     'message': 'Metal3 spacing < %d (M3.2a)',
                     'selectors': []},
                    {'name': 'M3.3',
                     'kind': 'area',
                     'layers': ['allm3,obsm3'],
                     'value': 144400,
                     'value2': 280,
                     'qualifier': '',
                     'message': 'Metal3 minimum area < %a (M3.3)',
                     'selectors': []},
                    {'name': 'magic.388',
                     'kind': 'width',
                     'layers': ['v3/m3'],
                     'value': 280,
                     'value2': 0,
                     'qualifier': '',
                     'message': 'Via3 width < %d (V3.1 + 2 * V3.4)',
                     'selectors': []},
                    {'name': 'magic.389',
                     'kind': 'spacing',
                     'layers': ['v3', 'v3'],
                     'value': 240,
                     'value2': 0,
                     'qualifier': 'touching_ok',
                     'message': 'Via3 spacing < %d (V3.2a - 2 * V3.4)',
                     'selectors': []},
                    {'name': 'magic.390',
                     'kind': 'surround',
                     'layers': ['v3/m3', '*m3'],
                     'value': 50,
                     'value2': 30,
                     'qualifier': 'directional',
                     'message': 'Metal3 overlap of Via3 < %d in one direction (V3.3i - V3.3)',
                     'selectors': []},
                    {'name': 'magic.399',
                     'kind': 'surround',
                     'layers': ['v3/m4', '*m4'],
                     'value': 50,
                     'value2': 30,
                     'qualifier': 'directional',
                     'message': 'Metal4 overlap of Via3 < %d in one direction (V3.4i - V3.4)',
                     'selectors': []},
                    {'name': 'M4.1',
                     'kind': 'width',
                     'layers': ['*m4,rm4'],
                     'value': 280,
                     'value2': 0,
                     'qualifier': '',
                     'message': 'Metal4 width < %d (M4.1)',
                     'selectors': []},
                    {'name': 'M4.2a',
                     'kind': 'spacing',
                     'layers': ['allm4,obsm4', 'allm4,obsm4'],
                     'value': 280,
                     'value2': 0,
                     'qualifier': 'touching_ok',
                     'message': 'Metal4 spacing < %d (M4.2a)',
                     'selectors': []},
                    {'name': 'M4.3',
                     'kind': 'area',
                     'layers': ['allm4,obsm4'],
                     'value': 144000,
                     'value2': 280,
                     'qualifier': '',
                     'message': 'Metal4 minimum area < %a (M4.3)',
                     'selectors': []},
                    {'name': 'magic.420',
                     'kind': 'width',
                     'layers': ['v4/m4'],
                     'value': 280,
                     'value2': 0,
                     'qualifier': '',
                     'message': 'Via4 width < %d (V4.1 + 2 * V4.4)',
                     'selectors': []},
                    {'name': 'magic.421',
                     'kind': 'spacing',
                     'layers': ['v4', 'v4'],
                     'value': 240,
                     'value2': 0,
                     'qualifier': 'touching_ok',
                     'message': 'Via4 spacing < %d (V4.2a - 2 * V4.4)',
                     'selectors': []},
                    {'name': 'magic.429',
                     'kind': 'surround',
                     'layers': ['v4/m4', '*m4'],
                     'value': 50,
                     'value2': 30,
                     'qualifier': 'directional',
                     'message': 'Metal4 overlap of Via4 < %d in one direction (V4.3i - V4.3)',
                     'selectors': []},
                    {'name': 'magic.431',
                     'kind': 'surround',
                     'layers': ['v4/m5', '*m5'],
                     'value': 50,
                     'value2': 30,
                     'qualifier': 'directional',
                     'message': 'Metal5 overlap of Via4 < %d in one direction (V4.4i - V4.4)',
                     'selectors': []},
                    {'name': 'MT.1',
                     'kind': 'width',
                     'layers': ['*m5,rm5'],
                     'value': 440,
                     'value2': 0,
                     'qualifier': '',
                     'message': 'Metal5 width < %d (MT.1)',
                     'selectors': []},
                    {'name': 'MT.2a',
                     'kind': 'spacing',
                     'layers': ['allm5,obsm5', 'allm5,obsm5'],
                     'value': 460,
                     'value2': 0,
                     'qualifier': 'touching_ok',
                     'message': 'Metal5 spacing < %d (MT.2a)',
                     'selectors': []},
                    {'name': 'MT.4',
                     'kind': 'area',
                     'layers': ['allm5,obsm5'],
                     'value': 526500,
                     'value2': 440,
                     'qualifier': '',
                     'message': 'Metal5 minimum area < %a (MT.4)',
                     'selectors': []},
                    {'name': 'DF.2c',
                     'kind': 'width',
                     'layers': ['mvnnfet'],
                     'value': 400,
                     'value2': 0,
                     'qualifier': '',
                     'message': 'MV nn Transistor width < %d (DF.2c)',
                     'selectors': []},
                    {'name': 'PRES.1',
                     'kind': 'width',
                     'layers': ['rpp'],
                     'value': 800,
                     'value2': 0,
                     'qualifier': '',
                     'message': 'ppolyres minimum width < %d (PRES.1)',
                     'selectors': []},
                    {'name': 'LRES.1',
                     'kind': 'width',
                     'layers': ['rnp'],
                     'value': 800,
                     'value2': 0,
                     'qualifier': '',
                     'message': 'npolyres minimum width < %d (LRES.1)',
                     'selectors': []},
                    {'name': 'PRES.2',
                     'kind': 'spacing',
                     'layers': ['rpp', 'rpp'],
                     'value': 400,
                     'value2': 0,
                     'qualifier': 'touching_ok',
                     'message': 'ppolyres minimum spacing < %d (PRES.2)',
                     'selectors': []},
                    {'name': 'LRES.2',
                     'kind': 'spacing',
                     'layers': ['rnp', 'rnp'],
                     'value': 400,
                     'value2': 0,
                     'qualifier': 'touching_ok',
                     'message': 'npolyres minimum spacing < %d (LRES.2)',
                     'selectors': []},
                    {'name': 'magic.500',
                     'kind': 'spacing',
                     'layers': ['rpp', 'pc'],
                     'value': 215,
                     'value2': 0,
                     'qualifier': 'touching_illegal',
                     'message': 'rpp spacing to Cont < %d (PRES.7 - CO.6)',
                     'selectors': []},
                    {'name': 'magic.501',
                     'kind': 'spacing',
                     'layers': ['rnp', 'pc'],
                     'value': 215,
                     'value2': 0,
                     'qualifier': 'touching_illegal',
                     'message': 'rnp spacing to Cont < %d (LRES.7 - CO.6)',
                     'selectors': []},
                    {'name': 'HRES.3',
                     'kind': 'width',
                     'layers': ['hires,mvhires'],
                     'value': 1000,
                     'value2': 0,
                     'qualifier': '',
                     'message': 'hires poly minimum width < %d (HRES.3)',
                     'selectors': []},
                    {'name': 'HRES.2',
                     'kind': 'spacing',
                     'layers': ['hires,mvhires', 'hires,mvhires'],
                     'value': 400,
                     'value2': 0,
                     'qualifier': 'touching_ok',
                     'message': 'hires poly minimum spacing < %d (HRES.2)',
                     'selectors': []},
                    {'name': 'DF.1b',
                     'kind': 'width',
                     'layers': ['rdn'],
                     'value': 300,
                     'value2': 0,
                     'qualifier': '',
                     'message': 'N-diffusion resistor width < %d (DF.1b)',
                     'selectors': []},
                    {'name': 'DF.1b#2',
                     'kind': 'width',
                     'layers': ['rdp'],
                     'value': 300,
                     'value2': 0,
                     'qualifier': '',
                     'message': 'P-diffusion resistor width < %d (DF.1b)',
                     'selectors': []},
                    {'name': 'FIXME',
                     'kind': 'overhang',
                     'layers': ['*nsd', 'nvar'],
                     'value': 320,
                     'value2': 0,
                     'qualifier': '',
                     'message': 'N-Ohmic overhang of Varactor < %d (FIXME)',
                     'selectors': []},
                    {'name': 'FIXME#2',
                     'kind': 'overhang',
                     'layers': ['*mvnsd', 'mvnvar'],
                     'value': 320,
                     'value2': 0,
                     'qualifier': '',
                     'message': 'N-Ohmic overhang of Varactor < %d (FIXME)',
                     'selectors': []},
                    {'name': 'DF.1c',
                     'kind': 'width',
                     'layers': ['nvar,mvnvar'],
                     'value': 1000,
                     'value2': 0,
                     'qualifier': '',
                     'message': 'Varactor length and width < %d (DF.1c)',
                     'selectors': []},
                    {'name': 'FIXME#3',
                     'kind': 'overhang',
                     'layers': ['*psd', 'pvar'],
                     'value': 320,
                     'value2': 0,
                     'qualifier': '',
                     'message': 'P-Ohmic overhang of Varactor < %d (FIXME)',
                     'selectors': []},
                    {'name': 'FIXME#4',
                     'kind': 'overhang',
                     'layers': ['*mvpsd', 'mvpvar'],
                     'value': 320,
                     'value2': 0,
                     'qualifier': '',
                     'message': 'P-Ohmic overhang of Varactor < %d (FIXME)',
                     'selectors': []},
                    {'name': 'DF.1c#2',
                     'kind': 'width',
                     'layers': ['pvar,mvpvar'],
                     'value': 1000,
                     'value2': 0,
                     'qualifier': '',
                     'message': 'Varactor length and width < %d (DF.1c)',
                     'selectors': []},
                    {'name': 'MIMTM.8a',
                     'kind': 'width',
                     'layers': ['*mimcap'],
                     'value': 5000,
                     'value2': 0,
                     'qualifier': '',
                     'message': 'MiM cap top plate width < %d (MIMTM.8a)',
                     'selectors': []},
                    {'name': 'MIMTM.6',
                     'kind': 'spacing',
                     'layers': ['*mimcap', '*mimcap'],
                     'value': 600,
                     'value2': 0,
                     'qualifier': 'touching_ok',
                     'message': 'MiM cap top plate spacing < %d (MIMTM.6)',
                     'selectors': []},
                    {'name': 'MIMTM.4-VT.4',
                     'kind': 'surround',
                     'layers': ['mimcc', 'mimcap'],
                     'value': 390,
                     'value2': 0,
                     'qualifier': 'absence_illegal',
                     'message': 'MiM cap must surround MiM cap contact by %d (MIMTM.4-VT.4)',
                     'selectors': []},
                    {'name': 'MIM1M.X',
                     'kind': 'spacing',
                     'layers': ['pad', '*mimcap'],
                     'value': 50,
                     'value2': 0,
                     'qualifier': 'touching_illegal',
                     'message': 'MiM cap cannot overlap pad (MIM1M.X)',
                     'selectors': []},
                    {'name': 'magic.560',
                     'kind': 'spacing',
                     'layers': ['mimcc', 'mimcc'],
                     'value': 480,
                     'value2': 0,
                     'qualifier': 'touching_ok',
                     'message': 'MiM cap contact spacing < %d (MIMTM.9 - 2 * VT.3)',
                     'selectors': []},
                    {'name': 'MIMTM.10',
                     'kind': 'spacing',
                     'layers': ['via3', '*mimcap'],
                     'value': 50,
                     'value2': 0,
                     'qualifier': 'touching_illegal',
                     'message': 'MiM cap cannot overlap via3 (MIMTM.10)',
                     'selectors': []},
                    {'name': 'MIMTM.1',
                     'kind': 'spacing',
                     'layers': ['*mimcap', '*m4,rm4'],
                     'value': 1200,
                     'value2': 0,
                     'qualifier': 'touching_ok',
                     'message': 'MiM cap to Metal4 spacing < %d (MIMTM.1)',
                     'selectors': []},
                    {'name': 'MIMTM.5',
                     'kind': 'spacing',
                     'layers': ['*mimcap', 'via4/m5'],
                     'value': 390,
                     'value2': 0,
                     'qualifier': 'touching_illegal',
                     'message': 'MiM cap spacing to via4 < %d (MIMTM.5)',
                     'selectors': []},
                    {'name': 'MIMTM.3',
                     'kind': 'surround',
                     'layers': ['*mimcap', 'm4'],
                     'value': 600,
                     'value2': 0,
                     'qualifier': 'absence_illegal',
                     'message': 'Bottom plate overlap of MiM cap < %d (MIMTM.3)',
                     'selectors': []},
                    {'name': 'VT.1+VT.3',
                     'kind': 'width',
                     'layers': ['mimcapc/m5'],
                     'value': 280,
                     'value2': 0,
                     'qualifier': '',
                     'message': 'MiM Contact width < %d (VT.1+VT.3)',
                     'selectors': []}]},
 'source_rules': 212,
 'active_rules': 212,
 'total_rules': 424,
 'unsupported': [{'line': 26,
                  'syntax': 'cifspacing mv_nwell mv_nwell 740 touching_ok "MV N-well spacing < %d (NW.2a)"',
                  'reason': 'Magic cifspacing is not implemented by the geometry engine'},
                 {'line': 36,
                  'syntax': 'surround pwell dnwell 2500 absence_ok  "Deep N-well surround P-well < %d (LPW.3)"',
                  'reason': 'qualifier semantics are not implemented: absence_ok'},
                 {'line': 39,
                  'syntax': 'surround nwell dnwell 500 absence_ok  "Deep N-well surround N-well < %d (NW.5)"',
                  'reason': 'qualifier semantics are not implemented: absence_ok'},
                 {'line': 44,
                  'syntax': 'cifwidth pwell_in_dnwell 600 "P-well in deep N-well size < %d (LPW.1)"',
                  'reason': 'Magic cifwidth is not implemented by the geometry engine'},
                 {'line': 45,
                  'syntax': 'cifwidth mvpwell_in_dnwell 740 "HV P-well in deep N-well size < %d (LPW.1)"',
                  'reason': 'Magic cifwidth is not implemented by the geometry engine'},
                 {'line': 47,
                  'syntax': 'cifspacing pwell_in_dnwell pwell_in_dnwell 860 touching_ok  "P-well in deep N-well '
                            'spacing < %d (LPW.2b)"',
                  'reason': 'Magic cifspacing is not implemented by the geometry engine'},
                 {'line': 49,
                  'syntax': 'cifspacing mvpwell_in_dnwell mvpwell_in_dnwell 860 touching_ok  "MV P-well in deep N-well '
                            'spacing < %d (LPW.2b)"',
                  'reason': 'Magic cifspacing is not implemented by the geometry engine'},
                 {'line': 52,
                  'syntax': 'cifmaxwidth bad_dnwell 0 bend_illegal  "Both LV and MV devices cannot be in the same deep '
                            'N-well (DN.11)"',
                  'reason': 'Magic cifmaxwidth is not implemented by the geometry engine'},
                 {'line': 55,
                  'syntax': 'cifmaxwidth bad_nwell 0 bend_illegal  "Both LV and MV devices cannot be in the same '
                            'N-well (DV.9)"',
                  'reason': 'Magic cifmaxwidth is not implemented by the geometry engine'},
                 {'line': 58,
                  'syntax': 'cifmaxwidth bad_rnw 0 bend_illegal  "N-well resistor cannot be in deep N-well (DN.12)"',
                  'reason': 'Magic cifmaxwidth is not implemented by the geometry engine'},
                 {'line': 62,
                  'syntax': 'spacing dnwell allnwell 3100 surround_ok  "Deep N-well spacing to N-well < %d (NW.3)"',
                  'reason': 'qualifier semantics are not implemented: surround_ok'},
                 {'line': 65,
                  'syntax': 'spacing pwell dnwell 1500 surround_ok  "Deep N-well spacing to P-well < %d (LPW.11)"',
                  'reason': 'qualifier semantics are not implemented: surround_ok'},
                 {'line': 104,
                  'syntax': 'surround *nsd allnwell 120 absence_okay  "N-well overlap of N-Ohmic < %d (DF.4a)"',
                  'reason': 'qualifier semantics are not implemented: absence_okay'},
                 {'line': 106,
                  'syntax': 'surround *mvnsd allnwell 160 absence_okay  "N-well overlap of N-Ohmic < %d (DF.4a)"',
                  'reason': 'qualifier semantics are not implemented: absence_okay'},
                 {'line': 108,
                  'syntax': 'surround *pdiff,*pdiode,pfet,pcap allnwell 430 absence_okay  "N-well overlap of '
                            'P-Diffusion < %d (DF.7)"',
                  'reason': 'qualifier semantics are not implemented: absence_okay'},
                 {'line': 110,
                  'syntax': 'surround *mvpdiff,*mvpdiode,hvpfet,mvpfet,mvpcap allnwell 600 absence_okay  "N-well '
                            'overlap of P-Diffusion < %d (DF.7)"',
                  'reason': 'qualifier semantics are not implemented: absence_okay'},
                 {'line': 112,
                  'syntax': 'surround srammvpfet allnwell 450 absence_okay  "N-well overlap of P-Diffusion in 5V SRAM '
                            '< %d (S.DF.7_MV)"',
                  'reason': 'qualifier semantics are not implemented: absence_okay'},
                 {'line': 114,
                  'syntax': 'surround srampfet allnwell 400 absence_okay  "N-well overlap of P-Diffusion in 3.3V SRAM '
                            '< %d (S.DF.4c_LV)"',
                  'reason': 'qualifier semantics are not implemented: absence_okay'},
                 {'line': 116,
                  'syntax': 'surround *nsd dnwell 620 absence_okay  "Deep N-well overlap of N-Ohmic < %d (DF.4b)"',
                  'reason': 'qualifier semantics are not implemented: absence_okay'},
                 {'line': 118,
                  'syntax': 'surround *mvnsd dnwell 660 absence_okay  "Deep N-well overlap of N-Ohmic < %d (DF.4b)"',
                  'reason': 'qualifier semantics are not implemented: absence_okay'},
                 {'line': 120,
                  'syntax': 'surround *pdiff,*pdiode,pfet,pcap dnwell 930 absence_okay  "Deep N-well overlap of '
                            'P-Diffusion < %d (DF.4e)"',
                  'reason': 'qualifier semantics are not implemented: absence_okay'},
                 {'line': 122,
                  'syntax': 'surround *mvpdiff,*mvpdiode,hvpfet,mvpfet,mvpcap dnwell 1100 absence_okay  "Deep N-well '
                            'overlap of P-Diffusion < %d (DF.4e)"',
                  'reason': 'qualifier semantics are not implemented: absence_okay'},
                 {'line': 125,
                  'syntax': 'spacing dnwell *psd,*mvpsd,*pdiff,*mvpdiff 2500 surround_ok  "Deep N-well spacing to '
                            'P-diffusion < %d (DF.18)"',
                  'reason': 'qualifier semantics are not implemented: surround_ok'},
                 {'line': 127,
                  'syntax': 'spacing dnwell *nsd,*ndiff 3200 surround_ok  "Deep N-well spacing to N-diffusion < %d '
                            '(DF.19_LV)"',
                  'reason': 'qualifier semantics are not implemented: surround_ok'},
                 {'line': 129,
                  'syntax': 'spacing dnwell *mvnsd,*mvndiff 3280 surround_ok  "Deep N-well spacing to MV N-diffusion < '
                            '%d (DF.19_MV)"',
                  'reason': 'qualifier semantics are not implemented: surround_ok'},
                 {'line': 134,
                  'syntax': 'edge4way *nsd,*mvnsd (*pdiff,*mvpdiff)/a 95 ~(pdc,mvpdc)/a ~(*nsd,*mvnsd)/a 95  "Contact '
                            'spacing to butted tap edge < %d (CO.5b)"',
                  'reason': 'Magic edge4way is not implemented by the geometry engine'},
                 {'line': 136,
                  'syntax': 'edge4way *psd,*mvpsd (*ndiff,*mvndiff)/a 95 ~(ndc,mvndc)/a ~(*psd,*mvpsd)/a 95  "Contact '
                            'spacing to butted tap edge < %d (CO.5a)"',
                  'reason': 'Magic edge4way is not implemented by the geometry engine'},
                 {'line': 152,
                  'syntax': 'cifmaxwidth missing_nwell 0 bend_illegal  "P-diffusion and N-ohmic must be over N-well or '
                            'deep N-well"',
                  'reason': 'Magic cifmaxwidth is not implemented by the geometry engine'},
                 {'line': 155,
                  'syntax': 'cifmaxwidth pohmic_missing_pwell 0 bend_illegal  "P-well must surround P-ohmic in deep '
                            'N-well by 0.12um (DF.5)"',
                  'reason': 'Magic cifmaxwidth is not implemented by the geometry engine'},
                 {'line': 157,
                  'syntax': 'cifmaxwidth mvpohmic_missing_pwell 0 bend_illegal  "P-well must surround MV P-ohmic in '
                            'deep N-well by 0.16um (DF.5)"',
                  'reason': 'Magic cifmaxwidth is not implemented by the geometry engine'},
                 {'line': 159,
                  'syntax': 'cifmaxwidth ndiff_missing_pwell 0 bend_illegal  "P-well must surround N-diffusion inside '
                            'deep N-well by 0.43um (DF.8)"',
                  'reason': 'Magic cifmaxwidth is not implemented by the geometry engine'},
                 {'line': 161,
                  'syntax': 'cifmaxwidth mvndiff_missing_pwell 0 bend_illegal  "P-well must surround MV N-diffusion '
                            'inside deep N-well by 0.60um (DF.8)"',
                  'reason': 'Magic cifmaxwidth is not implemented by the geometry engine'},
                 {'line': 185,
                  'syntax': 'edge4way fillpoly space/poly 2400 ~(fillpoly)/poly 0 0  "Lateral spacing between poly '
                            'fill shapes < %d (DPF.2a)"',
                  'reason': 'Magic edge4way is not implemented by the geometry engine'},
                 {'line': 188,
                  'syntax': 'spacing allpolynonfet alldifflvnonfet 100 corner_ok allfets  "Poly spacing to diffusion < '
                            '%d (PL.5a)"',
                  'reason': 'conditional Magic selectors are not implemented: allfets'},
                 {'line': 191,
                  'syntax': 'spacing allpolynonfet  '
                            '*mvndif,*mvnsd,*mvndiode,mvndiffres,*mvnndiode,*ldndiff,*mvpdif,*mvpsd,*mvpdiode,mvpdiffres,*ldpdiff  '
                            '300 corner_ok allfets "Poly spacing to MV diffusion < %d (PL.5a)"',
                  'reason': 'conditional Magic selectors are not implemented: allfets'},
                 {'line': 194,
                  'syntax': 'spacing allpolynonfet *srammvndiff 120 corner_ok allfets  "Poly spacing to MV diffusion '
                            'in SRAM < %d (S.PL.5a_MV)"',
                  'reason': 'conditional Magic selectors are not implemented: allfets'},
                 {'line': 207,
                  'syntax': 'angles allfets 45-only "Only 45 degrees allowed on transistors (PL.6)"',
                  'reason': 'Magic angles is not implemented by the geometry engine'},
                 {'line': 297,
                  'syntax': 'exact_overlap (ndc,pdc,psc,nsc,pc,ndic,pdic)/a',
                  'reason': 'Magic exact_overlap is not implemented by the geometry engine'},
                 {'line': 298,
                  'syntax': 'exact_overlap (mvndc,mvpdc,mvpsc,mvnsc,mvndic,mvnndic,mvpdic)/a',
                  'reason': 'Magic exact_overlap is not implemented by the geometry engine'},
                 {'line': 299,
                  'syntax': 'exact_overlap (srammvndc,srammvpdc)/a',
                  'reason': 'Magic exact_overlap is not implemented by the geometry engine'},
                 {'line': 300,
                  'syntax': 'exact_overlap (sramndc,srampdc)/a',
                  'reason': 'Magic exact_overlap is not implemented by the geometry engine'},
                 {'line': 313,
                  'syntax': 'widespacing allm1,obsm1 10005 allm1,obsm1  300 touching_ok  "Metal1 > 10um spacing to '
                            'unrelated m1 < %d (M1.2b)"',
                  'reason': 'non-integer rule value'},
                 {'line': 317,
                  'syntax': 'maxwidth allm1 30000 bend_ok "Metal1 maximum width without slots < %d (MSLOT1.1)"',
                  'reason': 'Magic maxwidth is not implemented by the geometry engine'},
                 {'line': 333,
                  'syntax': 'exact_overlap v1/m2',
                  'reason': 'Magic exact_overlap is not implemented by the geometry engine'},
                 {'line': 344,
                  'syntax': 'widespacing allm2,obsm2 10005 allm2,obsm2  300 touching_ok  "Metal2 > 10um spacing to '
                            'unrelated m2 < %d (M2.2b)"',
                  'reason': 'non-integer rule value'},
                 {'line': 348,
                  'syntax': 'maxwidth allm2 30000 bend_ok "Metal2 maximum width without slots < %d (MSLOT2.1)"',
                  'reason': 'Magic maxwidth is not implemented by the geometry engine'},
                 {'line': 361,
                  'syntax': 'exact_overlap v2/m3',
                  'reason': 'Magic exact_overlap is not implemented by the geometry engine'},
                 {'line': 375,
                  'syntax': 'widespacing allm3,obsm3 10005 allm3,obsm3  300 touching_ok  "Metal3 > %c spacing to '
                            'unrelated m3 < %d (M3.2b)"',
                  'reason': 'non-integer rule value'},
                 {'line': 379,
                  'syntax': 'maxwidth allm3 30000 bend_ok "Metal3 maximum width without slots < %d (MSLOT3.1)"',
                  'reason': 'Magic maxwidth is not implemented by the geometry engine'},
                 {'line': 393,
                  'syntax': 'exact_overlap v3/m4',
                  'reason': 'Magic exact_overlap is not implemented by the geometry engine'},
                 {'line': 407,
                  'syntax': 'widespacing allm4,obsm4 10005 allm4,obsm4  300 touching_ok  "Metal4 > %c spacing to '
                            'unrelated m4 < %d (M4.2b)"',
                  'reason': 'non-integer rule value'},
                 {'line': 411,
                  'syntax': 'maxwidth allm4 30000 bend_ok "Metal4 maximum width without slots < %d (MSLOT4.1)"',
                  'reason': 'Magic maxwidth is not implemented by the geometry engine'},
                 {'line': 422,
                  'syntax': 'exact_overlap v4/m5',
                  'reason': 'Magic exact_overlap is not implemented by the geometry engine'},
                 {'line': 439,
                  'syntax': 'widespacing allm5,obsm5 10005 allm5,obsm5  600 touching_ok  "Metal5 > %c spacing to '
                            'unrelated m5 < %d (MT.2b)"',
                  'reason': 'non-integer rule value'},
                 {'line': 442,
                  'syntax': 'cifmaxwidth top_metal_no_pad 30000 bend_ok  "Metal5 maximum width without slots < %d '
                            '(MSLOTMT.1)"',
                  'reason': 'Magic cifmaxwidth is not implemented by the geometry engine'},
                 {'line': 457,
                  'syntax': 'extend nnfet *ndiff 400 exclusive "nn Transistor length < %d (DF.2c)"',
                  'reason': 'Magic exclusive extension is not implemented by the geometry engine'},
                 {'line': 459,
                  'syntax': 'extend mvnnfet *mvndiff 1200 exclusive "MV nn Transistor length < %d (NAT.4)"',
                  'reason': 'Magic exclusive extension is not implemented by the geometry engine'},
                 {'line': 462,
                  'syntax': 'extend pfet,pcap *pdiff 280 exclusive "Transistor length < %d (PL.2)"',
                  'reason': 'Magic exclusive extension is not implemented by the geometry engine'},
                 {'line': 463,
                  'syntax': 'extend nfet,ncap *ndiff 280 exclusive "Transistor length < %d (PL.2)"',
                  'reason': 'Magic exclusive extension is not implemented by the geometry engine'},
                 {'line': 464,
                  'syntax': 'extend srampfet *srampdiff 280 exclusive "Transistor length < %d (PL.2)"',
                  'reason': 'Magic exclusive extension is not implemented by the geometry engine'},
                 {'line': 465,
                  'syntax': 'extend sramnfet *sramndiff 280 exclusive "Transistor length < %d (PL.2)"',
                  'reason': 'Magic exclusive extension is not implemented by the geometry engine'},
                 {'line': 466,
                  'syntax': 'width pfet,pcap 300 angles "Bent Transistor length < %d (PL.7)"',
                  'reason': 'qualifier semantics are not implemented: angles'},
                 {'line': 467,
                  'syntax': 'width nfet,ncap 300 angles "Bent Transistor length < %d (PL.7)"',
                  'reason': 'qualifier semantics are not implemented: angles'},
                 {'line': 469,
                  'syntax': 'extend mvpfet,mvpcap *mvpdiff 500 exclusive "MV Transistor length < %d (PL.2)"',
                  'reason': 'Magic exclusive extension is not implemented by the geometry engine'},
                 {'line': 470,
                  'syntax': 'extend mvnfet,mvncap *mvndiff 600 exclusive "MV Transistor length < %d (PL.2)"',
                  'reason': 'Magic exclusive extension is not implemented by the geometry engine'},
                 {'line': 471,
                  'syntax': 'extend hvpfet *mvpdiff 550 exclusive "6V MV Transistor length < %d (PL.2)"',
                  'reason': 'Magic exclusive extension is not implemented by the geometry engine'},
                 {'line': 472,
                  'syntax': 'extend hvnfet *mvndiff 700 exclusive "6V MV Transistor length < %d (PL.2)"',
                  'reason': 'Magic exclusive extension is not implemented by the geometry engine'},
                 {'line': 473,
                  'syntax': 'extend srammvpfet *srammvpdiff 500 exclusive "MV Transistor length < %d (PL.2)"',
                  'reason': 'Magic exclusive extension is not implemented by the geometry engine'},
                 {'line': 474,
                  'syntax': 'extend srammvnfet *srammvndiff 600 exclusive "MV Transistor length < %d (PL.2)"',
                  'reason': 'Magic exclusive extension is not implemented by the geometry engine'},
                 {'line': 476,
                  'syntax': 'width hvpfet,mvpfet,mvpcap 700 angles "Bent MV Transistor length < %d (PL.7)"',
                  'reason': 'qualifier semantics are not implemented: angles'},
                 {'line': 477,
                  'syntax': 'width hvnfet,mvnfet,mvncap 700 angles "Bent MV Transistor length < %d (PL.7)"',
                  'reason': 'qualifier semantics are not implemented: angles'},
                 {'line': 485,
                  'syntax': 'edge4way pfet,pcap,hvpfet,mvpfet,mvpcap *poly/a 320  ~(*nsd,*mvnsd)/a (*pdiff,*mvpdiff)/a '
                            '300  "n-ohmic spacing to PMOS gate < %d (NP.4b + PP.4c)"',
                  'reason': 'Magic edge4way is not implemented by the geometry engine'},
                 {'line': 488,
                  'syntax': 'edge4way nfet,ncap,nnfet,mvnnfet,hvnfet,mvnfet,mvncap *poly/a 320  ~(*psd,*mvpsd)/a '
                            '(*ndiff,*mvndiff)/a 300  "p-ohmic spacing to NMOS gate < %d (PP.4b + NP.4c)"',
                  'reason': 'Magic edge4way is not implemented by the geometry engine'},
                 {'line': 511,
                  'syntax': 'cifmaxwidth res_diff_space 0 bend_illegal  "High value resistor spacing to diffusion < '
                            '0.7um (HRES.5 + HRES.4)"',
                  'reason': 'Magic cifmaxwidth is not implemented by the geometry engine'},
                 {'line': 513,
                  'syntax': 'cifmaxwidth res_poly_space 0 bend_illegal  "High value resistor spacing to poly < 0.7um '
                            '(HRES.6 + HRES.4)"',
                  'reason': 'Magic cifmaxwidth is not implemented by the geometry engine'},
                 {'line': 516,
                  'syntax': 'cifmaxwidth res_cont_space_min 0 bend_illegal  "Unsalicided resistor spacing to poly '
                            'contact must be 0.22um (PRES/LRES/HRES.7)"',
                  'reason': 'Magic cifmaxwidth is not implemented by the geometry engine'},
                 {'line': 518,
                  'syntax': 'cifmaxwidth res_no_cont 0 bend_illegal  "Unsalicided resistor spacing to poly contact '
                            'must be 0.22um (PRES/LRES/HRES.7)"',
                  'reason': 'Magic cifmaxwidth is not implemented by the geometry engine'},
                 {'line': 573,
                  'syntax': 'cifmaxwidth mim_bottom_plate_space 0 bend_illegal  "MiM bottom plate to unrelated metal < '
                            '1.2um (MIMTM.1)"',
                  'reason': 'Magic cifmaxwidth is not implemented by the geometry engine'},
                 {'line': 575,
                  'syntax': 'cifmaxwidth mim_bot_cont_surround 0 bend_illegal  "MiM bottom plate surrounds contact < '
                            '0.4um (MIMTM.2)"',
                  'reason': 'Magic cifmaxwidth is not implemented by the geometry engine'}],
 'deck_text': '# pijl-silicon DRC deck: gf180mcuD\n'
              'format pijl-drc 1\n'
              'rule NW.1a width allnwell 860 "N-well width < %d (NW.1a)"\n'
              'rule NW.2a spacing allnwell allnwell 600 touching_ok "N-well spacing < %d (NW.2a)"\n'
              'rule NW.2b spacing rnw allnwell 1400 touching_ok "N-well resistor spacing < %d (NW.2b)"\n'
              'rule NW.1b width rnw 2000 "N-well resistor width < %d (NW.1b)"\n'
              'rule DN.1 width dnwell 1700 "Deep N-well width < %d (DN.1)"\n'
              'rule DN.2a spacing dnwell dnwell 2500 touching_ok "Deep N-well spacing < %d (DN.2a)"\n'
              'rule DF.1a width alldifflv 220 "Diffusion width < %d (DF.1a)"\n'
              'rule DF.1a#2 width alldiffmv 300 "Diffusion width < %d (DF.1a)"\n'
              'rule DF.9 area alldifflv 202500 220 "Diffusion minimum area < %a (DF.9)"\n'
              'rule DF.9#2 area alldiffmv 202500 300 "Diffusion minimum area < %a (DF.9)"\n'
              'rule DF.3a spacing alldifflv,nvar,pvar alldifflv,nvar,pvar 280 touching_ok "Diffusion spacing < %d '
              '(DF.3a)"\n'
              'rule DF.3a#2 spacing alldiffmv,mvnvar,mvpvar alldiffmv,mvnvar,mvpvar 360 touching_ok "Diffusion spacing '
              '< %d (DF.3a)"\n'
              'rule DF.3a#3 spacing *mvpdiff,mvpvar,*srammvpdiff *mvnsd 360 touching_ok "Diffusion spacing to tap < %d '
              '(DF.3a)"\n'
              'rule DF.3a#4 spacing *mvndiff,mvnvar,*srammvndiff *mvpsd 360 touching_ok "Diffusion spacing to tap < %d '
              '(DF.3a)"\n'
              'rule magic.85 spacing *mvpdiff,mvpvar,*srammvpdiff *nsd 480 touching_illegal "5/6V Diffusion spacing to '
              '3.3V tap < %d (DV.6 + DV.3)"\n'
              'rule magic.87 spacing *mvndiff,mvnvar,*srammvndiff *psd 480 touching_illegal "5/6V Diffusion spacing to '
              '3.3V tap < %d (DV.6 + DV.3)"\n'
              'rule DF.8 spacing *ndiff,*ndiode,nfet,nnfet,ncap/a allnwell 430 touching_illegal "N-Diffusion spacing '
              'to N-well < %d (DF.8)"\n'
              'rule DF.8#2 spacing *mvndiff,*mvndiode,hvnfet,mvnfet,mvncap,mvnnfet/a allnwell 600 touching_illegal '
              '"N-Diffusion spacing to N-well < %d (DF.8)"\n'
              'rule S.DF.8_MV spacing *srammvndiff,srammvnfet allnwell 450 touching_illegal "N-Diffusion spacing to '
              'N-well in 5V SRAM < %d (S.DF.8_MV)"\n'
              'rule S.DF.16_LV spacing *sramndiff,sramnfet allnwell 400 touching_illegal "N-Diffusion spacing to '
              'N-well in 3.3V SRAM < %d (S.DF.16_LV)"\n'
              'rule DF.5 spacing *psd allnwell 120 touching_illegal "P-Ohmic spacing to N-well < %d (DF.5)"\n'
              'rule DF.5#2 spacing *mvpsd allnwell 160 touching_illegal "P-Ohmic spacing to N-well < %d (DF.5)"\n'
              'rule magic.145 spacing *ndiff,*mvndiff *pdiff,*mvpdiff 320 touching_illegal "N-Diffusion to P-Diffusion '
              'spacing < %d (NP/PP.5b + NP/PP.3a/b)"\n'
              'rule magic.147 spacing *nsd,*mvnsd *psd,*mvpsd 320 touching_illegal "N-Ohmic to P-Ohmic spacing < %d '
              '(NP/PP.5b + NP/PP.3a/b)"\n'
              'rule magic.174 spacing *nndiode,*mvnndiode *psd,*mvpsd 610 touching_illegal "NAT Diffusion spacing to '
              'TAP diffusion < %d (NAT.5 + NAT.6)"\n'
              'rule PL.1 width allpoly 180 "Poly width < %d (PL.1)"\n'
              'rule DPF.1 width fillpoly 5600 "Poly fill width < %d (DPF.1)"\n'
              'rule PL.3a spacing allpoly allpoly 240 touching_ok "Poly spacing < %d (PL.3a)"\n'
              'rule DPF.5 spacing allpoly fillpoly 5000 touching_illegal "Poly fill spacing to poly < %d (DPF.5)"\n'
              'rule DPF.2b spacing fillpoly fillpoly 1100 touching_ok "Poly fill spacing < %d (DPF.2b)"\n'
              'rule DF.6 overhang *ndiff,rndiff nfet,nnfet,ncap 230 "N-Diffusion overhang of nmos < %d (DF.6)"\n'
              'rule DF.6#2 overhang *mvndiff,mvrndiff hvnfet,mvnfet,mvncap,mvnnfet 230 "N-Diffusion overhang of nmos < '
              '%d (DF.6)"\n'
              'rule DF.6#3 overhang *srammvndiff srammvnfet 230 "N-Diffusion overhang of nmos < %d (DF.6)"\n'
              'rule DF.6#4 overhang *pdiff,rpdiff pfet,pcap 230 "P-Diffusion overhang of pmos < %d (DF.6)"\n'
              'rule DF.6#5 overhang *mvpdiff,mvrpdiff hvpfet,mvpfet,mvpcap 230 "P-Diffusion overhang of pmos < %d '
              '(DF.6)"\n'
              'rule DF.6#6 overhang *srammvpdiff srammvpfet 230 "P-Diffusion overhang of pmos < %d (DF.6)"\n'
              'rule PL.4 overhang *poly allfetsnonnat allactivenonfet/a 220 "Poly overhang of transistor < %d (PL.4)"\n'
              'rule NAT.6 overhang *poly nnfet,mvnnfet 350 "Poly overhang of NAT transistor < %d (NAT.6)"\n'
              'rule PRES/LRES.2 spacing allpolysblkres allpolysblkres 400 touching_ok "Poly resistor spacing < %d '
              '(PRES/LRES.2)"\n'
              'rule PRES/LRES.4 spacing allpolysblkres allpolynonres 600 touching_ok "Poly resistor spacing to '
              'unrelated poly < %d (PRES/LRES.4)"\n'
              'rule PRES/LRES.3 spacing allpolysblkres allactive,allactiveres 600 touching_illegal "Poly resistor '
              'spacing to diffusion < %d (PRES/LRES.3)"\n'
              'rule NDRES.2 spacing allactiveres allactiveres 400 touching_ok "Diffusion resistor spacing < %d '
              '(NDRES.2)"\n'
              'rule NDRES.3 spacing allactiveres allactive 440 touching_ok "Diffusion resistor spacing to unrelated '
              'diffusion < %d (NDRES.3)"\n'
              'rule NDRES.4 spacing allactiveres allpoly 430 touching_ok "Diffusion resistor spacing to unrelated poly '
              '< %d (NDRES.4)"\n'
              'rule magic.233 width ndc,nsc,pdc,psc,ndic,pdic,pc/m1 230 "Diffusion contact width < %d (CO.1 + 2 * '
              'CO.6)"\n'
              'rule magic.235 spacing ndc,nsc,pdc,psc,ndic,pdic,pc/m1 ndc,nsc,pdc,psc,ndic,pdic,pc/m1 240 touching_ok '
              '"Diffusion contact spacing < %d (CO.2a - 2 * CO.6)"\n'
              'rule CO.6 surround ndc,nsc,pdc,psc,ndic,pdic,pc/m1 *m1 55 35 directional "Metal1 overlap of contact < '
              '%d in one direction (CO.6)"\n'
              'rule CO.4 surround ndc/a *ndiff 65 absence_illegal "N-Diffusion overlap of contact < %d (CO.4)"\n'
              'rule CO.4#2 surround nsc/a *nsd 65 absence_illegal "N-Diffusion overlap of contact < %d (CO.4)"\n'
              'rule CO.4#3 surround pdc/a *pdiff 65 absence_illegal "P-Diffusion overlap of contact < %d (CO.4)"\n'
              'rule CO.4#4 surround psc/a *psd 65 absence_illegal "P-Diffusion overlap of contact < %d (CO.4)"\n'
              'rule CO.4#5 surround ndic/a *ndiode 65 absence_illegal "N-Diffusion overlap of contact < %d (CO.4)"\n'
              'rule CO.4#6 surround pdic/a *pdiode 65 absence_illegal "P-Diffusion overlap of contact < %d (CO.4)"\n'
              'rule CO.3 surround pc/a *poly 65 absence_illegal "Poly overlap of contact < %d (CO.3)"\n'
              'rule magic.254 width mvndc,mvnsc,mvpdc,mvpsc,mvndic,mvnndic,mvpdic/m1 230 "MV Diffusion contact width < '
              '%d (CO.1 + 2 * CO.6)"\n'
              'rule magic.256 spacing mvndc,mvnsc,mvpdc,mvpsc,mvndic,mvnndic,mvpdic/m1 '
              'mvndc,mvnsc,mvpdc,mvpsc,mvndic,mvnndic,mvpdic/m1 240 touching_ok "Diffusion contact spacing < %d (CO.2a '
              '- 2 * CO.6)"\n'
              'rule CO.6#2 surround mvndc,mvnsc,mvpdc,mvpsc,mvndic,mvnndic,mvpdic/m1 *m1 55 35 directional "Metal1 '
              'overlap of contact < %d in one direction (CO.6)"\n'
              'rule CO.4#7 surround mvndc/a *mvndiff 65 absence_illegal "MV N-Diffusion overlap of contact < %d '
              '(CO.4)"\n'
              'rule CO.4#8 surround mvnsc/a *mvnsd 65 absence_illegal "MV N-Diffusion overlap of contact < %d (CO.4)"\n'
              'rule CO.4#9 surround mvpdc/a *mvpdiff 65 absence_illegal "MV P-Diffusion overlap of contact < %d '
              '(CO.4)"\n'
              'rule CO.4#10 surround mvpsc/a *mvpsd 65 absence_illegal "MV P-Diffusion overlap of contact < %d '
              '(CO.4)"\n'
              'rule CO.4#11 surround mvndic/a *mvndiode 65 absence_illegal "MV N-Diffusion overlap of contact < %d '
              '(CO.4)"\n'
              'rule CO.4#12 surround mvnndic/a *mvnndiode 65 absence_illegal "MV NAT N-Diffusion overlap of contact < '
              '%d (CO.4)"\n'
              'rule CO.4#13 surround mvpdic/a *mvpdiode 65 absence_illegal "MV P-Diffusion overlap of contact < %d '
              '(CO.4)"\n'
              'rule S.CO.4_MV surround srammvndc *srammvndiff 35 absence_illegal "MV N-Diffusion overlap of contact in '
              '5V SRAM < %d (S.CO.4_MV)"\n'
              'rule S.CO.4_MV#2 surround srammvpdc/a *srammvpdiff 35 absence_illegal "MV P-Diffusion overlap of '
              'contact in 5V SRAM < %d (S.CO.4_MV)"\n'
              'rule S.CO.3_LV surround sramndc *sramndiff 35 absence_illegal "MV N-Diffusion overlap of contact in '
              '3.3V SRAM < %d (S.CO.3_LV)"\n'
              'rule S.CO.3_LV#2 surround srampdc/a *srampdiff 35 absence_illegal "MV P-Diffusion overlap of contact in '
              '3.3V SRAM < %d (S.CO.3_LV)"\n'
              'rule magic.285 spacing allpdiffcont allndiffcont 240 touching_illegal "Diffusion contact spacing < %d '
              '(CO.2a - 2 * CO.6)"\n'
              'rule magic.287 spacing allndiffcont allndiffcont 240 touching_ok "Diffusion contact spacing < %d (CO.2a '
              '- 2 * CO.6)"\n'
              'rule magic.289 spacing allpdiffcont allpdiffcont 240 touching_ok "Diffusion contact spacing < %d (CO.2a '
              '- 2 * CO.6)"\n'
              'rule magic.291 spacing pc pc 240 touching_ok "Poly contact spacing < %d (CO.2a - 2 * CO.6)"\n'
              'rule magic.292 spacing pc alldiff 165 touching_illegal "Poly contact spacing to diffusion < %d (CO.8 - '
              'CO.6)"\n'
              'rule magic.294 spacing allpdiffcont,allndiffcont allpoly 145 touching_illegal "Diffusion contact '
              'spacing to poly < %d (CO.7 - CO.6)"\n'
              'rule M1.1 width *m1,rm1 230 "Metal1 width < %d (M1.1)"\n'
              'rule M1.2a spacing allm1,obsm1 allm1,obsm1 230 touching_ok "Metal1 spacing < %d (M1.2a)"\n'
              'rule M1.3 area allm1,obsm1 144400 230 "Metal1 minimum area < %a (M1.3)"\n'
              'rule V1.1 width v1/m1 260 "Via1 width < %d (V1.1)"\n'
              'rule V1.2a spacing v1 v1 260 touching_ok "Via1 spacing < %d (V1.2a)"\n'
              'rule V1.3 surround v1/m1 *m1 60 40 directional "Metal1 overlap of Via1 < %d in one direction (V1.3)"\n'
              'rule V1.4 surround v1/m2 *m2 10 absence_illegal "Metal2 overlap of Via1 < %d (V1.4)"\n'
              'rule V1.4i surround v1/m2 *m2 60 40 directional "Metal2 overlap of Via1 < %d in one direction (V1.4i)"\n'
              'rule M2.1 width *m2,rm2 280 "Metal2 width < %d (M2.1)"\n'
              'rule M2.2a spacing allm2,obsm2 allm2,obsm2 280 touching_ok "Metal2 spacing < %d (M2.2a)"\n'
              'rule M2.3 area allm2,obsm2 144400 280 "Metal2 minimum area < %a (M2.3)"\n'
              'rule magic.356 width v2/m2 280 "Via2 width < %d (V2.1 + 2 * V2.3)"\n'
              'rule magic.357 spacing v2 v2 240 touching_ok "Via2 spacing < %d (V2.2a - 2 * V2.3)"\n'
              'rule magic.358 surround v2/m2 *m2 50 30 directional "Metal2 overlap of Via2 < %d in one direction '
              '(V2.3i - V2.3)"\n'
              'rule magic.367 surround v2/m3 *m3 50 30 directional "Metal3 overlap of Via2 < %d in one direction '
              '(V2.4i - V2.4)"\n'
              'rule M3.1 width *m3,rm3 280 "Metal3 width < %d (M3.1)"\n'
              'rule M3.2a spacing allm3,obsm3 allm3,obsm3 280 touching_ok "Metal3 spacing < %d (M3.2a)"\n'
              'rule M3.3 area allm3,obsm3 144400 280 "Metal3 minimum area < %a (M3.3)"\n'
              'rule magic.388 width v3/m3 280 "Via3 width < %d (V3.1 + 2 * V3.4)"\n'
              'rule magic.389 spacing v3 v3 240 touching_ok "Via3 spacing < %d (V3.2a - 2 * V3.4)"\n'
              'rule magic.390 surround v3/m3 *m3 50 30 directional "Metal3 overlap of Via3 < %d in one direction '
              '(V3.3i - V3.3)"\n'
              'rule magic.399 surround v3/m4 *m4 50 30 directional "Metal4 overlap of Via3 < %d in one direction '
              '(V3.4i - V3.4)"\n'
              'rule M4.1 width *m4,rm4 280 "Metal4 width < %d (M4.1)"\n'
              'rule M4.2a spacing allm4,obsm4 allm4,obsm4 280 touching_ok "Metal4 spacing < %d (M4.2a)"\n'
              'rule M4.3 area allm4,obsm4 144000 280 "Metal4 minimum area < %a (M4.3)"\n'
              'rule magic.420 width v4/m4 280 "Via4 width < %d (V4.1 + 2 * V4.4)"\n'
              'rule magic.421 spacing v4 v4 240 touching_ok "Via4 spacing < %d (V4.2a - 2 * V4.4)"\n'
              'rule magic.429 surround v4/m4 *m4 50 30 directional "Metal4 overlap of Via4 < %d in one direction '
              '(V4.3i - V4.3)"\n'
              'rule magic.431 surround v4/m5 *m5 50 30 directional "Metal5 overlap of Via4 < %d in one direction '
              '(V4.4i - V4.4)"\n'
              'rule MT.1 width *m5,rm5 440 "Metal5 width < %d (MT.1)"\n'
              'rule MT.2a spacing allm5,obsm5 allm5,obsm5 460 touching_ok "Metal5 spacing < %d (MT.2a)"\n'
              'rule MT.4 area allm5,obsm5 526500 440 "Metal5 minimum area < %a (MT.4)"\n'
              'rule DF.2c width mvnnfet 400 "MV nn Transistor width < %d (DF.2c)"\n'
              'rule PRES.1 width rpp 800 "ppolyres minimum width < %d (PRES.1)"\n'
              'rule LRES.1 width rnp 800 "npolyres minimum width < %d (LRES.1)"\n'
              'rule PRES.2 spacing rpp rpp 400 touching_ok "ppolyres minimum spacing < %d (PRES.2)"\n'
              'rule LRES.2 spacing rnp rnp 400 touching_ok "npolyres minimum spacing < %d (LRES.2)"\n'
              'rule magic.500 spacing rpp pc 215 touching_illegal "rpp spacing to Cont < %d (PRES.7 - CO.6)"\n'
              'rule magic.501 spacing rnp pc 215 touching_illegal "rnp spacing to Cont < %d (LRES.7 - CO.6)"\n'
              'rule HRES.3 width hires,mvhires 1000 "hires poly minimum width < %d (HRES.3)"\n'
              'rule HRES.2 spacing hires,mvhires hires,mvhires 400 touching_ok "hires poly minimum spacing < %d '
              '(HRES.2)"\n'
              'rule DF.1b width rdn 300 "N-diffusion resistor width < %d (DF.1b)"\n'
              'rule DF.1b#2 width rdp 300 "P-diffusion resistor width < %d (DF.1b)"\n'
              'rule FIXME overhang *nsd nvar 320 "N-Ohmic overhang of Varactor < %d (FIXME)"\n'
              'rule FIXME#2 overhang *mvnsd mvnvar 320 "N-Ohmic overhang of Varactor < %d (FIXME)"\n'
              'rule DF.1c width nvar,mvnvar 1000 "Varactor length and width < %d (DF.1c)"\n'
              'rule FIXME#3 overhang *psd pvar 320 "P-Ohmic overhang of Varactor < %d (FIXME)"\n'
              'rule FIXME#4 overhang *mvpsd mvpvar 320 "P-Ohmic overhang of Varactor < %d (FIXME)"\n'
              'rule DF.1c#2 width pvar,mvpvar 1000 "Varactor length and width < %d (DF.1c)"\n'
              'rule MIMTM.8a width *mimcap 5000 "MiM cap top plate width < %d (MIMTM.8a)"\n'
              'rule MIMTM.6 spacing *mimcap *mimcap 600 touching_ok "MiM cap top plate spacing < %d (MIMTM.6)"\n'
              'rule MIMTM.4-VT.4 surround mimcc mimcap 390 absence_illegal "MiM cap must surround MiM cap contact by '
              '%d (MIMTM.4-VT.4)"\n'
              'rule MIM1M.X spacing pad *mimcap 50 touching_illegal "MiM cap cannot overlap pad (MIM1M.X)"\n'
              'rule magic.560 spacing mimcc mimcc 480 touching_ok "MiM cap contact spacing < %d (MIMTM.9 - 2 * VT.3)"\n'
              'rule MIMTM.10 spacing via3 *mimcap 50 touching_illegal "MiM cap cannot overlap via3 (MIMTM.10)"\n'
              'rule MIMTM.1 spacing *mimcap *m4,rm4 1200 touching_ok "MiM cap to Metal4 spacing < %d (MIMTM.1)"\n'
              'rule MIMTM.5 spacing *mimcap via4/m5 390 touching_illegal "MiM cap spacing to via4 < %d (MIMTM.5)"\n'
              'rule MIMTM.3 surround *mimcap m4 600 absence_illegal "Bottom plate overlap of MiM cap < %d (MIMTM.3)"\n'
              'rule VT.1+VT.3 width mimcapc/m5 280 "MiM Contact width < %d (VT.1+VT.3)"\n',
 'source': '/opt/pdks/gf180mcuD/libs.tech/magic/gf180mcuD-drc.tech',
 'source_sha256': '5ea9e4d696a322a98622a0258bbbfb74e4b707a75c9f544df61375a3dab40a78'}


def magic_deck() -> Deck:
    """Return all currently translated active Magic rules."""
    return parse_deck(_MAGIC_TRANSLATION["deck_text"], "gf180mcuD.magic.translated")


def unsupported_rules() -> list[tuple[int, str]]:
    return [(u["line"], u["reason"]) for u in _MAGIC_TRANSLATION["unsupported"]]


def source_report() -> dict[str, object]:
    """Installed-source provenance and exact translation accounting."""
    return {k: v for k, v in _MAGIC_TRANSLATION.items() if k != "deck_text"}

GF180MCU_DECK = deck()

__all__ = ["deck", "magic_deck", "unsupported_rules", "source_report", "raw_selector_identities", "selector_binding_report", "GF180MCU_DECK", "GF180MCU_COMPAT_DECK", "GF180MCU_ALIASES"]


# Raw CIF identities that are exactly equivalent to these deck selectors.
# Do not add derived selectors here: contact flavours, FETs, resistors and
# implant-dependent diffusion require CIF Boolean/geometry evaluation.
RAW_SELECTOR_IDENTITIES: dict[str, str] = {
    "nwell": "nwell", "dnwell": "dnwell", "poly": "poly",
    "allpoly": "poly", "fillpoly": "poly",
    "m1": "m1", "allm1": "m1", "m2": "m2", "allm2": "m2",
    "m3": "m3", "allm3": "m3", "m4": "m4", "allm4": "m4",
    "m5": "m5", "allm5": "m5",
    "v1": "via1", "m2c": "via1", "v2": "via2", "m3c": "via2",
    "v3": "via3", "via3": "via3", "v4": "via4", "via4": "via4",
    "ndc": "contact", "nsc": "contact", "pdc": "contact",
    "psc": "contact", "pc": "contact", "ndic": "contact", "pdic": "contact",
    "mvndc": "contact", "mvnsc": "contact", "mvpdc": "contact",
    "mvpsc": "contact", "mvndic": "contact", "mvnndic": "contact",
    "mvpdic": "contact", "sramndc": "contact", "srammvndc": "contact",
    "srammvpdc": "contact", "srampdc": "contact",
}


def raw_selector_identities() -> dict[str, str]:
    """Return conservative raw-layer bindings, not invented alias geometry."""
    return dict(RAW_SELECTOR_IDENTITIES)


def selector_binding_report() -> dict[str, object]:
    """Classify translated selectors for fail-closed adapter integration.

    ``raw`` entries are source-proven exact CIF identities. ``derived`` is a
    non-exhaustive warning list and is never used to authorize a binding.
    Callers must still reject comma selectors and wildcard expansion they do
    not implement; this report does not claim full CIF-plane semantics.
    """
    selectors = {s for rule in magic_deck().rules for s in rule.layers}
    raw = {s: RAW_SELECTOR_IDENTITIES[s] for s in selectors if s in RAW_SELECTOR_IDENTITIES}
    # Plane/comma selector expansion is performed only when every member is
    # raw and identical; this is a proof of equality, not CIF interpretation.
    for s in selectors - set(raw):
        terms = tuple(dict.fromkeys(s.lstrip("*").split(",")))
        if terms and all(t in RAW_SELECTOR_IDENTITIES for t in terms):
            targets = {RAW_SELECTOR_IDENTITIES[t] for t in terms}
            if len(targets) == 1:
                raw[s] = next(iter(targets))
    derived = sorted(s for s in selectors if s not in raw and (
        "fet" in s or "diff" in s or s in {"comp_mv", "rnw", "rnp", "rpp"}))
    return {"raw": raw, "derived": derived,
            "unresolved": sorted(selectors - set(raw))}
