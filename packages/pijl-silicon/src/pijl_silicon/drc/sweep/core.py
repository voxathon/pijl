"""Evidence-only whole-library DRC sweep primitives.

Only Magic observations are cached.  Pijl results are always recomputed.  The
cache is deliberately not an oracle fixture: changing the installed lock hash,
GDS bytes, Magic rc/deck/source bytes, parser bytes or cell identity rejects it.
All comparisons delegate to the existing ``oracle.compare_cell_drc`` functions.
"""
from __future__ import annotations

from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from decimal import Decimal
import hashlib
import json
import os
from pathlib import Path
import subprocess
import threading
import tempfile
import time
from typing import Any, Iterable, Sequence

CACHE_SCHEMA = "pijl-silicon-magic-evidence-cache/1"
CELL_SCHEMA = "pijl-silicon-drc-sweep-cell/1"
LEDGER_SCHEMA = "pijl-silicon-drc-sweep-ledger/1"
FAMILIES = ("gf180mcu", "sky130", "ihp-sg13g2")
EXPECTED_TOTAL = 759


def canonical(value: Any) -> str:
    return json.dumps(value, indent=2, sort_keys=True, ensure_ascii=True) + "\n"


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def atomic_json(path: Path, value: Any) -> str:
    text = canonical(value)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(text, encoding="utf-8")
    temporary.replace(path)
    return sha256_bytes(text.encode("utf-8"))


def read_json(path: Path) -> Any:
    # Deliberately strict: no salvage of truncated/corrupt evidence.
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"expected JSON object: {path}")
    return value


def _oracle():
    import sys
    package = Path(__file__).resolve().parents[4]
    oracle = package / "oracle"
    if str(oracle) not in sys.path:
        sys.path.insert(0, str(oracle))
    import compare_cell_drc
    import environment
    return compare_cell_drc, environment


def _pdk_lock(package: Path) -> dict[str, Any]:
    lock_path = package / "pdks.lock"
    lock = read_json(lock_path)
    if sha256_file(package / "src/pijl_silicon/pdk/pdks.lock") != sha256_file(lock_path):
        raise ValueError("root and packaged PDK locks differ")
    return lock


def context(root: Path, family: str) -> dict[str, Any]:
    """Build the fail-closed identity shared by a batch and its cache rows."""
    if family not in FAMILIES:
        raise ValueError(f"unsupported family {family}")
    compare, environment = _oracle()
    package = Path(__file__).resolve().parents[4]
    item = environment.INSTALLED[family]
    variant = environment.variant_root(root, family)
    lock = _pdk_lock(package)
    locked = lock["pdks"][family]
    if locked["ciel_hash"] != item["hash"]:
        raise ValueError(f"{family}: installed environment differs from PDK lock")
    if locked["selected_variant"] != item["variant"]:
        raise ValueError(f"{family}: selected variant differs from PDK lock")
    if locked["stdcell"] != item["library"]:
        raise ValueError(f"{family}: library differs from PDK lock")
    lock_hash = sha256_bytes(canonical(locked).encode("utf-8"))
    gds = compare.library_path(root, family)
    rc = variant / "libs.tech/magic" / (item["variant"] + ".magicrc")
    magic_dir = variant / "libs.tech/magic"
    sources: dict[str, str] = {}
    # Hash every installed Magic source.  This includes includes reachable from
    # the rc file and all deck/cif/GDS fragments, without modifying any of them.
    for path in sorted(magic_dir.iterdir(), key=lambda p: p.name):
        if path.is_file():
            sources[str(path.relative_to(variant))] = sha256_file(path)
    required = {str(rc.relative_to(variant)),
                f"libs.tech/magic/{item['variant']}.tech",
                f"libs.tech/magic/{item['variant']}-drc.tech"}
    if not required.issubset(sources) or not gds.is_file():
        raise FileNotFoundError(f"{family}: required installed GDS/Magic source missing")
    deck = compare.deck_for(family)
    magic_exe = Path(os.environ.get("MAGIC", "/usr/local/bin/magic"))
    version = subprocess.run([str(magic_exe), "-dnull", "-noconsole", "--version"],
                             input="", text=True, capture_output=True, timeout=15,
                             check=False)
    version_text = (version.stdout + version.stderr).strip()
    if version.returncode != 0 or not version_text:
        raise RuntimeError(f"Magic version probe failed: {version.returncode}: {version_text}")
    return {
        "schema": CACHE_SCHEMA,
        "evidence_only": True,
        "frozen_oracle_fixture": False,
        "family": family,
        "variant": item["variant"],
        "library": item["library"],
        "pdk_lock_hash": lock_hash,
        "gds_path": str(gds),
        "gds_sha256": sha256_file(gds),
        "magicrc_path": str(rc),
        "magicrc_sha256": sha256_file(rc),
        "magic_sources_sha256": sources,
        "magic_executable": str(magic_exe),
        "magic_version": version_text,
        "comparison_semantics": {
            "script": "drc(full); exact source reason + exact integer-nm box multisets",
            "oracle_compare_sha256": sha256_file(package / "oracle/compare_cell_drc.py"),
            "sweep_core_sha256": sha256_file(Path(__file__).resolve()),
            "translated_deck_sha256": sha256_bytes(canonical(deck.as_dict()).encode("utf-8")),
            "translated_rule_count": len(deck.rules),
        },
    }


