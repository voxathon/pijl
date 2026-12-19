# sky130 inverter/v2 seed23 — fresh Magic pin-order triage (in progress)

Base: main `104cf46686f31bc228d99421ce1d11a436b6b81e`. No product, test,
oracle, guard, fixture, design or PDK changes. Magic slot 1, sequential use.

## Checkpoint: exact reproduction and first fresh extraction attempt

From `packages/pijl-silicon`:

```
PDK_ROOT=/opt/pdks PYTHONPATH=src uv run --no-project --with numpy \
  python -m pijl_silicon.cli route designs/inverter/v2/sky130.json \
  --pdk sky130 --seed 0 --def evidence/route/SKY130_INVERTER_DFF0/fresh/routed.def \
  --json evidence/route/SKY130_INVERTER_DFF0/fresh/routed.json \
  --gds evidence/route/SKY130_INVERTER_DFF0/fresh/routed.gds
```

Generated `fresh/routed.gds` is 4,195,806 bytes, SHA256
`76c3da1d0698f8f73c10b43423b108894ee03b89c4118df27b413fe63e18a00b`, exactly
reproducing current main. The unchanged `layout_verification.execute_magic`
was called for family `sky130`, top `inverter`, this absolute GDS path, and
`fresh/magic` as workspace. Raw `drc.log`, `extract.log`, `inverter.ext`, the
child `.ext` and parsed `magic-result.json` are retained.

The DRC phase completed (returncode 0, explicit marker), `drc(fast)` count 10,
as in preserved route/8296 evidence; this is not strict full DRC. Extraction
completed Magic with `ORACLE_EXTRACT_END`, but `top_magic_extract.spice` was
not emitted: this checkpoint passed a relative workspace to the unchanged
helper, whose `ext2spice -o` path is resolved under Magic's workspace cwd.
The helper reports `extraction.valid=false`, `explicit_write=false`, and
`extracted_subcircuit=false`. No netgen comparison or pin-order conclusion was
made from this incomplete checkpoint. A corrected absolute-workspace rerun
and strict full DRC remain bounded next actions; the frozen oracle is not edited.

**NOT READY.**
