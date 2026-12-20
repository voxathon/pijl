# sky130 v2 batch 7 disposition

Append-only continuation from exact main `4cbb322576775be6514f421d2d3ff772522c7b6c`.
Two new source-rule controls were admitted: `met1.1` and `met2.1` (minimum Metal1
and Metal2 width). Fresh installed Magic 8.3.715 and fresh pijl DRC independently
report exactly one same-rule violation with exact box agreement and no extras.
Magic slot 1 of 2 was used sequentially under `ulimit -v 2097152`, `PDK_ROOT=/opt/pdks`,
with the existing 300-second bound. Evidence-only; no stage, parity, freeze, or
sign-off claim.

Admitted controls:

* `SKY130_MET1_1_WIDTH_V2`: both tools exactly one `met1.1`, `[0,0,130,700]`.
* `SKY130_MET2_1_WIDTH_V2`: both tools exactly one `met2.1`, `[0,0,130,700]`.

Rejected candidates (not present in final generator/manifest/GDS/report):

* `capm.3`: pijl one box `[100,140,100,1140]`; Magic four split surround boxes.
* `diff/tap.1`: pijl one `[0,0,140,1000]`; Magic multiple width/surround classes.
* `photo.2`/`photo.3`: isolated photo markers produced source/deep-Nwell extras;
  no exact one-rule pair was admitted.
* `mcon.1`: pijl expanded the isolated contact image and emitted no violation.
* `mcon.2`: pijl emitted two spacing fragments, not one exact violation.
* `capm.2a`: pijl no violation; Magic `capm.11` unrelated-Metal3 violations.
* `met1.4`: pijl no violation; Magic two `li.6` area boxes.
* `magic.480`: pijl no violation.
* `met3.4`: pijl `met3.2` spacing extras rather than the intended overlap.
* `li.6`: pijl `li.6` plus `li.6#2`; Magic two `li.6` boxes.
* `li.7`: both tools empty with the tested marker geometry.
* `difffill` and isolated plain-LI area alternatives were rejected for duplicate
  area classes; `via2` alias width was not source-rule-isolated.

Only geometry was changed during candidate exploration. Shared/product code,
historical v1/v2 fixtures, other PDKs, oracle material, scores and ledgers are
untouched. No skips or xfails were introduced.
