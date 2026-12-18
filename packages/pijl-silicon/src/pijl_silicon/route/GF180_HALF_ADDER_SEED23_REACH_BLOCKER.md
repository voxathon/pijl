# GF180 half_adder/v2 seed 23 reach blocker

EVIDENCE ONLY; not a Stage-3 pass, physical parity, score, or proctor sign-off.

Product checkpoint: `2d2eef67876fa31e42b618d39540f55db0f4bb64` (published in
main `0b6c959f1d`). `PDK_ROOT=/opt/pdks`, `PYTHONPATH=src`,
`PYTHONDONTWRITEBYTECODE=1`, `UV_PROJECT_ENVIRONMENT=/tmp/route9040/venv`.

Fresh reproduction after that checkpoint:

```
uv run --no-project --with numpy --with scipy python -m pijl_silicon.cli \
  place designs/half_adder/v2/gf180mcu.json --pdk gf180mcu --seed 23 \
  --def /tmp/route9040/placed.def --json /tmp/route9040/place.json
uv run --no-project --with numpy --with scipy python -m pijl_silicon.cli \
  route /tmp/route9040/placed.def --pdk gf180mcu --seed 23 \
  --def /tmp/route9040/routed.def --gds /tmp/route9040/half_adder.gds \
  --json /tmp/route9040/route.json
```

Placement exits 0. SHA-256 values are
`35e4de82aca0f1ae8cb4d29b0c43b87bc5079177ca5b96b66711d87e1c2fccf5`
(placed DEF) and
`699369d1fb0263a6c1ba3247cc6e7fdae0a3832eb6879a9af5d59588f476afbd`
(place JSON). Routing exits 1, before routed DEF/GDS/JSON emission:

```
pijl silicon: route: net __port/half_adder/1/0 cannot reach its terminals
without crossing LEF OBS, another pin, or a prior net
```

The pre-checkpoint DEF-order error was instead `net VDD cannot reach
('half_adder/5', 'VDD') ...`. The tested checkpoint aligns route and GDS
component transforms with placement's DEF origin convention and adds bounded
root/tree search. It does not establish a complete physical route.

Focused validation at the restored checkpoint:

```
pytest -q tests/test_route.py -m 'not slow'
# 44 passed, 25 deselected
```

An exhaustive permutation search over all six DEF nets was run only as an
investigation, with the same hard obstruction and spacing predicates. It timed
out after 1800 seconds without a complete route; no result from it is a pass.
That exploratory one-line edit was discarded. No fixture, PDK, oracle,
placement, extraction, tolerance, or protected file was changed.

Historical frozen OQ-027 GDS `4ee04aea...` remains Magic DRC=20 and
netgen-lvs=false; it is not current success. Because current routing exits
before GDS, no new Magic or netgen-lvs run can validly be claimed. Ripple4
nonconvergence remains independently RED and untouched.

Smallest next owner: silicon-route. Reduce `__port/half_adder/1/0` to its two
cell sinks plus input PIN, preserve all foreign-terminal/OBS blockers, and
replace the bounded greedy tree construction with a genuinely joint Steiner or
rip-up/reroute search. Validate the complete route through independent Magic
DRC and fail-closed netgen-lvs before making any physical-closure claim.
