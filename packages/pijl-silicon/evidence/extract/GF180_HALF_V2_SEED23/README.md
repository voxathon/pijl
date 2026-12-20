# GF180 half_adder/v2 seed23 — raw current-main RED checkpoint (a827)

Bound source: `fa8037620b58aa5b6f9e52526d6bfe5ac5ec6254`, with only the
unrelated exploratory test append reverted before this checkpoint. No route,
placement, GDS or PDK input was edited. `PDK_ROOT=/opt/pdks`, read-only.

## Reproduction

From `packages/pijl-silicon`, with
`PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1`:

1. Load `gf180mcu`; `place(pdk, json.load("designs/half_adder/v2/gf180mcu.json"), seed=23)`.
2. Serialize with `pijl_silicon.place.defout.text`, parse with `pijl_silicon.io.def.parse`.
3. `route_file(document, pdk, seed=23, def_output=..., json_output=..., gds_output=...)`.
4. `extract_routed_rc(result, routed.gds, pdk)` and, independently,
   `extract(routed.gds, pdk, top="half_adder")`.

Route returns 6/6 nets, 9 vias, wirelength 142.52 um. RC raises
`RcExtractionError: net __port/half_adder/1/0: repeated route vertex`.
The input net's 32 points include a branched Euler traversal back to the
starting `(2800,12320)` vertex. The canonical route writer emits both
occurrences of a repeated centreline edge as identical GDS rectangles; these
must be checked but not counted as two distinct physical resistors.

Whole-layout extraction returns 16 devices, but every gate terminal is on
`VSS`; 12 net objects become VSS, carry, or one unnamed `__net_0`. This is
**not fixed or hidden by the RC correction**.

## Exact placement-geometry cause of the gate short

The routed GDS is the placed cell GDS plus top-level route rectangles. A scan
of flattened M1 `(34,0)` before normalizing connectivity finds exactly one
positive-area cross-instance overlap:

* XOR2: `half_adder/5 gf180mcu_fd_sc_mcu7t5v0__xor2_1 + PLACED (1120 23520) FS`.
* AND2: `half_adder/8 gf180mcu_fd_sc_mcu7t5v0__and2_1 + PLACED (1120 7840) N`.
* XOR2 polygon: `(3270,8970) (3270,8140) (560,8140) (560,7540)
  (7280,7540) (7280,8140) (3610,8140) (3610,8970) close`.
* AND2 polygon: `(3165,6450) (3165,7540) (1035,7540) (1035,7145)
  (805,7145) (805,7540) (560,7540) (560,8140) (5040,8140)
  (5040,7540) (3395,7540) (3395,6450) close`.
* Intersection: **`(560,7540)-(5040,8140)`, 2,688,000 nm²**.

These are the two VSS rail polygons; other device M1 conductors connect to
the AND2 rail in the placed cell. Splitting this region in extraction would
manufacture connectivity absent from the physical artifact. The upstream
placement/overlap issue is reported separately. No LVS, netgen, Magic,
Stage-4, or parity pass is claimed.

## Immutable raw artifacts (SHA-256)

* `placed.def`: `34c075b395037055c14340cdcdaaff46b8ef3fe1989457f80eeb0c6f88521cc9`
* `route.json`: `65d9ac7e38898bf76f9d9d4d93c3774aa5c2d44447467427d2e13c1fa54903ac`
* `routed.def`: `2af5f466dffed3f852c0c8796e1d4ab018a42bd98a9f39e2fff5aeaf5dd42371`
* `routed.gds`: `e004d7113469d069792d36b9351abea4b51d5d6bee53a0c108f66c7b3294d2cf`

Status at this checkpoint: **NOT READY; both current RED mechanisms retained
for independent review**. Any later disposition is appended as a new file.
