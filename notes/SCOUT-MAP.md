# pijl codebase map (scout 2254) — for `pijl export-sv`

Facts verified by running things in this sandbox. Paths relative to repo root.
Packaging: `pyproject.toml` (`[project.scripts] pijl = "pijl:main"`), setuptools
replacement `uv_build`, `requires-python >=3.12`, `.python-version` = 3.13.

## 1. CLI
- `src/pijl/cli.py` (564 lines) — the only entry point. `src/pijl/__init__.py:main()`
  and `src/pijl/__main__.py` both call `cli.main`.
- `cli.COMMANDS = ("launch", "gui", "prefs", "run", "list", "bench")` (cli.py:56).
  `cli._parser()` (cli.py:~190) builds argparse subparsers; **register a new
  subcommand there** (`sub.add_parser("export-sv", parents=[common], ...)` with
  the shared `common(SUPPRESS)` parent for `-p/--project --data --engine --safe`).
  Dispatch: `cli.main()` ends with `if args.command == "list": ... ; return _run(engine, args)`
  (~cli.py:130-140) — add a branch before the `_run` fallback.
- Mods are loaded first for every command except launch/prefs: `_load_mods()`
  (cli.py:~145). `pijl: mod new: ...` warnings go to stderr; harmless.
- Project open errors: `pijl: can't open the project: no project at <path>`
  → returns 1 (cli.py `_fail`). `Engine(args.project)` builds the harness.
- `pijl run` (cli.py `_run`, ~cli.py:280):
  - `engine.harness(macro, settle_ticks=args.noise, seed=args.seed)`.
  - one-shot `pijl run M a=1 b=0` → `_apply` + settle + `_answer` (`q=1 nq=0`).
  - `--table` → `_table` (header `" ".join(in_lanes) + " | " + " ".join(out_lanes)`).
  - stream `pijl run M -` → `_stream`: per line `a=1 b=X`, all-bits string, JSON
    object, `step N`, `#`/blank ignored; answer = `read()` printed as
    `name=level` (or JSON with `--json`); after each line settle (or `--ticks N`).
  - `--raw` → `_raw`: `0 1 X Z` per input lane in pin order, `;` apply early,
    `@n=L` drive pin n (1-based) without running, `?` prints one char per output.
  - `--bin` → `pipe.serve` (see HEADLESS.md for the frame format).
  - exit codes: 0 ok, 1 couldn't run, 2 bad args/input, 3 didn't settle.
- `pijl list` (`_list`, cli.py:~250): prints `title [id]  (ins) -> (outs)`,
  buses as `name:lanes`.

## 2. Save / project format and loader API
- Data root: `project.data_root()` = `$PIJL_DATA` else per-user dir.
  Layout `src/pijl/project.py` docstring: `<root>/projects/<name>/{project.json,
  library.json, macros/<id>.json, parts/}`.
- `project.Project(path)` dataclass; `.macros_dir`, `.parts_dir`.
  `Project.open(name)` creates a project (not what a test wants; write files yourself).
- **Macro file format** (`src/pijl/storage.py` docstring, FORMAT = 1, one part /
  wire per line):
  ```json
  {"pijl": 1, "title": "d latch", "mods": ["..."],
   "parts": [{"uid": 1, "kind": "IN", "label": "d", "pos": [0,300]},
             {"uid": 3, "macro": "d-latch", "pos": [150,50]},
             {"uid": 9, "kind": "CLK", "pos": [0,0], "props": {"period": 4}}],
   "wires": [{"uid": 1, "from": {"part": 1, "out": 0}, "to": {"part": 3, "in": 0},
              "bends": [[x,y]], "color": "name", "width": 8}],
   "boxes": [...]}
  ```
  - kinds: `IN`, `OUT`, `AND`, `NAND`, `OR`, `XOR`, `NOT`, `BUF`, `TRI`, `CLK`,
    `PULLUP`, `PULLDOWN`, `SPLIT` (+ mod parts `7SEG`, `HEX`, `BAR`), or
    `"macro": "<id>"` for a placed macro (never both keys).
  - wire end: pin `{"part": uid, "in"/"out": index}`; **macro pin**
    `{"part": uid, "pin": <uid of the IN/OUT port inside the macro>}`; junction
    `{"wire": uid, "at": [x,y]}`; `{"wire": <own uid>, "at": ...}` = free end.
  - `label` only on IN/OUT (becomes the pin name); unlabeled ports are numbered
    by position. `props` only non-default values. `width` only for buses.
