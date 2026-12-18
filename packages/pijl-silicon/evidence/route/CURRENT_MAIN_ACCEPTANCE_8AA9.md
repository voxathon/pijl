# Current-main bounded routing acceptance evidence (8aa9)

Evidence only on exact clean main `08014626c49bfd10d32a6375acbfca96ab1ef575`;
all commands used `PDK_ROOT=/opt/pdks` and `PYTHONPATH=src`. No product,
test, oracle, PDK, tolerance, fixture, skip, or design change is claimed.

- `pytest tests/test_route.py -q -m 'not slow' --tb=short`: **33 passed,
  21 deselected in 15.58 s**.
- Full `pytest tests/test_route.py -q --tb=short`: **52 passed, 2 failed in
  112.03 s**. The focused GF180 full_adder two-net seed-23 control passed.
  The failures are the unchanged sky130 logical-versus-primitive TEXT
  expectation (`KeyError: 'a'`) and its preserved GF180 SHA expectation
  (actual `f996b402d002ed9dfb5bc38d55a3c4fe2c82319ca576f9851c098727a9c14387`,
  expected `854c0b53...`), not new route geometry failures.
- A fresh real `full_adder/v2/gf180mcu.json` place/route at seed 23,
  `iterations=0`, placed all **8 nets** in 5.33 s, then failed closed after
  45.81 s: `RouteError: net __port/full_adder/2/0 cannot reach
  ('full_adder/6/5', 'A2') without crossing LEF OBS, another pin, or a prior
  net`. Thus the validated two-net prefix fallback does **not** complete the
  full eight-net design; the next deterministic route-owned acceptance gap is
  the later A2 terminal, not the already-fixed PIN-a prefix.

This preserves every existing RED and makes no stage, parity, freeze, RV32E,
score, or sign-off claim.
