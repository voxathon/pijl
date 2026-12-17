#!/usr/bin/env python3
"""Independent Magic DRC oracle with explicit clean/known-error controls.

Magic is a separate process.  A zero process status is never treated as a
pass: Tcl END, loaded cell, technology, selected DRC style and diagnostic
counts are checked.  Both controls explicitly use ``drc(fast)``; this is a
recorded bare-cell control scope, not a reason filter.  The separate
``compare_cell_drc.py`` comparator continues to use ``drc(full)``.  The
known-error control uses explicit Magic internal units: ``box`` otherwise
uses the technology-dependent lambda grid.  Coordinates retain internal units
and nm computed using Magic's own CIF scale.
"""
from __future__ import annotations
import argparse, base64, json, os, re, subprocess, tempfile
from decimal import Decimal
from pathlib import Path
from typing import Any, Sequence
from environment import FAMILIES, INSTALLED, variant_root
from magic_probe import gds_path, magicrc_path
MARK = "PIJL_ORACLE_DRC_"
DRC_STYLE = "drc(fast)"
NEGATIVE_BOX = (0, 0, 20, 10)
class MagicDRCError(RuntimeError):
    pass

def _marker(line: str, key: str) -> str | None:
    prefix = MARK + key + " "
    return line[len(prefix):].strip() if line.startswith(prefix) else None

def _single(output: str, key: str) -> str | None:
    vals = [_marker(line, key) for line in output.splitlines()]
    vals = [v for v in vals if v is not None]
    if len(vals) != 1:
        raise MagicDRCError(f"expected one {key} marker, got {len(vals)}")
    return vals[0]

def _whys(output: str) -> list[str]:
    vals = []
    for line in output.splitlines():
        v = _marker(line, "WHY")
        if v is not None:
            fields = v.split()
            if len(fields) != 1:
                raise MagicDRCError(f"WHY has {len(fields)} fields")
            vals.append(base64.b64decode(fields[0], validate=True).decode())
    return vals

def _boxes(output: str) -> list[tuple[int, int, int, int]]:
    out = []
    for line in output.splitlines():
        v = _marker(line, "BOX")
        if v is not None:
            if not re.fullmatch(r"(?:-?\d+ ){3}-?\d+", v):
                raise MagicDRCError(f"bad box {v!r}")
            out.append(tuple(map(int, v.split())))
    return out

def script(gds: Path | None, top: str, negative: bool) -> str:
    if gds is not None:
        setup = f"gds read {{{gds}}}\nload {{{top}}}\n"
    else:
        # Do not use lambda units here.  GF180's magicrc selects a lambda grid
        # ten times coarser than sky130/IHP's, so the same numeric box would
        # otherwise be a legal 1.0 x 0.5 um rectangle only on GF180.
        setup = f'''cellname rename (UNNAMED) {top}
load {top}
units internal
box 0 0 20 10
paint m1
puts "{MARK}GEOMETRY [box values]"
select top cell
save {top}
'''
    return f'''proc oracle_b64 {{s}} {{ return [binary encode base64 -maxlen 0 [encoding convertto utf-8 $s]] }}
puts "{MARK}BEGIN"
puts "{MARK}TECH [tech name]"
puts "{MARK}CIF_SCALE [cif scale out]"
drc style {DRC_STYLE}
puts "{MARK}STYLE [drc list style]"
{setup}select top cell
load {top}
puts "{MARK}LOADED [cellname list self]"
select top cell
puts "{MARK}EXTENT [box values]"
drc check
set oracle_dict [drc listall why]
set oracle_box_count 0
dict for {{oracle_message oracle_coords}} $oracle_dict {{ incr oracle_box_count [llength $oracle_coords] }}
puts "{MARK}COUNT $oracle_box_count"
puts "{MARK}WHY_COUNT [dict size $oracle_dict]"
dict for {{oracle_message oracle_coords}} $oracle_dict {{
    foreach oracle_box $oracle_coords {{
        if {{[llength $oracle_box] != 4}} {{ error "unexpected DRC box" }}
        puts "{MARK}WHY [oracle_b64 $oracle_message]"
        puts "{MARK}BOX [join $oracle_box {{ }}]"
    }}
}}
puts "{MARK}END ok"
quit -noprompt
'''

def run_magic(family: str, *, negative: bool = False,
              pdk_root: Path = Path(os.environ.get("PDK_ROOT", "/opt/pdks")),
              magic: str = "/usr/local/bin/magic", timeout_s: int = 240) -> dict[str, Any]:
    item = INSTALLED[family]
    top = item["nand"] if not negative else "pijl_oracle_drc_negative"
    gds = None if negative else gds_path(pdk_root, family)
    rcfile = magicrc_path(pdk_root, family)
    if not Path(magic).is_file() or not rcfile.is_file() or (gds is not None and not gds.is_file()):
        raise MagicDRCError(f"required Magic/PDK input missing for {family}")
    env = dict(os.environ)
    env["PDK_ROOT"] = str(variant_root(pdk_root, family).parent)
    with tempfile.TemporaryDirectory(prefix="pijl-oracle-drc-") as temp:
        work = Path(temp)
        source = script(gds, top, negative)
        (work / "oracle.tcl").write_text(source)
        command = [magic, "-dnull", "-noconsole", "-rcfile", str(rcfile)]
        p = subprocess.run(command, input=source, text=True, stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, cwd=work, env=env,
                           timeout=timeout_s, check=False)
        return parse_result(family, top, negative, command, p.returncode,
                            p.stdout, str(gds) if gds else None, str(rcfile))

