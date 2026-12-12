# scout map: `collapse=macros` (macro-level LUT)

Facts verified by running code in the sandbox (numpy 2.x/scipy 1.18 via
`uv sync`; full suite 552 passed). Paths relative to repo root.

## 1. How `eval=lut` tabulates pure kinds today

- `src/pijl/sim/lut.py:56` `tabulate(t)` — the whole mechanism.
  - `lut.py:60-63` cache hit: `_tables[t]`, a `weakref.WeakKeyDictionary`
    keyed by the **PartType object** (`lut.py:53`). One table per kind object,
    reused by every instance and every Circuit built from that same MacroType
    instance.
  - `lut.py:66` guard: `t.pure and t.has("eval") and t.outs and k <= KMAX`.
  - `lut.py:39` `KMAX = 4` (4^4 = 256 rows; row offset fits a byte).
  - `lut.py:67-69` rows: `np.arange(4**k)`, input i = `(rows >> 2*i) & 3`,
    i.e. **row = in0 + 4*in1 + 16*in2 + 64*in3**, each a 4-state **code**
    (`logic.py:32 CODE = np.uint8`; `logic.py:35 Level`: Z=0, ZERO=1, ONE=2,
    X=3). X/Z are just rows 0..3 of each input, so every table is total over
    4-state values by construction.
  - `lut.py:69` `ctx = Ctx([None]*len(rows), 0, 0.0)` — `Ctx.n` is
    `len(ctx.parts)` (`contract.py:328`); a pure eval must not touch ctx.
  - `lut.py:71-74` `_evaluate(t, ctx, ins)` (`circuit.py:2178`) then checks
    shape `(len(t.outs), 4**k)` and `table.max() <= 3`.
  - `lut.py:64,75-77` any failure ⇒ `table = None` ⇒ that kind still runs
    batch-at-a-time (`batches.py`) in the same step; a kind that lands in
    `c.faults` or whose batch has `no_table` also gets `None` (`lut.py:95`).
- Use: `_Plan` (`lut.py:84`, built at `lut.py:153` `_plan(c)`, cached on
  `c._lut_plan` and rebuilt when `c._eval_batches()` identity changes,
  `lut.py:155-157`). `_Plan` puts 6-input-wide unit arrays together at
  `lut.py:115`; the row a step computes is
  `table_start + in0 + 4*in1 + 16*in2 + 64*in3` (module docstring
  `lut.py:10`). Entry points: `run_all` (`lut.py:164`), `run_all_tracked`
  (`lut.py:177`), `run_some` (`lut.py:193`), `_settle` (`lut.py:213`).
  `COSTS` at `lut.py:42`.

**Prototype finding (important for the builder):** a table bigger than
`KMAX` is refused by `tabulate` for *any* type. A collapsed macro with 5-6
inputs therefore needs either a larger cap for macro kinds or its own table
store — do not rely on `lut.tabulate` as-is. Measured: evaluating a 6-input
`eval` over all 4096 rows costs **0.07 ms**, so a `collapse` table of 4^6 rows
is cheap to build once (a full-adder body built by settling, see §6, cost
~21 ms in a deliberately unoptimised loop).

## 2. Tick/settle loop and where macros are expanded

- Stepper bound once per Circuit: `circuit.py:721-732`
  (`stepper = {"adaptive": dirty, "off": plain}[self.config.dirty]`,
  `evaluator = {"batches": batches, "lut": lut}[self.config.eval]`), config
  stored at `circuit.py:618`. `sim/plain.py:17 step()` = `_run_all()` then
  `_carry()`, `tick += 1`, decrement settling counters;
  `plain.py:31 run_until_stable(limit)` compares `_pins.states` before/after.
  `sim/dirty.py` is the same shape with dirty sets.
