# Bounded GF180 shared-tri-state-net investigation

Base: current main after `a837be3e85`; independent deck generated without
importing simulator code. Two installed `gf180mcu_fd_sc_mcu7t5v0__bufz_1`
instances shared one Y node with typical models and 1.8 V supplies.

Persistent ngspice 20%/80% digitization for
`(a,ea,b,eb) = (0,0,0,0),(1,0,0,0),(0,1,0,0),(1,1,0,0),(0,0,1,1),(1,1,0,1),(1,1,1,1)`:
`X,X,0,1,1,0,1`; measured Y volts
`0.8993122,0.8993013,0.01053239,1.783807,1.798941,0.1888446,1.798944`.

Original mapped net resolver returns X whenever driver strings differ, so a
real `0` plus `Z` (or `1` plus `Z`) is falsely X. The owned correction filters
only Z, retains explicit X for driven disagreement, and leaves all-Z as Z.

Persistent full-history parity is **not** claimed. A separate pre-existing
zero-delta behavior remains: a `bufz` driven high then simultaneously disabled
with I=0 returns low rather than Z. The existing focused test explicitly
preserves that behavior. Simultaneous enable/data changes are split into two
engine phases; the intermediate phase can back-drive the disabled output.
Changing that storage/event behavior is outside this bounded correction and
was not hidden by editing the old regression.
