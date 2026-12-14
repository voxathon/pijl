"""A bundled mod's files may only change along with its version (mod.json's).

pijl copies a bundled mod into the mods folder once, and over that copy again only
when the shipped version is newer (mods.install_bundled). A change shipped without a
version bump never reaches anyone who already has the mod: the Junk Drawer's 1-lane
defaults and EXTEND didn't, until 1.2.

bundled_mods.lock records each mod's version and a hash of its files. Changed a mod?
Bump its version in mod.json, then run

    python tests/test_bundled_versions.py

to rewrite the lock.
"""

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BUNDLED = ROOT / "src" / "pijl" / "bundled"
LOCK = Path(__file__).resolve().parent / "bundled_mods.lock"


def digest(mod: Path) -> str:
    """A hash of the mod's files (paths and bytes), the version in mod.json left out."""
    h = hashlib.sha256()
    for f in sorted(p for p in mod.rglob("*") if p.is_file() and "__pycache__" not in p.parts):
        data = f.read_bytes().replace(b"\r\n", b"\n")  # (a Windows checkout's line ends)
        if f.name == "mod.json":
            manifest = json.loads(data)
            manifest.pop("version", None)
            data = json.dumps(manifest, sort_keys=True).encode()
        h.update(f.relative_to(mod).as_posix().encode() + b"\0" + data + b"\0")
    return h.hexdigest()


def current() -> dict:
    return {
        m.name: {"version": json.loads((m / "mod.json").read_text())["version"], "files": digest(m)}
        for m in sorted(BUNDLED.iterdir())
        if (m / "__init__.py").is_file()
    }


def test_a_changed_bundled_mod_has_a_new_version():
    lock, now = json.loads(LOCK.read_text()), current()
    for name, mod in now.items():
        was = lock.get(name)
        if was is None or was == mod:
            continue
        assert mod["version"] != was["version"], (
            f"bundled mod {name!r} changed but its version is still {mod['version']}: "
            "bump it in mod.json (or nobody who has it gets the change), then run "
            "`python tests/test_bundled_versions.py`"
        )
        raise AssertionError(f"{name} is {mod['version']} now: run `python tests/test_bundled_versions.py`")
    assert set(lock) == set(now), "a bundled mod came or went: run `python tests/test_bundled_versions.py`"


if __name__ == "__main__":
    LOCK.write_text(json.dumps(current(), indent=2) + "\n")
    print(f"wrote {LOCK.relative_to(ROOT)}", file=sys.stderr)