- Loader API: `storage.decode(data_dict, types) -> storage.Loaded`
  (`.snapshot`, `.warnings`, `.title`, `.mods`); `storage.load_file(path, types)`;
  `storage.encode(snapshot, types, title, mods) -> dict`; `storage.dumps(dict) -> text`.
  `MacroStore(folder)` (`storage.py:357`): `.ids() .titles() .find(title) .find_id(id)
  .title(id) .uses(id) .save(id, snap, types=None, title=None) .load(id, types)`.
- In-memory `src/pijl/snapshot.py`: `Snapshot(parts: dict[uid, (kind,label,x,y,props)],
  wires: dict[uid, (src_ref, dst_ref, bends, src_pt, dst_pt)], wire_colors, wire_widths,
  boxes)`. `EndRef` = `("p", part_uid, is_input: bool, pin_index)` or `("w", wire_uid)`;
  junction point `None` for pin ends. `MACRO = "macro:"`.
- Sim→save: nothing writes; export is read-only over a `Snapshot`/`Catalog`.

## 3. Part types / primitive registry
`src/pijl/parts/` — `registry.py` (loading, `Registry.get/__contains__`),
`contract.py` (`PartType`, `part()`, `layout_of`, `MAX_WIDTH = 64`, `GRID_STEP = 20`),
`ports.py` (IN/OUT, engine-defined; scripts may not define a `port`),
`settings.py` (Number/Text/Toggle/Choice), `templates/` (copied into each project's
`parts/`; loaded by `parts.load(folder)`; `parts.builtin_registry()` for templates).

| kind | ins | outs | semantics |
|---|---|---|---|
| `IN` | – | `out` (width prop) | macro input / switch; drives a constant; click toggles |
| `OUT` | `in` (width prop) | – | macro output / LED; reads only |
| `AND` | a b | out | `a & b` |
| `NAND` | a b | out | `~(a & b)` |
| `OR` | a b | out | `a | b` |
| `XOR` | a b | out | `a ^ b` |
| `NOT` | a | out | `~a` |
| `BUF` | a | out | `a & 1` (X in → X out) |
| `TRI` | a en | out | `en ? a : Z` (`where(en,a,Z)`); unknown en → X |
| `CLK` | – | clk | `tick % period >= (period+1)//2` (`period` prop, default 32) |
| `PULLUP`/`PULLDOWN` | in | out | inline (`joins=(("in","out"),)`), `weak=("out",)`, drives 1/0 weakly; `priority` prop 0..9 |
| `SPLIT` | bus / fans | fans / bus | bus ↔ lane groups, `width`, `pattern` ("4,4","1x8"), `flip` |
| mod `7SEG` | a b c d e f g dp | – | display, no eval |
| mod `HEX` | 8 4 2 1 | – | display, face() decodes |
| mod `BAR` | (8 lanes) | – | 8-LED bar |
No adder, DFF, D-latch or counter primitive exists: **all are macro-level
circuits** (built from NAND etc.) — export must handle them structurally.

`PartType`: class attrs `ins`, `outs`, `props`, `settings`, `pure`, `weak`,
`joins`, `widths` (pin → lanes or prop name), `port`; hooks `eval(ctx,*ins)`,
`open/close/frame/changed/action/face/click/click_cell/layout(props)`.
`layout_of(t, props) -> Layout(ins, outs, widths, joins)` — **the one place to get
an instance's real pins** (SPLIT and buses depend on props).

## 4. Engine semantics (`src/pijl/sim/circuit.py` module docstring is authoritative)
- 4-state 2-bit codes (`src/pijl/logic.py`): `Z=00, 0=01, 1=10, X=11`; a net is the
  OR of its drivers (fights → X); no driver → Z; a gate reads Z as X.
- Nets: everything joined by wires; junctions attach to another wire by uid
  (always a smaller uid), so wiring is a graph → connected components (scipy).
- One `Circuit.step()` = one tick = one gate delay: all parts compute from current
  inputs, then nets carry values. Feedback loops are legal (latch = 2 ticks/round trip).
- Power-on: outputs X (IN at 0), `settle_ticks` (default 64 in engine/cli) injects
  seeded random 0/1s for a while; `settle()`/`run_until_stable` steps until nothing
  changes (CLI limit `--max-ticks`, default 10000) — a combinational loop never settles.
- **Macros are never evaluated**: `Circuit._expand` inlines the body as hidden parts
  and wires, and the macro's pins are joined to the nets of the body's IN/OUT ports
  (via joined pins), so there is **no delay at a macro boundary** — flattening the
  hierarchy is timing-neutral (important: an SV `module` with ports must be driven
  combinationally to match; safest export is a flat netlist of assigns, or modules
  with `assign`-wired ports plus explicit gate instances).
