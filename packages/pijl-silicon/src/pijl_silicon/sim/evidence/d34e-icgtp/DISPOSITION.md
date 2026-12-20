# WIP GF180 icgtp power-up disposition (evidence only, no product correction)

Base `8902d251f0e8abfd3f89e3ce85f0bb6ac5ddaa85` (main at probe creation).
`PDK_ROOT=/opt/pdks`; GF180 variant `gf180mcuA`, Ciel hash
`354ca965b3ea7bc881dc849e27f00d1e1d7a2376`.

Focused request follows `sim/2bdf` `e45040b3f8`: GF180
`gf180mcu_fd_sc_mcu7t5v0__icgtp_1`, binary events 100/110/000/100/000 as
`CLK,E,TE`, 100 ns periods and one 80 ns sample per event. No waveform,
timing, stage, convergence-family or parity claim.

Independent real-PDK command (ordinary ngspice operating point, real transistor
netlist/models, no product code in the reference process):

    OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PDK_ROOT=/opt/pdks \
      PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src:oracle \
      UV_PROJECT_ENVIRONMENT=/tmp/pijl-sim-d34e-venv \
      uv run --project ../.. --frozen --group dev python \
      src/pijl_silicon/sim/evidence/d34e-icgtp/probe.py

Fresh reference was valid (`ngspice returncode=0`, all 45 numeric observations).
Raw deck/stdout/command and parsed candidate/reference/comparison are bound in
this directory. Internal reference observations use `xdut.<net>`; the comparison
metadata is normalized to the candidate's net labels only, with no measured
voltage changed.

At event 0 (`CLK=1,E=0,TE=0`) ngspice's operating point selects `net53=1.8 V`,
`QD~0 V`, `Q~0 V`; candidate retains `net53/QD/Q=X`. Event 2 has complete
`net53=1,QD=0,d3=1,Q=0` agreement.

The active output loop explains the first difference. At CLK=1, NCK=0 and CK=1,
so input-latch pass devices MI82/MI91 and MU16/MI90 are off. QD/net53 is a
cross-coupled active inverter loop; Q is d3's inverter output. Direct switch
state enumeration gives both physical consistent outcomes: `net53=0,QD=1,Q=1`
and `net53=1,QD=0,Q=0`. Enumerating input-latch-only states `net50/net61/net58`
leaves all Q branches X. The raw detailed 64-hypothesis diagnostic is not
needed for this conclusion; the two net53 seeds are the reduced control.

This means the default ngspice zero is not by itself a sound reason to discard
the opposite stored state. No product correction is yet established. The WIP
remaining control is an independently generated real-PDK deck with only the
initial net53/QD state reversed (and/or separate `.nodeset` versus `.ic`
controls), then preservation/hold/release history. If both are valid, X must be
preserved and the exact strict Q mismatch is an oracle power-up-selection
limitation; if only one is valid, the next correction must concern state
enumeration, not force the observed zero.

Baseline non-slow suite before evidence: **67 passed, 64 deselected, 0 failed**
in 5.85 s. Probe script is additive evidence/debugging only; no product,
oracle, PDK, frozen/protected or strict-comparator edits. No WE=X semantics,
unknown/Z propagation or prior evidence altered. Different-role review is
required before any publication.
