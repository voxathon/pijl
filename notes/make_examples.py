"""Regenerate notes/example-d-latch.json (+ dl-top): a gated-NAND D latch macro.

    PIJL_DATA=/tmp/d PYTHONPATH=src python notes/make_examples.py
"""
import json, os, sys
from pathlib import Path

sys.path.insert(0, "src")
from pijl.project import Project            # noqa: E402
from pijl.snapshot import Snapshot          # noqa: E402
from pijl.storage import MacroStore, encode # noqa: E402

p = Project.open("demo")
st = MacroStore(p.macros_dir)
O = lambda u, i: ("p", u, False, i)         # noqa: E731
I = lambda u, i: ("p", u, True, i)          # noqa: E731
w = lambda a, b: (a, b, (), None, None)     # noqa: E731

parts = {1: ("IN", "d", 0, 300, {}), 2: ("IN", "en", 0, 150, {}),
         3: ("NAND", "", 100, 300, {}), 4: ("NAND", "", 200, 300, {}),
         5: ("NAND", "", 200, 150, {}), 6: ("NAND", "", 100, 150, {}),
         7: ("OUT", "q", 300, 300, {}), 8: ("OUT", "nq", 300, 150, {})}
wires = {1: w(O(1, 0), I(3, 0)), 2: w(O(2, 0), I(3, 1)), 3: w(O(2, 0), I(6, 0)),
         4: w(O(3, 0), I(6, 1)), 5: w(O(3, 0), I(4, 0)), 6: w(O(6, 0), I(5, 1)),
         7: w(O(4, 0), I(5, 0)), 8: w(O(5, 0), I(4, 1)), 9: w(O(4, 0), I(7, 0)),
         10: w(O(5, 0), I(8, 0))}
st.save("d-latch", Snapshot(parts, wires), title="d latch")

from pijl.engine import Engine              # noqa: E402
eng = Engine("demo")
wrap = Snapshot({1: ("IN", "d", 0, 100, {}), 2: ("IN", "en", 0, 0, {}),
                 3: ("macro:d-latch", "", 150, 50, {}),
                 4: ("OUT", "q", 300, 100, {}), 5: ("OUT", "nq", 300, 0, {})},
                {1: w(O(1, 0), I(3, 0)), 2: w(O(2, 0), I(3, 1)),
                 3: w(O(3, 0), I(4, 0)), 4: w(O(3, 1), I(5, 0))})
st.save("dl-top", wrap, eng.catalog, title="dl top")

out = Path("notes")
for id, title in (("d-latch", "d latch"), ("dl-top", "dl top")):
    if id == "d-latch":
        snap, types = Snapshot(parts, wires), None
    else:
        snap, types = wrap, eng.catalog
    (out / f"example-{id}.json").write_text(json.dumps(encode(snap, types, title)) + "\n")
print("wrote notes/example-*.json")
