"""JSON command-line adapter for the silicon engine."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

from .cellgen import dumps as dump_parts, generate
from .pdk import available, load
from .score import DEFAULT_MANIFEST, score_file, score_grid


def _emit(text: str, output: Path | None = None) -> None:
    if output is None:
        print(text, end="" if text.endswith("\n") else "\n")
    else:
        # CLI output paths are user-facing products, not pre-created temp files.
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(text if text.endswith("\n") else text + "\n",
                          encoding="utf-8", newline="\n")


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="pijl silicon")
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("drc", "place", "route", "extract", "render", "score"):
        command = sub.add_parser(name)
        command.add_argument("design", help=(
            "placed DEF, or cell-netlist JSON to place first" if name == "route"
            else "input design file"))
        command.add_argument("--pdk", required=True, choices=available())
        command.add_argument("--seed", type=int, default=0)
        if name == "place":
            command.add_argument("--json", dest="json_output", type=Path,
                                 help="write placement report here (otherwise stdout)")
            command.add_argument("--def", dest="def_output", type=Path,
                                 help="write placed DEF here")
            command.add_argument("--gds", dest="gds_output", type=Path,
                                 help="write placed GDS here")
        if name == "route":
            command.add_argument("--json", dest="json_output", type=Path,
                                 help="write route report here (otherwise stdout)")
            command.add_argument("--def", dest="def_output", type=Path,
                                 help="write routed DEF here")
            command.add_argument("--gds", dest="gds_output", type=Path,
                                 help="write routed GDS here")
        if name == "extract":
            command.add_argument("--json", dest="json_output", type=Path,
                                 help="write extraction report here (otherwise stdout)")
            command.add_argument("--spice", type=Path,
                                 help="write extracted SPICE here")
            command.add_argument("--top", help="GDS structure (defaults to the unique root)")
        if name == "drc":
            command.add_argument("--json", action="store_true",
                                 help="emit JSON (the default; retained for compatibility)")
            command.add_argument("--top", help="GDS structure (defaults to the unique root)")
            command.add_argument("--output", type=Path,
                                 help="write JSON here instead of stdout")
        if name == "render":
            command.add_argument("--svg", required=True, type=Path)
            command.add_argument("--top", help="GDS structure (defaults to the unique/last root)")

    sta = sub.add_parser("sta", help="static timing analysis against pinned Liberty")
    sta.add_argument("design", type=Path, help="cell-netlist JSON file")
    sta.add_argument("--pdk", required=True, choices=available())
    sta.add_argument("--parasitics", type=Path, help="JSON extraction parasitics")
    sta.add_argument("--clock-period-s", type=float, help="clock period in seconds")
    sta.add_argument("--input-slew-s", type=float, default=0.0)
    sta.add_argument("--output-load-f", type=float, default=0.0)
    sta.add_argument("--clock-slew-s", type=float)
    sta.add_argument("--output", type=Path, help="write JSON here instead of stdout")

    sim = sub.add_parser("sim", help="simulate a SPICE subcircuit as switch-level logic")
    sim.add_argument("design", type=Path, help="SPICE netlist file")
    sim.add_argument("--pdk", required=True, choices=available())
    sim.add_argument("--cell", help="subcircuit name (defaults to the first)")
    sim.add_argument("--inputs", type=Path, help="JSON object of input values, or {inputs, supplies}")
    sim.add_argument("--events", type=Path, help="JSON array of input objects for sequential events")
    sim.add_argument("--reset", action="store_true", help="reset stored charge between events")
    sim.add_argument("--json", dest="json_output", type=Path,
                     help="write simulation report here (otherwise stdout)")

    grid = sub.add_parser(
        "score-grid", help="emit the checked-in design-manifest x PDK null grid",
    )
    grid.add_argument("manifest", nargs="?", type=Path, default=DEFAULT_MANIFEST)
    grid.add_argument("--seed", type=int, default=0)
    grid.add_argument("--output", type=Path, help="write JSON here instead of stdout")

    cells = sub.add_parser(
        "cells", aliases=["cellgen"],
        help="generate deterministic standard-cell family parts as JSON",
    )
    cells.add_argument("--pdk", required=True, choices=available())
    cells.add_argument("--output", type=Path, help="write JSON here instead of stdout")
    return parser


def _route_input(source, pdk, seed):
    """Return placed DEF, composing the established placer for netlist JSON."""
    if Path(source).suffix.lower() != ".json":
        return source
    data = json.loads(Path(source).read_text(encoding="utf-8"))
    if not isinstance(data, dict) or data.get("format") != "pijl-silicon-cell-netlist":
        raise ValueError("route JSON input must have format 'pijl-silicon-cell-netlist'")
    declared_pdk = data.get("pdk")
    if declared_pdk is not None and declared_pdk != pdk.name:
        raise ValueError(f"design PDK {declared_pdk!r} does not match requested PDK {pdk.name!r}")
    from .place import place
    return place(pdk, data, seed=seed).def_document()


def render_path(source, destination, structure=None, *, pdk) -> None:
    """Render GDS directly or compose placed DEF macros from the pinned PDK."""
    from fractions import Fraction
    from importlib import import_module
    def_io = import_module(".io.def", __package__)
    from .io import gds
    from . import render
    suffix = Path(source).suffix.lower()
    if suffix == ".gds":
        render.render_gds(source, destination, structure)
        return
    if suffix != ".def":
        raise ValueError("render input must be .gds or .def")
    document = def_io.read(source)
    library = gds.read(pdk.cell_gds_path)
    scale = Fraction(1, document.units_per_micron or 0) / Fraction(str(library.units[0]))
    orientations = {"N": (False, 0), "W": (False, 90), "S": (False, 180),
                    "E": (False, 270), "FN": (True, 180), "FW": (True, 90),
                    "FS": (True, 0), "FE": (True, 270)}
    references = []
    for component in document.components:
        placement = component.placement
        if placement is None or placement.status == "UNPLACED":
            continue
        library.structure(component.macro)
        reflected, angle = orientations[placement.orientation or "N"]
        xy = []
        for value in (placement.x, placement.y):
            converted = value * scale
            if converted.denominator != 1:
                raise ValueError(f"DEF placement {component.name} is not on the GDS integer DBU grid")
            xy.append(int(converted))
        records = [gds.GDSRecord(gds.SREF, 0),
                   gds.GDSRecord(gds.SNAME, 6, component.macro.encode("ascii") + b"\0")]
        if reflected:
            records.append(gds.GDSRecord(gds.STRANS, 1, b"\x80\x00"))
        if angle:
            records.append(gds.GDSRecord(gds.ANGLE, 5, gds.encode_real8(float(angle))))
        records.extend((gds.GDSRecord(gds.XY, 3, b"".join(int(v).to_bytes(4, "big", signed=True) for v in (*xy, 0, 0))),
                        gds.GDSRecord(gds.ENDEL, 0)))
        references.append(gds.GDSElement(records))
    top = structure or "__pijl_def_top"
    if any(item.name == top for item in library.structures):
        raise ValueError(f"DEF top structure collides with PDK cell: {top}")
    combined = gds.GDSLibrary(prefix=library.prefix, structures=[*library.structures, gds.GDSStructure(top, elements=references)])
    text = render.svg(combined, top, title=document.design or top)
    with open(destination, "w", encoding="utf-8", newline="\n") as stream:
        stream.write(text)



def drc_path(source, *, pdk, structure=None):
    """Run the merged PDK adapter/checker without relaxing selector errors.

    This adapter deliberately does not catch an unresolved deck or unsupported
    geometry and turn it into an empty violation set.  A successful return is
    our DRC result only; it is not a Magic agreement or stage-1 claim.
    """
    from .drc.engine import check
    from .drc.gf180mcu import deck as gf180mcu_deck
    from .drc.ihp_sg13g2 import deck as ihp_sg13g2_deck
    from .drc.sky130 import deck as sky130_deck
    from .pdk.gds_adapter import gds_polygons

    decks = {"gf180mcu": gf180mcu_deck, "sky130": sky130_deck,
             "ihp-sg13g2": ihp_sg13g2_deck}
    deck = decks[pdk.name]()
    geometry = gds_polygons(pdk, source, deck, top=structure)
    result = check(deck, geometry.polygons, contact_images=geometry.contact_images)
    return {"input": str(source), "pdk": pdk.name, "top": geometry.top,
            "geometry": geometry.as_dict(), **result}

def main(argv: list[str] | None = None) -> int:
    if argv is not None and not argv:
        _parser().print_help()
        return 0
    args = _parser().parse_args(argv)
    if args.command is None:
        _parser().print_help()
        return 0
    if args.command == "score-grid":
        try:
            result = score_grid(args.manifest, available(), seed=args.seed)
        except (OSError, ValueError, KeyError) as exc:
            print(f"pijl silicon: score-grid: {exc}", file=sys.stderr)
            return 1
        _emit(json.dumps(result, indent=2), args.output)
        return 0
    try:
        pdk = load(args.pdk)
        pdk.require()
    except (OSError, ValueError) as exc:
        print(f"pijl silicon: {exc}", file=sys.stderr)
        return 2
    if args.command == "render":
        try:
            render_path(args.design, args.svg, args.top, pdk=pdk)
        except (OSError, ValueError, KeyError) as exc:
            print(f"pijl silicon: render: {exc}", file=sys.stderr)
            return 1
        _emit(json.dumps({"ok": True, "input": str(args.design),
                          "svg": str(args.svg), "pdk": pdk.name}))
        return 0
    if args.command == "drc":
        try:
            result = drc_path(args.design, pdk=pdk, structure=args.top)
            _emit(json.dumps(result, indent=2, sort_keys=True), args.output)
        except (OSError, ValueError, KeyError) as exc:
            print(f"pijl silicon: drc: {exc}", file=sys.stderr)
            return 1
        return 0
    if args.command == "place":
        import importlib
        place_module = importlib.import_module("pijl_silicon.place")
        # The package also owns the public place() API; load JSON at the file boundary.
        try:
            result = place_module.place(pdk, json.loads(Path(args.design).read_text(encoding="utf-8")), seed=args.seed)
            if args.def_output is not None:
                result.write_def(args.def_output)
            if args.gds_output is not None:
                # Physical placement view: no routes are invented; DEF is routed
                # only by the route command, so place GDS is not yet emitted.
                raise ValueError("place --gds is not implemented yet; use --def")
            _emit(result.dumps_json(), args.json_output)
        except (OSError, ValueError, KeyError) as exc:
            print(f"pijl silicon: place: {exc}", file=sys.stderr)
            return 1
        return 0
    if args.command == "route":
        from .route import route_file
        try:
            result = route_file(_route_input(args.design, pdk, args.seed), pdk, seed=args.seed,
                                def_output=args.def_output,
                                json_output=args.json_output,
                                gds_output=args.gds_output)
            if args.json_output is None:
                _emit(result.json())
        except (OSError, ValueError, KeyError) as exc:
            print(f"pijl silicon: route: {exc}", file=sys.stderr)
            return 1
        return 0
    if args.command == "extract":
        from .extract import extract_file
        try:
            result = extract_file(args.design, pdk, top=args.top,
                                  spice_output=args.spice,
                                  json_output=args.json_output)
            if args.json_output is None:
                _emit(result.json())
        except (OSError, ValueError, KeyError) as exc:
            print(f"pijl silicon: extract: {exc}", file=sys.stderr)
            return 1
        return 0
    if args.command == "sta":
        from .sta import TimingError, analyze
        from .sta.graph import dumps
        try:
            parasitics = (json.loads(args.parasitics.read_text(encoding="utf-8"))
                          if args.parasitics else None)
            report = analyze(args.design, pdk, parasitics=parasitics,
                             clock_period_s=args.clock_period_s,
                             input_slew_s=args.input_slew_s,
                             output_loads_f=args.output_load_f,
                             clock_slew_s=args.clock_slew_s)
            _emit(dumps(report), args.output)
        except (OSError, ValueError, KeyError, TimingError) as exc:
            print(f"pijl silicon: sta: {exc}", file=sys.stderr)
            return 1
        return 0
    if args.command == "sim":
        from .sim import read_spice, simulate, simulate_events
        try:
            netlist = read_spice(args.design)
            cell = args.cell or next(iter(netlist.subcircuits))
            graph = netlist.cell(cell)
            inputs = json.loads(args.inputs.read_text(encoding="utf-8") if args.inputs else "{}")
            events = json.loads(args.events.read_text(encoding="utf-8")) if args.events else None
            if events is not None:
                result = simulate_events(graph, events, supplies=inputs.get("supplies"),
                                         reset=bool(args.reset))
            else:
                result = simulate(graph, inputs.get("inputs", inputs),
                                  supplies=inputs.get("supplies"))
            _emit(json.dumps(result.as_dict(), indent=2, sort_keys=True,
                             ensure_ascii=False, allow_nan=False), args.json_output)
        except (OSError, ValueError, KeyError) as exc:
            print(f"pijl silicon: sim: {exc}", file=sys.stderr)
            return 1
        return 0
    if args.command == "score":
        try:
            result = score_file(args.design, pdk.name, args.seed)
        except (OSError, ValueError, KeyError) as exc:
            print(f"pijl silicon: score: {exc}", file=sys.stderr)
            return 1
        _emit(json.dumps(result, indent=2))
        return 0
    if args.command in ("cells", "cellgen"):
        try:
            _emit(dump_parts(generate(pdk.cell_lib_path, pdk.cell_lef_path)), args.output)
        except (OSError, ValueError) as exc:
            print(f"pijl silicon: cells: {exc}", file=sys.stderr)
            return 1
        return 0
    print(f"pijl silicon: {args.command} is not implemented yet", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
