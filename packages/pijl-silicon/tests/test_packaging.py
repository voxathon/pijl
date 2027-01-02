"""Keep run artifacts out of the import package and its built wheel."""
from __future__ import annotations

import importlib
from pathlib import Path, PurePosixPath
import subprocess
import zipfile

import pytest


ROOT = Path(__file__).resolve().parents[1]
PACKAGE = PurePosixPath("pijl_silicon")
PACKAGE_DATA = {
    PurePosixPath("pijl_silicon/drc/gf180mcu_rules.txt"),
    PurePosixPath("pijl_silicon/drc/ihp_sg13g2_rules.txt"),
    PurePosixPath("pijl_silicon/drc/sky130_rules.txt"),
    PurePosixPath("pijl_silicon/pdk/pdks.lock"),
    # source of the native A* (route/_native.py compiles it on first use)
    PurePosixPath("pijl_silicon/route/_maze.cpp"),
}
ARTIFACT_SUFFIXES = {
    ".cdl", ".cir", ".def", ".ext", ".gds", ".json", ".log", ".md",
    ".out", ".spice", ".stdout", ".svg",
}
ARTIFACT_WORDS = ("ACCEPTANCE", "DISPOSITION", "EVIDENCE", "HANDOFF")


def assert_code_and_declared_package_data(names) -> None:
    package_files = set()
    for raw_name in names:
        if raw_name.endswith("/"):
            continue
        name = PurePosixPath(raw_name)
        # Executable diagnostic helpers are code, not evidence payloads. All
        # non-code artifacts are rejected even when their parent is evidence/.
        if name.is_relative_to(PACKAGE) and name.suffix == ".py":
            continue
        upper_name = name.as_posix().upper()
        assert "evidence" not in (part.lower() for part in name.parts), raw_name
        assert not any(word in upper_name for word in ARTIFACT_WORDS), raw_name
        assert name.suffix.lower() not in ARTIFACT_SUFFIXES, raw_name
        if name.is_relative_to(PACKAGE):
            package_files.add(name)
    assert package_files == PACKAGE_DATA


def test_tracked_source_contains_only_code_and_declared_package_data():
    result = subprocess.run(
        ["git", "ls-files", "-z", "--", "src/pijl_silicon"],
        cwd=ROOT, check=True, capture_output=True,
    )
    names = [name.decode().removeprefix("src/")
             for name in result.stdout.split(b"\0") if name]
    assert names
    assert_code_and_declared_package_data(names)


def test_built_wheel_contains_no_evidence_or_run_artifacts(tmp_path, monkeypatch):
    uv_build = pytest.importorskip("uv_build")
    # Call the backend module by name so pytest's assertion rewriting and import
    # modes cannot shadow the freshly downloaded build dependency.
    backend = importlib.reload(uv_build)
    monkeypatch.chdir(ROOT)
    wheel_name = backend.build_wheel(str(tmp_path))
    with zipfile.ZipFile(tmp_path / wheel_name) as wheel:
        names = wheel.namelist()
    assert any(name.startswith("pijl_silicon/") and name.endswith(".py")
               for name in names)
    assert_code_and_declared_package_data(names)
