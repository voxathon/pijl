# RV32E v1 candidate — PREPARATION / NOT VALIDATED

This is an unapproved source-level preparation artifact. It is **not a benchmark**,
has no score, has not entered a physical flow, and has no PROCTOR SIGN-OFF.

Current local checkpoint is RED and must not be promoted as validated:

- Native pijl macro and scalar generic export exist; export is 17,189 cells and
  25,465 nets. `generate.py --check` is intended to check deterministic creation.
- The independent interpreter reaches EBREAK after 32 events, but the immutable
  program reports failure: x1=`0xffffffff`, data u32@8=`0xbacfffff` instead of
  `0xc0de0001`, and data u32@12=`0xffffffff` instead of zero.
- Generic-vs-reference differential testing has not completed. Earlier structural
  smoke checks exposed sequential wiring and export issues; the current candidate
  still requires complete reset/PC/register/trace validation.
- The shared ladder exporter omits CONST cell values. The RV32E-local generator
  wraps it and annotates top-level CONST values without changing shared files.
  This needs independent review and must not be treated as established oracle
  behavior. There is no third-party RTL/transistor comparison in this package.
- Directed decode/register/branch/memory tests, negative controls, exact artifact
  hashes, and independent silicon-audit review are still required.

Only source-level generic/reference validation is authorized for this preparation.
No DRC/LVS/STA/timing/power/transistor-flow command or score has been run.