- **Macros are never evaluated**: `circuit.py:33` docstring. `_make`
  (`circuit.py:977`) sees `body = getattr(t, "body", None)` and calls
  `_expand` (`circuit.py:1018`); `_expand` is at `circuit.py:1062` and builds
  the body as *hidden* parts + wires, joining outside pins to the body's
  IN/OUT ports so inside and outside are one net. Later instances are stamped
  from a `_Blueprint` (`circuit.py:983-986`, `_stamp` at `circuit.py:1025`).
  `macros.py:11` says the same: "a macro costs exactly one gate of delay" per
  gate inside.
- Consequence measured: a 1-gate macro (IN,IN→AND→OUT) needs **2 steps** to
  settle after an input changes (`run_until_stable` returns 2 when the output
  actually flips, 1 when it doesn't), and the instance occupies 4 hidden part
  rows with one `AND` batch. With `collapse`, the macro must become one
  evaluated row instead of a body, i.e. **1 step** and 1 unit. Timing and
  glitches differ by design — must be documented (`docs/`, plus a note in
  `sim/config.py`'s Options block).

## 3. Engine options: the exact pattern `eval` uses (minimal diff shape)

1. `src/pijl/sim/config.py:28-31` `OPTIONS` dict — add
   `"collapse": ("off", "macros")` (**first entry is the default**, see
   `config.py:5`).
2. `config.py:34-37` `EngineConfig` dataclass — add `collapse: str =
   OPTIONS["collapse"][0]`. `__post_init__` (`:39`), `parse` (`:45`) and
   `__str__` (`:60`) all loop over `fields(self)`/`OPTIONS`, so nothing else
   changes. Also add an "Options:" paragraph at `config.py:12-21`.
3. `src/pijl/prefs.py:52-70` — `SECTIONS`'s "Engine" group is generated from
   `OPTIONS`, so the new pref key `engine.collapse` appears automatically;
   add a label/hint in `_ENGINE_LABELS`/`_ENGINE_HINTS` (`prefs.py:27-28`).
   `prefs.engine_config()` (`prefs.py:152-157`) also loops over `OPTIONS`.
   `parse_text` handles `Choice` via `setting.values` (`prefs.py:145-148`);
   see `tests/test_launcher.py:80-84` for the typed-values test.
4. CLI/startup: nothing to add. `cli.py:11` documents `--engine OPTIONS`;
   `cli.py:94` `set_default(prefs.engine_config(values))`. `Circuit.__init__`
   reads `config.default()` (`circuit.py:618`).
5. Tests that enumerate every engine combination and will need a decision
   (either pin `collapse="off"` there or extend the sweep):
   `tests/test_circuit.py:493` and `tests/test_buses.py:412`, both
   `EngineConfig(**dict(zip(OPTIONS, combo))) for combo in itertools.product(*OPTIONS.values())`.
   Adding an option **doubles** both sweeps; with the default first and the
   reference `EngineConfig(dirty="off", eval="batches")`, extend carefully or
   the suite time doubles.
6. Where the option must be read: bind it like the others at
   `circuit.py:721-732` (e.g. `self._collapse = self.config.collapse == "macros"`)
   and consult it in `_make`/`_make_one` (`circuit.py:981`, `:1017`) *before*
   `_expand`, so a collapsed macro never expands.

## 4. `pure`, and how feedback/state is detectable

- `PartType.pure: bool = False` at `src/pijl/parts/contract.py:157`
  ("outputs depend only on inputs: the engine may optimize it");
  `FunctionPart.pure = True` at `contract.py:345`; `part()` at
  `contract.py:357` makes those. `has(hook)` at `contract.py:218`.
- Verified on the built-ins: `IN`, `OUT`, `CLK`, `SPLIT` have `pure=False`;
  `AND`, `NAND`, `NOT`, `XOR`, `BUF`, `TRI` have `pure=True, has("eval")`;
  `CLK` is `pure=False` but `has("eval")` (so a body containing a clock is
  never eligible). `PULL`, `DFF`, `LATCH`, `PACK` are **not** shipped kinds —
  latches in tests are built from `NAND`/`AND`+`NOT` with a feedback wire
  (`tests/test_macros.py` helpers, `notes/example-d-latch.json`).
- `MacroType` (`src/pijl/macros.py:33`) sets **no `pure`** ⇒ `False`
  inherited; its `uses` (`macros.py:60`) is the set of macros used directly in
  the body. `macros.py:29 CycleError` guards macro-definition cycles;
  `MacroBook.contains` at `macros.py:135`.
  **Eligibility of a body must therefore be computed by walking the body**:
  every referenced kind must satisfy `t.pure and t.has("eval")` (recursing
  into nested `macro:` types via `Catalog.get`), and the body's own wiring must
  be acyclic — a *structural* cycle check over the body's parts+wires (pins
  graph), which is exactly what makes a NAND latch ineligible. Note `pure`
  alone is not enough: `TRI` and `PULL`-style kinds are pure yet weak/joined;
  `sh.tabulable` (`circuit.py:2130`) is the existing signal that a kind's pins
  can be tabulated at all.
- Cycle detection primitive that works here: `scipy.sparse.csgraph
  .connected_components(g, directed=True, connection="strong")` (already
  imported in `circuit.py:87-88`; verified: a 0→1→2→1 graph gives SCCs
  marking {1,2}, a cycle). A body is combinational iff every nontrivial SCC
  contains no part the design needs to settle through (simplest safe form:
  the whole body's pin graph is a DAG).
- Also note `circuit.py:2032`: a type needs the slow path when
  `bool(t.joins) or getattr(t, "body", None) is not None or layout_props(t)
  is None`, and `circuit.py:2119`: a part with no body starts lane by lane.
  A collapsed macro should keep `layout()` (`macros.py:62`) exactly as it is
  (same `ins`/`outs`/`widths`) so pins, buses and props are untouched.

## 5. Full test suite: command and conventions

- Command (verified green, 552 passed in ~42 s):
  `PYGLET_HEADLESS=1 PYTHONPATH=src uv run --no-sync python -m pytest -q`
  - The repo's venv is read-only in the sandbox: `uv sync` fails on
    `.venvs/gek`. What worked:
    `UV_PROJECT_ENVIRONMENT=$XDG_CACHE_HOME/pjvenv uv sync --all-extras --all-groups`
    then run with the same env var plus `uv run --no-sync`.
  - pytest has **no** `--timeout` plugin here; don't pass it.
  - `tests/sv/toolchain.py:1-20` explains `iverilog` lookup; the sv/equiv
    tests skip (not fail) when no compiler is found. `PIJL_IVERILOG_BIN`,
    `$XDG_CACHE_HOME/iv/usr/bin`, or `tools/fetch_iverilog.sh`.
  - CI: `.github/workflows/tests.yml` installs iverilog + libEGL and runs
    pytest; `HEADLESS.md` documents `PYGLET_HEADLESS`.
- Conventions to copy:
  - `tests/test_circuit.py` builds tiny part scripts inline with `part(...)`
    (e.g. `:472` `MAJ`, and a tick-dependent `BLINK`), and cross-checks
    engines tick-for-tick (`:493`).
  - `tests/test_macros.py:138 test_a_macro_computes_like_its_body` builds a
    macro from a `Snapshot` via `catalog({...})` and drives IN/OUT; helpers
    `w()`, `wrap()`, `random_board()` there are what new collapse tests should
    reuse. `:358 test_wrapping_parts_in_macros_never_changes_behavior` and
    `:401`-`:437` cover nested macros/blueprints (= nested-macro risk).
  - Fixture style: `monkeypatch.setenv("PIJL_DATA"/"PIJL_ENGINE", ...)`
    (`tests/test_launcher.py:25-27`); prefs tests at `:80-84` and `:185-215`.
  - Macro fixtures on disk: `notes/example-d-latch.json`; `tools/
    equiv_macros.py`, `tools/equiv_buffers.py` are the existing
    macro-equivalence scripts.

## 6. Where to build the macro table (chosen shape)

Mirrors `tabulate` (`lut.py:56`) but per `MacroType`:

1. **Eligibility** (per macro, once, cached): walk the body; every part kind
   pure+eval+tabulable; recurse into nested macros; the body's pin graph is a
   DAG. Fail ⇒ the instance expands exactly as today.
2. **Build**: a scratch `Circuit` from the same `Catalog`, one instance of the
   macro, `IN` per input pin, `OUT` per output pin (this is precisely
   `macros.Catalog` + `Circuit.add_part("macro:…")` as in
   `tests/test_macros.py:143`). For each of the 4^k rows drive
   `[Z, ZERO, ONE, X][code]` on the INs and `run_until_stable(limit)`
   (`plain.py:31`), then read the OUTs' input states. Assert it settled
   (feedback noise would make `n is None`).
   **Verified**: for a full adder (3 IN, 2 OUT, 6 gates) this reproduces the
   expanded board's answer on **all 64 rows including X and Z rows**, 0
   mismatches, ~21 ms unoptimised.
3. **Serve it in one step**: the cheapest shape found is to give the collapsed
   instance a `pure=True` type with an `eval` (a `MacroType` subclass whose
   `body` is `None`, so `_make`'s `getattr(t, "body", None)` skips
   `_expand` at `circuit.py:1017`, keeping `ins`/`outs`/`layout` identical):
   `eval` gathers `ctx.n` row indices as `row = c0 + 4*c1 + 16*c2 …` and
   indexes the table. Verified: `lut.tabulate` still refuses it at k>KMAX, and
   its output matched the table on all 64 rows in 1 step. Alternative: teach
   `_Plan`/`tabulate` about a per-type table override and a `KMAX` of 6.
4. **Cache**: key on the `MacroType` object, like `lut._tables`
   (`lut.py:53`), so all instances and all boards share one table. Invalidate
   when the macro's body changes (`MacroBook.forget`/revision,
   `macros.py:130`; `Catalog.get` at `macros.py:164`).

## Risks

- **Nested-macro purity**: `MacroType.uses` (`macros.py:60`) only sees direct
  uses; a nested macro type may itself be ineligible. Recurse, and note a
  nested macro that is itself collapsed must not change the *table* you build
  for the outer one (build tables from the expanded/plain bodies, i.e. with
  `collapse` off in the scratch circuit, or you'll bake in timing-dependent
  answers).
- **Feedback detection**: `pure` alone does not exclude latches — a D-latch is
  `NAND`s plus a wire loop (`tests/test_macros.py` fixtures,
  `notes/example-d-latch.json`). Structural SCC check (§4) is required; also
  refuse any body containing a kind with `pure=False` or `has("eval")==False`,
  and any joined/tri-state output (see `tabulable`, `circuit.py:2130`).
- **X/Z handling**: tables are total (every 4^k row is evaluated, matching
  `lut.tabulate`). API-1 part scripts coerce X/Z to 0 and force X on output
  (`_evaluate`, `circuit.py:2183-2192`) — record whatever the expanded board
  would give, do not "improve" it. `run_until_stable` compares *all* pin
  states, so power-on X (`circuit.py:1016`) and `settle_ticks` randomness
  matter: build the table on a circuit with `settle_ticks=0`.
- **4^k table size**: k=6 ⇒ 4096 rows/cell × outputs, fine (0.07 ms/eval).
  k=8 ⇒ 65536, ~16× and starts to hurt; make the cap configurable and default
  it to 6. A macro with buses (`widths` > 1) multiplies per-lane: consider
  counting `sum(widths)` rather than pin count.
- **Timing/glitches**: collapsed answers in one step, expanded in one per
  gate. Anything asserting exact tick counts or `run_until_stable` return
  values (`plain.py:31`) will change for collapsed macros by design — keep the
  option off by default and document it in `sim/config.py`'s Options block and
  `docs/`.
- **Suite surface**: `itertools.product(*OPTIONS.values())` sweeps at
  `test_circuit.py:493` / `test_buses.py:412` double in size; the "option off
  = tick-for-tick identical" test is the guard that today's behavior is
  untouched.
