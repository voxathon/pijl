"""Independent ngspice decks for mapped register-file event comparisons.

This module deliberately imports no pijl simulator code.  It reads the mapped
connectivity, resolves each standard-cell subcircuit's declared port order from
the installed SPICE library, and emits a single persistent-history transient
run.  The pijl candidate is generated separately by ``candidate_events``.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from typing import Any, Mapping, Sequence

SCHEMA = "pijl-silicon-ngspice-mapped-register-file/1"
NUMBER = r"[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?"
SPECS = {
    "gf180mcu": {
        "variant": ("gf180mcu", "354ca965b3ea7bc881dc849e27f00d1e1d7a2376", "gf180mcuA"),
        "library": "gf180mcu_fd_sc_mcu7t5v0", "vdd": 1.8,
        "models": ("libs.tech/ngspice/design.ngspice",),
        "libs": (("libs.tech/ngspice/sm141064.ngspice", "typical"),),
        "supplies": {"VDD": 1.8, "VNW": 1.8, "VPW": 0.0, "VSS": 0.0},
        "cwd": True,
    },
    "sky130": {
        "variant": ("sky130", "354ca965b3ea7bc881dc849e27f00d1e1d7a2376", "sky130A"),
        "library": "sky130_fd_sc_hd", "vdd": 1.8, "models": (),
        "libs": (("libs.tech/ngspice/sky130.lib.spice", "tt"),),
        "supplies": {"VDD": 1.8, "VSS": 0.0}, "cwd": False,
    },
    "ihp-sg13g2": {
        "variant": ("ihp-sg13", "e73adb4045731ddec21634146d536380057f6a26", "ihp-sg13g2"),
        "library": "sg13g2_stdcell", "vdd": 1.2,
        "models": ("libs.tech/ngspice/models/sg13g2_moslv_mod.lib",),
        "libs": (("libs.tech/ngspice/models/cornerMOSlv.lib", "mos_tt"),),
        "supplies": {"VDD": 1.2, "VSS": 0.0}, "cwd": False,
    },
}
OSDI = ("psp103", "psp103_nqs", "r3_cmc", "mosvar", "cap_cmomi", "cap_cmomf")
SUBCKT = re.compile(r"^\s*\.subckt\s+(\S+)(.*)$", re.I | re.M)


def _variant(root: Path, family: str) -> Path:
    return root / "ciel" / SPECS[family]["variant"][0] / "versions" / SPECS[family]["variant"][1] / SPECS[family]["variant"][2]


def _cell_ports(path: Path) -> dict[str, tuple[str, ...]]:
    """Read declared subcircuit ports without importing the candidate parser."""
    logical: list[str] = []
    continued = False
    for raw in path.read_text(encoding="utf-8", errors="strict").splitlines():
        if continued:
            text = raw.lstrip()
            if text.startswith("+"):
                logical[-1] += " " + text[1:].strip()
                continued = text.rstrip().endswith("\\")
                continue
            continued = False
        text = raw.strip()
        if text:
            logical.append(text)
            continued = text.endswith("\\")
    ports: dict[str, tuple[str, ...]] = {}
    for line in logical:
        match = re.match(r"^\.subckt\s+(\S+)(.*)$", line, re.I)
        if match:
            ports[match.group(1)] = tuple(match.group(2).split())
    return ports


def _event(document: Mapping[str, Any], row: Mapping[str, Any], index: int) -> dict[str, Any]:
    expected = {p["name"]: int(p["width"]) for p in document["inputs"]}
    if set(row) != set(expected):
        raise ValueError(f"event {index}: input names differ from mapped design")
    result = dict(row)
    for name, width in expected.items():
        value = row[name]
        if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value < (1 << width):
            raise ValueError(f"event {index}: {name} is not an unsigned {width}-bit integer")
    return result


def make_deck(document: Mapping[str, Any], events: Sequence[Mapping[str, Any]], *,
              root: str | Path = "/opt/pdks", event_period_s: float = 10e-9,
              sample_offset_s: float = 5e-9, edge_s: float = 1e-12,
              osdi_root: str | Path = "/opt/ihp-osdi") -> tuple[str, dict[str, Any]]:
    family = str(document["pdk"])
    if family not in SPECS:
        raise ValueError(f"unsupported mapped family {family!r}")
    if document.get("name") != "register_file":
        raise ValueError("this bounded comparison requires the existing register_file design")
    if not events:
        raise ValueError("at least one persistent event is required")
    for value, name in ((event_period_s, "event period"), (sample_offset_s, "sample offset"), (edge_s, "edge")):
        if not math.isfinite(value) or value <= 0:
            raise ValueError(f"{name} must be finite and positive")
    if not 0 < sample_offset_s < event_period_s or edge_s >= min(sample_offset_s, event_period_s - sample_offset_s):
        raise ValueError("sample must be settled between nonoverlapping edges")
    rows = [_event(document, row, i) for i, row in enumerate(events)]
    spec = SPECS[family]
    root = Path(root)
    variant = _variant(root, family)
    library = spec["library"]
    spice = variant / "libs.ref" / library / "spice" / f"{library}.spice"
    required = [spice] + [variant / rel for rel in spec["models"]] + [variant / rel for rel, _ in spec["libs"]]
    missing = [str(path) for path in required if not path.is_file()]
    if missing:
        raise FileNotFoundError(f"missing real PDK files: {missing}")
    cells = document["cells"]
    ids = {cell["id"]: i for i, cell in enumerate(cells)}
    if len(ids) != len(cells):
        raise ValueError("duplicate cell id")
    ports = _cell_ports(spice)
    pins: dict[tuple[int, str], str] = {}
    inputs: dict[str, str] = {}
    observations: list[tuple[str, str]] = []
    for ni, net in enumerate(document["nets"]):
        node = f"NET{ni}"
        drivers = net.get("drivers", ())
        if len(drivers) != 1:
            raise ValueError(f"{net['name']}: independent deck requires exactly one driver")
        raw = drivers[0]
        if "cell" in raw:
            pins[(ids[raw["cell"]], raw["pin"])] = node
        else:
            pin = raw["pin"]
            if pin in inputs:
                raise ValueError(f"duplicate top input {pin}")
            inputs[pin] = node
        for raw in net.get("loads", ()):
            if "cell" in raw:
                key = (ids[raw["cell"]], raw["pin"])
                if key in pins:
                    raise ValueError(f"multiple connections for {key}")
                pins[key] = node
            else:
                observations.append((raw["pin"], node))
    expected_inputs = {f"{p['name']}[{i}]" if p["width"] > 1 else p["name"]
                       for p in document["inputs"] for i in range(p["width"])}
    if set(inputs) != expected_inputs:
        raise ValueError("mapped netlist does not expose every declared input exactly once")
    if not observations or len({label for label, _ in observations}) != len(observations):
        raise ValueError("output observations must be present and unique")
    lines = [f"* independent persistent ngspice {family} whole mapped register_file"]
    lines += [f".include {variant / rel}" for rel in spec["models"]]
    lines += [f".lib {variant / rel} {section}" for rel, section in spec["libs"]]
    lines += [f".include {spice}"]
    for node, volts in spec["supplies"].items():
        lines.append(f"V{node} {node} 0 {volts:.17g}")
    for i, cell in enumerate(cells):
        kind = cell["kind"]
        if kind not in ports:
            raise ValueError(f"standard-cell subcircuit absent: {kind}")
        declared = ports[kind]
        signal = cell["pins"]["ins"] + cell["pins"]["outs"]
        supply = [pin for pin in declared if pin.upper() in spec["supplies"]]
        if len(signal) + len(supply) != len(declared) or set(signal + supply) != set(declared):
            raise ValueError(f"{kind}: mapped/supply pins do not match declared subcircuit ports {declared}")
        missing_pins = [pin for pin in signal if (i, pin) not in pins]
        if missing_pins:
            raise ValueError(f"{cell['id']}: unbound signal pins {missing_pins}")
        binding = {pin: pins[(i, pin)] for pin in signal}
        binding.update({pin: pin for pin in supply})
        lines.append(f"XU{i} {' '.join(binding[pin] for pin in declared)} {kind}")
    vdd = float(spec["vdd"])
    for pin, node in inputs.items():
        if "[" in pin:
            name, raw_bit = pin[:-1].split("[")
            bit = int(raw_bit)
        else:
            name, bit = pin, None
        def level(row: Mapping[str, Any]) -> float:
            return vdd * ((row[name] >> bit) & 1 if bit is not None else row[name])
        points = [f"0 {level(rows[0]):.17g}"]
        for index in range(1, len(rows)):
            edge = index * event_period_s
            points += [f"{edge-edge_s:.17g} {level(rows[index-1]):.17g}",
                       f"{edge+edge_s:.17g} {level(rows[index]):.17g}"]
        lines.append(f"VIN_{node} {node} 0 PWL({' '.join(points)})")
    lines += [f".tran {event_period_s / 10:.17g} {len(rows) * event_period_s:.17g}", ".control", "set noaskquit"]
    if family == "ihp-sg13g2":
        paths = [Path(osdi_root) / f"{name}.osdi" for name in OSDI]
        absent = [str(path) for path in paths if not path.is_file()]
        if absent:
            raise FileNotFoundError(f"missing IHP OSDI models: {absent}")
        # ngspice 44.2 requires these in .control, before run/model evaluation.
        lines += [f"pre_osdi {path}" for path in paths]
    lines.append("run")
    for index in range(len(rows)):
        for oi, (_, node) in enumerate(observations):
            lines.append(f"meas tran M_{index}_{oi} FIND v({node}) AT={index * event_period_s + sample_offset_s:.17g}")
    lines += ["quit", ".endc", ".end"]
    metadata = {
        "family": family, "design": document["name"],
        "design_sha256": hashlib.sha256(json.dumps(document, sort_keys=True, separators=(",", ":")).encode()).hexdigest(),
        "inputs": [dict(row) for row in rows],
        "observations": [label for label, _ in observations],
        "event_period_s": event_period_s, "sample_offset_s": sample_offset_s,
        "supply_volts": vdd, "cell_count": len(cells),
        "analog_initialization": {
            "kind": "ngspice-transient-operating-point",
            "transient_uic": False,
            "node_initial_conditions_injected": False,
            "explicit_x_state_available": False,
            "note": "analog DC operating point is not a source-faithful initial bit state",
        },
    }
    return "\n".join(lines) + "\n", metadata


def parse_output(text: str, metadata: Mapping[str, Any]) -> dict[str, Any]:
    """Accept only a complete, uniquely indexed set of voltage measurements."""
    count = len(metadata["inputs"]) * len(metadata["observations"])
    found: dict[tuple[int, int], float] = {}
    errors: list[str] = []
    for line in text.splitlines():
        match = re.fullmatch(rf"\s*m_(\d+)_(\d+)\s*=\s*({NUMBER})\s*", line, re.I)
        if not match:
            continue
        event, observation = int(match.group(1)), int(match.group(2))
        value = float(match.group(3))
        if (event, observation) in found:
            errors.append(f"duplicate measurement {event}/{observation}")
        found[(event, observation)] = value
    if len(found) != count:
        errors.append(f"measurement count {len(found)} != required {count}")
    rows = []
    for event, inputs in enumerate(metadata["inputs"]):
        values = {}
        for oi, label in enumerate(metadata["observations"]):
            if (event, oi) in found:
                values[label] = found[(event, oi)]
        rows.append({"index": event, "inputs": dict(inputs), "observed_volts": values})
    for line in text.splitlines():
        if re.search(r"\b(?:error|fatal|aborted|singular matrix|iteration limit|non-convergence)\b", line, re.I):
            errors.append(f"ngspice diagnostic: {line.strip()}")
    return {"valid": not errors, "errors": errors, "measured": rows}


def reference(document: Mapping[str, Any], events: Sequence[Mapping[str, Any]], *,
              root: str | Path = "/opt/pdks", executable: str = "ngspice",
              timeout_s: float = 300.0, evidence: Path | None = None,
              osdi_root: str | Path = "/opt/ihp-osdi") -> dict[str, Any]:
    deck, metadata = make_deck(document, events, root=root, osdi_root=osdi_root)
    family = metadata["family"]
    variant = _variant(Path(root), family)
    cwd = variant / "libs.tech/ngspice" if SPECS[family]["cwd"] else None
    import time
    started = time.monotonic()
    text = ""
    returncode: int | None = None
    timed_out = False
    errors: list[str] = []
    command = [executable, "-b"]
    with tempfile.TemporaryDirectory(prefix="pijl-mapped-ngspice-") as temporary:
        path = Path(temporary) / "reference.cir"
        path.write_text(deck, encoding="utf-8")
        command.append(str(path))
        try:
            run = subprocess.run(command, cwd=cwd, env=os.environ.copy(), text=True,
                                 stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                 timeout=timeout_s, check=False)
            text, returncode = run.stdout, run.returncode
        except subprocess.TimeoutExpired as exc:
            timed_out = True
            raw = exc.stdout or ""
            text = raw.decode(errors="replace") if isinstance(raw, bytes) else raw
            errors = [f"ngspice exceeded {timeout_s} s; no observations are valid"]
        except OSError as exc:
            errors = [f"{type(exc).__name__}: {exc}"]
        if returncode is not None and not timed_out:
            parsed = parse_output(text, metadata)
            errors += parsed["errors"]
            if returncode != 0:
                errors.append(f"ngspice exit status {returncode}")
        else:
            parsed = {"measured": []}
        if evidence:
            evidence.mkdir(parents=True, exist_ok=True)
            (evidence / "reference.cir").write_text(deck, encoding="utf-8")
            (evidence / "ngspice.stdout.txt").write_text(text, encoding="utf-8")
            (evidence / "command.json").write_text(json.dumps({"command": command, "cwd": str(cwd), "timeout_s": timeout_s}, indent=2) + "\n", encoding="utf-8")
    return {**metadata, "schema": SCHEMA, "valid": returncode == 0 and not timed_out and not errors,
            "errors": errors, "measured": parsed["measured"], "command": command,
            "cwd": str(cwd), "returncode": returncode, "timed_out": timed_out,
            "elapsed_s": time.monotonic() - started,
            "deck_sha256": hashlib.sha256(deck.encode()).hexdigest(),
            "output_sha256": hashlib.sha256(text.encode()).hexdigest(),
            "output_tail": text[-50000:]}


def main(argv: Sequence[str] | None = None) -> int:
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("design", type=Path)
    parser.add_argument("events", type=Path, help="JSON array of complete input mappings")
    parser.add_argument("--pdk-root", type=Path, default=Path(os.environ.get("PDK_ROOT", "/opt/pdks")))
    parser.add_argument("--ngspice", default=shutil.which("ngspice") or "ngspice")
    parser.add_argument("--report", type=Path)
    parser.add_argument("--evidence", type=Path)
    parser.add_argument("--timeout", type=float, default=300.0)
    args = parser.parse_args(argv)
    document = json.loads(args.design.read_text())
    events = json.loads(args.events.read_text())
    report = reference(document, events, root=args.pdk_root, executable=args.ngspice,
                       timeout_s=args.timeout, evidence=args.evidence)
    text = json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n"
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(text, encoding="utf-8")
    else:
        print(text, end="")
    return 0 if report["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
