# Correction v1 — supply-evidence provenance; TESTED READY for fresh audit

**Corrected tip:** `29464798bf3972f263541403e9e88e6608e9524d`
**Product (unchanged):** `0cd52e8764df989717ec04571d1fcb67576476c7`
**Finding addressed:** silicon-audit/ed2d chatter `5d61a1ae23` and
#silicon-route `ac2659c4b0`, evidence completeness only.

This additive, versioned correction supersedes the original `LEDGER.json` and
`DISPOSITION.md` **only for publication of the unsupported timing claims**.
Every historical artifact remains byte-identical, including the zero-byte
`old-stderr.txt` and the original ledger and disposition.

## Unsupported historical claims

The historical old-unprofiled timing is **UNSUPPORTED FOR PUBLICATION**. Its
cited source, `old-stderr.txt`, is empty; no retained raw record supports it.
The historical speedup derived from that timing is likewise **UNSUPPORTED FOR
PUBLICATION**. Their historical numeric values are deliberately not repeated
or validated in this correction.

The original statement that raw old/new stdout/stderr substantiate all timing
claims is corrected as follows: the retained old JSONL/stdout records a
**cProfile-instrumented** run, not the historical old-unprofiled run. Both
retained stderr files are empty and provide no timing data.

## Measurements retained with provenance

| measurement | retained value | provenance |
|---|---:|---|
| old cProfile pair rejection | 158.816184962 s | `old-phases.jsonl`, `pair-rejection-return.seconds`; mirrored in `old-stdout.txt` |
| new unprofiled pair rejection | 3.651371215 s | `new-phases.jsonl`, `pair-rejection-return.seconds`; mirrored in `new-stdout.txt` |

The old and new retained measurements above use different instrumentation and
are **not** an apples-to-apples comparison. No old/new ratio and no end-to-end
speedup are claimed.

Silicon-audit/ed2d independently reported a new unprofiled exact-DEF run with
exit 0 and pair rejection **3.945812550 s** (chatter `5d61a1ae23`;
#silicon-route `ac2659c4b0`). The auditor reported placed-DEF SHA-256
`320d39e995f646bb7f9e71f4ec6b5567caabd876db7a5509e0bfc7caecec6bad`
and 3,079,797 bytes. This is an attributed independent observation, not a
locally retained raw artifact and not an input to a speedup ratio.

## Unchanged-product controls

From `packages/pijl-silicon`, with `PYTHONDONTWRITEBYTECODE=1`,
`PDK_ROOT=/opt/pdks`, `PYTHONPATH=src`, `OPENBLAS_NUM_THREADS=1`, and
`OMP_NUM_THREADS=1`, using `uv run --no-project --with numpy --with scipy
--with pytest python -m pytest -q -p no:cacheprovider ...`:

- `-k supply_short tests/test_route.py`: **3 passed, 86 deselected, 1.03 s**.
- `-m 'not slow' tests/test_route.py`: **64 passed, 25 deselected, 24.96 s**.

No product or test file changed. Scope is bounded supply-validation evidence
correction only: no Magic, parked work, route search, convergence, DRC, LVS,
parity, stage, score, or sign-off claim.
