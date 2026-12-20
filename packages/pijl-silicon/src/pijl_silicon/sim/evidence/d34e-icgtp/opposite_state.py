"""Independent ngspice initial-condition control for the two icgtp Q states."""
import hashlib
import json
import re
import subprocess
from pathlib import Path

from ngspice_transient import make_deck

ROOT = Path("/opt/pdks")
CELL = "gf180mcu_fd_sc_mcu7t5v0__icgtp_1"
OUT = Path(__file__).resolve().parent
OBS = (("Q", "Q"), ("net53", "xdut.net53"), ("QD", "xdut.QD"), ("d3", "xdut.d3"))
raw = (OUT / "raw" / "reference.cir").read_text()
base = make_deck(ROOT, "gf180mcu", CELL, ("CLK", "E", "TE"),
                 [{"CLK": 1, "E": 0, "TE": 0}], OBS,
                 sample_offsets_s=[80e-9], event_period_s=100e-9)[0]
# Preserve the ordinary controls but remove the multi-event measurement tail.
head = base.split(".control\n", 1)[0]
records = []
for label, net53 in (("ordinary", None), ("zero", 0.0), ("one", 1.8)):
    deck = head
    if net53 is not None:
        deck += f".ic v(xdut.net53)={net53:.17g}\n"
    deck += """.control
set noaskquit
run
meas tran M0 FIND v(Q) AT=8e-8
meas tran M1 FIND v(xdut.net53) AT=8e-8
meas tran M2 FIND v(xdut.QD) AT=8e-8
meas tran M3 FIND v(xdut.d3) AT=8e-8
quit
.endc
.end
"""
    directory = OUT / "raw" / label
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "reference.cir").write_text(deck)
    command = ["ngspice", "-b", str(directory / "reference.cir")]
    done = subprocess.run(command, text=True, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, check=False, timeout=120)
    text = done.stdout
    (directory / "ngspice.stdout.txt").write_text(text)
    values = {}
    for index, node in enumerate(("Q", "xdut.net53", "xdut.QD", "xdut.d3")):
        matches = re.findall(rf"^m{index}\s*=\s*([-+0-9.eE]+)\s*$", text, re.M | re.I)
        values[node] = float(matches[-1]) if matches else None
    records.append({"initialization": "ordinary" if net53 is None else f".ic net53={net53}",
                    "command": command, "returncode": done.returncode, "values": values,
                    "deck_sha256": hashlib.sha256(deck.encode()).hexdigest(),
                    "output_sha256": hashlib.sha256(text.encode()).hexdigest()})
    print(label, done.returncode, values)
(OUT / "opposite-state.json").write_text(json.dumps(records, indent=2) + "\n")
