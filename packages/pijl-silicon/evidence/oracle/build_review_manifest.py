#!/usr/bin/env python3
"""Rebuild the deterministic review inventory of every regular oracle file.

Run from packages/pijl-silicon. The manifest itself is excluded to avoid a
recursive self-hash. Commands are reproduction aids, not fresh-run claims.
"""
from __future__ import annotations
import hashlib
import json
from pathlib import Path

PACKAGE = Path(__file__).resolve().parents[2]
ORACLE = PACKAGE / "oracle"
EVIDENCE = PACKAGE / "evidence/oracle"
FAMILIES = ("gf180mcu", "sky130", "ihp-sg13g2")


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def command(text: str) -> str:
    return "PDK_ROOT=/opt/pdks PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src " + text


def build() -> dict:
    lock = json.loads((PACKAGE / "pdks.lock").read_text())
    hashes = {f: lock["pdks"][f]["ciel_hash"] for f in FAMILIES}
    variants = {f: lock["pdks"][f]["selected_variant"] for f in FAMILIES}
    c = command
    # role, tools, families, reproduction, disposition. Commands run in package root.
    specs = {
        "cell_drc_matrix.py": ("executable oracle script", ["Magic"], FAMILIES,
            c('python3 oracle/cell_drc_matrix.py --pdk-root /opt/pdks gf180mcu --output-dir "$(mktemp -d /tmp/oracle-cell-matrix.XXXXXX)"'),
            "Full-cell comparison; cached observations may be RED. Uses cell_drc_matrix.json and Magic plus pijl DRC."),
        "compare_cell_drc.py": ("executable oracle script", ["Magic"], FAMILIES,
            c('uv run --no-project --with numpy python3 oracle/compare_cell_drc.py --pdk-root /opt/pdks --output /tmp/oracle-cell-drc-summary.json gf180mcu gf180mcu_fd_sc_mcu7t5v0__inv_1'),
            "Strict two-sided cell DRC comparator; nonzero means disagreement. Current ours() already forwards contact_images through DrcLayerMapping. The uv launcher explicitly supplies NumPy on a clean system interpreter."),
        "environment.py": ("executable oracle support module", [], FAMILIES,
            "python3 -c 'import sys; sys.path.insert(0,\"oracle\"); import environment; print(environment.INSTALLED)'",
            "PDK discovery/hash support only; no external oracle process."),
        "extracted_sta_ngspice.py": ("executable oracle diagnostic script", ["Magic", "ngspice"], ["gf180mcu"],
            c('W="$(mktemp -d /tmp/oracle-extracted-sta.XXXXXX)" && uv run --no-project --with numpy python3 oracle/extracted_sta_ngspice.py evidence "$W" --candidate "$W/sta.json" --json "$W/comparison.json"'),
            "DIAGNOSTIC/EXPECTED RED: independent extracted-path OQ-017 comparison; not the official cell-arc comparison and not acceptance."),
        "extraction_probe.py": ("executable oracle diagnostic script", ["Magic"], ["gf180mcu"],
            c('W="$(mktemp -d /tmp/oracle-extract-probe.XXXXXX)" && python3 oracle/extraction_probe.py --pdk-root /opt/pdks --output "$W/report.json"'),
            "Diagnostic device/connectivity comparison; nonzero means disagreement."),
        "extraction_rc_probe.py": ("executable oracle diagnostic script", ["Magic"], ["gf180mcu"],
            c('W="$(mktemp -d /tmp/oracle-extract-rc.XXXXXX)" && uv run --no-project --with numpy python3 oracle/extraction_rc_probe.py --pdk-root /opt/pdks --output "$W/report.json"'),
            "DIAGNOSTIC/EXPECTED RED: nonzero denotes an unagreed RC comparison."),
        "gf180_liberty_characterization.py": ("executable oracle diagnostic script", ["ngspice"], ["gf180mcu"],
            c('W="$(mktemp -d /tmp/oracle-lib-char.XXXXXX)" && uv run --no-project --with numpy python3 oracle/gf180_liberty_characterization.py --pdk-root /opt/pdks --work "$W" --json "$W/report.json"'),
            "DIAGNOSTIC ONLY: shipped-cell ngspice versus installed Liberty semantics; incomplete/mismatch is not normalized."),
        "gf180_liberty_pex_control.py": ("executable oracle diagnostic script", ["ngspice"], ["gf180mcu"],
            c('W="$(mktemp -d /tmp/oracle-lib-pex.XXXXXX)" && uv run --no-project --with numpy python3 oracle/gf180_liberty_pex_control.py --pdk-root /opt/pdks --work "$W" --json "$W/report.json"'),
            "DIAGNOSTIC ONLY: preserved historical PEX input; incomplete crossings remain RED/incomplete."),
        "gf180_resolved_controls_v1.py": ("executable golden-fixture companion", ["Magic", "netgen-lvs"], ["gf180mcu"],
            c('W="$(mktemp -d /tmp/oracle-resolved-controls.XXXXXX)" && python3 oracle/gf180_resolved_controls_v1.py materialize --source oracle/gf180_inverter_resolved_v1.reference.cdl --output-dir "$W/package" --manifest "$W/provenance.json" && python3 oracle/gf180_resolved_controls_v1.py compare --package-dir "$W/package" --gds /tmp/CALLER_INVERTER_GDS --evidence-dir "$W/evidence"'),
            "Golden package producer plus real Magic/netgen comparison. Caller must supply matching inverter GDS at /tmp/CALLER_INVERTER_GDS; checked-in package has no routed.gds."),
        "gf180_resolved_short_control_v1.py": ("executable golden-fixture companion", ["netgen-lvs"], ["gf180mcu"],
            c('W="$(mktemp -d /tmp/oracle-resolved-short.XXXXXX)" && python3 oracle/gf180_resolved_short_control_v1.py materialize --source oracle/gf180_inverter_resolved_v1.reference.cdl --output-dir "$W/package" --manifest "$W/provenance.json" && python3 oracle/gf180_resolved_short_control_v1.py compare --package-dir "$W/package" --extracted /tmp/CALLER_MAGIC_EXTRACTION.spice --evidence-dir "$W/evidence"'),
            "Negative control requires caller extraction; expected rc=1 when explicit mismatch is detected. Not a pass fixture."),
        "gf180_resolved_reference_v1.py": ("executable golden-fixture companion", [], ["gf180mcu"],
            c('W="$(mktemp -d /tmp/oracle-resolved-reference.XXXXXX)" && python3 oracle/gf180_resolved_reference_v1.py --reference designs/inverter/v2/gf180mcu.reference.cdl --output "$W/reference.cdl" --manifest "$W/manifest.json"'),
            "Explicit source-bound reference producer only; no external oracle process and no comparison/acceptance verdict."),
        "hierarchical_lvs_diagnostic.py": ("executable oracle diagnostic script", ["netgen-lvs"], ["gf180mcu"],
            c('W="$(mktemp -d /tmp/oracle-hier-lvs.XXXXXX)" && python3 oracle/hierarchical_lvs_diagnostic.py gf180mcu --cell gf180mcu_fd_sc_mcu7t5v0__inv_1 --child-cell gf180mcu_fd_sc_mcu7t5v0__inv_1 --reference designs/inverter/v2/gf180mcu.reference.cdl --extracted /tmp/CALLER_MAGIC_EXTRACTION.spice --evidence-dir "$W"'),
            "DIAGNOSTIC ONLY: requires caller-supplied matching hierarchical reference and Magic extraction; explicit removed-device negative control; not acceptance."),
        "irsim_probe.py": ("executable oracle diagnostic script", ["IRSIM"], FAMILIES,
            c('W="$(mktemp -d /tmp/oracle-irsim.XXXXXX)" && DISPLAY=:99 python3 oracle/irsim_probe.py --pdk-root /opt/pdks gf180mcu --evidence-dir "$W"'),
            "GF180/IHP EXPECTED UNSUPPORTED (OQ-008, no .prm). Sky130 EXPECTED RED/INCOMPATIBLE (OQ-019): installed Debian IRSIM rejects the unmodified installed .prm device declarations with 'unknown electrical parameter: (device)' and returns 1; this is a tool/deck incompatibility, not a successful simulation. All rows use DISPLAY=:99."),
        "layout_diagnostics.py": ("executable oracle support module", [], FAMILIES,
            "python3 -c 'import sys; sys.path.insert(0,\"oracle\"); import layout_diagnostics; print(\"parser import complete\")'",
            "Parser support only; no external oracle process."),
        "layout_verification.py": ("executable oracle diagnostic script", ["Magic", "netgen-lvs"], FAMILIES,
            c('W="$(mktemp -d /tmp/oracle-layout.XXXXXX)" && python3 oracle/layout_verification.py --pdk-root /opt/pdks --family gf180mcu --evidence-dir "$W"'),
            "Real GDS/reference driver; strict positive and removed-device controls, nonzero on DRC/LVS failure."),
        "magic_cell_rc.py": ("executable oracle diagnostic script", ["Magic"], ["gf180mcu"],
            c('python3 oracle/magic_cell_rc.py --pdk-root /opt/pdks --family gf180mcu --cell gf180mcu_fd_sc_mcu7t5v0__inv_1 --evidence-dir "$(mktemp -d /tmp/oracle-cell-rc.XXXXXX)" --output /tmp/oracle-cell-rc.json'),
            "Real-cell RC probe; nonzero denotes mismatch."),
        "magic_drc.py": ("executable oracle diagnostic script", ["Magic"], FAMILIES,
            c('W="$(mktemp -d /tmp/oracle-magic-drc.XXXXXX)" && python3 oracle/magic_drc.py --pdk-root /opt/pdks --pdk gf180mcu --evidence-dir "$W"'),
            "Bare-cell clean/known-error DRC controls only; this is not the retained 20-violation routed half_adder physical ladder and is not acceptance."),
        "magic_ext_connectivity.py": ("executable oracle diagnostic script", [], ["gf180mcu"],
            c('python3 oracle/magic_ext_connectivity.py oracle/magic_ext_half_adder_supply_short_v1/*.ext --top half_adder --json /tmp/oracle-half-ext-connectivity.json'),
            "DIAGNOSTIC/EXPECTED RED: parses retained Magic .ext files; detects historical supply short. Drives no external process itself."),
        "magic_lvs_probe.py": ("executable oracle diagnostic script", ["Magic", "netgen-lvs"], FAMILIES,
            c('W="$(mktemp -d /tmp/oracle-magic-lvs.XXXXXX)" && python3 oracle/magic_lvs_probe.py --pdk-root /opt/pdks gf180mcu --evidence-dir "$W"'),
            "Installed-cell Magic extraction/netgen compatibility probe; not pijl extraction or physical sign-off."),
        "magic_probe.py": ("executable oracle diagnostic script", ["Magic"], FAMILIES,
            c('W="$(mktemp -d /tmp/oracle-magic-probe.XXXXXX)" && python3 oracle/magic_probe.py --pdk-root /opt/pdks gf180mcu --evidence-dir "$W"'),
            "Installed PDK compatibility probe, not a golden DRC result."),
        "mapped_register_file_ngspice.py": ("executable oracle diagnostic script", ["ngspice"], ["gf180mcu", "sky130"],
            c('python3 oracle/mapped_register_file_ngspice.py designs/register_file/v3/gf180mcu.json /tmp/CALLER_COMPLETE_EVENTS.json --report "$W/report.json" --evidence "$W/evidence"'),
            "DIAGNOSTIC: requires caller-supplied integer-valued complete events; disagreement stays RED. IHP uses separate KLU adapter register_file_solver.py."),
        "netgen_controls.py": ("executable oracle diagnostic script", ["netgen-lvs"], ["gf180mcu"],
            c('W="$(mktemp -d /tmp/oracle-netgen-controls.XXXXXX)" && python3 oracle/netgen_controls.py gf180mcu --evidence-dir "$W"'),
            "Positive plus short/open/removed-device sensitivity controls; expected negative verdicts are not physical LVS passes."),
        "netgen_probe.py": ("executable oracle diagnostic script", ["netgen-lvs"], FAMILIES,
            c('W="$(mktemp -d /tmp/oracle-netgen-probe.XXXXXX)" && python3 oracle/netgen_probe.py --pdk-root /opt/pdks gf180mcu --evidence-dir "$W"'),
            "Netgen setup compatibility self-check; zero status alone is not LVS."),
        "netlist_lvs_ladder.py": ("executable oracle diagnostic script", ["netgen-lvs"], ["gf180mcu"],
            c('W="$(mktemp -d /tmp/oracle-netlist-ladder.XXXXXX)" && python3 oracle/netlist_lvs_ladder.py --family gf180mcu --design designs/inverter/v2/gf180mcu.json --evidence-dir "$W"'),
            "Mapped-netlist adapter control only; NOT physical/routed LVS."),
        "ngspice_cell_dc.py": ("executable oracle diagnostic script", ["ngspice"], FAMILIES,
            c('W="$(mktemp -d /tmp/oracle-cell-dc.XXXXXX)" && python3 oracle/ngspice_cell_dc.py --pdk-root /opt/pdks --family gf180mcu --cell gf180mcu_fd_sc_mcu7t5v0__inv_1 --input I --vector I=0 --vector I=1 --observe ZN --evidence "$W" --report "$W/report.json"'),
            "Independent real-cell DC truth; IHP additionally requires /opt/ihp-osdi."),
        "ngspice_probe.py": ("executable oracle diagnostic script", ["ngspice"], FAMILIES,
            c('W="$(mktemp -d /tmp/oracle-ngspice-probe.XXXXXX)" && python3 oracle/ngspice_probe.py --pdk-root /opt/pdks gf180mcu --evidence-dir "$W"'),
            "Installed-model compatibility probe; IHP additionally requires /opt/ihp-osdi."),
        "ngspice_transient.py": ("executable oracle diagnostic script", ["ngspice"], FAMILIES,
            c('W="$(mktemp -d /tmp/oracle-transient.XXXXXX)" && python3 oracle/ngspice_transient.py observe --pdk-root /opt/pdks --family gf180mcu --cell gf180mcu_fd_sc_mcu7t5v0__inv_1 --input I --event I=0 --event I=1 --observe ZN --event-period 10e-9 --sample-offset 8e-9 --evidence "$W" --report "$W/report.json"'),
            "Independent transient reference; IHP additionally requires /opt/ihp-osdi."),
        "physical_lvs_ladder.py": ("executable oracle diagnostic script", ["Magic", "netgen-lvs"], ["gf180mcu"],
            c('W="$(mktemp -d /tmp/oracle-physical-ladder.XXXXXX)" && uv run --no-project --with numpy python3 oracle/physical_lvs_ladder.py --gds oracle/wake635_physical_ladder/inputs/half_adder.v2.seed23.gds --design designs/half_adder/v2/gf180mcu.json --routed-def oracle/wake635_physical_ladder/inputs/half_adder.v2.seed23.routed.def --evidence-dir "$W/evidence" --json "$W/report.json"'),
            "EXPECTED RED replay: 20 Magic DRC and no unique physical netgen match on retained routed input; negative control must remain sensitive."),
        "register_file_solver.py": ("executable oracle script", ["ngspice"], ["ihp-sg13g2"],
            c('W="$(mktemp -d /tmp/oracle-register-solver.XXXXXX)" && python3 oracle/register_file_solver.py designs/register_file/v3/ihp-sg13g2.json /tmp/CALLER_COMPLETE_EVENTS.json --report "$W/report.json" --evidence "$W/evidence"'),
            "IHP-only KLU/gmin execution adapter with unchanged independent deck/parser; caller supplies complete event mappings. No tolerance or model change."),
        "routed_alias_netgen.py": ("executable oracle support module", ["netgen-lvs"], ["gf180mcu"],
            c('W="$(mktemp -d /tmp/oracle-routed-alias.XXXXXX)" && uv run --no-project --with numpy python3 oracle/routed_lvs.py inverter --gds evidence/route/GF180_EXACT_GDS_DISPOSITION_EVIDENCE/run2/inverter/inverter.gds --routed-def evidence/route/GF180_EXACT_GDS_DISPOSITION_EVIDENCE/run2/inverter/routed.def --evidence-dir "$W" --json "$W/report.json"'),
            "Support module, no standalone CLI. Consumer command may be RED: strict LVS is never converted to a pass by explicit aliases."),
        "routed_connectivity.py": ("executable oracle diagnostic script", ["netgen-lvs"], ["gf180mcu"],
            c('W="$(mktemp -d /tmp/oracle-routed-connectivity.XXXXXX)" && uv run --no-project --with numpy python3 oracle/routed_connectivity.py gf180mcu --design designs/inverter/v2/gf180mcu.json --seed 0 --work-dir "$W" --json "$W/report.json"'),
            "Bounded routed connectivity plus pijl-SPICE/netgen observation; not Magic extraction or physical LVS acceptance."),
        "routed_lvs.py": ("executable oracle diagnostic script", ["Magic", "netgen-lvs"], ["gf180mcu"],
            c('W="$(mktemp -d /tmp/oracle-routed-lvs.XXXXXX)" && uv run --no-project --with numpy python3 oracle/routed_lvs.py inverter --gds evidence/route/GF180_EXACT_GDS_DISPOSITION_EVIDENCE/run2/inverter/inverter.gds --routed-def evidence/route/GF180_EXACT_GDS_DISPOSITION_EVIDENCE/run2/inverter/routed.def --evidence-dir "$W" --json "$W/report.json"'),
            "EXPECTED RED where DRC/LVS mismatch remains; explicit aliases never relax strict top-level LVS."),
        "routed_pin_aliases.py": ("executable oracle support module", [], ["gf180mcu"],
            "python3 -c 'import sys; sys.path.insert(0,\"oracle\"); import routed_pin_aliases; print(\"parser import complete\")'",
            "DEF/LEF alias parser support only; no standalone CLI or external process."),
        "sim_contract.py": ("executable oracle support module", [], FAMILIES,
            "python3 -c 'import sys; sys.path.insert(0,\"oracle\"); import sim_contract; print(\"contract import complete\")'",
            "Strict comparator support only; no standalone CLI or external process."),
        "sim_ngspice.py": ("executable oracle script", ["ngspice"], FAMILIES,
            c('W="$(mktemp -d /tmp/oracle-sim-ngspice.XXXXXX)" && python3 oracle/sim_ngspice.py --pdk-root /opt/pdks reference gf180mcu inv --evidence "$W"'),
            "Independent real-cell simulator reference; IHP additionally requires /opt/ihp-osdi. Comparison mode may be RED."),
        "sky130_li6.py": ("executable oracle diagnostic script", ["Magic"], ["sky130"],
            c("python3 oracle/sky130_li6.py"),
            "DIAGNOSTIC/KNOWN RED historical li.6 compatibility source probe; no result normalization."),
        "sta_ngspice.py": ("executable oracle script", ["ngspice"], ["gf180mcu"],
            c('W="$(mktemp -d /tmp/oracle-sta.XXXXXX)" && python3 oracle/sta_ngspice.py reference clkinv --evidence-dir "$W"'),
            "Official independent OQ-017 reference mode. Comparison tolerances remain unchanged and existing comparison RED is not closed."),
        "sta_waveform_diagnostic.py": ("executable oracle diagnostic script", ["ngspice"], ["gf180mcu"],
            c('W="$(mktemp -d /tmp/oracle-sta-wave.XXXXXX)" && python3 oracle/sta_waveform_diagnostic.py --pdk-root /opt/pdks --evidence-dir "$W" --output "$W/report.json"'),
            "DIAGNOSTIC ONLY/OQ-017: never agreement evidence; do not use to reopen authorized skip or alter tolerances."),
        "transistor_truth_probe.py": ("executable oracle diagnostic script", ["ngspice"], FAMILIES,
            c('W="$(mktemp -d /tmp/oracle-truth.XXXXXX)" && python3 oracle/transistor_truth_probe.py --pdk-root /opt/pdks gf180mcu'),
            "Independent truth-table model execution probe; IHP additionally requires /opt/ihp-osdi."),
    }
    assert set(specs) == {p.name for p in ORACLE.glob("*.py")}
    rows = []

    def add(path, role, tools, families, reproduction, notes, fixture_kind=None):
        row = {
            "path": str(path.relative_to(PACKAGE)), "sha256": sha(path),
            "bytes": path.stat().st_size, "classification": role,
            "external_tools": tools, "pdk_families": list(families),
            "installed_pdk": {f: {"ciel_hash": hashes[f], "variant": variants[f]} for f in families},
            "working_directory": "packages/pijl-silicon",
            "reproduction_command": reproduction, "notes": notes,
        }
        if fixture_kind:
            row["fixture_kind"] = fixture_kind
        rows.append(row)

    for family in FAMILIES:
        cells = {"gf180mcu": {"inv": "gf180mcu_fd_sc_mcu7t5v0__inv_1", "I": "I", "out": "ZN"},
                 "sky130": {"inv": "sky130_fd_sc_hd__inv_1", "I": "A", "out": "Y"},
                 "ihp-sg13g2": {"inv": "sg13g2_inv_1", "I": "A", "out": "Y"}}[family]
        for name in sorted(specs):
            role, tools, families, reproduction, notes = specs[name]
            if family in families:
                reproduction = reproduction.replace("gf180mcu_fd_sc_mcu7t5v0__inv_1", cells["inv"])
                if name not in ("gf180_resolved_controls_v1.py", "gf180_resolved_reference_v1.py", "gf180_resolved_short_control_v1.py"):
                    reproduction = reproduction.replace("gf180mcu.json", family + ".json")
                reproduction = reproduction.replace("--family gf180mcu", "--family " + family)
                reproduction = reproduction.replace("--pdk gf180mcu", "--pdk " + family)
                reproduction = reproduction.replace(" reference gf180mcu ", " reference " + family + " ")
                if name in ("cell_drc_matrix.py", "compare_cell_drc.py", "magic_lvs_probe.py",
                            "magic_probe.py", "irsim_probe.py", "netgen_probe.py", "ngspice_probe.py",
                            "transistor_truth_probe.py"):
                    reproduction = reproduction.replace(" gf180mcu", " " + family)
                if name in ("ngspice_cell_dc.py", "ngspice_transient.py"):
                    reproduction = reproduction.replace("--input I", "--input " + cells["I"])
                    reproduction = reproduction.replace("I=0", cells["I"] + "=0").replace("I=1", cells["I"] + "=1")
                    reproduction = reproduction.replace("--observe ZN", "--observe " + cells["out"])
                add(ORACLE / name, role, tools, [family], reproduction, notes)
    for path in sorted(ORACLE.rglob("*")):
        if not path.is_file() or (path.parent == ORACLE and path.suffix == ".py") or "__pycache__" in path.parts:
            continue
        relative = path.relative_to(ORACLE)
        top = relative.parts[0]
        if relative.name == "gf180_inverter_resolved_v1.reference.cdl":
            add(path, "golden fixture", ["netgen-lvs"], ["gf180mcu"],
                c('python3 oracle/layout_verification.py --family gf180mcu --reference oracle/gf180_inverter_resolved_v1.reference.cdl --gds /tmp/CALLER_INVERTER_GDS --evidence-dir "$(mktemp -d /tmp/oracle-resolved-reference-replay.XXXXXX)"'),
                "Versioned hierarchical resolved reference. Caller must supply matching routed GDS. No freeze/acceptance claim.",
                "versioned GF180 hierarchical resolved reference")
        elif relative.name == "OQ-027-RESULT.md":
            add(path, "historical diagnostic evidence", ["netgen-lvs"], ["gf180mcu"],
                "sha256sum " + str(path.relative_to(PACKAGE)),
                "Historical bounded routed-connectivity result; not a golden fixture, physical Magic extraction, or acceptance.")
        elif top == "gf180_inverter_resolved_controls_v1":
            role = "golden fixture/provenance" if path.suffix == ".cdl" else "golden fixture provenance"
            reproduction = c('python3 oracle/gf180_resolved_controls_v1.py compare --package-dir oracle/gf180_inverter_resolved_controls_v1 --gds /tmp/CALLER_INVERTER_GDS --evidence-dir "$(mktemp -d /tmp/oracle-resolved-replay.XXXXXX)"') if path.suffix == ".cdl" else "sha256sum " + str(path.relative_to(PACKAGE))
            note = "Versioned package artifact. Caller must supply matching inverter GDS; this package has no routed.gds. Not declared frozen by this inventory."
            add(path, role, ["Magic", "netgen-lvs"] if path.suffix == ".cdl" else [], ["gf180mcu"], reproduction, note,
                "versioned GF180 LVS package" if path.suffix == ".cdl" else None)
        elif top == "gf180_inverter_resolved_short_control_v1":
            reproduction = c('python3 oracle/gf180_resolved_short_control_v1.py compare --package-dir oracle/gf180_inverter_resolved_short_control_v1 --extracted /tmp/CALLER_MAGIC_EXTRACTION.spice --evidence-dir "$(mktemp -d /tmp/oracle-short-replay.XXXXXX)"') if path.suffix == ".cdl" else "sha256sum " + str(path.relative_to(PACKAGE))
            add(path, "golden fixture/provenance" if path.suffix == ".cdl" else "golden fixture provenance",
                ["netgen-lvs"] if path.suffix == ".cdl" else [], ["gf180mcu"], reproduction,
                "Negative-control package artifact; caller must supply Magic extraction. Expected completed mismatch, not a passing LVS.",
                "versioned GF180 LVS negative package" if path.suffix == ".cdl" else None)
        elif top == "magic_ext_half_adder_supply_short_v1":
            add(path, "historical diagnostic evidence", [], ["gf180mcu"], "sha256sum " + str(path.relative_to(PACKAGE)),
                "Retained raw Magic EXT supply-short observation; not executable and not an accepted fixture.")
        elif top == "wake635_physical_ladder":
            is_input = relative.parts[1] == "inputs" and path.suffix in (".gds", ".def")
            reproduction = c('W="$(mktemp -d /tmp/oracle-wake635-replay.XXXXXX)" && uv run --no-project --with numpy python3 oracle/physical_lvs_ladder.py --gds oracle/wake635_physical_ladder/inputs/half_adder.v2.seed23.gds --design designs/half_adder/v2/gf180mcu.json --routed-def oracle/wake635_physical_ladder/inputs/half_adder.v2.seed23.routed.def --evidence-dir "$W/evidence" --json "$W/report.json"') if is_input else "sha256sum " + str(path.relative_to(PACKAGE))
            add(path, "historical replay input" if is_input else "historical diagnostic evidence",
                ["Magic", "netgen-lvs"] if is_input else [], ["gf180mcu"], reproduction,
                "Known-RED retained half_adder replay input (DRC=20, LVS=false)." if is_input else "Historical log/result/readme; not executable and not a golden fixture.")
        elif top == "wake626_semantics":
            add(path, "historical diagnostic evidence", [], ["gf180mcu"], "sha256sum " + str(path.relative_to(PACKAGE)),
                "Historical ngspice-44 deck/log diagnostic; not a maintained executable oracle or accepted fixture.")
        else:
            raise AssertionError(top)
    # Inventory excludes generated Python bytecode; it is not source, fixture or oracle evidence.
    dispositions = [
        "GF180 wake635 half_adder replay is intentionally RED: Magic DRC=20, netgen LVS=false; negative control remains separate.",
        "OQ-017 official comparison and tolerances are unchanged and RED per the 2026-12-16 proctor directive; diagnostic scripts are not replacements.",
        "GF180 and IHP IRSIM have no installed .prm decks (OQ-008); their probes must report unsupported/failure rather than fabricate a simulation.",
        "Sky130 IRSIM is EXPECTED RED/INCOMPATIBLE (OQ-019): installed Debian IRSIM rejects the unmodified installed .prm device declarations ('unknown electrical parameter: (device)') and exits 1. This does not alter or excuse the separate GF180/IHP OQ-008 missing-deck condition; no deck conversion or fabricated simulation is accepted.",
        "The GF180 resolved-controls package has no routed.gds; replay needs a caller-supplied matching GDS and is not represented as a self-contained passing replay.",
        "Focused 2026-12-18 control on this branch: sky130 xor2 compare_cell_drc exit 0, Magic=14/pijl=14, agreement/count/location all true; existing contact_images adapter required no new source commit.",
        "No claim of current fresh replay for every command is made; exact commands are supplied for proctor execution. Known historical results are identified per row.",
    ]
    actual_paths = {str(p.relative_to(PACKAGE)) for p in ORACLE.rglob("*")
                    if p.is_file() and "__pycache__" not in p.parts}
    inventory_paths = {row["path"] for row in rows}
    assert inventory_paths == actual_paths, (sorted(actual_paths - inventory_paths),
                                             sorted(inventory_paths - actual_paths))
    return {
        "schema": "pijl-silicon-oracle-review-manifest/1",
        "generated_from": {"pdk_lock": "pdks.lock", "pdk_lock_sha256": sha(PACKAGE / "pdks.lock")},
        "pdk_root": "/opt/pdks", "entry_count": len(rows), "script_count": len(specs),
        "inventory_file_count": sum(1 for p in ORACLE.rglob("*") if p.is_file() and "__pycache__" not in p.parts),
        "scope": "Every regular source/fixture/evidence file under oracle/, excluding generated __pycache__ bytecode. Manifests themselves are under evidence/oracle and intentionally not self-hashed.",
        "status": "PROCTOR REVIEW REQUESTED: oracle; inventory and reproduction aid only; no freeze, parity, stage, score or sign-off claim",
        "known_dispositions": dispositions, "files": rows,
    }


