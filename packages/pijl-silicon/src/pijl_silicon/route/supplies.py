"""Lossless explicit routing nets for real hierarchical LEF supply ports."""
from __future__ import annotations

from importlib import import_module

from . import RouteError

def_io = import_module("pijl_silicon.io.def")


def _statement(text):
    document = def_io.parse(text)
    return document.sections[0].statements[0]


def explicit_supply_nets(document, macros, routing_layers):
    """Append routed-net declarations from source LEF POWER/GROUND ports.

    The logical DEF may omit implicit standard-cell supplies.  Physical
    connectivity cannot: every routing-layer supply terminal is therefore
    made explicit.  Well/substrate ports are intentionally not routing nets.
    Existing net/pin declarations and their terminal memberships are retained.
    A missing external supply pin is represented by a real DIEAREA edge port.
    """
    from .geometry import macro_geometry
    die = document.die_area
    if die is None:
        raise RouteError("explicit supplies require DIEAREA")
    by_pin = {pin.name: pin for pin in document.pins}
    nets = {net.name: net for net in document.nets}
    owned = {terminal for net in document.nets for terminal in net.connections}
    candidates = {}
    layer_indices = {layer.name: layer.index for layer in routing_layers}
    layer_indices.update({layer.index: layer.index for layer in routing_layers})
    geometry = macro_geometry(document, macros, layer_indices)
    for component in document.components:
        macro = macros.get(component.macro)
        if macro is None:
            raise RouteError(f"component {component.name} references absent LEF macro {component.macro}")
        for pin in macro.pins:
            if pin.use not in {"POWER", "GROUND"}:
                continue
            layers = [layer.name for port in pin.ports for layer in port.layers]
            routing = [layer for layer in layers if layer.lower().startswith(("metal", "met"))]
            if not routing:
                continue
            terminal = (component.name, pin.name)
            candidates.setdefault(pin.name, {"use": pin.use, "layer": routing[0],
                                             "terminals": []})["terminals"].append(terminal)
    additions = []
    for name in sorted(candidates):
        info = candidates[name]
        net = nets.get(name)
        if net is None:
            net = def_io.DEFNet(_statement(
                f"NETS 1 ;\n- {name} ( PIN {name} ) + USE {info['use']} ;\nEND NETS\n"))
            nets[name] = net
            additions.append(("net", net.statement))
        missing = [terminal for terminal in info["terminals"] if terminal not in owned]
        if missing:
            words = def_io.DEFDocument._words(net.statement)
            route_at = next((i for i, word in enumerate(words)
                             if word in {"ROUTED", "FIXED", "COVER", "SHIELD"}),
                            len(words))
            cut = next((i for i, token in enumerate(net.statement.tokens)
                        if token.text == ";" and i), len(net.statement.tokens))
            if route_at < len(words):
                route_word = words[route_at]
                cut = next(i for i, token in enumerate(net.statement.tokens)
                           if token.text == route_word)
                while cut and net.statement.tokens[cut - 1].text == "+":
                    cut -= 1
            items = [token for token in net.statement.tokens[:cut] if token.text != ";"]
            for instance, pin in missing:
                items.extend(def_io.Token(text) for text in ("(", instance, pin, ")"))
            items.append(def_io.Token(";"))
            net.statement.items = items
            owned.update(missing)
        pin = by_pin.get(name)
        if pin is None:
            width = next(layer.width for layer in routing_layers
                         if layer.name == info["layer"])
            x0, _die_y0, _x1, die_y1 = die
            rail_boxes = [box for terminal in info["terminals"]
                          for layer, box in geometry.pins[terminal]
                          if next(model.name for model in routing_layers if model.index == layer) == info["layer"]]
            # Use the widest source rail as the natural external access row.
            rail = max(rail_boxes, key=lambda b: ((b[2]-b[0])*(b[3]-b[1]), b))
            y0 = (rail[1] + rail[3]) // 2
            if not _die_y0 <= y0 <= die_y1:
                raise RouteError(f"supply {name} access lies outside DIEAREA")
            pin = def_io.DEFPin(_statement(
                f"PINS 1 ;\n- {name} + NET {name} + DIRECTION INOUT "
                f"+ USE {info['use']} + LAYER {info['layer']} WIDTH {width} "
                f"+ PLACED ( {x0} {y0} ) N ;\nEND PINS\n"))
            by_pin[name] = pin
            additions.append(("pin", pin.statement))
    for kind, statement in additions:
        section = document.section("PINS" if kind == "pin" else "NETS")
        if section is None:
            section = def_io.DEFSection("PINS" if kind == "pin" else "NETS", 0)
            # Keep the conventional DEF order even for sparse hand-written DEF.
            before = "NETS" if kind == "pin" else None
            index = next((i for i, item in enumerate(document.sections)
                          if before is not None and item.name == before), len(document.sections))
            document.sections.insert(index, section)
        section.statements.append(statement)
        section.count = (section.count or 0) + 1
    return document


def reject_supply_shorts(document, macros, layers):
    """Fail closed on physical overlap between distinct supply net classes."""
    from .geometry import macro_geometry
    geometry = macro_geometry(document, macros, {layer.name: layer.index for layer in layers})
    nets = {terminal: net.name for net in document.nets for terminal in net.connections}
    rails = []
    for (instance, pin), rectangles in geometry.pins.items():
        macro = macros[next(c.macro for c in document.components if c.name == instance)]
        model = next(p for p in macro.pins if p.name == pin)
        if model.use not in {"POWER", "GROUND"}:
            continue
        net = nets.get((instance, pin))
        if net is None:
            raise RouteError(f"supply terminal {instance}/{pin} has no explicit net")
        for layer, box in rectangles:
            layer_name = next(model.name for model in layers if model.index == layer)
            rails.append((net, instance, pin, layer_name, box))
    for i, (net, instance, pin, layer, box) in enumerate(rails):
        for other_net, other_instance, other_pin, other_layer, other in rails[i + 1:]:
            if net == other_net or layer != other_layer:
                continue
            overlap = (max(box[0], other[0]), max(box[1], other[1]),
                       min(box[2], other[2]), min(box[3], other[3]))
            if overlap[0] < overlap[2] and overlap[1] < overlap[3]:
                raise RouteError(
                    f"physical supply short {net} ({instance}/{pin}) / "
                    f"{other_net} ({other_instance}/{other_pin}) on layer {layer}: {overlap}")
