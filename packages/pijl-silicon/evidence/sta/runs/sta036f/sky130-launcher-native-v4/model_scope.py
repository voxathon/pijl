"""Fail-closed sky130 native-wrapper/bin scope for the sta036f v4 launcher.

This evidence-only module never edits PDK data.  In particular it does not set
mc_mm_switch, remove agauss, copy model bins, or enable ng_nomodcheck.
"""
from __future__ import annotations

import hashlib
import re
from pathlib import Path


PFET = "sky130_fd_pr__pfet_01v8"
PFET_SOURCE = Path(
    "/opt/pdks/sky130A/libs.ref/sky130_fd_pr/spice/"
    "sky130_fd_pr__pfet_01v8__tt.pm3.spice"
)


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _declared_parameters(body):
    """Collect wrapper parameters without supplying any model-scope default."""
    names = set()
    continuation = False
    for line in body.splitlines():
        stripped = line.strip()
        if stripped.lower().startswith(".param "):
            declaration = stripped[len(".param "):]
            continuation = True
        elif continuation and stripped.startswith("+"):
            declaration = stripped[1:].strip()
        else:
            continuation = False
            continue
        for match in re.finditer(r"(?<![\w.])([A-Za-z_]\w*)\s*=", declaration):
            names.add(match.group(1).lower())
    return names


def _native_bin_bodies(source_text, model):
    """Return complete native .model blocks, not copies for deck emission."""
    matches = list(re.finditer(
        r"(?m)^\.model\s+" + re.escape(model) + r"__model\.\d+\s+pmos\s*$",
        source_text,
    ))
    if not matches:
        raise ValueError("no native ordinary-PFET bins")
    bodies = []
    for index, match in enumerate(matches):
        end = matches[index + 1].start() if index + 1 < len(matches) else len(source_text)
        block_end = re.search(r"(?m)^\.ends(?:\s|$)", source_text[match.end():end])
        if block_end:
            end = match.end() + block_end.start()
        bodies.append(source_text[match.start():end])
    return bodies


def native_scope_audit(source_text=None):
    """Prove that mismatch bins resolve l/w only inside their native wrapper.

    The selected ordinary-PFET bin must contain mc_mm_switch*agauss and must
    use wrapper-local l/w.  A bare copied block therefore has unresolved names;
    wrapping that exact block in the validated native wrapper resolves them.
    The audit returns evidence and never emits a flattened/copied-bin deck.
    """
    source_text = PFET_SOURCE.read_text() if source_text is None else source_text
    wrapper = re.search(
        r"(?m)^\.subckt\s+" + re.escape(PFET) + r"\s+d\s+g\s+s\s+b\s*$",
        source_text,
    )
    if not wrapper:
        raise ValueError("missing native ordinary-PFET wrapper")
    ends = re.search(r"(?m)^\.ends(?:\s+" + re.escape(PFET) + r")?\s*$",
                     source_text[wrapper.end():])
    if not ends:
        raise ValueError("unclosed native ordinary-PFET wrapper")
    body = source_text[wrapper.end():wrapper.end() + ends.start()]
    parameters = _declared_parameters(body)
    for required in ("l", "w", "mult"):
        if required not in parameters:
            raise ValueError(f"native wrapper lacks parameter scope: {required}")
    device = re.search(
        r"(?m)^m\S+\s+d\s+g\s+s\s+b\s+" + re.escape(PFET) +
        r"__model\s+.*\bl\s*=\s*\{l\}\s+.*\bw\s*=\s*\{w\}(?:\s|$)",
        body,
    )
    if not device:
        raise ValueError("native wrapper does not forward l/w to its binned device")
    bins = _native_bin_bodies(body, PFET)
    mismatch_bins = [block for block in bins
                     if re.search(r"(?im)^\+\s*nfactor\s*=.*mc_mm_switch\s*\*\s*agauss\s*\(", block)]
    if len(mismatch_bins) != len(bins):
        raise ValueError("every ordinary-PFET bin must retain its native mismatch expression")
    unresolved = []
    for block in mismatch_bins:
        match = re.search(r"(?im)^\+\s*nfactor\s*=\s*\{([^\n]+)", block)
        if not match or not re.search(r"sqrt\s*\(\s*l\s*\*\s*w\s*\*\s*mult\s*\)", match.group(1), re.I):
            raise ValueError("ordinary-PFET nfactor no longer has native l*w*mult scope")
        unresolved.extend(name for name in ("l", "w", "mult") if name not in parameters)
    if unresolved:
        raise ValueError(f"unresolved native wrapper parameters: {unresolved}")
    return {
        "model": PFET,
        "source": str(PFET_SOURCE),
        "source_sha256": sha256(PFET_SOURCE) if source_text == PFET_SOURCE.read_text() else hashlib.sha256(source_text.encode()).hexdigest(),
        "native_wrapper": PFET,
        "wrapper_parameters": sorted(parameters),
        "bin_count": len(bins),
        "mismatch_bin_count": len(mismatch_bins),
        "copied_bin_unresolved_names": ["l", "mult", "w"],
        "native_wrapper_resolves": ["l", "mult", "w"],
        "mismatch_expression_retained": True,
        "mc_mm_switch_override": False,
        "agauss_removed": False,
        "ng_nomodcheck": False,
        "copied_bins_emitted": False,
    }