def cell_key(identity: dict[str, Any], cell: str) -> str:
    """Key includes lock hash, exact cell, GDS and exact Magic source/deck hash."""
    key_data = {key: identity[key] for key in (
        "schema", "family", "variant", "library", "pdk_lock_hash",
        "gds_sha256", "magicrc_sha256", "magic_sources_sha256",
        "magic_version", "comparison_semantics")}
    key_data["cell"] = cell
    return sha256_bytes(canonical(key_data).encode("utf-8"))


def _validate_magic_payload(magic: dict[str, Any], family: str, cell: str) -> None:
    """Structural validation is required even for a correctly keyed cache row."""
    compare, environment = _oracle()
    if (magic.get("tech") != environment.INSTALLED[family]["variant"]
            or magic.get("loaded_cell") != cell or magic.get("valid") is not True
            or magic.get("record_error") is not None):
        raise ValueError(f"invalid cached Magic identity/status for {cell}")
    records = magic.get("violations")
    if not isinstance(records, list) or magic.get("drc_count") != len(records):
        raise ValueError(f"invalid cached Magic violation count for {cell}")
    internal_nm = magic.get("internal_nm_per_unit")
    for record in records:
        if not isinstance(record, dict) or record.get("reason_id") != compare.reason_id(record.get("message", "")):
            raise ValueError(f"invalid cached Magic reason for {cell}")
        if (len(record.get("internal_box", [])) != 4
                or len(record.get("box_nm", [])) != 4):
            raise ValueError(f"invalid cached Magic record for {cell}")
        if [str(Decimal(v) * internal_nm) for v in record["internal_box"]] != record["box_nm"]:
            raise ValueError(f"invalid cached Magic coordinates for {cell}")
    if sorted({compare.reason_id(r["message"]) for r in records}) != magic.get("reason_ids"):
        raise ValueError(f"invalid cached Magic reason index for {cell}")


def run_magic_batch(root: Path, family: str, cells: Sequence[str],
                    identity: dict[str, Any], cache_dir: Path,
                    work_root: Path, *, max_workers: int = 2,
                    semaphore: threading.Semaphore | None = None) -> dict[str, dict[str, Any]]:
    """Run exact oracle functions with aggregate concurrency capped by caller.

    Magic launches are independent: each call uses the installed single-cell
    oracle function.  The caller supplies at most two concurrent calls total.
    This deliberately avoids changing Magic state or comparison semantics.
    """
    from concurrent.futures import ThreadPoolExecutor
    compare, _ = _oracle()
    cache_dir.mkdir(parents=True, exist_ok=True)
    work_root.mkdir(parents=True, exist_ok=True)
    cached: dict[str, dict[str, Any]] = {}
    missing: list[str] = []
    for cell in cells:
        key = cell_key(identity, cell)
        path = cache_dir / family / (key + ".json")
        try:
            row = read_json(path)
            if (row.get("schema") != CACHE_SCHEMA or row.get("key") != key
                    or row.get("cell") != cell or row.get("identity") != identity
                    or not isinstance(row.get("magic"), dict)
                    or row["magic"].get("valid") is not True):
                raise ValueError(f"cache identity mismatch: {path}")
            expected = sha256_bytes(canonical(row["magic"]).encode("utf-8"))
            if row.get("magic_sha256") != expected:
                raise ValueError(f"cache payload digest mismatch: {path}")
            _validate_magic_payload(row["magic"], family, cell)
            cached[cell] = row["magic"]
        except FileNotFoundError:
            missing.append(cell)
    if missing:
        def one(cell: str) -> tuple[str, dict[str, Any]]:
            work = work_root / cell
            work.mkdir(parents=True, exist_ok=True)
            if semaphore is None:
                return cell, compare.magic(root, family, cell, work)
            with semaphore:
                return cell, compare.magic(root, family, cell, work)
        with ThreadPoolExecutor(max_workers=min(max_workers, len(missing))) as pool:
            fresh = dict(pool.map(one, missing))
        for cell, magic in fresh.items():
            if not magic.get("valid"):
                raise ValueError(f"Magic failed for {family}/{cell}: {magic.get('record_error')}")
            key = cell_key(identity, cell)
            row = {"schema": CACHE_SCHEMA, "key": key, "family": family,
                   "cell": cell, "identity": identity, "magic": magic,
                   "magic_sha256": sha256_bytes(canonical(magic).encode("utf-8")),
                   "evidence_only": True, "frozen_oracle": False}
            atomic_json(cache_dir / family / (key + ".json"), row)
            cached[cell] = magic
    return {cell: cached[cell] for cell in cells}

