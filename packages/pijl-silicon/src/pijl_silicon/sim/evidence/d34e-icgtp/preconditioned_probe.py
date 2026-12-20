"""Strict real-cell control: explicit low-clock phase before icgtp power-up."""
import json
from pathlib import Path

from pijl_silicon.sim.transient import sequential_events, compare_transient_levels
from ngspice_transient import reference

FAMILY = "gf180mcu"
CELL = f"{FAMILY}_fd_sc_mcu7t5v0__icgtp_1"
EVENTS = [
    {"CLK": 0, "E": 0, "TE": 0}, {"CLK": 1, "E": 0, "TE": 0},
    {"CLK": 1, "E": 1, "TE": 0}, {"CLK": 0, "E": 0, "TE": 0},
    {"CLK": 1, "E": 0, "TE": 0}, {"CLK": 0, "E": 0, "TE": 0},
]
OBSERVATIONS = {"Q": "Q", "net53": "net53", "QD": "QD", "d3": "d3",
                "net50": "net50", "net61": "net61", "net58": "net58",
                "net033": "net033", "net062": "net062"}
OUT = Path(__file__).resolve().parent / "preconditioned"
REF_OBSERVATIONS = tuple((name, node if node == "Q" else "xdut." + node)
                         for name, node in OBSERVATIONS.items())
candidate = sequential_events(FAMILY, CELL, EVENTS, OBSERVATIONS,
                              sample_offsets_s=[80e-9], event_period_s=100e-9,
                              pdk_root="/opt/pdks")
report = reference(Path("/opt/pdks"), FAMILY, CELL, ("CLK", "E", "TE"),
                   EVENTS, REF_OBSERVATIONS, sample_offsets_s=[80e-9],
                   event_period_s=100e-9, timeout_s=240, evidence=OUT / "raw")
# The physical node labels differ only by XDUT hierarchy. Preserve that fact in
# the original deck/log and align the metadata for the unmodified strict comparator.
report["observations"] = candidate["observations"]
comparison = compare_transient_levels(candidate, report, low_volts=0.36, high_volts=1.44)
for name, value in (("candidate", candidate), ("reference", report),
                    ("comparison", comparison)):
    (OUT / f"{name}.json").write_text(json.dumps(value, indent=2) + "\n")
print("reference valid:", report["valid"])
print("strict samples/mismatches/agree:", comparison["sample_count"],
      comparison["mismatch_count"], comparison["all_levels_match"])
print("mismatches:", [(item["event"], item["pin"], item["switch"], item["reference_level"])
                      for item in comparison["mismatches"]])
