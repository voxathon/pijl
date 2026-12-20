"""Cached-Magic-only, bounded fresh-pijl whole-library evidence.

This module never calls Magic.  It reads the immutable cache identity and rows
created by :mod:`pijl_silicon.drc.sweep.core`, validates every payload before
use, and delegates each fresh comparison to ``core.compare_cell``.  Per-cell
checkpoints are resumable only when the complete product/comparator source
fingerprint is identical; they are not a reusable pijl-result cache.
"""
from __future__ import annotations

from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import re
import time
from typing import Any, Sequence

from . import core

CURRENT_CELL_SCHEMA = "pijl-silicon-drc-current-cell/1"
CURRENT_CHUNK_SCHEMA = "pijl-silicon-drc-current-chunk/1"
CURRENT_LEDGER_SCHEMA = "pijl-silicon-drc-current-ledger/1"


def stream_directory(evidence: Path, stream: str,
                     main_sha: str | None = None) -> Path:
    """Select an isolated evidence stream; never rewrite a historical stream."""
    if re.fullmatch(r"(?:current_main|main_[0-9a-f]{10})", stream) is None:
        raise ValueError("stream must be current_main or main_<10 lowercase hex>")
    if (stream.startswith("main_") and main_sha is not None
            and stream != "main_" + main_sha[:10]):
        raise ValueError("stream directory prefix does not match exact main SHA")
    return evidence / stream


def product_fingerprint(package: Path) -> dict[str, Any]:
    """Hash every product Python source and the unchanged exact comparator."""
    paths = [package / "oracle/compare_cell_drc.py"]
    paths += sorted(p for p in (package / "src/pijl_silicon").rglob("*.py")
                    if "drc/sweep" not in p.relative_to(package / "src/pijl_silicon").as_posix())
    digest = hashlib.sha256()
    files: dict[str, str] = {}
    for path in paths:
        relative = path.relative_to(package).as_posix()
        value = core.sha256_file(path)
        files[relative] = value
        digest.update(relative.encode("utf-8") + b"\0" + value.encode("ascii") + b"\n")
    return {
        "algorithm": "sha256 of relative-path NUL file-sha256 LF records",
        "sha256": digest.hexdigest(),
        "file_count": len(files),
        "files_sha256": files,
        "sweep_core_sha256": core.sha256_file(Path(core.__file__).resolve()),
        "cached_driver_sha256": core.sha256_file(Path(__file__).resolve()),
    }


def load_identity(evidence: Path, family: str) -> dict[str, Any]:
    """Read, rather than regenerate, the identity to which cache keys are bound."""
    identity = core.read_json(evidence / "identities" / (family + ".json"))
    if identity.get("family") != family or identity.get("schema") != core.CACHE_SCHEMA:
        raise ValueError(f"invalid preserved cache identity for {family}")
    semantics = identity.get("comparison_semantics", {})
    current_core = core.sha256_file(Path(core.__file__).resolve())
    if semantics.get("sweep_core_sha256") != current_core:
        raise ValueError(f"preserved {family} cache identity no longer matches sweep core")
    return identity


def load_magic(evidence: Path, family: str, cell: str,
               identity: dict[str, Any]) -> tuple[dict[str, Any], str]:
    """Validate one exact cached Magic row; absence is fatal, never a launch."""
    key = core.cell_key(identity, cell)
    path = evidence / "magic_cache" / family / (key + ".json")
    row = core.read_json(path)  # FileNotFoundError deliberately propagates.
    if (row.get("schema") != core.CACHE_SCHEMA or row.get("key") != key
            or row.get("cell") != cell or row.get("family") != family
            or row.get("identity") != identity or not isinstance(row.get("magic"), dict)):
        raise ValueError(f"cached Magic identity mismatch for {family}/{cell}")
    magic = row["magic"]
    expected = core.sha256_bytes(core.canonical(magic).encode("utf-8"))
    if row.get("magic_sha256") != expected:
        raise ValueError(f"cached Magic payload digest mismatch for {family}/{cell}")
    core._validate_magic_payload(magic, family, cell)
    return magic, key


def source_metadata(package: Path, main_sha: str) -> dict[str, Any]:
    if len(main_sha) != 40 or any(c not in "0123456789abcdef" for c in main_sha):
        raise ValueError("main SHA must be an exact lowercase 40-character commit")
    value = product_fingerprint(package)
    value["main_sha256"] = main_sha
    return value


