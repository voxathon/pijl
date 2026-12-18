# sky130 contact-image DRC consumer handoff (2026-12-17)

Bounded from main `8f58948ea719bb8f5938cf69bd1caa67c7ee3bb2` plus tested IO
commit `0d3cbaf86fe47fba6790882e7999849b2612e6d6`. No PDK, oracle, fixture,
tolerance, skip, tolerance or OQ-017 files were changed.

## Implemented consumer

`drc.engine.check(..., contact_images=geometry.contact_images)` adds declared
`contact/plane` images only to the outer material of directional-surround
rules whose inner selector names that contact image. The ordinary directional
predicate and original cut-residue diagnostics are retained. Images are not
merged into raw `GDSGeometry.polygons`, width, spacing or full-surround rules.
An exact 80 nm positive boundary passes; 79 nm and empty images fail.

Installed xor2 direct API regression: baseline 15 violations including the
sole false `li.5#2 [635,415,805,585]`; consumer 14 violations, exactly the
baseline minus that location. Raw polygons are unchanged.

## Exact remaining integration RED

The current oracle adapter `oracle/compare_cell_drc.py::ours()` calls
`check(deck, geometry.polygons)` and drops the additive IO field. Its strict
comparison therefore remains RED: `agreement=false`, `count_agreement=false`,
ours-only `li.5 [635,415,805,585]`, Magic-only `[]`. This is not waived and no
agreement/stage/parity/sign-off claim is made. The required integration is for
the IO/oracle owner to pass `contact_images=geometry.contact_images` at that
call site (and the core-owned CLI equivalent), preserving all other code.

Commands on this tree, with `PYTHONPATH=src PDK_ROOT=/opt/pdks`:

- `uv run --no-project --with numpy --with pytest pytest -q tests/test_drc.py`:
  **115 passed in 7.51s**.
- `uv run --no-project --with numpy --with pytest pytest -q tests/test_gds.py`:
  **22 passed in 18.59s**.
- focused contact-image/xor2 controls: **3 passed, 112 deselected in 3.21s**.
- `uv run --no-project --with numpy python oracle/compare_cell_drc.py
  --pdk-root /opt/pdks --output /tmp/xor2_after.json sky130
  sky130_fd_sc_hd__xor2_1`: exits **1**, ours 15 vs Magic 14, one ours-only
  location as above, Magic-only zero (adapter has not consumed the new field).
