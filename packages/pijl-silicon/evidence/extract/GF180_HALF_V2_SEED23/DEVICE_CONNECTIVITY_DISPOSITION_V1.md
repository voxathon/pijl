# V1 — bounded device/connectivity investigation: NOT READY

Base: `d9abf7244076a2ad31c3f5a1dd03820feecc1254`. Scope was only physical
GF180 device/connectivity extraction for the retained half_adder/v2 seed23
artifacts. No Magic/netgen invocation or LVS/parity/stage claim was made.
Product and tests remain byte-identical to the base.

## Reproduction

`PDK_ROOT=/opt/pdks PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src OPENBLAS_NUM_THREADS=1 uv run --no-project --with numpy ...`
on `routed.gds` produced 16 devices, 14 gates on VSS and 2 on `__net_0`.
Flattened poly/contact/M1 tracing located every input gate contact and its
selected landing; the source GDS has 28 Contact regions. A focused union of
all positive-area M1 regions over each cut was tried as a hypothesis, but its
retained control remained 16 devices with 14 VSS gates and 2 `__net_0` gates.
That speculative product/test change was restored, not committed. No
source-faithful device correction was validated. The physical RED remains.

The accepted six-net/213-coupling RC result was not modified or revalidated.
The overall extraction vertical slice remains NOT READY. Upstream routed
geometry still needs independent repair/review; extraction must not relabel,
split, or remove physical shorts to manufacture agreement.

## Frozen artifact hashes (unchanged)

- placed.def: `34c075b395037055c14340cdcdaaff46b8ef3fe1989457f80eeb0c6f88521cc9`
- route.json: `65d9ac7e38898bf76f9d9d4d93c3774aa5c2d44447467427d2e13c1fa54903ac`
- routed.def: `2af5f466dffed3f852c0c8796e1d4ab018a42bd98a9f39e2fff5aeaf5dd42371`
- routed.gds: `e004d7113469d069792d36b9351abea4b51d5d6bee53a0c108f66c7b3294d2cf`

## Regression

`PDK_ROOT=/opt/pdks PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 uv run --no-project --with numpy --with pytest pytest -q -m 'not slow' tests/test_extract.py`

Result: 58 passed, 28 deselected in 32.11s at the unchanged base. No new
control is committed because the candidate failed and was reverted.