def validate_checkpoint(row: dict[str, Any], family: str, cell: str,
                        source: dict[str, Any], identity: dict[str, Any]) -> None:
    if (row.get("schema") != CURRENT_CELL_SCHEMA or row.get("family") != family
            or row.get("cell") != cell or row.get("source") != source
            or row.get("cache_identity") != identity
            or row.get("cache_key") != core.cell_key(identity, cell)):
        raise ValueError(f"stale or invalid current checkpoint for {family}/{cell}")
    result = row.get("result")
    if not isinstance(result, dict) or result.get("schema") != core.CELL_SCHEMA:
        raise ValueError(f"missing exact comparison result for {family}/{cell}")
    if (result.get("family") != family or result.get("cell") != cell
            or result.get("cache_key") != row["cache_key"]
            or result.get("magic_valid") is not True
            or not isinstance(result.get("ours_valid"), bool)
            or result.get("agreement") not in (True, False, None)):
        raise ValueError(f"invalid exact comparison status for {family}/{cell}")
    if row.get("result_sha256") != core.sha256_bytes(core.canonical(result).encode("utf-8")):
        raise ValueError(f"current checkpoint result digest mismatch for {family}/{cell}")


def write_cell(directory: Path, family: str, cell: str, source: dict[str, Any],
               identity: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
    row = {
        "schema": CURRENT_CELL_SCHEMA,
        "evidence_only": True,
        "family": family,
        "cell": cell,
        "source": source,
        "cache_identity": identity,
        "cache_key": result["cache_key"],
        "magic_launched": False,
        "result": result,
        "result_sha256": core.sha256_bytes(core.canonical(result).encode("utf-8")),
    }
    core.atomic_json(directory / family / (cell + ".json"), row)
    return row


def compare_chunks(root: Path, evidence: Path, family: str, main_sha: str, *,
                   chunk_size: int = 8, max_chunks: int | None = None,
                   resume: bool = True, stream: str = "current_main") -> dict[str, Any]:
    """Run at most one fresh pijl process, sequentially, in bounded chunks."""
    if family not in core.FAMILIES:
        raise ValueError(f"unsupported family {family}")
    if not 1 <= chunk_size <= 16:
        raise ValueError("chunk size must be 1..16")
    if max_chunks is not None and max_chunks < 1:
        raise ValueError("max_chunks must be positive")
    package = Path(__file__).resolve().parents[4]
    source = source_metadata(package, main_sha)
    identity = load_identity(evidence, family)
    cells = core.inventory(root)[family]
    output = stream_directory(evidence, stream, main_sha)
    cell_dir = output / "cells"
    chunk_dir = output / "chunks" / family
    started = time.monotonic()
    chunks = [cells[index:index + chunk_size] for index in range(0, len(cells), chunk_size)]
    if max_chunks is not None:
        chunks = chunks[:max_chunks]
    chunk_summaries: list[dict[str, Any]] = []
    for index, chunk_cells in enumerate(chunks, 1):
        chunk_path = chunk_dir / (f"{index:03d}.json")
        expected_names = list(chunk_cells)
        if resume and chunk_path.exists():
            previous = core.read_json(chunk_path)
            if (previous.get("schema") != CURRENT_CHUNK_SCHEMA
                    or previous.get("source") != source
                    or previous.get("cells") != expected_names):
                raise ValueError(f"stale chunk checkpoint {chunk_path}")
            for cell in expected_names:
                row = core.read_json(cell_dir / family / (cell + ".json"))
                validate_checkpoint(row, family, cell, source, identity)
            chunk_summaries.append({"chunk": index, "cells": expected_names,
                                    "reused_exact_source_checkpoint": True})
            continue
        batch_started = time.monotonic()
        for cell in chunk_cells:
            magic, _ = load_magic(evidence, family, cell, identity)
            cell_started = time.monotonic()
            result = core.compare_cell(root, family, cell, identity, magic)
            result["pijl_elapsed_s"] = time.monotonic() - cell_started
            write_cell(cell_dir, family, cell, source, identity, result)
        summary = {
            "schema": CURRENT_CHUNK_SCHEMA,
            "evidence_only": True,
            "family": family,
            "chunk": index,
            "cells": expected_names,
            "source": source,
            "magic_launched": False,
            "magic_workers": 0,
            "pijl_workers": 1,
            "chunk_wall_s": time.monotonic() - batch_started,
        }
        core.atomic_json(chunk_path, summary)
        chunk_summaries.append({"chunk": index, "cells": expected_names,
                                "reused_exact_source_checkpoint": False,
                                "chunk_wall_s": summary["chunk_wall_s"]})
    ledger = build_family_ledger(root, evidence, family, main_sha, stream=stream)
    ledger["invocation"] = {
        "chunks": chunk_summaries,
        "wall_s": time.monotonic() - started,
        "magic_launched": False,
        "magic_workers": 0,
        "pijl_workers": 1,
    }
    core.atomic_json(output / (family + "_progress.json"), ledger)
    return ledger


def _rows_for_family(root: Path, evidence: Path, family: str,
                     main_sha: str, stream: str = "current_main") -> tuple[list[dict[str, Any]], list[str], dict[str, Any], dict[str, Any]]:
    package = Path(__file__).resolve().parents[4]
    source = source_metadata(package, main_sha)
    identity = load_identity(evidence, family)
    expected = core.inventory(root)[family]
    rows: list[dict[str, Any]] = []
    missing: list[str] = []
    for cell in expected:
        path = stream_directory(evidence, stream, main_sha) / "cells" / family / (cell + ".json")
        if not path.exists():
            missing.append(cell)
            continue
        row = core.read_json(path)
        validate_checkpoint(row, family, cell, source, identity)
        # Revalidate the cached payload used by every comparison when forming
        # the final evidence ledger, not only when initially executing a chunk.
        load_magic(evidence, family, cell, identity)
        rows.append(row["result"])
    rows.sort(key=lambda row: row["cell"])
    return rows, missing, source, identity


def _mismatch_groups(family: str, rows: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    compare, _ = core._oracle()
    deck = compare.deck_for(family)
    by_statement = {rule.name: compare.reason_id(rule.message) for rule in deck.rules}
    grouped: dict[tuple[str, str], dict[str, Any]] = {}
    for row in rows:
        magic_by_rule = Counter(v["reason_id"] for v in row["magic_violations"])
        ours_by_rule = Counter()
        for violation in row.get("ours_violations") or []:
            ours_by_rule[by_statement.get(violation.get("rule"), "<unmapped>")] += 1
        for rule in sorted(set(magic_by_rule) | set(ours_by_rule)):
            magic_count = magic_by_rule[rule]
            ours_count = ours_by_rule[rule]
            magic_only = [x for x in row["magic_only_locations"] if x["rule"] == rule]
            ours_only = [x for x in row["ours_only_locations"] if x["rule"] == rule]
            if not (magic_count != ours_count or magic_only or ours_only):
                continue
            group = grouped.setdefault((family, rule), {
                "pdk": family, "rule": rule, "affected_cells": [],
                "magic_violations": 0, "pijl_violations": 0,
                "magic_only_locations": 0, "pijl_only_locations": 0, "cells": []})
            group["affected_cells"].append(row["cell"])
            group["magic_violations"] += magic_count
            group["pijl_violations"] += ours_count
            group["magic_only_locations"] += sum(x["count"] for x in magic_only)
            group["pijl_only_locations"] += sum(x["count"] for x in ours_only)
            group["cells"].append({"cell": row["cell"], "magic_count": magic_count,
                "pijl_count": ours_count, "magic_only_locations": magic_only,
                "pijl_only_locations": ours_only})
    answer = list(grouped.values())
    for group in answer:
        group["affected_cell_count"] = len(group["affected_cells"])
        group["affected_cells"].sort()
        group["cells"].sort(key=lambda item: item["cell"])
    answer.sort(key=lambda group: (-group["affected_cell_count"],
        -(group["magic_only_locations"] + group["pijl_only_locations"]),
        -(group["magic_violations"] + group["pijl_violations"]), group["pdk"], group["rule"]))
    return answer


def _family_summary(family: str, rows: Sequence[dict[str, Any]], expected_count: int,
                    missing: list[str]) -> dict[str, Any]:
    return {
        "installed_cells": expected_count,
        "completed_cells": len(rows),
        "missing_cells": missing,
        "complete": not missing and len(rows) == expected_count,
        "magic_valid": sum(row["magic_valid"] is True for row in rows),
        "pijl_valid": sum(row["ours_valid"] is True for row in rows),
        "exact_count_and_location_agreement": sum(row["agreement"] is True for row in rows),
        "exact_disagreement_RED": sum(row["agreement"] is False for row in rows),
        "agreement_unknown_or_failure": sum(row["agreement"] is None for row in rows),
        "count_agreement": sum(row["count_agreement"] is True for row in rows),
        "magic_violations": sum(len(row["magic_violations"]) for row in rows),
        "pijl_violations": sum(len(row.get("ours_violations") or []) for row in rows),
        "pijl_elapsed_s": sum(float(row.get("pijl_elapsed_s", 0.0)) for row in rows),
        "pijl_failures": [{"cell": row["cell"], "error": row["ours_error"]}
                          for row in rows if not row["ours_valid"]],
    }


def build_family_ledger(root: Path, evidence: Path, family: str,
                        main_sha: str, *, stream: str = "current_main") -> dict[str, Any]:
    rows, missing, source, identity = _rows_for_family(root, evidence, family, main_sha, stream)
    expected_count = len(core.inventory(root)[family])
    return {
        "schema": CURRENT_LEDGER_SCHEMA,
        "status": "evidence-only cached-Magic/fresh-pijl; not a stage/parity/freeze/sign-off claim",
        "family": family,
        "stream": stream,
        "main_sha256": main_sha,
        "source": source,
        "cache_identity": identity,
        "magic_launched": False,
        "per_pdk": {family: _family_summary(family, rows, expected_count, missing)},
        "ranking": "affected cells desc, exact one-sided locations desc, violations desc, PDK/rule asc",
        "mismatch_ledger": _mismatch_groups(family, rows),
    }


def build_complete_ledger(root: Path, evidence: Path, main_sha: str, *,
                          stream: str = "current_main") -> dict[str, Any]:
    families = list(core.FAMILIES)
    partial = {family: build_family_ledger(root, evidence, family, main_sha, stream=stream)
               for family in families}
    incomplete = [family for family in families if not partial[family]["per_pdk"][family]["complete"]]
    if incomplete:
        raise ValueError("cannot finalize incomplete current-main families: " + ", ".join(incomplete))
    per_pdk = {family: partial[family]["per_pdk"][family] for family in families}
    mismatches = [group for family in families for group in partial[family]["mismatch_ledger"]]
    mismatches.sort(key=lambda group: (group["pdk"], -group["affected_cell_count"],
        -(group["magic_only_locations"] + group["pijl_only_locations"]),
        -(group["magic_violations"] + group["pijl_violations"]), group["rule"]))
    result = {
        "schema": CURRENT_LEDGER_SCHEMA,
        "status": "evidence-only cached-Magic/fresh-pijl; not a stage/parity/freeze/sign-off claim",
        "main_sha256": main_sha,
        "stream": stream,
        "source": partial[families[0]]["source"],
        "cache_identities": {family: partial[family]["cache_identity"] for family in families},
        "magic_launched": False,
        "expected_inventory": {"gf180mcu": 229, "sky130": 446, "ihp-sg13g2": 84, "total": 759},
        "per_pdk": per_pdk,
        "total": {
            "completed_cells": sum(row["completed_cells"] for row in per_pdk.values()),
            "magic_valid": sum(row["magic_valid"] for row in per_pdk.values()),
            "pijl_valid": sum(row["pijl_valid"] for row in per_pdk.values()),
            "exact_count_and_location_agreement": sum(row["exact_count_and_location_agreement"] for row in per_pdk.values()),
            "exact_disagreement_RED": sum(row["exact_disagreement_RED"] for row in per_pdk.values()),
            "agreement_unknown_or_failure": sum(row["agreement_unknown_or_failure"] for row in per_pdk.values()),
            "magic_violations": sum(row["magic_violations"] for row in per_pdk.values()),
            "pijl_violations": sum(row["pijl_violations"] for row in per_pdk.values()),
            "pijl_elapsed_s": sum(row["pijl_elapsed_s"] for row in per_pdk.values()),
        },
        "ranking": "PDK asc, then affected cells desc, exact one-sided locations desc, violations desc, rule asc",
        "mismatch_ledger": mismatches,
    }
    core.atomic_json(stream_directory(evidence, stream, main_sha) / "ledger.json", result)
    return result
