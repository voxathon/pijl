# V2 — current-main physical-device reproduction checkpoint: NOT READY

Base branch: `c602e61514919cd716b59fbe1dbf6527e34bfa65`. During this bounded
pass the publisher announced new main `e367c28d2674396f66360da1115cf945fa5d4362`;
that RC-orientation integration is not part of this checkpoint. No product or
test has been edited in this pass. No Magic or netgen process was launched.

## Exact current reproduction

From `packages/pijl-silicon`:

```
PDK_ROOT=/opt/pdks PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src \
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 \
uv run --no-project --with numpy python - <<'PY'
from pijl_silicon import pdk
from pijl_silicon.extract import extract
r = extract("evidence/extract/GF180_HALF_V2_SEED23/routed.gds",
            pdk.load("gf180mcu"), top="half_adder")
print(len(r.devices), len(r.nets), r.ports)
print([(d.model, d.terminals) for d in r.devices])
print([(n["name"], n["labels"]) for n in r.nets])
PY
```

The retained input SHA-256 remains
`e004d7113469d069792d36b9351abea4b51d5d6bee53a0c108f66c7b3294d2cf`.
Before any candidate correction, the exact result is **16 devices / 7 nets**,
with **14 gate terminals named `VSS` and 2 named `__net_0`**. The seven net
names are `__net_0`, `VDD`, `VSS`, `__net_3`, `__net_4`, `__net_5`, `__net_6`.
Public ports are `VDD`, `carry`, `VSS`, `a`, `b`, `sum`, `VNW`, `VPW`.

`VSS` has labels `A1`, `A2`, `VSS`, `a`, `b`, the XOR2 `Z`, and `sum`; `VDD`
has `VDD`, `carry`, and the AND2 `Z`. Thus both public input labels and both
public outputs are physically merged with supplies. These are physical GDS
observations, not a request for extraction to split them. After-correction
counts and READY status do not yet exist.

This additive checkpoint preserves the V1 dispositions, raw artifacts, existing
RED expectations and every append-only input byte-identically. It makes no
Stage-4, Magic/netgen, parity or LVS claim.
