"""Append-only sta036f sky130 native-model resolution and fail-closed controls."""
from __future__ import annotations
import hashlib
import json
import re
from pathlib import Path

SKY130_MODELS = {
    "sky130_fd_pr__nfet_01v8": "nmos",
    "sky130_fd_pr__pfet_01v8_hvt": "pmos",
}
SKY130_SPICE = Path("/opt/pdks/sky130A/libs.ref/sky130_fd_pr/spice")
SKY130_TT = Path("/opt/pdks/sky130A/libs.tech/ngspice/corners/tt.spice")


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def dump(path, value):
    Path(path).write_text(json.dumps(value, indent=2, sort_keys=True, allow_nan=False) + "\n")


def assert_balanced_subckts(lines):
    stack = []
    for number, line in enumerate(lines, 1):
        fields = line.split()
        if not fields:
            continue
        directive = fields[0].lower()
        if directive == ".subckt":
            if len(fields) < 2:
                raise ValueError(f"missing subcircuit name at deck line {number}")
            stack.append((fields[1], number))
        elif directive == ".ends":
            if not stack:
                raise ValueError(f"unmatched .ends at deck line {number}")
            name, opened = stack.pop()
            if len(fields) > 1 and fields[1].lower() != name.lower():
                raise ValueError(f".ends {fields[1]} at deck line {number} closes {name} from line {opened}")
    if stack:
        raise ValueError(f"unclosed subcircuits: {stack}")


def sky130_model_resolution(sub, tt_text=None, sources=None):
    """Resolve extracted names only through declarations shipped in the tt corner."""
    tt_text = SKY130_TT.read_text() if tt_text is None else tt_text
    includes = []
    for line in tt_text.splitlines():
        fields = line.split()
        if fields and fields[0].lower() == ".include" and len(fields) == 2:
            includes.append((SKY130_TT.parent / fields[1].strip('"')).resolve())
    models = []
    for number, line in enumerate(sub.splitlines(), 1):
        fields = line.split()
        if fields and fields[0].lower().startswith("x") and len(fields) >= 6 and fields[5] in SKY130_MODELS:
            models.append(fields[5])
        elif fields and fields[0].lower().startswith("x") and len(fields) >= 6 and fields[5].startswith("sky130_fd_pr__"):
            raise ValueError(f"unsupported extracted sky130 model at line {number}: {fields[5]}")
    if not models:
        raise ValueError("no supported extracted sky130 devices")
    if len(set(models)) != len(SKY130_MODELS):
        raise ValueError(f"expected both nmos and pmos families, got {models}")
    resolution = {}
    for model in sorted(set(models)):
        source = SKY130_SPICE / f"{model}__tt.pm3.spice"
        if source.resolve() not in includes:
            raise ValueError(f"{model} source is not included by installed tt: {source}")
        text = source.read_text() if sources is None else sources[model]
        wrapper = re.search(r"^\.subckt\s+" + re.escape(model) + r"\s+d\s+g\s+s\s+b\s*$", text, re.M)
        if not wrapper:
            raise ValueError(f"missing native wrapper declaration: {model}")
        end = re.search(r"^\.ends(?:\s|$)", text[wrapper.end():], re.M)
        if not end:
            raise ValueError(f"unclosed native wrapper declaration: {model}")
        body = text[wrapper.end():wrapper.end() + end.start()]
        native = re.search(r"^m\S+\s+d\s+g\s+s\s+b\s+" + re.escape(model) + r"__model(?:\s|$)", body, re.M)
        if not native:
            raise ValueError(f"missing native binned device: {model}")
        bins = re.findall(r"^\.model\s+" + re.escape(model) + r"__model\.\d+\s+([np]mos)\s*$", body, re.M)
        if not bins or set(bins) != {SKY130_MODELS[model]}:
            raise ValueError(f"invalid model bins for {model}: {len(bins)} {set(bins)}")
        if not re.search(r"^\.param\s+l\s*=\s*1\s+w\s*=\s*1\s+.*\bmult\s*=\s*1\s*$", body, re.M):
            raise ValueError(f"missing native geometry/default parameter scope: {model}")
        resolution[model] = {
            "source": str(source),
            "source_sha256": sha(source),
            "included_by": str(SKY130_TT),
            "included_by_sha256": sha(SKY130_TT),
            "native_wrapper": model,
            "bin_count": len(bins),
            "model_type": SKY130_MODELS[model],
        }
    return resolution


def sky130_dimension(value, name, line_number):
    """Native PDK wrappers take scaled numeric l/w; a trailing u is not a unit."""
    match = re.fullmatch(r"([0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:e[+-]?[0-9]+)?u", value, re.I)
    if not match:
        raise ValueError(f"{name} at line {line_number} must be numeric micrometres with one trailing u: {value}")
    converted = value[:-1]
    if float(converted) <= 0:
        raise ValueError(f"nonpositive {name} at line {line_number}")
    return converted


