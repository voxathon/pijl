"""Fail-closed sky130 native-wrapper geometry for extracted STA decks.

The installed sky130 wrappers take numeric, micrometre-scaled ``l``/``w``
arguments.  Extraction can spell those dimensions either as ``0.65u`` or as
the unit-cancelling expression ``{ 0.65u/1u }``.  This module performs only
that syntax conversion; it never evaluates arbitrary SPICE expressions or
changes device geometry.
"""
from __future__ import annotations

from decimal import Decimal, InvalidOperation
import hashlib
from pathlib import Path
import re
from typing import Mapping

SKY130_MODELS = {
    "sky130_fd_pr__nfet_01v8": "nmos",
    "sky130_fd_pr__pfet_01v8_hvt": "pmos",
}
SKY130_SPICE = Path("/opt/pdks/sky130A/libs.ref/sky130_fd_pr/spice")
SKY130_TT = Path("/opt/pdks/sky130A/libs.tech/ngspice/corners/tt.spice")

_NUMBER = r"(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:e[+-]?[0-9]+)?"
_PLAIN_DIMENSION = re.compile(rf"({_NUMBER})u", re.IGNORECASE)
_SCALED_DIMENSION = re.compile(
    rf"\{{\s*({_NUMBER})u\s*/\s*1u\s*\}}", re.IGNORECASE)


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def assert_balanced_subckts(lines: list[str]) -> None:
    """Reject unbalanced or mismatched extracted subcircuit declarations."""
    stack: list[tuple[str, int]] = []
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
                raise ValueError(
                    f".ends {fields[1]} at deck line {number} closes "
                    f"{name} from line {opened}"
                )
    if stack:
        raise ValueError(f"unclosed subcircuits: {stack}")


def sky130_model_resolution(
    sub: str,
    tt_text: str | None = None,
    sources: Mapping[str, str] | None = None,
) -> dict[str, dict[str, object]]:
    """Resolve extracted names only through declarations in installed ``tt``.

    No model declaration is copied or synthesized.  Both exact supported
    families, their direct corner inclusion, native four-terminal wrappers,
    native binned devices, model polarities and wrapper-local geometry/default
    parameter scope are required.
    """
    tt_text = SKY130_TT.read_text() if tt_text is None else tt_text
    includes: list[Path] = []
    for line in tt_text.splitlines():
        fields = line.split()
        if fields and fields[0].lower() == ".include" and len(fields) == 2:
            includes.append((SKY130_TT.parent / fields[1].strip('"')).resolve())
    models: list[str] = []
    for number, line in enumerate(sub.splitlines(), 1):
        fields = line.split()
        if (fields and fields[0].lower().startswith("x") and len(fields) >= 6
                and fields[5] in SKY130_MODELS):
            models.append(fields[5])
        elif (fields and fields[0].lower().startswith("x") and len(fields) >= 6
                and fields[5].startswith("sky130_fd_pr__")):
            raise ValueError(
                f"unsupported extracted sky130 model at line {number}: {fields[5]}"
            )
    if not models:
        raise ValueError("no supported extracted sky130 devices")
    if len(set(models)) != len(SKY130_MODELS):
        raise ValueError(f"expected both nmos and pmos families, got {models}")

    resolution: dict[str, dict[str, object]] = {}
    for model in sorted(set(models)):
        source = SKY130_SPICE / f"{model}__tt.pm3.spice"
        if source.resolve() not in includes:
            raise ValueError(f"{model} source is not included by installed tt: {source}")
        text = source.read_text() if sources is None else sources[model]
        wrapper = re.search(
            r"^\.subckt\s+" + re.escape(model) + r"\s+d\s+g\s+s\s+b\s*$",
            text, re.M,
        )
        if not wrapper:
            raise ValueError(f"missing native wrapper declaration: {model}")
        end = re.search(r"^\.ends(?:\s|$)", text[wrapper.end():], re.M)
        if not end:
            raise ValueError(f"unclosed native wrapper declaration: {model}")
        body = text[wrapper.end():wrapper.end() + end.start()]
        native = re.search(
            r"^m\S+\s+d\s+g\s+s\s+b\s+" + re.escape(model)
            + r"__model(?:\s|$)", body, re.M,
        )
        if not native:
            raise ValueError(f"missing native binned device: {model}")
        bins = re.findall(
            r"^\.model\s+" + re.escape(model) + r"__model\.\d+\s+([np]mos)\s*$",
            body, re.M,
        )
        if not bins or set(bins) != {SKY130_MODELS[model]}:
            raise ValueError(f"invalid model bins for {model}: {len(bins)} {set(bins)}")
        if not re.search(
            r"^\.param\s+l\s*=\s*1\s+w\s*=\s*1\s+.*\bmult\s*=\s*1\s*$",
            body, re.M,
        ):
            raise ValueError(f"missing native geometry/default parameter scope: {model}")
        resolution[model] = {
            "source": str(source),
            "source_sha256": _sha(source),
            "included_by": str(SKY130_TT),
            "included_by_sha256": _sha(SKY130_TT),
            "native_wrapper": model,
            "bin_count": len(bins),
            "model_type": SKY130_MODELS[model],
        }
    return resolution


