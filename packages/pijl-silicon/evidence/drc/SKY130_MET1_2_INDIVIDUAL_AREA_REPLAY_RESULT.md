# sky130 `met1.2` individual-cookie/area replay: NOT READY

Status: EVIDENCE-ONLY NOT READY. Product was restored byte-identical to the
starting main after the experiment; no stage, parity, convergence, freeze,
readiness or sign-off claim is made.

## Committed chronology

- `342af0896d`: new pre-product design for one source-faithful individual-cookie
  replay.
- `e80deafb8b`: cache and baseline checkpoint.
- `5a8f7e5770`: unfinished experimental core, subsequently restored and not a
  publishable product candidate.
- final result commit: product/tests restored; only this evidence is additive.

## Exact measurements

On the cached immutable `SKY130_INVERTER_0CC5/fresh/routed.gds`, existing source
paint metadata gives the central MCON `[1525,4505,1695,4675]` and separate
surviving metal1 residues, with no additional CIF border. Before the experiment,
the focused command reported `1 failed, 169 deselected in 1.37s`: `met1.2` was
`[]`, while `met1.6` remained exactly five.

The experimental core canonicalized installed type synonyms and expanded Magic
selectors. An important bug was found and corrected in the experiment: trimming
both full operand sets to present types before comparing them made unequal sets
look equal. The corrected direct helper produced 133 raw hits, but its candidate
per-constraint clipping produced 62 boxes, including obvious false positives;
it did **not** reproduce the cached five and is rejected. No tests were changed
to accept those boxes.

The installed MCON wiring declaration is size 170, m1 surround 30 and extend 60;
the type synonym for `mcon` is canonical `viali`, and `metal1/m1/met1` are one
physical type. These facts must be retained. Exact five-box replay still needs
the correct `DRCBasicCheck`/`areaCheck` touching and clip semantics; raw cookie
count or per-constraint union is not success evidence.

## Restoration and handoff

After restoration, rerun the focused control and full non-slow DRC suite. The
unfinished core is not active in product. No independent Magic was launched,
no PDK/protected file was edited, and no GF180 work was performed. A future
candidate requires exact cached five-box evidence, preserved met1.6 five,
non-slow regression results, and a fresh different-role audit ACCEPT.
