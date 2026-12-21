"""Bounded instrumentation of the exact RV32E rejection subphases.

No product monkeypatch: this evidence script reproduces reject_supply_shorts's
straight-line rail extraction with flush/timing points, then calls the helper.
It does not route or change the exact placed DEF.
"""
from __future__ import annotations
import hashlib
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
PLACED = ROOT / "evidence/route/rv32e_v3_gf180_seed23_run197e/placed.def"
EXPECTED = "320d39e995f646bb7f9e71f4ec6b5567caabd876db7a5509e0bfc7caecec6bad"
assert hashlib.sha256(PLACED.read_bytes()).hexdigest() == EXPECTED
sys.path.insert(0, str(ROOT / "src"))

from importlib import import_module
from pijl_silicon import pdk
import pijl_silicon.route as routing
from pijl_silicon.route.geometry import macro_geometry
from pijl_silicon.route.supplies import explicit_supply_nets, _reject_supply_short_pairs

def_io = import_module("pijl_silicon.io.def")
started = time.monotonic()
def emit(phase, **values):
    print(json.dumps({"phase": phase, "elapsed_s": time.monotonic()-started, **values}, sort_keys=True), flush=True)

document = def_io.read(PLACED)
process = pdk.load("gf180mcu")
layers = routing._layer_models(process)
macros = routing._macro_geometry(process)
document = explicit_supply_nets(document, macros, layers)
emit("explicit-supplies", components=len(document.components), nets=len(document.nets))
tick = time.monotonic()
geometry = macro_geometry(document, macros, {layer.name: layer.index for layer in layers})
emit("macro-geometry", seconds=time.monotonic()-tick, pin_keys=len(geometry.pins),
     rectangles=sum(len(rects) for rects in geometry.pins.values()))
nets = {terminal: net.name for net in document.nets for terminal in net.connections}
components = {component.name: component for component in document.components}
macro_pins = {(name, pin.name): pin for name, macro in macros.items() for pin in macro.pins}
rails = []
tick = time.monotonic()
for index, ((instance, pin), rectangles) in enumerate(geometry.pins.items()):
    macro_name = components[instance].macro
    model = macro_pins[(macro_name, pin)]
    if model.use not in {"POWER", "GROUND"}:
        continue
    net = nets.get((instance, pin))
    if net is None:
        raise routing.RouteError(f"supply terminal {instance}/{pin} has no explicit net")
    for layer, box in rectangles:
        layer_name = next(model.name for model in layers if model.index == layer)
        rails.append((net, instance, pin, layer_name, box))
emit("rail-extraction", seconds=time.monotonic()-tick, rails=len(rails),
     layer_counts={layer.name: sum(rail[3] == layer.name for rail in rails) for layer in layers},
     nets={net: sum(rail[0] == net for rail in rails) for net in sorted(set(r[0] for r in rails))})
emit("sweep-start")
tick = time.monotonic()
_reject_supply_short_pairs(rails)
emit("sweep-return", seconds=time.monotonic()-tick)
