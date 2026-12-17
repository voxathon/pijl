# sky130 xor2 DRC evidence handoff (main 7ad4780286)

Evidence only: no rule, geometry, checker, fixture, or oracle expectation was
changed. The installed PDK remained read-only.

Reproduce from `packages/pijl-silicon`:

```sh
PDK_ROOT=/opt/pdks PYTHONPATH=src uv run --no-project --with numpy python \
  oracle/compare_cell_drc.py --pdk-root /opt/pdks --output /tmp/xor2.json \
  sky130 sky130_fd_sc_hd__xor2_1
```

On clean main `7ad47802863c447fa80d94014725cebb6ea7349a`, Magic 8.3 revision
530 reported **0** errors while pijl-silicon reported **2** errors. Both pijl
locations are ours-only (zero full locations in common):

* `li.5#2`: `[635, 415, 805, 585]` nm, message `Local-interconnect overlap of
  contact < 80 nm in one direction (li.5)`.
* `licon.5c#2`: `[2835, 1535, 3005, 1705]` nm, message `P-diffusion overlap
  of P-diffusion contact < 60 nm in one direction (licon.5c)`.

The focused baseline command is:

```sh
PDK_ROOT=/opt/pdks PYTHONPATH=src uv run --no-project --with numpy --with pytest \
  python -m pytest tests/test_drc.py -q
```

It passed **111/111 in 10.69 s** on the same clean baseline.

Source inspection localized the remaining analysis to the DRC-owned
`check_directional_surround` implementation in `engine.py`. Its current
component-bbox/opposite-side-pair model is only an approximation of Magic's
triggered edge-and-corner semantics (`DRCtech.c:drcSurround`,
`DRCbasic.c:triggered` processing). No narrowly justified replacement was
validated before handoff. In particular, changing the existing predicate to
pass this cell without independently checking Magic's directional trigger
semantics would not be acceptable evidence. Keep both diagnostics as honest
RED until a focused regression and the real oracle comparison agree.

Do not route this mismatch to silicon-route, silicon-io, or silicon-oracle:
their ownership was not implicated by this reproduction. No PDK or oracle
material was edited, and no agreement, stage, freeze, RV32E, or sign-off claim
is made.