- Buses: a pin of width w = w pin slots; nets are per lane; eval gets `(n, w)` arrays.
- Handles: `Circuit.add_part(kind, uid)` / `add_parts(types, uids, props=)`,
  `Circuit.connect(src_pin, dst_pin, uid=None)`; `Harness` (`src/pijl/engine.py`)
  builds `macro + IN per input + OUT per output` on an empty board.
- `engine.Engine(project)`: `.macro(name) -> MacroType`, `.harness(name, settle_ticks,
  seed, config)`, `.catalog`, `.store`, `.macros()`, `.problems`.
  `macros.MacroType`: `.kind = "macro:<id>"`, `.title`, `.body` (Snapshot),
  `.in_ids/.out_ids` (port uids), `.ins/.outs` (pin names, top→bottom, unlabeled
  numbered `"1","2",...`), `.uses`.

## 5. Example circuits
- **No .json circuits exist in the repo.** Tests build snapshots in code:
  - half adder (NAND netlist, pins a,b → sum,carry): `tests/test_macros.py:half_adder()`
  - SR NAND latch (s,r → q,nq): `tests/test_engine.py:sr_latch()`
  - 3-NOT ring (never settles): `tests/test_engine.py:ring()`
  - macro-inside-macro file & pin-by-port-uid: `tests/test_engine.py:project` fixture
  - `tests/test_macros.py:latch()` cross-coupled NANDs; `tests/part_scripts/good/*`
- I built and ran a gated-NAND **D latch** for real (IN d,en → OUT q,nq): the file
  is `notes/example-d-latch.json`; `notes/make_examples.py` regenerates it and a
  `dl top` macro that instantiates `macro:d-latch`. Verified with
  `pijl run -p demo "d latch" --noise 0 -`: en=1,d=1 → q=1 nq=0; en=0,d=0 holds.
- DFF / 4-bit counter / adder: must be built (NAND latch → master/slave DFF → ripple
  counter; adder = XOR/AND chains). `pijl bench bogobips` (`src/pijl/bogobips.py`)
  generates sipo/piso/counter/lfsr/tree/decoder/adder shift-register circuits in
  code — a source of generated netlists if wanted.
- **Gotcha:** encode/decode refuse `out→out` / `in→in` / part-to-itself wires and a
  second wire into an input pin. Feed several inputs by wiring OUT→IN and chaining
  *wire-on-wire junctions* (`{"wire": uid, "at": [x,y]}`), not by copying an OUT end.

## 6. Tests and CI
- `tests/` = 38 files, 524 tests, plain pytest. `tests/conftest.py`: autouse fixture
  redirects `mods.BUNDLED` to an empty dir.
- **There is no CI config at all** (no `.github/`, no yml) — the export tests must
  also add one (GitHub Actions, `uv sync`, `uv run pytest`, plus `apt-get install
  iverilog`).
- Headless test runs need `PYGLET_HEADLESS=1`, else `tests/test_line_edit.py`,
  `test_wire_edit.py`, `test_menus.py`, `test_painter...` fail to collect with
  `NoSuchDisplayException`. With `PYGLET_HEADLESS=1`: **523 passed, 1 failed**
  (`tests/test_launcher.py::test_rename_refusals`, pre-existing, filesystem/env).
- Lint: `ruff>=0.16.9` is a runtime dependency, but pyproject has **no `[tool.ruff]`
  or `[tool.pytest]` section**, and `ruff check src tests` already reports 144
  pre-existing errors → do not gate CI on ruff.
- Run: `uv sync`, `uv run pytest`. In this sandbox the project venv is read-only;
  use `UV_PROJECT_ENVIRONMENT=$XDG_CACHE_HOME/pijl-venv uv sync --frozen` and
  `$XDG_CACHE_HOME/pijl-venv/bin/python -m pytest`. Tests use `tmp_path` +
  `monkeypatch.setenv("PIJL_DATA", ...)` + `MacroStore.save(...)` — the pattern to copy.

## 7. Headless / iverilog
- Nothing needs a display: `pijl run/list/bench`, `pijl.engine`, `pijl.pipe`.
  `HEADLESS.md` documents all of it (docs to extend with the mapping's limits).
- **iverilog is NOT installed** (`iverilog: not found`). `apt-get`/`apt download`
  works (network is on, no root): `iverilog 12.0-2+b1` (Debian trixie).
  Extract without root: `apt-get download iverilog && dpkg-deb -x iverilog_*.deb <dir>`
  → `<dir>/usr/bin/iverilog -V` works (tested: "Icarus Verilog version 12.0 (stable)").
  `vvp` is in the same .deb. Tests should skip if `iverilog`/`vvp` are missing
  (shutil.which), and CI must install it (`apt-get install -y iverilog`).