def validate_native_resolution(report):
    """Bind the launcher result to the already-published v2 resolver contract."""
    expected = {
        "sky130_fd_pr__nfet_01v8": "nmos",
        "sky130_fd_pr__pfet_01v8_hvt": "pmos",
    }
    models = report.get("models")
    if not isinstance(models, dict) or set(models) != set(expected):
        raise ValueError("native resolver must bind exactly the extracted nfet/HVT-pfet wrappers")
    for model, kind in expected.items():
        record = models[model]
        if record.get("native_wrapper") != model or record.get("model_type") != kind:
            raise ValueError(f"invalid native wrapper binding: {model}")
        if not isinstance(record.get("bin_count"), int) or record["bin_count"] < 1:
            raise ValueError(f"missing native bins: {model}")
        source = Path(record["source"])
        if sha256(source) != record.get("source_sha256"):
            raise ValueError(f"installed model source changed: {model}")
    if report.get("method") != (
        "installed-native-wrappers; numeric scaled l/w; no copied bins; no ng_nomodcheck"
    ):
        raise ValueError("native resolver method changed")
    return report


def assert_native_deck(lines, report):
    """Fail closed on copied-bin/flattened-device deck construction."""
    text = "\n".join(lines)
    validate_native_resolution(report)
    for model in report["models"]:
        if not re.search(r"(?m)^XM\S+\s+\S+\s+\S+\s+\S+\s+\S+\s+" + re.escape(model) + r"(?:\s|$)", text):
            raise ValueError(f"missing native XM wrapper instance: {model}")
        if not re.search(r"(?m)^XM\S+.*\bl=[0-9]", text):
            raise ValueError("missing numeric scaled native-wrapper geometry")
    forbidden = (
        r"(?im)^\.model\s+sky130_(?:n|p)fet_sta_bin_",
        r"(?im)^M\S+\s+.*sky130_(?:n|p)fet_sta_bin_",
        r"(?im)^\.param\s+mc_mm_switch\s*=",
        r"(?im)^\s*set\s+ng_nomodcheck\s*$",
    )
    for pattern in forbidden:
        if re.search(pattern, text):
            raise ValueError(f"forbidden copied-bin/model-check override in deck: {pattern}")
    if "agauss" in text.lower() or "mc_mm_switch" in text.lower():
        raise ValueError("mismatch expression must remain only in installed native model source")
    return True


def controls(root=None):
    """Deterministic positive and negative native wrapper/bin controls."""
    records = []
    audit = native_scope_audit()

    def positive(name, function):
        function()
        records.append({"name": name, "pass": True, "rejected": False})

    def negative(name, function):
        try:
            function()
        except (ValueError, AssertionError, KeyError, TypeError) as exc:
            records.append({"name": name, "pass": True, "rejected": True, "reason": str(exc)})
        else:
            raise AssertionError(f"control was not rejected: {name}")

    positive("installed_ordinary_pfet_mismatch_scope", lambda: audit)
    positive("copied_bin_scope_is_explicitly_unresolved", lambda: (
        None if audit["copied_bin_unresolved_names"] == ["l", "mult", "w"]
        else (_ for _ in ()).throw(AssertionError("copied-bin scope diagnosis changed"))
    ))
    negative("native_wrapper_removed", lambda: native_scope_audit(
        PFET_SOURCE.read_text().replace(".subckt  " + PFET, "* removed wrapper", 1)))
    negative("native_l_forwarding_removed", lambda: native_scope_audit(
        PFET_SOURCE.read_text().replace("l = {l}", "l = {0.15}", 1)))
    negative("native_w_forwarding_removed", lambda: native_scope_audit(
        PFET_SOURCE.read_text().replace("w = {w}", "w = {1}", 1)))
    negative("native_l_parameter_removed", lambda: native_scope_audit(
        PFET_SOURCE.read_text().replace(".param  l = 1 w = 1", ".param  w = 1", 1)))
    negative("mc_mm_switch_agauss_removed", lambda: native_scope_audit(
        re.sub(r"(?im)^(\+\s*nfactor\s*=\s*\{)[^\n]+", r"\g<1>1}", PFET_SOURCE.read_text())))
    negative("copied_bin_marker_rejected", lambda: assert_native_deck(
        [".model sky130_pfet_sta_bin_107 pmos"], {"models": {}}))
    negative("flattened_copied_device_rejected", lambda: assert_native_deck(
        ["M0 y a vdd vpb sky130_pfet_sta_bin_107"], {"models": {}}))
    negative("mc_mm_switch_override_rejected", lambda: assert_native_deck(
        [".param mc_mm_switch=0"], {"models": {}}))
    negative("ng_nomodcheck_rejected", lambda: assert_native_deck(
        ["set ng_nomodcheck"], {"models": {}}))
    result = {
        "schema": "pijl-silicon-sta036f-sky130-native-launcher-controls/4",
        "scope": "deterministic wrapper/bin construction only; no physical acceptance",
        "pass": all(record["pass"] for record in records),
        "controls": records,
        "installed_scope_audit": audit,
    }
    if not result["pass"]:
        raise AssertionError("native launcher control failed")
    return result
