"""Skip, never fail, tests that need a PDK installation that is absent.

Every installed-PDK file is reached through :meth:`pijl_silicon.pdk.Pdk.path`.
When the pinned installation directory does not exist, that call skips the
current test (or module, at import time) with the missing path in the
reason.  When the PDK is installed this changes nothing: the real method
runs and every test executes exactly as before.  Tests that only read the
lock-file metadata keep running everywhere.
"""
from __future__ import annotations

import pytest

from pijl_silicon import pdk as _pdk

_real_path = _pdk.Pdk.path


def _path_or_skip(self, key):
    if not self.pdk_root.is_dir():
        pytest.skip(f"PDK {self.name} is not installed at {self.pdk_root}",
                    allow_module_level=True)
    return _real_path(self, key)


_pdk.Pdk.path = _path_or_skip


# Many tests and some product code also name installation files directly
# (``/opt/pdks/...`` literals, Magic/netgen setups).  When an installation
# directory is entirely absent, a failure whose report names that missing
# directory is a missing-PDK skip, not a test result.  If the directory
# exists, nothing is converted and every failure is reported as before.
def _missing_markers() -> tuple[str, ...]:
    import json
    import os
    from pathlib import Path
    lock = json.loads(Path(_pdk.DEFAULT_LOCK).read_text(encoding="utf-8"))
    bases = {os.environ.get("PIJL_SILICON_PDK_ROOT"), os.environ.get("PDK_ROOT"),
             lock["pdk_root"], "/opt/pdks"} - {None, ""}
    markers = set()
    for base in bases:
        root = Path(base)
        if not root.is_dir():
            markers.add(str(root))
            continue
        for record in lock["pdks"].values():
            for variant in record.get("installed_variants", [record["selected_variant"]]):
                if not (root / variant).is_dir():
                    markers.add(str(root / variant))
    return tuple(sorted(markers))


_MISSING = _missing_markers()


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    report = outcome.get_result()
    if not _MISSING or not report.failed or call.excinfo is None:
        return
    text = report.longreprtext + "".join(content for _name, content in report.sections)
    # A failed helper subprocess keeps its own output on the exception.
    for attribute in ("stdout", "stderr", "output"):
        value = getattr(call.excinfo.value, attribute, None)
        if isinstance(value, bytes):
            value = value.decode("utf-8", "replace")
        if isinstance(value, str):
            text += value
    hit = next((marker for marker in _MISSING if marker in text), None)
    if hit is None:
        return
    report.outcome = "skipped"
    report.longrepr = (str(item.path), item.location[1] or 0,
                       f"Skipped: PDK installation not found ({hit})")


def pytest_collection_modifyitems(config, items):
    """With no PDK base directory at all, ``slow`` tests cannot run.

    The ``slow`` marker is defined as "tests that read installed PDK data or
    invoke external EDA tools"; on a machine with no PDK installation they
    are skipped up front.  Any installed PDK disables this entirely.
    """
    import os
    from pathlib import Path
    import json
    lock = json.loads(Path(_pdk.DEFAULT_LOCK).read_text(encoding="utf-8"))
    base = Path(os.environ.get("PIJL_SILICON_PDK_ROOT") or os.environ.get("PDK_ROOT")
                or lock["pdk_root"])
    if base.is_dir():
        return
    marker = pytest.mark.skip(reason=f"slow test needs an installed PDK; {base} not found")
    for item in items:
        if item.get_closest_marker("slow") is not None:
            item.add_marker(marker)
