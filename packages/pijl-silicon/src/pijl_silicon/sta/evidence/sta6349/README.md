# Bounded STA correction disposition (sta/6349)

This is diagnostic evidence only: no stage, parity, freeze, RV32E, score, or
sign-off claim. No Magic was run. The forbidden GF180 `inv_1` output-slew case
was not run or diagnosed. Sky130 model-loading and physical-VGND failures are
unchanged and are not passes.

## Exact non-forbidden comparisons

Both candidate and restored-baseline calculations used the existing sta036f
extracted-device+RC decks, GF180 NAND2/A1 and IHP NAND2/A, and the predeclared
**10% relative OR 5 ps absolute** tolerance. The candidate STA was regenerated
from the existing aligned RC/design at the same input slew and 1 fF output load;
the existing ngspice references were reused. `compare()` was called with
`selected_output=y`, repairing only that transient harness input.

At candidate `ffdfad9cbb` (characterized-span to physical-30--70 conversion):

* IHP: **6/6 pass** (baseline 4/6); output slews became 13.408331156393443 ps
  versus 12.367619005025517 ps reference and 12.57966430919987 ps versus
  9.2078280952909735 ps reference.
* GF180: **0/6 pass**, unchanged from baseline. Selected A1 path delays were
  201.17021563693882 / 306.7174192536309 ps versus 160.17801202846792 /
  213.10262060814992 ps; output slews 111.85939522212065 /
  191.19148589241001 ps versus 87.01995129282344 / 123.0867579338944 ps;
  cell delays 177.1947998181176 / 241.7420034348096 ps versus
  160.14668494125115 / 213.0683936702184 ps.

The candidate was **reverted**, not handed off as validated: the complete
owned suite had 71 passed and 2 failed, including a real Sky130/OpenSTA slew
regression (candidate 10.471288742621843 ps versus established 15.706932172 ps)
and the pre-existing physical-VGND failure. A single span rule is therefore not
consistent with the existing independent OpenSTA convention. No tolerance or
check was weakened.

## Restored baseline

Product and tests were restored byte-for-byte to `ffdfad9cbb^`. The two
`restored-baseline-comparison.json` files confirm GF180 **0/6** and IHP **4/6**
at the unchanged tolerance; all original REDs remain in sta036f. The next STA
investigation must reconcile OpenSTA's slew reporting convention with physical
30--70 before changing product behavior, and must separately localize the
GF180 A1 delay/slew mismatch without substituting the unrelated critical A2
path.
