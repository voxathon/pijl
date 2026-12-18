# sky130 VGND source-geometry disposition (2026-12-17)

**Disposition: EVIDENCE-ONLY; no route correction is justified.**  Investigated
from a clean `git archive` of exact main
`ce32ed5784b5f33e71acc07b570f83c0277dc311`, with `PDK_ROOT=/opt/pdks`.
The route/GDS files on that main are identical to this branch's base.  No PDK,
extraction, oracle, route geometry, expected SHA, tolerance or connectivity was
changed.

## Exact source and generated geometry

For `designs/inverter/v1/generic.json`, placement seed 0 and route seed 0,
`sky130_fd_sc_hd__inv_1` is placed at DBU `(920,5440)` with DEF DBU/um 2000.
The installed LEF declares:

```
PIN VGND ... PORT LAYER met1 ; RECT 0.000 -0.240 3.680 0.240 ;
PIN VPWR ... PORT LAYER met1 ; RECT 0.000  2.480 3.680 2.960 ;
```

The source-tracked placed LEF rectangles are therefore:

* VGND: DBU `(920,4960,3680,5920)`, nm `(460,2480,1840,2960)`, area
  `662400 nm^2`; centre/access `(2300,5440)` DBU = `(1150,2720)` nm.
* VPWR: DBU `(920,10400,3680,11360)`, nm `(460,5200,1840,5680)`, area
  `662400 nm^2`.

The unmodified routed GDS has **zero** coverage of either LEF abstraction on
met1 drawing `(68,20)`.  It does, however, preserve the installed cell's real
source geometry, without any route addition:

* VGND LI drawing `(67,20)` `(460,2635,1840,2805)` and LI stems
  `(780,2725,1010,3625)` and `(1180,2975,1510,5185)`.
* VPWR LI drawing `(67,20)` `(460,5355,1840,5525)` and LI stems
  `(800,4215,1010,5395)` and `(1180,2975,1510,5185)`.
* MCON cuts `(67,44)` at x `605..775`, `1065..1235`, `1525..1695`, with
  y `2635..2805` for VGND and `5355..5525` for VPWR.
* port-bearing met1 text planes `(68,16)` at `(605,2635,775,2805)` and
  `(605,5355,775,5525)` respectively.  These are source text planes, not
  fabricated met1 drawing polygons.

Thus the placed LEF `met1` rectangle is a logical pin-access abstraction of a
real LI/contact rail, not a requirement that the installed GDS contain a
coincident LEF-sized met1 drawing rectangle.  Adding such a rectangle in the
router would invent source geometry.  Independent unmodified Magic 9.?? (the
installed `/usr/local/bin/magic`) reads the generated routed GDS and extracts
both ports successfully (`returncode=0`, `inverter.ext` exists):

```
node "VGND" 0 0 230 544 m1 ...
node "VPWR" 0 0 230 1088 m1 ...
```

The Magic coordinates correspond to the placed rail centres.  This confirms
that absence of `(68,20)` coverage is not loss of physical VGND connectivity.

## Controls and current fail-closed boundary

On the same exact-main archive and same generation procedure, all six GF180
physical source rectangles have full drawing-plane coverage and all four IHP
rectangles have full drawing-plane coverage.  Exact GF180 coverage in nm^2 is
`1344000/1344000`, `250700/250700`, `8029000/8029000`, `6789000/6789000`,
`197800/197800`, `1344000/1344000`; IHP is `633600/633600`,
`458900/458900`, `633600/633600`, `371800/371800`.  These controls confirm
that the coverage calculation detects actual same-layer source geometry rather
than ignoring every child polygon.

`extract_routed_rc` currently emits `physical_pin_nodes` only for GF180; the
sky130 routed extraction test passes and does not execute this proposed sky130
check.  If extraction later opts sky130 into physical supply nodes, its
owner must define source-aware LI/MCON attachment semantics or keep failing
closed on an unsupported abstraction.  **Do not relax the existing rectangle
coverage check and do not manufacture met1 to satisfy it.**  Route owns the
source-faithful GDS above; any future changed coverage interpretation belongs
to silicon-extract, with independent Magic evidence.

## Reproduction

From the repository root (all commands are read-only with respect to the PDK):

```sh
rm -rf /tmp/sky-vgnd-main && mkdir /tmp/sky-vgnd-main
git archive ce32ed5784b5f33e71acc07b570f83c0277dc311 packages/pijl-silicon \
  | tar -x -C /tmp/sky-vgnd-main
cd /tmp/sky-vgnd-main/packages/pijl-silicon
PDK_ROOT=/opt/pdks PYTHONPATH=src uv run --no-project --with numpy python - <<'PY'
import json
from fractions import Fraction
from importlib import import_module
from pathlib import Path
from pijl_silicon import pdk
from pijl_silicon.place import place
from pijl_silicon.place.defout import text
from pijl_silicon.route import route
from pijl_silicon.route.gds import write_routed_gds
from pijl_silicon.io.gds import read, flatten_gds, convert_to_dbu
D = import_module('pijl_silicon.io.def')
p = pdk.load('sky130')
design = json.loads(Path('designs/inverter/v1/generic.json').read_text())
placed = D.parse(text(place(p, design, seed=0, iterations=0)))
r = route(placed, p, seed=0)
write_routed_gds(r, '/tmp/sky-vgnd.gds', p)
layout = convert_to_dbu(flatten_gds(read('/tmp/sky-vgnd.gds'), 'inverter',
                                   include_text=False), Fraction(1000))
for pin in r.physical_pins:
    if pin.pin not in {'VGND', 'VPWR'}:
        continue
    box = tuple(int(Fraction(v * 1000, placed.units_per_micron)) for v in pin.box)
    print(pin.vertex, box)
    for shape in layout.shapes:
        if shape.kind != 'boundary':
            continue
        points = shape.points.tolist()
        xs = [p[0] for p in points]; ys = [p[1] for p in points]
        bounds = min(xs), min(ys), max(xs), max(ys)
        if bounds == box or ((shape.layer, shape.datatype) == (67, 20)
                and shape.path == ('inverter', 'sky130_fd_sc_hd__inv_1')
                and ((pin.pin == 'VGND' and bounds[1] < 2960)
                     or (pin.pin == 'VPWR' and bounds[3] > 5200))):
            print('  ', (shape.layer, shape.datatype), bounds)
PY
PDK_ROOT=/opt/pdks PYTHONPATH=src uv run --no-project --with numpy --with pytest \
  python -m pytest tests/test_extract.py -q -k \
  'real_routed_wrapper_multipdk_public_ports_and_rc or real_gf180_routed_physical_supply_and_well_rc_nodes or real_gf180_physical_supply_and_well_rc_reject_geometry_mismatch'
# exact-main result: 2 passed, 59 deselected in 22.45s
PDK_ROOT=/opt/pdks PYTHONPATH=src uv run --no-project --with numpy --with pytest \
  python -m pytest tests/test_route.py -q -m 'not slow'
# exact-main result: 33 passed, 21 deselected in 33.01s
```

For the independent Magic check, run Magic with
`-dnull -noconsole -rcfile /opt/pdks/sky130A/libs.tech/magic/sky130A.magicrc`
and `PDK_ROOT=/opt/pdks`, then issue `gds read /tmp/sky-vgnd.gds`,
`load inverter`, `select top cell`, `extract all`, and inspect `inverter.ext`.
The exact-main run returned 0 and produced the two node records above.