def compare_cell(root: Path, family: str, cell: str, identity: dict[str, Any],
                 magic: dict[str, Any]) -> dict[str, Any]:
    """Run pijl fresh and use the existing exact comparator without edits."""
    compare, _ = _oracle()
    deck = compare.deck_for(family)
    ours = compare.ours(root, family, cell, deck)
    count_agreement, comparison_note = compare.agreement(deck, magic, ours)
    exact, location_note = compare.location_agreement(deck, magic, ours)
    magic_counts = Counter(v["reason_id"] for v in magic["violations"])
    our_counts = Counter(ours.get("by_rule", {}))
    magic_events, our_events, event_error = compare.location_events(deck, magic, ours)
    only_magic = magic_events - our_events
    only_ours = our_events - magic_events
    return {
        "schema": CELL_SCHEMA, "evidence_only": True,
        "family": family, "cell": cell,
        "cache_key": cell_key(identity, cell),
        "magic_valid": magic.get("valid") is True,
        "ours_valid": ours.get("valid") is True,
        "agreement": exact, "count_agreement": count_agreement,
        "comparison_note": comparison_note, "location_note": location_note,
        "location_event_error": event_error,
        "magic_reason_counts": dict(sorted(magic_counts.items())),
        "ours_rule_counts": dict(sorted(our_counts.items())),
        "magic_violations": magic["violations"],
        "ours_violations": ours.get("violations"),
        "ours_error": None if ours.get("valid") else {
            "type": ours.get("error_type"), "message": ours.get("error")},
        "magic_only_locations": [{"rule": r, "box_nm": list(box), "count": n}
                                  for (r, box), n in sorted(only_magic.items())],
        "ours_only_locations": [{"rule": r, "box_nm": list(box), "count": n}
                                 for (r, box), n in sorted(only_ours.items())],
        "magic_reason_total": magic.get("magic_reason_total"),
        "translated_rules_executed": ours.get("executed_rules"),
        "unsupported_rules": ours.get("unsupported_rules"),
    }


def inventory(root: Path) -> dict[str, list[str]]:
    compare, _ = _oracle()
    result = {family: compare.cells(root, family) for family in FAMILIES}
    expected = {"gf180mcu": 229, "sky130": 446, "ihp-sg13g2": 84}
    if {family: len(cells) for family, cells in result.items()} != expected:
        raise ValueError("installed per-PDK cell counts differ from directive inventory")
    if sum(map(len, result.values())) != EXPECTED_TOTAL:
        raise ValueError("installed total is not 759")
    return result


