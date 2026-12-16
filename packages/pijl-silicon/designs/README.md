# pijl-silicon test ladder

These are the real, append-only test macros required by BRIEF.md §5. A design
has immutable versioned files under `<name>/v1/`:

- `macro.json` is pijl's native macro format (format `pijl: 1`).
- `generic.json` is the exported primitive-cell netlist (format
  `pijl-silicon-cell-netlist`, version 1). Its `pdk` is `generic`; these are
  not yet mapped to any real PDK.

`manifest.json` is the ordered index and records SHA-256 for each committed
artifact. Cell netlists are scalar, sorted JSON with named input/output
terminals, primitive cells, and explicit net drivers/loads. Primitive cell IDs
are `<macro-instance>/<part-uid>`. Ports are listed separately from cells.
PDK-specific exports will be separate additions when cell support is ready.

## Reproduce and validate

From the repository root, with Python 3.12 and uv:

```sh
export UV_PROJECT_ENVIRONMENT=/tmp/pijl-designs-venv
export PYTHONPATH=src
uv run --no-project --with numpy --with scipy --with pyglet python \
  packages/pijl-silicon/designs/tools/check_designs.py
uv run --no-project --with numpy --with scipy --with pyglet python \
  packages/pijl-silicon/designs/tools/build_ladder.py --design inverter --check
sha256sum -c packages/pijl-silicon/designs/manifest.sha256
```

`--check` re-exports each selected checked-in macro and requires byte-for-byte
identity with its netlist. It also evaluates every exhaustive input vector in
both `pijl.engine` and an independent plain-Python scalar netlist evaluator.
No PDK or physical verification is claimed for these generic netlists.

## Append-only rule

Once a design artifact is committed it must never be edited or replaced. A
correction is added as `v2`, and a new manifest entry marks `v1` superseded.
The generator's write mode refuses to overwrite an existing design version.
Use `--design NAME` to add exactly one new design. Do not generate later
ladder entries as part of validating earlier ones.

No RV32E design, score, or benchmark is present here. RV32E requires the
outside proctor sign-off described in BRIEF.md §8.
