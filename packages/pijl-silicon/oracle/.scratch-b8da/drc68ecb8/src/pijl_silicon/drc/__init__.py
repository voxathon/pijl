"""PDK rule decks and pure-Python DRC entry points."""
from .engine import (
    Deck, Rule, check, check_layers, parse_deck, dump_deck,
    rectangles_from_polygons, parse_rects,
)
from .gf180mcu import GF180MCU_DECK, deck as gf180mcu_deck
from .sky130 import deck as sky130_deck, source_report as sky130_source_report
from .ihp_sg13g2 import deck as ihp_sg13g2_deck, source_report as ihp_sg13g2_source_report
from .public import ResolvedLayers, resolve as resolve_layers, report as selector_report
from .magic import Translation, UnsupportedMagicRule, translate_magic_drc, translated_text

__all__ = [
    "Deck", "Rule", "check", "check_layers", "parse_deck", "dump_deck",
    "rectangles_from_polygons", "parse_rects", "GF180MCU_DECK", "gf180mcu_deck",
    "sky130_deck", "ihp_sg13g2_deck", "sky130_source_report", "ihp_sg13g2_source_report",
    "ResolvedLayers", "resolve_layers", "selector_report",
    "Translation", "UnsupportedMagicRule", "translate_magic_drc", "translated_text",
]