def markdown(data: dict) -> str:
    lock = data["generated_from"]["pdk_lock_sha256"]
    lines = [
        "# Oracle proctor review manifest", "",
        "**PROCTOR REVIEW REQUESTED: oracle.** Deterministic inventory of every regular source/fixture/evidence file under `oracle/`; SHA-256 values bind the reviewed bytes. This is not fixture freeze, acceptance, stage/parity, or sign-off. No oracle comparison was weakened or normalized.", "",
        "## Reproduction contract", "",
        "Run commands from `packages/pijl-silicon` with read-only `PDK_ROOT=/opt/pdks`. `/tmp` commands use fresh work directories; existing evidence is not overwritten. `PYTHONPATH=src` and `PYTHONDONTWRITEBYTECODE=1` are explicit. Use installed `/usr/local/bin/magic`, `/usr/bin/netgen-lvs`, `ngspice`, and (with `DISPLAY=:99`) IRSIM. IHP ngspice rows additionally require compiled models in `/opt/ihp-osdi`. Commands marked diagnostic or expected-RED can correctly return nonzero. Placeholders such as `/tmp/CALLER_INVERTER_GDS` are explicit prerequisites, not executable fake inputs. JSON is the authoritative complete inventory; this Markdown repeats every row.", "",
        "NumPy is a declared dependency, not a system-Python precondition. Rows invoking NumPy-dependent code use the literal self-contained launcher `uv run --no-project --with numpy python3`; this supplies NumPy without modifying the source or installed PDK. The `uv` executable and its normal package cache/network access are required on a clean archive. IRSIM needs no NumPy and keeps the system `python3` launcher. Expected RED remains a failed check, not a successful reproduction of agreement.", "",
        f"Installed Ciel hashes from `pdks.lock` (`{lock}`):", "",
    ]
    lock_data = json.loads((PACKAGE / "pdks.lock").read_text())
    for family in FAMILIES:
        item = lock_data["pdks"][family]
        lines.append(f"- **{family}** / {item['selected_variant']}: `{item['ciel_hash']}`")
    lines += ["", "## Known-RED and diagnostic boundaries", ""] + ["- " + x for x in data["known_dispositions"]]

    def row(item):
        tools = ", ".join(item["external_tools"]) or "none (support/verification)"
        text = lambda s: str(s).replace("|", "\\|").replace("\n", " ")
        return f"| `{item['path']}` | `{item['sha256']}` | {tools} | {text(item['classification'] + '; ' + item['notes'])} | `{text(item['reproduction_command'])}` |"

    def section(title, predicate):
        lines.extend(["", "## " + title, "", "| File | SHA-256 | Tool | Class / disposition | Exact reproduction/verification |", "|---|---|---|---|---|"])
        lines.extend(row(item) for item in data["files"] if predicate(item))

    section("GF180MCU first: executable oracle code", lambda x: x["classification"].startswith("executable") and x["pdk_families"] == ["gf180mcu"])
    section("Sky130 executable oracle code", lambda x: x["classification"].startswith("executable") and x["pdk_families"] == ["sky130"])
    section("IHP SG13G2 executable oracle code", lambda x: x["classification"].startswith("executable") and x["pdk_families"] == ["ihp-sg13g2"])
    lines += ["", "The following bytes are inventoried for review, **not declared frozen** by this manifest. Provenance/log files verify by `sha256sum` rather than pretending to execute."]
    section("GF180 versioned golden fixtures and provenance", lambda x: "golden" in x["classification"])
    lines += ["", "Historical logs are separated from executable code. The wake635 GDS/DEF pair is only an input for the known-RED physical replay."]
    section("Historical diagnostic evidence and replay inputs", lambda x: x["classification"].startswith("historical"))
    golden = sum("golden" in x["classification"] for x in data["files"])
    historical = sum(x["classification"].startswith("historical") for x in data["files"])
    lines += ["", "## Completeness", "",
        f"- {data['script_count']} Python scripts/support modules; {golden} golden/provenance files; {historical} historical files; **{data['inventory_file_count']} inventoried files** ({data['entry_count']} family-specific rows).",
        "- Every non-generated regular file under `oracle/` appears in the inventory. Multi-PDK scripts have one row per family, with the same file hash and exact family-specific command.",
        "- `none` means the file itself launches no external program. Consumer commands are supplied where a support module needs one.",
        "- Generated `oracle/__pycache__/*.pyc` files are excluded: they are reproducible bytecode, not source, golden fixtures or historical evidence.",
        "- Manifest files in `evidence/oracle/` are excluded from their own hash inventory to avoid recursive self-hashing.", ""]
    return "\n".join(lines)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true",
        help="verify committed manifests exactly match the deterministic build without writing them")
    args = parser.parse_args()
    result = build()
    outputs = {
        EVIDENCE / "REVIEW-MANIFEST.json": json.dumps(result, indent=2, sort_keys=True) + "\n",
        EVIDENCE / "REVIEW-MANIFEST.md": markdown(result),
    }
    if args.check:
        stale = [str(path) for path, text in outputs.items()
                 if not path.is_file() or path.read_text() != text]
        if stale:
            raise SystemExit("stale oracle review manifest(s): " + ", ".join(stale))
        print(f"checked {result['entry_count']} rows for {result['inventory_file_count']} files")
    else:
        EVIDENCE.mkdir(parents=True, exist_ok=True)
        for path, text in outputs.items():
            path.write_text(text)
        print(f"wrote {result['entry_count']} rows for {result['inventory_file_count']} files")