def sky130_dimension(value: str, name: str, line_number: int) -> str:
    """Return numeric wrapper micrometres for the two emitted dimension forms.

    A braced quotient is accepted only when numerator and denominator both
    carry ``u`` and the denominator is mathematically one.  The numerator's
    original decimal spelling is retained, so no floating-point geometry
    round-trip or expression evaluation occurs.
    """
    plain = _PLAIN_DIMENSION.fullmatch(value)
    if plain:
        converted = plain.group(1)
    else:
        scaled = _SCALED_DIMENSION.fullmatch(value)
        if not scaled:
            raise ValueError(
                f"{name} at line {line_number} must be numeric micrometres "
                f"with one trailing u or an exact <value>u/1u expression: {value}"
            )
        converted = scaled.group(1)
    try:
        dimension = Decimal(converted)
    except InvalidOperation as exc:  # The regexp should already exclude this.
        raise ValueError(f"invalid {name} at line {line_number}") from exc
    if dimension <= 0:
        raise ValueError(f"nonpositive {name} at line {line_number}")
    return converted


def _parameters(fields: list[str], line_number: int) -> list[tuple[str, str, str, str]]:
    """Tokenize device parameters without splitting balanced braced values."""
    result: list[tuple[str, str, str, str]] = []
    index = 6
    while index < len(fields):
        original_key, separator, value = fields[index].partition("=")
        if not separator or not original_key or not value:
            raise ValueError(
                f"malformed device parameter at line {line_number}: {fields[index]}"
            )
        key = original_key.lower()
        if value.startswith("{"):
            parts = [value]
            while not parts[-1].endswith("}"):
                index += 1
                if index >= len(fields):
                    raise ValueError(f"unclosed device expression at line {line_number}")
                parts.append(fields[index])
            value = " ".join(parts)
            if value.count("{") != 1 or value.count("}") != 1:
                raise ValueError(f"nested device expression at line {line_number}")
        elif "{" in value or "}" in value:
            raise ValueError(f"malformed device expression at line {line_number}")
        result.append((key, original_key, value, f"{original_key}={value}"))
        index += 1
    return result


def rewrite_sky130_extracted(
    sub: str,
    resolution: Mapping[str, object] | None = None,
) -> tuple[list[str], dict[str, object]]:
    """Bind extracted devices to native wrappers with numeric scaled geometry."""
    resolved = sky130_model_resolution(sub) if resolution is None else resolution
    out: list[str] = []
    devices: list[str] = []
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
            if len(fields) < 8 or fields[5] not in resolved:
                raise ValueError(f"malformed/unsupported sky130 device at line {number}")
            converted: dict[str, str] = {}
            seen: set[str] = set()
            parameters = _parameters(fields, number)
            for key, _original_key, value, _raw in parameters:
                if key in seen:
                    raise ValueError(f"duplicate device parameter at line {number}: {key}")
                seen.add(key)
                if key in ("l", "w"):
                    converted[key] = key + "=" + sky130_dimension(value, key, number)
            if set(converted) != {"l", "w"}:
                raise ValueError(f"missing l/w at line {number}")
            rendered = [converted.get(key, raw) for key, _ok, _value, raw in parameters]
            out.append(" ".join(fields[:6] + rendered))
            devices.append(fields[5])
            continue
        out.append(line)
    assert_balanced_subckts(out)
    return out, {
        "method": "installed-native-wrappers; numeric scaled l/w; no copied bins; no ng_nomodcheck",
        "devices": devices,
        "models": resolved,
    }
