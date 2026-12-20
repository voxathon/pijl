# GF180 v4 batches B2-B4 — EVIDENCE-ONLY NOT READY

Base assignment: accepted initial-v4 tip 48d27f60b0, with publisher relocation
c62494aa on main. No initial v1/v2/v4 bytes, shared engine, protected ledger, or
oracle expectation were edited. No new rule is accepted from these probes.

## Scope and inventory

Fresh `deck().rules` inventory has 58 statements. Existing v1/v2/v4 controls
cover 13. The 45 uncovered statements are CO.1, CO.2, CO.3, CO.4/#2-#6,
V1.1/2/3/3i/4/4i, V2.1/2/3/3i/4/4i, M3.1/2/4, V3.1/2/3/3i/4/4i,
M4.1/2/4, V4.1/2/3/3i/4/4i, MT.1/2a/4. The v3 rejection independently
established that M3-M5/V3-V4 cannot be observed with the required installed
Magic gf180mcuA technology. Do not repeat that probe.

The first uncommitted via/contact exploration was discarded before commit.
Raw CONTACT (33/0) is not the CIF source selected by the translated via rules;
CALMA VIA1/VIA2 import to `via1arrow`/`via2arrow`, while the translated
enclosure statements use `v1/...` and `v2/...`. No admissible independent via
fixture resulted, and no contact image was manufactured to force one.

## Versioned rejected contact probes

All generators preserve deterministic GDS records, integer-nm grid, explicit
rectangles and SHA-256 manifests. Every `--check` must pass before use. These
are append-only rejected probes, not passing negative controls.

- B2, generator `generate_gf180mcu_v4_b2.py`, two poly-contact candidates.
  Fresh pijl: CO.1 `[-5,205,205,215]`; CO.2 `[420,0,460,220]`.
  Sequential installed Magic logs in `logs_b2/`: CO.1 has two width boxes and
  three CO.3 boxes; CO.2 has four CO.3 boxes. Both fail exact-one-rule.
- B3, generator `generate_gf180mcu_v4_b3.py`, enlarged poly margins/span.
  Fresh pijl remains the same one-rule boxes. Magic CO.1 has two CO.1 source
  boxes `[205,-5,225,205]` and `[-5,205,205,225]` versus pijl's merged
  `[-5,205,205,215]`; CO.2 has zero Magic errors. Both fail exact box/rule.
- B4, generator `generate_gf180mcu_v4_b4.py`, one 200x210 nm CO.1 probe.
  Fresh pijl: CO.1 `[205,-5,215,215]`. Magic has two edge boxes
  `[205,-5,225,215]` and `[-5,215,205,225]`; no exact agreement.

Magic imports CONTACT through the installed CIF recipe, yielding a 5 nm image
border. Its observed message is `Diffusion contact width < 46 (CO.1 + 2 * CO.6)`
while pijl core statement CO.1 is 220 nm. Pijl CO.2 selector `pc/m1` is empty
on these fresh GDS inputs; Magic merges the connected poly contacts. This is
an adapter/contact-image blocker requiring shared-code investigation, not a
geometry-only fixture opportunity. The raw logs are immutable evidence of the
rejection. No verifier was weakened and no expectation was edited to agree.

## Commands and disposition

From `packages/pijl-silicon`, with `PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src
PDK_ROOT=/opt/pdks` and `${XDG_CACHE_HOME}/drc0f99-venv/bin/python`:

```
python designs/drc_negative/gf180mcu_v4/generate_gf180mcu_v4_b2.py --check
python designs/drc_negative/gf180mcu_v4/verify_gf180mcu_v4_b2.py --fresh
python designs/drc_negative/gf180mcu_v4/generate_gf180mcu_v4_b3.py --check
python designs/drc_negative/gf180mcu_v4/verify_gf180mcu_v4_b3.py --fresh
python designs/drc_negative/gf180mcu_v4/generate_gf180mcu_v4_b4.py --check
python designs/drc_negative/gf180mcu_v4/verify_gf180mcu_v4_b4.py --fresh
```

Each generator check succeeds for its own fixture count (2/2/1). Each verifier
fails closed on the first mismatch, as intended; there is no PASS count and no
TESTED READY claim. Final focused+historical regression (same command with both test paths): **39 passed in 3.03s**. Final initial-v4 focused regression: `UV_PROJECT_ENVIRONMENT=${XDG_CACHE_HOME}/drc0f99-test-venv uv run --with pytest --with numpy pytest tests/test_drc_negative_gf180_v4.py -q` => **5 passed in 1.15s**.
Next owner should resolve shared contact-image selector/import semantics and
then create NEW versioned fixtures, not regenerate B2-B4. No skip, xfail,
stage/parity/freeze claim, publication acceptance, or proctor sign-off.

Final exact tip: `017b76b8d7` on `role/silicon-drc-fixtures/0f99`. Zero new accepted rules; different-role audit requested for evidence-only disposition, not publication as passing controls.