def run_sweep(root: Path, output: Path, *, families: Sequence[str] = FAMILIES,
              jobs: int = 2, batch_size: int = 8, resume: bool = True,
              limits: dict[str, int] | None = None) -> dict[str, Any]:
    if jobs not in (1, 2):
        raise ValueError("jobs must be 1 or 2 (aggregate Magic concurrency cap)")
    if not 2 <= batch_size <= 16:
        raise ValueError("batch size must be 2..16 cells per Magic launch")
    package = Path(__file__).resolve().parents[4]
    all_cells = inventory(root)
    source_paths = [package / "oracle/compare_cell_drc.py"]
    source_paths += sorted((package / "src/pijl_silicon").rglob("*.py"))
    source_hash = sha256_bytes(b"".join(str(p.relative_to(package)).encode() + p.read_bytes()
                                         for p in source_paths))
    output.mkdir(parents=True, exist_ok=True)
    magic_slots = threading.Semaphore(jobs)
    cache_dir = output / "magic_cache"
    cell_dir = output / "cells"
    cell_dir.mkdir(parents=True, exist_ok=True)
    contexts = {family: context(root, family) for family in families}
    for family, identity in contexts.items():
        atomic_json(output / "identities" / (family + ".json"), identity)
    tasks: list[tuple[str, str]] = []
    for family in families:
        cells = all_cells[family]
        if limits and family in limits:
            cells = cells[:limits[family]]
        tasks.extend((family, cell) for cell in cells)
    failures: list[dict[str, Any]] = []
    started = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="pijl-drc-sweep-") as temporary:
        work_root = Path(temporary)
        # Batches are the unit of Magic concurrency.  Pijl is evaluated in the
        # same worker, so there are never more than two Magic processes.
        batches = [(family, tuple(cell for f, cell in tasks[index:index + batch_size] if f == family))
                   for family in families
                   for index in range(0, sum(f == family for f, _ in tasks), batch_size)]
        batches = [(family, cells) for family, cells in batches if cells]

        def run_batch(family: str, cells: Sequence[str]) -> list[dict[str, Any]]:
            identity = contexts[family]
            work = work_root / family / (cell_key(identity, cells[0])[:16] + "-" + str(len(cells)))
            work.mkdir(parents=True, exist_ok=True)
            batch_start = time.monotonic()
            magic_results = run_magic_batch(root, family, cells, identity, cache_dir, work,
                                            max_workers=jobs, semaphore=magic_slots)
            magic_elapsed = time.monotonic() - batch_start
            rows: list[dict[str, Any]] = []
            for cell in cells:
                start = time.monotonic()
                # Resume reuses only Magic observations.  Pijl is deliberately
                # re-run on every invocation; no pijl-result cache exists.
                row = compare_cell(root, family, cell, identity, magic_results[cell])
                row["identity"] = identity
                row["source_sha256"] = source_hash
                row["pijl_elapsed_s"] = time.monotonic() - start
                atomic_json(cell_dir / family / (cell + ".json"), row)
                rows.append(row)
            timing = {"family": family, "cells": list(cells),
                      "batch_size": len(cells), "magic_wall_s": magic_elapsed,
                      "batch_wall_s": time.monotonic() - batch_start}
            with (output / "timings.jsonl").open("a", encoding="utf-8") as stream:
                stream.write(json.dumps(timing, sort_keys=True) + "\n")
                stream.flush()
                os.fsync(stream.fileno())
            return rows

        # Serial scheduling within each family avoids concurrent writes to the
        # same deterministic output directory; two families can run together.
        family_batches = {family: [(f, c) for f, c in batches if f == family] for family in families}
        def run_family(family: str) -> list[dict[str, Any]]:
            rows: list[dict[str, Any]] = []
            for _, cells in family_batches[family]:
                rows.extend(run_batch(family, cells))
            return rows
        with ThreadPoolExecutor(max_workers=jobs) as pool:
            futures = {family: pool.submit(run_family, family) for family in families}
            for family, future in futures.items():
                try:
                    future.result()
                except Exception as exc:
                    failures.append({"family": family, "type": type(exc).__name__, "message": str(exc)})
    ledger = build_ledger(root, output, families=families, limits=limits)
    ledger["failures"] = sorted(failures, key=lambda row: (row["family"], row["type"], row["message"]))
    ledger["sweep_wall_s"] = time.monotonic() - started
    atomic_json(output / "ledger.json", ledger)
    return ledger


def _checkpoint_identity(row: dict[str, Any], current: dict[str, Any]) -> None:
    if row.get("identity") != current:
        raise ValueError(f"stale cell identity for {row.get('family')}/{row.get('cell')}")


