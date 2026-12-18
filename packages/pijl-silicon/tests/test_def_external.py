"""OQ-014 third-party DEF I/O coverage and explicit coverage limitations.

The upstream DEF blobs are immutable inputs.  Round-trip success is not a
physical-validity or macro-resolution claim; manifest limitations are tested
as limitations, while the original empty-PDK-vendor checks stay in test_def.py.
"""
from __future__ import annotations

import hashlib
import importlib
import json
import os
from pathlib import Path

import pytest


defio = importlib.import_module("pijl_silicon.io.def")
leflib = importlib.import_module("pijl_silicon.io.lef")

FIXTURES = Path(__file__).parent / "fixtures" / "def_external"
MANIFEST_PATH = FIXTURES / "manifest.json"
MANIFEST = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
FIXTURE_BY_ID = {entry["path"]: entry for entry in MANIFEST["fixtures"]}
PDK_ROOT = Path(os.environ.get("PDK_ROOT", "/opt/pdks"))

# Select a single expensive input without deselecting the other cases.  The
# default and an unset/empty selector both mean the complete eight-file corpus.
# This is a bounded-run facility, not a skip or an expected failure.
SELECTED = os.environ.get("PIJL_DEF_EXTERNAL")
ENTRIES = ([FIXTURE_BY_ID[SELECTED]] if SELECTED
           else MANIFEST["fixtures"])
IDS = [entry["path"] for entry in ENTRIES]


def _ids(entry: dict) -> str:
    return entry["path"]


@pytest.fixture(scope="module")
def installed_macros() -> dict[str, frozenset[str]]:
    result: dict[str, frozenset[str]] = {}
    for family in sorted({entry["pdk_family"] for entry in MANIFEST["fixtures"]}):
        entry = next(item for item in MANIFEST["fixtures"]
                     if item["pdk_family"] == family)
        names: set[str] = set()
        for relative in entry["installed_lef"]:
            path = PDK_ROOT / relative
            if not path.is_file():
                pytest.skip(f"installed LEF not available: {path}")
            names.update(macro.name for macro in leflib.read(path).macros)
        result[family] = frozenset(names)
    return result


def test_exact_append_only_corpus_and_provenance():
    """Byte identity is checked before any parser can report a round trip."""
    paths = {entry["path"] for entry in MANIFEST["fixtures"]}
    assert len(paths) == len(MANIFEST["fixtures"]) == 8
    actual = {str(path.relative_to(FIXTURES))
              for path in FIXTURES.rglob("*.def")}
    assert actual == paths
    assert (FIXTURES / "PROVENANCE.md").is_file()
    for entry in MANIFEST["fixtures"]:
        data = (FIXTURES / entry["path"]).read_bytes()
        assert len(data) == entry["bytes"], entry["path"]
        assert hashlib.sha256(data).hexdigest() == entry["sha256"], entry["path"]
        assert entry["source_url"] and len(entry["commit"]) == 40
        assert entry["source_path"] and entry["license"] in {
            "BSD-3-Clause", "Apache-2.0"}
        assert entry["attribution"]


@pytest.mark.parametrize("entry", ENTRIES, ids=_ids)
def test_external_def_no_loss_and_second_write_stable(entry, tmp_path):
    path = FIXTURES / entry["path"]
    first = defio.read(path)

    # The lossless tree contains all tokens/comments, including properties and
    # extension sections that have no typed convenience property.  Expected
    # section/cardinality data also guards against a well-formed generic tree
    # with broken typed views (for example merged multiline PINS entries).
    actual_sections = [{"name": section.name, "count": section.count,
                        "statements": len(section.statements)}
                       for section in first.sections]
    assert actual_sections == entry["expected_sections"]
    assert len(first.components) == entry["expected_components"]
    assert len(first.pins) == entry["expected_pins"]
    assert len(first.nets) == entry["expected_nets"]
    for section in first.sections:
        if section.name in {"COMPONENTS", "PINS", "NETS", "SPECIALNETS",
                            "VIAS", "REGIONS", "GROUPS"}:
            # The IHP ethmac source itself declares NETS 11552 but has no net
            # entries.  Preserve and expose that limitation, never invent nets.
            if section.count != len(section.statements):
                assert (entry["path"].endswith("ihp_ethmac/floorplan.def")
                        and section.name == "NETS" and section.count == 11552
                        and not section.statements)
                continue
            assert len(section.statements) == section.count
            assert all(statement.tokens[0].text == "-"
                       for statement in section.statements)

    # Use real file writes as well as strings: this is write/read/write, not
    # merely parse/dumps on an already-canonical in-memory representation.
    once_path = tmp_path / "once.def"
    twice_path = tmp_path / "twice.def"
    defio.write(first, once_path)
    once_bytes = once_path.read_bytes()
    second = defio.read(once_path)
    assert defio.semantic_snapshot(second) == defio.semantic_snapshot(first)
    assert [(c.name, c.macro, c.placement) for c in second.components] == [
        (c.name, c.macro, c.placement) for c in first.components]
    def pin_view(pin):
        return (pin.name, pin.net, pin.direction,
                [(token.text, token.quoted) for token in pin.statement.tokens])
    assert [pin_view(pin) for pin in second.pins] == [
        pin_view(pin) for pin in first.pins]
    assert [(n.name, n.connections, n.routed_layers) for n in second.nets] == [
        (n.name, n.connections, n.routed_layers) for n in first.nets]
    defio.write(second, twice_path)
    assert twice_path.read_bytes() == once_bytes


@pytest.mark.parametrize("entry", ENTRIES, ids=_ids)
def test_external_def_macro_coverage_is_honest(entry, installed_macros):
    document = defio.read(FIXTURES / entry["path"])
    referenced = {component.macro for component in document.components}
    assert len(referenced) == entry["referenced_macro_count"]
    missing = sorted(referenced - installed_macros[entry["pdk_family"]])
    assert missing == entry["missing_macros"]
    if missing:
        assert entry["macro_validation"] == "limited_missing_macros"
    else:
        assert entry["macro_validation"] == "all_referenced_macros_resolved"
        # Only these two installed-macro cases are macro-resolution passes.
        assert entry["path"] in {
            "openroad/openroad/drt/test/gcd_sky130hd.def",
            "caravel/def/caravel_clocking.def"}


def test_routed_and_ihp_coverage_limits_are_not_overstated():
    routed = [entry["path"] for entry in MANIFEST["fixtures"]
              if entry["coverage"] == "sky130 routed"]
    assert routed == ["caravel/def/caravel_clocking.def"]
    for entry in MANIFEST["fixtures"]:
        if entry["pdk_family"] == "ihp-sg13g2":
            assert entry["expected_nets"] == 0
            assert entry["missing_macros"]
            assert "floorplan only" in entry["coverage"]
