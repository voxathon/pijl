"""Wake1556 full default-flow diagnostic for the one joint trunk candidate.

Wraps only _route_once terminal selection.  Negotiation accounting, history,
rip-up, final geometry/connectivity gate and the production probe are shared
with the baseline.  This runner is evidence-only and has no effect on imports
outside this process.
"""
from __future__ import annotations
import os
from pathlib import Path
import runpy

import pijl_silicon.route as route

original = route._route_once


def selected(*args, **kwargs):
    name = kwargs.get("only_net")
    if name == "VPWR":
        kwargs.update(joint_root=("PIN", "VPWR"),
                      joint_first=("half_adder/5", "VPWR"),
                      joint_target=None)
    elif name == "__port/half_adder/1/0":
        kwargs.update(joint_root=("PIN", "a"),
                      joint_first=("half_adder/8", "A"),
                      joint_target=None)
    return original(*args, **kwargs)


route._route_once = selected
os.environ.setdefault("PROBE_ITERS", "2")
runpy.run_path(str(Path(__file__).with_name("_wake1323_f9ea_probe.py")),
               run_name="__main__")
