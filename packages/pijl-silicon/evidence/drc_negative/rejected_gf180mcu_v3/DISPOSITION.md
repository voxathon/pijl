# GF180 v3 candidates: EVIDENCE-ONLY NOT READY

Nine uncommitted width/spacing/area candidates for Metal3, Metal4 and Metal5 were
rejected.  No v3 GDS, generator, manifest or fixture test is committed.  The nine
installed-Magic logs (the complete first sequential fail-closed run)  in this directory preserve the rejection observations; they
are not passing evidence and must not be reused as valid fixture observations.
A second sequential diagnostic run reproduced the same classifications before
the Wake1317 no-fresh-Magic instruction; its duplicate logs were discarded.
No Magic was launched after that instruction.

| candidate | pijl rule count | Magic observations | disposition |
|---|---:|---|---|
| GF180_M3_1_WIDTH_V3 | M3.1 = 1 | MT30.1 = 2 | wrong rule and extra box |
| GF180_M3_2A_SPACING_V3 | M3.2 = 1 | MT30.1 = 5, MT30.2 = 1 | extra rule classes/boxes; fail-closed count mismatch |
| GF180_M3_3_AREA_V3 | M3.4 = 1 | MT30.1 = 2 | wrong rule and extra box |
| GF180_M4_1_WIDTH_V3 | M4.1 = 1 | no Magic violations | intended rule not independently caught |
| GF180_M4_2A_SPACING_V3 | M4.2 = 1 | no Magic violations | intended rule not independently caught |
| GF180_M4_3_AREA_V3 | M4.4 = 1 | no Magic violations | intended rule not independently caught |
| GF180_MT_1_WIDTH_V3 | MT.1 = 1 | no Magic violations | intended rule not independently caught |
| GF180_MT_2A_SPACING_V3 | MT.2a = 1 | no Magic violations | intended rule not independently caught |
| GF180_MT_3_AREA_V3 | MT.4 = 1 | no Magic violations | intended rule not independently caught |

The committed valid GF180 coverage remains v1=8 plus v2=6.  Creating another
valid batch requires independently cached Magic observations for the exact new
geometry or permission for a fresh sequential Magic run.  This is not a stage,
parity, freeze, acceptance, or proctor-sign-off claim.
