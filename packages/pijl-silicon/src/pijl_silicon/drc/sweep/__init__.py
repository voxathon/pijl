"""Evidence-only, resumable whole-library DRC comparison.

No result here is a frozen oracle fixture, stage/parity result, or sign-off.
Only valid Magic observations are cached. Pijl DRC always executes afresh.
"""

from .core import CACHE_SCHEMA, CELL_SCHEMA, LEDGER_SCHEMA

__all__ = ["CACHE_SCHEMA", "CELL_SCHEMA", "LEDGER_SCHEMA"]
