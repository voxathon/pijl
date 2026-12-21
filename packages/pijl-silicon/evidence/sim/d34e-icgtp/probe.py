"""Temporary local reproduction; not used by the production engine."""
import json
from pathlib import Path
import numpy as np
from pijl_silicon.sim.netlist import Netlist, flatten
from pijl_silicon.sim.engine import SwitchSimulator, _STORAGE_FACTOR, INPUT_STRENGTH
from pijl_silicon.sim.transient import sequential_events, compare_transient_levels
from ngspice_transient import reference

family = "gf180mcu"
cell = f"{family}_fd_sc_mcu7t5v0__icgtp_1"
events = [
    {"CLK": 1, "E": 0, "TE": 0}, {"CLK": 1, "E": 1, "TE": 0},
    {"CLK": 0, "E": 0, "TE": 0}, {"CLK": 1, "E": 0, "TE": 0},
    {"CLK": 0, "E": 0, "TE": 0},
]
obs = {name: name for name in
       ("Q", "net53", "QD", "d3", "net50", "net61", "net58", "net033", "net062")}
ref_obs = tuple((label, node if node == "Q" else "xdut." + node)
                for label, node in obs.items())
cand = sequential_events(family, cell, events, obs, sample_offsets_s=[80e-9],
                         event_period_s=100e-9, pdk_root="/opt/pdks")
ref = reference(Path("/opt/pdks"), family, cell, ("CLK", "E", "TE"), events,
                ref_obs, sample_offsets_s=[80e-9], event_period_s=100e-9,
                evidence=Path(__file__).parent / "raw", timeout_s=240)
# The candidate's labels are flat netlist names; the reference deck requires
# hierarchical names. Preserve the exact label correspondence for comparison.
ref["observations"] = cand["observations"]
comp = compare_transient_levels(cand, ref, low_volts=.36, high_volts=1.44)
print("valid", ref["valid"], "errors", ref["errors"])
for i, (c, r) in enumerate(zip(cand["measured"], ref["measured"])):
    print(i, {n: (c["observed"][n]["value"],
                   r["samples"][0]["observed_volts"][n]) for n in obs})
print("COMPARISON", json.dumps(comp, indent=2))
sim = SwitchSimulator(flatten(Netlist.load(family, root="/opt/pdks"), cell))
for names in [(), ("net50", "net61", "net58"), ("net53", "QD", "d3"),
              ("net50", "net61", "net58", "net53", "QD", "d3")]:
    nodes = [sim._index[n] for n in names]
    branches = []
    for a in range(1 << len(nodes)):
        sim._stored = np.full(len(sim._index), 2, dtype=np.int8)
        sim._charge = np.zeros(len(sim._index))
        for bit, node in enumerate(nodes):
            sim._stored[node] = (a >> bit) & 1
            sim._charge[node] = _STORAGE_FACTOR * INPUT_STRENGTH
        s = sim._settle_switch(events[0])
        branches.append({n: s.nodes[n].value for n in
                         ("Q", "net50", "net61", "net58", "net53", "QD", "d3", "net033", "net062")})
    print("HYP", names, branches)
for name, data in (("candidate.json", cand), ("reference.json", ref),
                   ("comparison.json", comp)):
    (Path(__file__).parent / name).write_text(json.dumps(data, indent=2) + "\n")