def build_ledger(root: Path, output: Path, *, families: Sequence[str] = FAMILIES,
                 limits: dict[str, int] | None = None) -> dict[str, Any]:
    """Deterministically rank exact differences; timing lives outside this data."""
    compare, _ = _oracle()
    all_cells = inventory(root)
    rows: list[dict[str, Any]] = []
    contexts: dict[str, Any] = {}
    for family in families:
        contexts[family] = read_json(output / "identities" / (family + ".json"))
        if contexts[family] != context(root, family):
            raise ValueError(f"stale identity artifact for {family}")
        cells = all_cells[family]
        if limits and family in limits:
            cells = cells[:limits[family]]
        for cell in cells:
            row = read_json(output / "cells" / family / (cell + ".json"))
            _checkpoint_identity(row, contexts[family])
            if row.get("cell") != cell or row.get("family") != family:
                raise ValueError(f"cell artifact mismatch for {family}/{cell}")
            rows.append(row)
    per_family: dict[str, Any] = {}
    mismatch_ledger: list[dict[str, Any]] = []
    for family in families:
        family_rows = [r for r in rows if r["family"] == family]
        deck = compare.deck_for(family)
        by_statement = {rule.name: compare.reason_id(rule.message) for rule in deck.rules}
        grouped: dict[tuple[str, str, str], dict[str, Any]] = {}
        for row in family_rows:
            magic_by_rule = Counter(v["reason_id"] for v in row["magic_violations"])
            ours_by_rule = Counter()
            for violation in row.get("ours_violations") or []:
                ours_by_rule[by_statement.get(violation.get("rule"), "<unmapped>")] += 1
            for rule in sorted(set(magic_by_rule) | set(ours_by_rule)):
                magic_count = magic_by_rule[rule]
                ours_count = ours_by_rule[rule]
                magic_only = sum(item["count"] for item in row["magic_only_locations"] if item["rule"] == rule)
                ours_only = sum(item["count"] for item in row["ours_only_locations"] if item["rule"] == rule)
                if not (magic_count != ours_count or magic_only or ours_only):
                    continue
                key = (family, rule, "difference")
                group = grouped.setdefault(key, {"pdk": family, "rule": rule,
                    "affected_cells": [], "magic_violations": 0, "pijl_violations": 0,
                    "magic_only_locations": 0, "pijl_only_locations": 0,
                    "cells": []})
                group["affected_cells"].append(row["cell"])
                group["magic_violations"] += magic_count
                group["pijl_violations"] += ours_count
                group["magic_only_locations"] += magic_only
                group["pijl_only_locations"] += ours_only
                group["cells"].append({"cell": row["cell"],
                    "magic_count": magic_count, "pijl_count": ours_count,
                    "magic_only_locations": [x for x in row["magic_only_locations"] if x["rule"] == rule],
                    "pijl_only_locations": [x for x in row["ours_only_locations"] if x["rule"] == rule]})
        for group in grouped.values():
            group["affected_cell_count"] = len(group["affected_cells"])
            group["affected_cells"] = sorted(group["affected_cells"])
            group["cells"] = sorted(group["cells"], key=lambda x: x["cell"])
        mismatch_ledger.extend(grouped.values())
        per_family[family] = {
            "requested_cells": len(family_rows), "reported_cells": len(family_rows),
            "magic_valid": sum(r["magic_valid"] for r in family_rows),
            "pijl_valid": sum(r["ours_valid"] for r in family_rows),
            "exact_count_and_location_agreement": sum(r["agreement"] is True for r in family_rows),
            "exact_disagreement": sum(r["agreement"] is False for r in family_rows),
            "agreement_unknown_or_failure": sum(r["agreement"] is None for r in family_rows),
            "count_agreement": sum(r["count_agreement"] is True for r in family_rows),
            "magic_violations": sum(len(r["magic_violations"]) for r in family_rows),
            "pijl_violations": sum(len(r.get("ours_violations") or []) for r in family_rows),
            "pijl_failures": [{"cell": r["cell"], "error": r["ours_error"]}
                               for r in family_rows if not r["ours_valid"]],
        }
    mismatch_ledger.sort(key=lambda g: (-g["affected_cell_count"],
        -(g["magic_only_locations"] + g["pijl_only_locations"]),
        -g["magic_violations"] - g["pijl_violations"], g["pdk"], g["rule"]))
    return {"schema": LEDGER_SCHEMA, "status": "evidence-only; not a stage/parity/freeze/sign-off claim",
            "expected_inventory": {"gf180mcu": 229, "sky130": 446, "ihp-sg13g2": 84, "total": 759},
            "requested_families": list(families), "limits": limits or {},
            "identities": contexts, "per_pdk": per_family,
            "ranking": "affected cells desc, exact one-sided locations desc, violations desc, PDK/rule asc",
            "mismatch_ledger": mismatch_ledger}