def parse_result(family: str, top: str, negative: bool, command: list[str],
                 returncode: int, output: str, gds: str | None,
                 rcfile: str) -> dict[str, Any]:
    if returncode != 0:
        raise MagicDRCError(f"Magic exited {returncode}: {output[-4000:]}")
    if _single(output, "END") != "ok":
        raise MagicDRCError("Magic did not reach END")
    tech = _single(output, "TECH")
    if tech != INSTALLED[family]["variant"]:
        raise MagicDRCError(f"unexpected technology {tech}")
    style = _single(output, "STYLE")
    if style != DRC_STYLE:
        raise MagicDRCError(f"unexpected DRC style {style}; expected {DRC_STYLE}")
    scale = Decimal(_single(output, "CIF_SCALE"))
    if scale <= 0:
        raise MagicDRCError("nonpositive CIF scale")
    count_text = _single(output, "COUNT")
    if not count_text.isdigit():
        raise MagicDRCError("invalid DRC count")
    count = int(count_text)
    why_count = _single(output, "WHY_COUNT")
    if not why_count.isdigit():
        raise MagicDRCError("invalid DRC rule count")
    messages = _whys(output)
    boxes = _boxes(output)
    if len(messages) != count or len(boxes) != count:
        raise MagicDRCError(f"count {count}, messages {len(messages)}, boxes {len(boxes)}")
    if _single(output, "LOADED") != top:
        raise MagicDRCError("wrong loaded cell")
    extent = tuple(map(int, _single(output, "EXTENT").split()))
    if len(extent) != 4:
        raise MagicDRCError("invalid extent")
    if negative:
        geometry_text = _single(output, "GEOMETRY")
        if not re.fullmatch(r"(?:-?\d+ ){3}-?\d+", geometry_text):
            raise MagicDRCError(f"bad known-error geometry {geometry_text!r}")
        geometry = tuple(map(int, geometry_text.split()))
        if geometry != NEGATIVE_BOX or extent != NEGATIVE_BOX:
            raise MagicDRCError(
                f"known-error control was not the requested 20 x 10 internal-unit "
                f"rectangle: geometry={geometry}, extent={extent}")
    violations = [{"message": m, "internal_box": list(b),
                   "box_nm": [str(Decimal(v) * scale * 1000) for v in b]}
                  for m, b in zip(messages, boxes)]
    clean = count == 0
    return {"family": family, "top": top, "control": "known_error" if negative else "real_cell",
            "command": command, "returncode": returncode, "technology": tech,
            "drc_style": style,
            "gds": gds, "magicrc": rcfile, "cif_scale_um_per_internal_unit": str(scale),
            "drc_count": count, "clean": clean, "expected_clean": not negative,
            "passed": (not clean) if negative else clean, "loaded_marker": top,
            "extent_internal": list(extent), "violations": violations, "magic_output": output}

def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--pdk-root", default=os.environ.get("PDK_ROOT", "/opt/pdks"))
    group = ap.add_mutually_exclusive_group(required=True)
    group.add_argument("--pdk", choices=FAMILIES)
    group.add_argument("--all", action="store_true")
    ap.add_argument("--negative", action="store_true")
    ap.add_argument("--evidence-dir", type=Path, required=True)
    ap.add_argument("--timeout", type=int, default=240)
    args = ap.parse_args(argv)
    results = []
    for family in (FAMILIES if args.all else (args.pdk,)):
        for negative in ((False, True) if not args.negative else (True,)):
            try:
                result = run_magic(family, negative=negative, timeout_s=args.timeout,
                                   pdk_root=Path(args.pdk_root))
            except Exception as exc:
                result = {"family": family, "control": "known_error" if negative else "real_cell",
                          "passed": False, "error": str(exc)}
            results.append(result)
    args.evidence_dir.mkdir(parents=True, exist_ok=True)
    for result in results:
        stem = f"{result['family']}-{result['control']}"
        (args.evidence_dir / f"{stem}.json").write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
        if result.get("magic_output") is not None:
            (args.evidence_dir / f"{stem}.magic.log").write_text(result["magic_output"])
    print(json.dumps(results, indent=2, sort_keys=True))
    return 0 if results and all(r.get("passed") is True for r in results) else 1
if __name__ == "__main__":
    raise SystemExit(main())
