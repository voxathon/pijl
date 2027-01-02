"""Lossless explicit routing nets for real hierarchical LEF supply ports."""
from __future__ import annotations

from array import array
from importlib import import_module

from . import RouteError

def_io = import_module("pijl_silicon.io.def")


def _statement(text):
    document = def_io.parse(text)
    return document.sections[0].statements[0]


def _signal_pin_points(by_pin, routing_layers, unit):
    """(x, y) of every placed top-level pin."""
    from . import _top_pin_geometry
    points = []
    for pin in by_pin.values():
        try:
            point, _rect = _top_pin_geometry(pin, routing_layers, unit)
        except RouteError:
            continue
        points.append((point.x, point.y))
    return points


def _supply_pin_spot(rail_boxes, die, taken, keep):
    """Edge point for a synthetic supply pin: the widest rail row's centre on
    the left edge, else the next rows, else the right edge, avoiding any
    existing pin within ``keep`` on that edge.  Falls back to the first."""
    x_left, _y0, x_right, _y1 = die
    ranked = sorted(rail_boxes, key=lambda b: ((b[2] - b[0]) * (b[3] - b[1]), b), reverse=True)
    rows = list(dict.fromkeys((b[1] + b[3]) // 2 for b in ranked))
    for edge in (x_left, x_right):
        for y in rows:
            if not any(x == edge and abs(py - y) < keep for x, py in taken):
                return edge, y
    return x_left, rows[0]


def explicit_supply_nets(document, macros, routing_layers, *, cache=None):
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
    # Large DEF views are deliberately lossless and reconstruct their semantic
    # objects on access.  Reuse one snapshot through the two initialization
    # phases instead of rebuilding every net for every supply component.
    if cache is not None and "by_pin" not in cache:
        nets = document.nets
        cache.update(by_pin={pin.name: pin for pin in document.pins},
                     nets={net.name: net for net in nets},
                     owned={terminal for net in nets for terminal in net.connections})
    if cache is not None:
        by_pin = cache["by_pin"]
        nets = cache["nets"]
        owned = cache["owned"]
    else:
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
            # Use the widest source rail as the natural external access row,
            # on the left edge, unless a signal port already sits there: the
            # two pins would overlap and seal the port.  Then the next widest
            # rail row, then the right edge.
            x0, y0 = _supply_pin_spot(rail_boxes, die, _signal_pin_points(
                by_pin, routing_layers, document.units_per_micron),
                2 * max(round(layer.pitch * document.units_per_micron)
                        for layer in routing_layers))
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


def reject_supply_shorts(document, macros, layers, *, cache=None):
    """Fail closed on physical overlap between distinct supply net classes."""
    from .geometry import macro_geometry
    geometry = macro_geometry(document, macros, {layer.name: layer.index for layer in layers})
    # Read each DEF net view's name once: the view re-parses it per access,
    # which made large supply nets quadratic here.
    views = cache["nets"].values() if cache is not None else document.nets
    nets = {terminal: name for net in views for name in (net.name,)
            for terminal in net.connections}
    components = {component.name: component for component in document.components}
    macro_pins = {(name, pin.name): pin for name, macro in macros.items()
                  for pin in macro.pins}
    rails = []
    layer_names = {layer.index: layer.name for layer in layers}
    for (instance, pin), rectangles in geometry.pins.items():
        macro_name = components[instance].macro
        model = macro_pins[(macro_name, pin)]
        if model.use not in {"POWER", "GROUND"}:
            continue
        net = nets.get((instance, pin))
        if net is None:
            raise RouteError(f"supply terminal {instance}/{pin} has no explicit net")
        for layer_index, box in rectangles:
            rails.append((net, instance, pin, layer_names[layer_index], box))
    _reject_supply_short_pairs(rails)


def _rectangle_tree(items):
    """Return a deterministic packed index over ``(original_index, rail)``."""
    # Normalize once: all subsequent positions are local and dense.  The leaf
    # values alone carry original rail identities back to the caller.
    items = list(items)
    indices = array("q", range(len(items)))
    bounds = [array("q") for _ in range(4)]
    ranges = [array("q") for _ in range(2)]

    def build(begin, end):
        number = len(ranges[0])
        boxes = [items[index][1][4] for index in indices[begin:end]]
        for values, value in zip(bounds, (min(box[0] for box in boxes),
                                         min(box[1] for box in boxes),
                                         max(box[2] for box in boxes),
                                         max(box[3] for box in boxes))):
            values.append(value)
        ranges[0].append(begin)
        ranges[1].append(end)
        if end - begin <= 8:
            return
        xs = [box[0] + box[2] for box in boxes]
        ys = [box[1] + box[3] for box in boxes]
        axis = 1 if max(ys) - min(ys) > max(xs) - min(xs) else 0
        middle = (begin + end) // 2
        indices[begin:end] = array("q", sorted(
            indices[begin:end],
            key=lambda i: (items[i][1][4][axis] + items[i][1][4][axis + 2], i)))
        build(begin, middle)
        build(middle, end)

    if items:
        build(0, len(items))
    originals = array("q", (index for index, _rail in items))
    return array("q", (originals[i] for i in indices)), bounds, ranges


def _reject_supply_short_pairs(rails):
    """Reject the original first pair using an exact spatial index.

    The net/layer partition and final original-index ordering are unchanged.
    A packed rectangle tree replaces the exhaustive active-list enumeration;
    every candidate still passes the same strict positive-area predicate.
    """
    groups = {}
    for index, rail in enumerate(rails):
        groups.setdefault((rail[0], rail[3]), []).append((index, rail))
    best = None
    names = sorted(groups)
    for group_index, name in enumerate(names):
        left = groups[name]
        right = [item for other in names[group_index + 1:]
                 if other[1] == name[1] for item in groups[other]]
        if not right:
            continue
        indices, bounds, ranges = _rectangle_tree(right)
        x_bounds, y_bounds = bounds[0], bounds[1]
        x_end_bounds, y_end_bounds = bounds[2], bounds[3]
        begins, ends = ranges
        for left_index, rail in left:
            x0, y0, x1, y1 = rail[4]
            stack = [0]
            while stack:
                current = stack.pop()
                if (x_bounds[current] >= x1 or x_end_bounds[current] <= x0 or
                        y_bounds[current] >= y1 or y_end_bounds[current] <= y0):
                    continue
                begin, end = begins[current], ends[current]
                if end - begin <= 8:
                    for position in range(begin, end):
                        other_index = indices[position]
                        other = rails[other_index][4]
                        overlap = (max(x0, other[0]), max(y0, other[1]),
                                   min(x1, other[2]), min(y1, other[3]))
                        if overlap[0] < overlap[2] and overlap[1] < overlap[3]:
                            pair = tuple(sorted((left_index, other_index)))
                            if best is None or pair < best:
                                best = pair
                else:
                    # Appending children in address order is deterministic;
                    # final selection never depends on traversal order.
                    stack.extend((current + 1, current + 2))
    if best is not None:
        left_index, other_index = best
        net, instance, pin, layer, box = rails[left_index]
        other_net, other_instance, other_pin, other_layer, other = rails[other_index]
        overlap = (max(box[0], other[0]), max(box[1], other[1]),
                   min(box[2], other[2]), min(box[3], other[3]))
        raise RouteError(
            f"physical supply short {net} ({instance}/{pin}) / "
            f"{other_net} ({other_instance}/{other_pin}) on layer {layer}: {overlap}")