def rewrite_sky130_extracted(sub, resolution=None):
    resolution = sky130_model_resolution(sub) if resolution is None else resolution
    out = []
    devices = []
    for number, line in enumerate(sub.splitlines(), 1):
        fields = line.split()
        if fields and fields[0].lower() == ".subckt":
            if len(fields) < 3:
                raise ValueError(f"malformed extracted subcircuit at line {number}")
            out.append(".subckt " + fields[1] + "_MODELLED " + " ".join(fields[2:]))
            continue
        if fields and fields[0].startswith("X") and not fields[0].startswith("XM"):
            raise ValueError(f"unexpected extracted instance at line {number}: {fields[0]}")
        if fields and fields[0].startswith("XM"):
            if len(fields) < 8 or fields[5] not in resolution:
                raise ValueError(f"malformed/unsupported sky130 device at line {number}")
            converted = {}
            seen = set()
            for token in fields[6:]:
                if "=" not in token:
                    raise ValueError(f"malformed device parameter at line {number}: {token}")
                key, value = token.split("=", 1)
                key = key.lower()
                if key in seen:
                    raise ValueError(f"duplicate device parameter at line {number}: {key}")
                seen.add(key)
                if key in ("l", "w"):
                    converted[key] = key + "=" + sky130_dimension(value, key, number)
            if set(converted) != {"l", "w"}:
                raise ValueError(f"missing l/w at line {number}")
            parameters = [converted.get(token.split("=", 1)[0].lower(), token) for token in fields[6:]]
            out.append(" ".join(fields[:6] + parameters))
            devices.append(fields[5])
            continue
        out.append(line)
    assert_balanced_subckts(out)
    return out, {
        "method": "installed-native-wrappers; numeric scaled l/w; no copied bins; no ng_nomodcheck",
        "devices": devices,
        "models": resolution,
    }


MINIMAL_SUB = """* control
.subckt inverter VGND VPWR Y A VNB VPB
XM0 Y A VGND VNB sky130_fd_pr__nfet_01v8 ad=0.169p pd=1.82u as=0.169p ps=1.82u w=0.65u l=0.15u
XM1 Y A VPWR VPB sky130_fd_pr__pfet_01v8_hvt ad=0.26p pd=2.52u as=0.26p ps=2.52u w=1u l=0.15u
.ends
"""


def controls(root):
    root = Path(root)
    actual = root / "controls-input.spice"
    sub = actual.read_text() if actual.exists() else MINIMAL_SUB
    resolved = sky130_model_resolution(sub)
    rewritten, report = rewrite_sky130_extracted(sub, resolved)
    text = "\n".join(rewritten)
    assert "XM0 Y A VGND VNB sky130_fd_pr__nfet_01v8 " in text
    assert "w=0.65 l=0.15" in text and "w=1 l=0.15" in text
    assert "w=0.65u" not in text and "l=0.15u" not in text
    assert ".subckt inverter_MODELLED VGND VPWR Y A VNB VPB" in text
    assert_balanced_subckts(rewritten)
    checks = []

    def check(name, fn):
        try:
            fn()
        except (ValueError, AssertionError):
            checks.append({"name": name, "rejected": True})
        else:
            raise AssertionError("control was not rejected: " + name)

    check("unknown-model", lambda: sky130_model_resolution(sub.replace("sky130_fd_pr__pfet_01v8_hvt", "sky130_fd_pr__pfet_01v8")))
    check("missing-wrapper", lambda: sky130_model_resolution(sub, sources={m: "* none\n" for m in SKY130_MODELS}))
    missing = "\n".join(x for x in SKY130_TT.read_text().splitlines() if "pfet_01v8_hvt__tt.pm3.spice" not in x) + "\n"
    check("missing-tt-include", lambda: sky130_model_resolution(sub, tt_text=missing))
    check("missing-l", lambda: rewrite_sky130_extracted(sub.replace(" l=0.15u", "", 1), resolved))
    check("bad-w-unit", lambda: rewrite_sky130_extracted(sub.replace("w=0.65u", "w=0.65um"), resolved))
    check("duplicate-l", lambda: rewrite_sky130_extracted(sub.replace(" l=0.15u", " l=0.15u l=0.15u", 1), resolved))
    check("unexpected-instance", lambda: rewrite_sky130_extracted(sub.replace("XM0", "XBAD", 1), resolved))
    check("unmatched-ends", lambda: assert_balanced_subckts(rewritten + [".ends"]))
    check("unclosed-subckt", lambda: assert_balanced_subckts([x for x in rewritten if not x.lower().startswith(".ends")]))
    check("mismatched-ends", lambda: assert_balanced_subckts([".subckt a x", ".ends b"]))
    result = {
        "status": "pass",
        "positive": {"models": resolved, "rewritten_lines": rewritten, "rewrite": report},
        "negative_controls": checks,
        "ng_nomodcheck": False,
    }
    dump(root / "controls.json", result)
    print(json.dumps({"controls": len(checks), "status": "pass"}, indent=2))
    return result
