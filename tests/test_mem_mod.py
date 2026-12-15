"""The Memory bundled mod (bundled/mem): ROM and RAM behave, keep their words in the
board, and the editor's memory panel shows them and assembles a ROM's program as you
type. The editor half needs GL (a hidden window, see hidden_editor.py) and is skipped
where there's none."""

import sys
import time
from pathlib import Path

import numpy as np
import pytest
from hidden_editor import hidden_editor

from pijl import memfile, mods
from pijl.logic import X, ints
from pijl.parts import TEMPLATES, fresh_props, registry
from pijl.sim import Circuit

SHIPPED = Path(mods.__file__).parent / "bundled"


PATCHED = ("__init__", "update", "on_key_press", "on_text", "on_text_motion", "on_mouse_press",
           "on_mouse_drag", "on_mouse_release", "on_mouse_scroll", "_move_keys",
           "_board_right", "on_resize", "_toggle_sv_panel")  # fmt: skip


@pytest.fixture(scope="module")
def mem(tmp_path_factory):
    """The mod, enabled and loaded; its registry and editor patches are taken back."""
    try:
        import pijl.ui.editor as editor_mod  # (before loading: the editor patch lands now)
    except Exception:  # noqa: BLE001 (no GL here: the editor half is skipped, the rest runs)
        editor_mod = None
    saved = {n: getattr(editor_mod.Editor, n) for n in PATCHED} if editor_mod else {}
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(mods, "BUNDLED", SHIPPED)
        mp.setenv("PIJL_DATA", str(tmp_path_factory.mktemp("data")))
        mp.setenv("PIJL_MODS", "")
        mp.setenv("PIJL_SAFE", "")
        mp.setattr(registry.Registry, "load_folder", registry.Registry.load_folder)
        before = mods._report  # (load() runs once per process: an earlier test's report
        mods._report = None  # would stand in for ours)
        mods.plan()
        mods.enable("mem")
        rep = mods.load()
        assert [m.name for m in rep.loaded] == ["mem"] and not rep.problems, rep.problems
        module = sys.modules["pijl_mods.mem"]
        if editor_mod:
            assert sys.modules["pijl_mods.mem.ui"].PATCHED == PATCHED
        yield module
        for n, f in saved.items():
            setattr(editor_mod.Editor, n, f)
        module.MEM.ui = None
        mods._report = before
        mods._hooks.clear()
        mods._tracebacks.clear()
        for name in [n for n in sys.modules if n == mods.PACKAGE or n.startswith(mods.PACKAGE + ".")]:
            del sys.modules[name]


def circuit():
    return Circuit(registry.load(TEMPLATES))


def add(c, kind, **props):
    t = c.registry.get(kind)
    return c.add_parts([t], [None], props=[fresh_props(t) | props])[0]


def bus(c, width):
    return add(c, "IN", width=width)


def value(pin):
    v, known = ints(pin.state)
    return int(v) if known else None


def test_rom_and_ram_reach_every_registry(mem):
    reg = registry.load(TEMPLATES)
    assert reg.get("ROM").category == reg.get("RAM").category == "MEMORY"


def test_a_rom_reads_its_words_and_x_for_an_unknown_address(mem):
    c = circuit()
    rom = add(c, "ROM", data=memfile.encode(np.arange(256)[::-1], 8))
    a = bus(c, 8)
    c.connect(a.outputs[0], rom.inputs[0])
    for addr in (0, 7, 255):
        a.outputs[0].state = addr
        c.run_until_stable(10)
        assert value(rom.outputs[0]) == 255 - addr
    assert rom.state["addr"] == 255
    a.outputs[0].state = X
    c.run_until_stable(10)
    assert set(rom.outputs[0].state.codes.tolist()) == {int(X)}


def test_a_roms_size_settings_reshape_it_and_keep_its_words(mem):
    c = circuit()
    rom = add(c, "ROM", data=memfile.encode([0x1234, 0xBEEF], 16), abits=4, dbits=16)
    assert [p.width for p in rom.pins] == [4, 16]
    a = bus(c, 4)
    c.connect(a.outputs[0], rom.inputs[0])
    a.outputs[0].state = 1
    c.run_until_stable(10)
    assert value(rom.outputs[0]) == 0xBEEF


def ram_board():
    c = circuit()
    ram = add(c, "RAM")
    a, d, we, clk = bus(c, 8), bus(c, 8), add(c, "IN"), add(c, "IN")
    for src, dst in zip((a, d, we, clk), ram.inputs):
        c.connect(src.outputs[0], dst)
    return c, ram, a.outputs[0], d.outputs[0], we.outputs[0], clk.outputs[0]


def pulse(c, clk):
    for level in (False, True, False):
        clk.state = level
        c.run_until_stable(10)


def test_a_ram_writes_on_a_rising_clock_edge_with_we_high(mem):
    c, ram, a, d, we, clk = ram_board()
    a.state, d.state, we.state = 3, 42, False
    pulse(c, clk)
    assert value(ram.outputs[0]) == 0  # (we low: nothing written)
    we.state = True
    c.run_until_stable(10)
    assert value(ram.outputs[0]) == 0  # (no edge yet)
    pulse(c, clk)
    assert value(ram.outputs[0]) == 42
    a.state = 4
    c.run_until_stable(10)
    assert value(ram.outputs[0]) == 0
    d.state = X
    pulse(c, clk)
    assert value(ram.outputs[0]) is None  # (an unknown din reads back unknown)
    a.state = 3
    c.run_until_stable(10)
    assert value(ram.outputs[0]) == 42


def test_ram_actions_keep_reset_and_clear(mem):
    c, ram, a, d, we, clk = ram_board()
    a.state, d.state, we.state = 9, 7, True
    pulse(c, clk)
    c.run_action([ram], "keep")
    assert memfile.decode(ram.props["data"], 256, 8)[9] == 7
    d.state = 1
    pulse(c, clk)
    assert value(ram.outputs[0]) == 1
    c.run_action([ram], "reset")
    c.run_until_stable(10)
    assert value(ram.outputs[0]) == 7  # (back to what it was kept with)
    c.run_action([ram], "clear")
    c.run_until_stable(10)
    assert value(ram.outputs[0]) == 0 and ram.props["data"] == ""


def test_a_ram_can_start_unknown(mem):
    c, ram, a, *_ = ram_board()
    c.set_setting([ram], "unknown", True)
    a.state = 5
    c.run_until_stable(10)
    assert value(ram.outputs[0]) is None


def test_an_assembled_program_in_a_rom(mem):
    from pijl.asm import assemble

    res = assemble("""
#ruledef {
    ld {v: u8} => 0x1 @ v[3:0]
    halt => 0xF0
}
ld 5
ld 0xA
halt
""")
    assert res.ok, res.errors
    c = circuit()
    rom = add(c, "ROM", data=memfile.encode(res.array(256), 8))
    a = bus(c, 8)
    c.connect(a.outputs[0], rom.inputs[0])
    got = []
    for addr in range(3):
        a.outputs[0].state = addr
        c.run_until_stable(10)
        got.append(value(rom.outputs[0]))
    assert got == [0x15, 0x1A, 0xF0]


# ---- the editor ---------------------------------------------------------------------


@pytest.fixture(scope="module")
def ed(mem, tmp_path_factory):
    editor = hidden_editor(tmp_path_factory)
    yield editor
    editor.close()


def fresh(ed):
    ed._clear_board()
    ed._reset_history(None)
    if ed._mem is not None:
        sys.modules["pijl_mods.mem.ui"]._close(ed)


def frames(ed, n=3):
    for _ in range(n):
        ed.update(0.016)


def view_of(ed, part):
    return next(v for p, v in ed.part_views.items() if p.uid == part.uid)


def test_memory_parts_say_what_they_are_on_their_bodies(ed):
    fresh(ed)
    rom = ed.add_part("ROM", 0, 0)
    ram = ed.add_part("RAM", 300, 0)
    frames(ed)
    (title, info), labels = ed._mem_labels[rom.part]
    assert title == "ROM 256x8" and info == "@?"
    assert ed._mem_labels[ram.part][0][0] == "RAM 256x8"
    x0 = labels[0].x
    rom.move_to(100, 100)
    frames(ed, 1)
    assert labels[0].x != x0  # (the text moves with the body)
    ed._clear_board()
    frames(ed, 1)
    assert rom.part not in ed._mem_labels


def test_the_panel_assembles_as_you_type_in_one_undo_step(ed):
    from pyglet.window import key

    ui = sys.modules["pijl_mods.mem.ui"]
    fresh(ed)
    rom = ed.add_part("ROM", 0, 0)
    ed._record()
    ed._run_action([rom], "show")
    s = ed._mem
    assert s is not None and s.panel.mode == "asm" and s.template  # (a starter program)
    assert ed._board_right() == s.panel.x
    # click in the editor: it has the keyboard now
    x, y = s.panel.x + 120, s.panel.body_top - 30
    ed.dispatch_event("on_mouse_press", x, y, 1, 0)
    ed.dispatch_event("on_mouse_release", x, y, 1, 0)
    assert s.panel.focused
    s.panel.caret.select_all()
    cam = (ed.camera.x, ed.camera.y)
    src = "#ruledef {\n  put {v: u8} => 0xA0 @ v\n}\nput 1\nput 2"
    ed.dispatch_event("on_text", src)
    ed.dispatch_event("on_key_press", key.DELETE, 0)  # (not the editor's Delete)
    ed._move_keys(0.5)  # (nor WASD panning)
    assert (ed.camera.x, ed.camera.y) == cam and rom.part.live
    frames(ed, 1)  # (the edit is seen)
    s.due = time.monotonic() - 1  # (as if the typing stopped a while ago)
    frames(ed, 2)
    assert rom.part.props["source"] == src
    assert memfile.decode(rom.part.props["data"], 4, 8).tolist() == [0xA0, 1, 0xA0, 2]
    ed.dispatch_event("on_text", "\nput 300")  # (a broken edit keeps the old words)
    frames(ed, 1)
    s.due = time.monotonic() - 1
    frames(ed, 2)
    assert "doesn't fit" in s.panel.summary.text
    assert memfile.decode(rom.part.props["data"], 6, 8).tolist() == [0xA0, 1, 0xA0, 2, 0, 0]
    ed.dispatch_event("on_key_press", key.ESCAPE, 0)
    assert not s.panel.focused
    ed._undo() if hasattr(ed, "_undo") else ed.dispatch_event("on_key_press", key.Z, key.MOD_CTRL)
    frames(ed, 2)
    part = ed.circuit.part_by_uid[rom.part.uid]
    assert part.props.get("source", "") == "" and part.props.get("data", "") == ""  # (one step)
    assert ui.TEMPLATE.startswith(s.panel.source[:20])  # (and the panel follows)


def test_the_panel_marks_the_line_being_run(ed):
    ui = sys.modules["pijl_mods.mem.ui"]
    fresh(ed)
    rom, a = ed.add_parts([("ROM", 0, 0, None, "", None), ("IN", -240, 0, None, "", {"width": 8})])
    ed.connect(a.part.outputs[0], rom.part.inputs[0])
    ed._record()
    ui.load_source(ed, [rom.part], "#ruledef {\n  op {v: u8} => v`8\n}\nop 1\nop 2\nop 3")
    ui.open_panel(ed, rom.part)
    frames(ed)
    a.part.outputs[0].state = 2
    frames(ed, 3)
    s = ed._mem
    assert s.panel.asm_marks == {5: ui.C_PC}  # (line 6, 0-based: op 3)
    assert "assembled: 3 of 256 words" in s.panel.summary.text
    s.panel.set_mode("hex")
    frames(ed)
    assert s.panel.cursor[0] == 2 and "@02 03" in s.panel.summary.text


def test_loading_and_saving_files(ed, tmp_path):
    ui = sys.modules["pijl_mods.mem.ui"]
    fresh(ed)
    ram = ed.add_part("RAM", 0, 0)
    (tmp_path / "in.hex").write_text("de ad be ef\n")
    note = ui.load_words(ed, [ram.part], tmp_path / "in.hex")
    assert note == "4 words (hex)"
    frames(ed)
    assert ram.part.state["mem"][:4].tolist() == [0xDE, 0xAD, 0xBE, 0xEF]
    assert ui.save_to(ram.part, tmp_path / "out.bin") == "binary"
    assert (tmp_path / "out.bin").read_bytes() == bytes([0xDE, 0xAD, 0xBE, 0xEF])
    with pytest.raises(ValueError, match="no source"):
        ui.save_to(ram.part, tmp_path / "out.asm")


def test_the_panel_follows_the_selection_and_closes_with_its_part(ed):
    ui = sys.modules["pijl_mods.mem.ui"]
    fresh(ed)
    rom = ed.add_part("ROM", 0, 0)
    ram = ed.add_part("RAM", 300, 0)
    ui.open_panel(ed, rom.part)
    ed.selection.set(parts=[ram])
    frames(ed)
    assert ed._mem.uid == ram.part.uid and ed._mem.panel.mode == "hex"
    assert not ed._mem.panel.can_asm
    ed._clear_board()
    frames(ed)
    assert ed._mem is None


# ---- SystemVerilog ------------------------------------------------------------------


def _sv_tools():
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from sv import regressions, testbench, toolchain

    return regressions, testbench, toolchain


def _levels(pin) -> str:
    """A pin's lanes as `pijl run` and $display("%b") print them: MSB first, x unknown."""
    st = pin.state
    ones = np.asarray(st.is1, bool).reshape(-1)
    known = np.asarray(st.known, bool).reshape(-1)
    return "".join("1" if o else "0" if k else "x" for o, k in zip(ones, known))[::-1]


def test_rom_ram_and_dpram_export_to_sv_that_simulates_the_same(ed, tmp_path):
    """Differential, like tests/test_sv_export.py: one board with all three memories,
    driven through the same vectors in pijl and (exported) in iverilog."""
    from pijl.asm import assemble
    from pijl.ui.sv_export import live

    regressions, testbench, toolchain = _sv_tools()
    tool = toolchain.find()
    if tool is None:
        pytest.skip(toolchain.why_not())
    fresh(ed)
    prog = assemble("#ruledef {\n op {v: u8} => v`8\n}\nop 0x11\nop 0x22\n#addr 9\nop 0xAB")
    ins = {"ra": 4, "a": 3, "d": 8, "we": 1, "clk": 1, "aa": 3, "ab": 3, "da": 8, "db": 8,
           "wea": 1, "web": 1, "fwa": 2, "fwd": 4, "fwe": 1, "fra0": 2, "fra1": 2}  # fmt: skip
    outs = {"rq": 8, "q": 8, "qa": 8, "qb": 8, "frd0": 4, "frd1": 4}
    specs = [("IN", -400, 300 - 60 * i, None, n, {"width": w}) for i, (n, w) in enumerate(ins.items())]
    specs += [("OUT", 500, 300 - 80 * i, None, n, {"width": w}) for i, (n, w) in enumerate(outs.items())]

    def mem_props(kind, **kw):
        return fresh_props(ed.catalog.get(kind)) | kw

    specs += [
        ("ROM", 0, 300, None, "", mem_props("ROM", abits=4, data=memfile.encode(prog.array(16), 8))),
        ("RAM", 0, 100, None, "", mem_props("RAM", abits=3,
                                           data=memfile.encode([7, 0, 0, 0, 0, 0, 0, 5], 8))),
        ("DPRAM", 0, -150, None, "", mem_props("DPRAM", abits=3)),
        ("REGFILE", 0, -450, None, "", mem_props("REGFILE", abits=2, dbits=4, zero=True,
                                                 data=memfile.encode([9, 0, 0, 6], 4))),
    ]
    views = ed.add_parts(specs)
    by = {v.part.label or v.part.type.kind: v.part for v in views}
    wire = [("ra", "ROM", 0), ("ROM", "rq", 0)]
    wire += [(n, "RAM", i) for i, n in enumerate(("a", "d", "we", "clk"))] + [("RAM", "q", 0)]
    wire += [(n, "DPRAM", i) for i, n in enumerate(("aa", "da", "wea", "ab", "db", "web", "clk"))]
    wire += [("DPRAM", "qa", 0), ("DPRAM", "qb", 1)]
    wire += [(n, "REGFILE", i) for i, n in enumerate(("fwa", "fwd", "fwe", "fra0", "fra1", "clk"))]
    wire += [("REGFILE", "frd0", 0), ("REGFILE", "frd1", 1)]
    for src, dst, i in wire:
        if src in outs or dst in outs:  # (a memory's output to an OUT)
            assert ed.connect(by[src].outputs[i], by[dst].inputs[0]) is not None, (src, dst, i)
        else:
            assert ed.connect(by[src].outputs[0], by[dst].inputs[i]) is not None, (src, dst, i)
    ed._record()
    by = {k: ed.circuit.part_by_uid[p.uid] for k, p in by.items()}
    vectors = [
        {"ra": 0}, {"ra": 1}, {"ra": 9}, {"ra": 2},
        {"a": 7}, {"a": 0},  # (the RAM's starting words)
        {"a": 3, "d": 0x5A, "we": 1}, {"clk": 1}, {"clk": 0, "we": 0, "d": 0}, {"a": 0}, {"a": 3},
        {"aa": 1, "da": 0x0F, "wea": 1, "ab": 2, "db": 0xF0, "web": 1}, {"clk": 1},
        {"clk": 0, "wea": 0, "web": 0}, {"aa": 2, "ab": 1},
        {"aa": 4, "da": 1, "ab": 4, "db": 2, "wea": 1, "web": 1}, {"clk": 1},  # (b wins a clash)
        {"clk": 0, "wea": 0, "web": 0},
        {"fra0": 0, "fra1": 3},  # (r0 is 0 whatever it started with; r3 started 6)
        {"fwa": 1, "fwd": 0xC, "fwe": 1}, {"clk": 1}, {"clk": 0, "fwe": 0, "fra0": 1},
        {"fwa": 0, "fwd": 0xF, "fwe": 1}, {"clk": 1}, {"clk": 0, "fwe": 0, "fra1": 0},  # (dropped)
    ]
    ex = live(ed.catalog, ed.history.current, None)
    assert "unmapped" not in ex.text and "always_ff" in ex.text
    ports = regressions.port_widths(ex.text, ex.top)
    names = {n for n, _w, _d in ports}
    assert names == set(ins) | set(outs), ports
    pijl = []
    for vec in vectors:
        for name, v in vec.items():
            by[name].outputs[0].state = v
        ed.circuit.run_until_stable(50)
        pijl.append(" ".join(f"{n}={_levels(by[n].inputs[0])}" for n, _w, d in ports if d == "output"))
    tb = regressions._bus_tb(ex.top, ports, vectors)
    got, log = testbench.run(tool, tmp_path / "build", tb, ex.text, stem="mem")
    assert got == pijl, "\n".join(f"{a}   |   {b}" for a, b in zip(pijl, got)) + "\n" + ex.text
    assert "rq=10101011" in pijl[2] and "qb=00000010" in pijl[17]  # (not a trivial pass)
    assert "frd0=0000 frd1=0110" in pijl[18] and "frd0=1100" in pijl[21] and "frd1=0000" in pijl[-1]


def test_a_dpram_has_two_ports_and_b_wins_a_clash(mem):
    c = circuit()
    dp = add(c, "DPRAM", abits=4)
    srcs = [bus(c, 4), bus(c, 8), add(c, "IN"), bus(c, 4), bus(c, 8), add(c, "IN"), add(c, "IN")]
    for s, pin in zip(srcs, dp.inputs):
        c.connect(s.outputs[0], pin)
    aa, da, wea, ab, db, web, clk = (s.outputs[0] for s in srcs)
    aa.state, da.state, wea.state, ab.state, db.state, web.state = 1, 10, True, 2, 20, True
    pulse(c, clk)
    assert (value(dp.outputs[0]), value(dp.outputs[1])) == (10, 20)
    aa.state, ab.state = 2, 1
    c.run_until_stable(10)
    assert (value(dp.outputs[0]), value(dp.outputs[1])) == (20, 10)
    aa.state, ab.state, da.state, db.state = 5, 5, 1, 2
    pulse(c, clk)
    assert (value(dp.outputs[0]), value(dp.outputs[1])) == (2, 2)


def test_a_roms_source_includes_files_from_the_project_folder_only(ed, tmp_path):
    ui = sys.modules["pijl_mods.mem.ui"]
    fresh(ed)
    rom = ed.add_part("ROM", 0, 0)
    isa = Path(ed.project.path) / "test_isa.asm"
    isa.write_text("#ruledef {\n  put {v: u8} => 0xA0 @ v\n}\n#macro pair {v}\n put {v}\n put {v}\n#endmacro\n")
    try:
        note = ui.load_source(ed, [rom.part], '#include "test_isa.asm"\npair 3')
        assert note == "assembled, 4 words"
        assert memfile.decode(rom.part.props["data"], 4, 8).tolist() == [0xA0, 3, 0xA0, 3]
        outside = tmp_path / "x.asm"
        outside.write_text("#d8 1")
        note = ui.load_source(ed, [rom.part], f'#include "{outside}"')
        assert "only files in the project's folder" in note
    finally:
        isa.unlink()


def test_a_register_file_reads_at_once_and_writes_on_the_edge(mem):
    c = circuit()
    rf = add(c, "REGFILE", reads=3, writes=2, zero=True, data=memfile.encode([5, 6, 7], 8))
    assert rf.layout.ins == ("wa0", "wd0", "we0", "wa1", "wd1", "we1", "ra0", "ra1", "ra2", "clk")
    assert rf.layout.outs == ("rd0", "rd1", "rd2")
    srcs = [bus(c, 4), bus(c, 8), add(c, "IN"), bus(c, 4), bus(c, 8), add(c, "IN"),
            bus(c, 4), bus(c, 4), bus(c, 4), add(c, "IN")]  # fmt: skip
    for s, pin in zip(srcs, rf.inputs):
        c.connect(s.outputs[0], pin)
    wa0, wd0, we0, wa1, wd1, we1, ra0, ra1, ra2, clk = (s.outputs[0] for s in srcs)
    ra0.state, ra1.state, ra2.state = 0, 1, 2
    c.run_until_stable(10)
    assert [value(p) for p in rf.outputs] == [0, 6, 7]  # (r0 is 0, whatever it was given)
    wa0.state, wd0.state, we0.state, wa1.state, wd1.state, we1.state = 2, 0x10, True, 2, 0x20, True
    pulse(c, clk)
    assert value(rf.outputs[2]) == 0x20  # (the second write port wins)
    wa0.state, wa1.state, we1.state = 0, 3, False
    pulse(c, clk)
    ra2.state = 3
    c.run_until_stable(10)
    assert value(rf.outputs[0]) == 0 and value(rf.outputs[2]) == 0  # (r0 dropped it)
    from pijl.parts.contract import layout_of

    one = layout_of(rf.type, rf.props | {"reads": 1, "writes": 1})
    assert one.ins == ("wa", "wd", "we", "ra0", "clk") and one.outs == ("rd0",)


def test_a_register_files_ports_follow_its_settings_in_the_editor(ed):
    ui = sys.modules["pijl_mods.mem.ui"]
    fresh(ed)
    rf = ed.add_part("REGFILE", 0, 0)
    ed._record()
    assert ed._set_setting([rf], "reads", 4)
    ed._set_setting([view_of(ed, rf.part)], "writes", 2)
    frames(ed)
    part = view_of(ed, rf.part).part
    assert len(part.layout.ins) == 11 and len(part.layout.outs) == 4
    texts = ed._mem_labels[part][0]
    assert texts[0] == "REGS 16x8" and texts[1] == "4R 2W" and texts[2] == "00"
    ui.open_panel(ed, part)
    frames(ed)
    assert ed._mem.panel.mode == "hex" and "16 words" in ed._mem.panel.summary.text


def test_one_bit_addresses_and_words(mem):
    c = circuit()
    rom = add(c, "ROM", abits=1, dbits=1, data=memfile.encode([0, 1], 1))
    a = add(c, "IN")
    c.connect(a.outputs[0], rom.inputs[0])
    got = []
    for level in (False, True):
        a.outputs[0].state = level
        c.run_until_stable(10)
        got.append(bool(rom.outputs[0].state))
    assert got == [False, True] and not c.faults


def test_breakpoints_on_rom_lines_stop_the_run(ed):
    ui = sys.modules["pijl_mods.mem.ui"]
    fresh(ed)
    rom, a = ed.add_parts([("ROM", 0, 0, None, "", None), ("IN", -240, 0, None, "", {"width": 8})])
    ed.connect(a.part.outputs[0], rom.part.inputs[0])
    ed._record()
    src = "#ruledef {\n  op {v: u8} => v`8 @ 0x00\n}\nop 1\nop 2\nop 3"  # (two words a line)
    ui.load_source(ed, [rom.part], src)
    ui.open_panel(ed, rom.part)
    frames(ed)
    s = ed._mem
    # a click on line 6's number (op 3, at address 4)
    y = s.panel.line_top(5) - s.panel.line_h / 2
    x = s.panel.x + 12
    assert s.panel.hit(x, y) == "gutter"
    ed.dispatch_event("on_mouse_press", x, y, 1, 0)
    part = ed.circuit.part_by_uid[rom.part.uid]
    assert part.props["breaks"] == [[6, 4]]
    frames(ed)
    assert s.panel.breaks == {5} and len(s.panel.dots) == 1
    ed.running = True
    a.part.outputs[0].state = 2  # (line 5: not a breakpoint)
    frames(ed, 3)
    assert ed.running
    a.part.outputs[0].state = 4
    frames(ed, 3)
    assert not ed.running and "line 6, address 0x4" in ed.stopped_by
    ui.toggle_break(ed, 6)  # (and off again: one undo step each)
    assert ed.circuit.part_by_uid[rom.part.uid].props["breaks"] == []
    ui.toggle_break(ed, 2)  # (a rule line: no words of its own, so no breakpoint)
    assert ed.circuit.part_by_uid[rom.part.uid].props["breaks"] == []
    ed.running = True


def test_opening_the_panel_on_a_rom_with_a_program_shows_its_text(ed):
    """(pyglet skips a hidden layout's updates: the source, set while the panel was
    still in HEX, used to stay blank until the first keystroke.)"""
    ui = sys.modules["pijl_mods.mem.ui"]
    fresh(ed)
    rom = ed.add_part("ROM", 0, 0)
    ui.load_source(ed, [rom.part], "#ruledef {\n  op => 0x01\n}\nop\nop")
    ui.open_panel(ed, rom.part)
    frames(ed)
    from pyglet import gl

    panel = ed._mem.panel
    assert panel.mode == "asm"
    ed.switch_to()
    ed.on_draw()
    lay = panel.asm_layout
    x, y, w, h = (int(v) for v in (lay.x, lay.y + lay.height - 40, 200, 40))  # (the top lines)
    buf = (gl.GLubyte * (w * h * 4))()
    gl.glReadBuffer(gl.GL_BACK)
    gl.glReadPixels(x, y, w, h, gl.GL_RGBA, gl.GL_UNSIGNED_BYTE, buf)
    brightest = max(bytes(buf)[i] for i in range(0, len(buf), 4))  # (red channel)
    assert brightest > 150, "the ASM text didn't draw"


def _drawn(layout) -> int:
    """How many of an IncrementalTextLayout's glyph vertex lists are drawn (visible)."""
    n = 0
    for line in layout.lines:
        for box in line.boxes:
            for vl in getattr(box, "vertex_lists", ()):
                n += bool(np.asarray(vl.visible[:]).any())
    return n


def test_hex_hides_the_asm_editor(ed):
    """pyglet's IncrementalTextLayout ignores `visible = False` for glyphs it has
    already laid out (it never lists them in _boxes), so HEX was drawn over the ASM
    text. Switching tabs hides and shows them for real."""
    fresh(ed)
    rom = ed.add_part("ROM", 0, 0)
    ed._record()
    ed._run_action([rom], "show")
    s = ed._mem
    frames(ed, 2)
    assert s.panel.mode == "asm" and _drawn(s.panel.asm_layout) > 0
    s.panel.set_mode("hex")
    frames(ed, 2)
    assert _drawn(s.panel.asm_layout) == 0
    s.panel.set_mode("asm")
    frames(ed, 2)
    assert _drawn(s.panel.asm_layout) > 0
    s.panel.set_mode("hex")
    s.panel.set_source(s.panel.source + "\nnop")  # (a change while HEX shows: still hidden)
    frames(ed, 2)
    assert _drawn(s.panel.asm_layout) == 0


# ---- typing words in HEX ---------------------------------------------------------------


def _click_word(ed, a):
    """Click word `a` in the panel's HEX view, as a person would (it must be on screen)."""
    p = ed._mem.panel
    ad = p.hex_key[4]
    row = a // p.per_row - p.scroll
    P = sys.modules["pijl_mods.mem.panel"]

    x = p.x + P.PAD + (ad + 2 + (a % p.per_row) * (p.digits + 1) + 0.5) * p.char_w
    y = p.body_top - P.PAD / 2 - (row + 0.5) * p.line_h
    assert p.word_at(x, y) == a
    ed.dispatch_event("on_mouse_press", x, y, 1, 0)
    ed.dispatch_event("on_mouse_release", x, y, 1, 0)


def _rom_in_hex(ed, **props):
    fresh(ed)
    dbits = props.get("dbits", 8)
    rom, a, led = ed.add_parts([("ROM", 0, 0, None, "", props or None), ("IN", -240, 0, None, "", {"width": 8}),
                                ("OUT", 240, 0, None, "", {"width": dbits})])  # fmt: skip
    ed.connect(a.part.outputs[0], rom.part.inputs[0])
    ed.connect(rom.part.outputs[0], led.part.inputs[0])
    ed._record()
    ed._run_action([rom], "show")
    ed._mem.panel.set_mode("hex")
    frames(ed, 2)
    return rom.part, a.part, led.part


def test_typing_words_into_a_rom_in_hex_is_one_undo_step(ed):
    from pyglet.window import key

    rom, a, led = _rom_in_hex(ed)
    s = ed._mem
    cam = (ed.camera.x, ed.camera.y)
    _click_word(ed, 0x10)
    assert s.panel.edit == (0x10, "")
    ed.dispatch_event("on_text", "4")
    ed.dispatch_event("on_text", "a")  # (a full word: written, on to the next)
    assert s.panel.edit == (0x11, "")
    ed.dispatch_event("on_text", "7")
    ed.dispatch_event("on_key_press", key.RETURN, 0)  # (written as typed: 07)
    ed.dispatch_event("on_text", "sw")  # (not hex: ignored, and no panning)
    ed._move_keys(0.5)
    assert (ed.camera.x, ed.camera.y) == cam
    ed.dispatch_event("on_key_press", key.ESCAPE, 0)
    assert s.panel.edit is None
    words = memfile.decode(rom.props["data"], 256, 8)
    assert (int(words[0x10]), int(words[0x11]), int(words[0x12])) == (0x4A, 0x07, 0)
    ed.circuit.part_by_uid[a.uid].outputs[0].state = 0x10  # (the ROM reads the new word)
    ed.circuit.run_until_stable(200)  # (past the new parts' power-on settling: SETTLE_TICKS)
    assert int(ints(ed.circuit.part_by_uid[led.uid].inputs[0].state)[0]) == 0x4A
    ed._undo()
    frames(ed, 1)
    part = ed.circuit.part_by_uid[rom.uid]
    assert part.props.get("data", "") == ""  # (both words: one step)


def test_a_word_that_doesnt_fit_is_refused(ed):
    rom, _a, _led = _rom_in_hex(ed, dbits=5)
    s = ed._mem
    _click_word(ed, 3)
    ed.dispatch_event("on_text", "3F")  # (63: 5 bits hold up to 1F)
    assert s.panel.edit == (3, "3F") and "doesn't fit in 5 bits" in ed.status.text
    from pyglet.window import key

    ed.dispatch_event("on_key_press", key.BACKSPACE, 0)
    ed.dispatch_event("on_key_press", key.BACKSPACE, 0)
    ed.dispatch_event("on_text", "1F")
    assert s.panel.edit == (4, "")
    assert int(memfile.decode(rom.props["data"], 256, 5)[3]) == 0x1F


def test_a_rom_written_in_assembly_isnt_edited_in_hex(ed):
    ui = sys.modules["pijl_mods.mem.ui"]
    fresh(ed)
    rom = ed.add_part("ROM", 0, 0)
    ed._record()
    ui.load_source(ed, [rom.part], "#ruledef {\n  op {v: u8} => v`8\n}\nop 1\nop 2")
    ui.open_panel(ed, rom.part)
    ed._mem.panel.set_mode("hex")
    frames(ed, 2)
    data = rom.part.props["data"]
    _click_word(ed, 0)
    assert ed._mem.panel.edit is None and "change them in ASM" in ed.status.text
    assert rom.part.props["data"] == data


def test_typing_into_a_ram_changes_what_it_holds_now(ed):
    ui = sys.modules["pijl_mods.mem.ui"]
    fresh(ed)
    ram = ed.add_part("RAM", 0, 0)
    ed._record()
    ui.open_panel(ed, ram.part)
    frames(ed, 2)
    assert ed._mem.panel.mode == "hex"
    _click_word(ed, 5)
    ed.dispatch_event("on_text", "C3")
    words, known = ui.words_of(ram.part)
    assert int(words[5]) == 0xC3 and known[5]
    assert ram.part.props.get("data", "") == ""  # (its starting contents: untouched)


# ---- PLA ----------------------------------------------------------------------------


def _pla():
    return sys.modules["pijl_mods.mem.pla"]


def test_a_pla_table_reads_msb_first_with_dont_cares_and_comments(mem):
    pla = _pla()
    p = pla.parse(".i 4\n.o 2\n# a comment\n1-0_1  10 // R\n--11 01\n.e\nnot a row", 4, 2)
    assert p.ok and p.terms == 2 and p.lines == [4, 5]
    assert (p.care, p.want, p.drive) == ([0b1011, 0b0011], [0b1001, 0b0011], [0b10, 0b01])
    assert p.out(0b1001) == 0b10 and p.out(0b1011) == 0b01 and p.out(0b0000) == 0
    assert p.fired(0b1111) == [1]
    again = pla.parse(pla.espresso(p), 4, 2)
    assert (again.care, again.want, again.drive) == (p.care, p.want, p.drive)
    assert pla.declared(".i 9\n.o 12\n") == (9, 12) and pla.declared("01 1") == (None, None)


def test_a_pla_table_says_what_doesnt_read(mem):
    pla = _pla()
    p = pla.parse(".i 3\n10 1\n1z 1\n10 2\n.type fr\n.bogus\n101 1", 2, 1)
    assert [n for n, _ in p.errors] == [0, 3, 4, 5, 6, 7] and p.terms == 1
    msgs = [m for _, m in p.errors]
    assert "says 3 input bits; this PLA has 2" in msgs[0] and "input 'z'" in msgs[1]
    assert "output '2'" in msgs[2] and "4 characters; a row here is 2 in + 1 out" in msgs[5]


def _pla_board(planes, ibits, obits):
    c = circuit()
    i = bus(c, ibits)
    p = add(c, "PLA", ibits=ibits, obits=obits, planes=planes)
    o = add(c, "OUT", width=obits)
    c.connect(i.outputs[0], p.inputs[0])
    c.connect(p.outputs[0], o.inputs[0])
    return c, i, p, o


def test_a_pla_drives_an_output_when_any_of_its_terms_is_1(mem):
    c, i, p, o = _pla_board("1-- 10\n-11 01\n", 3, 2)
    got = []
    for v in range(8):
        i.outputs[0].state = v
        c.run_until_stable(20)
        got.append((value(o.inputs[0]), p.state["fired"]))
    assert got == [(0, ()), (0, ()), (0, ()), (1, (1,)), (2, (0,)), (2, (0,)), (2, (0,)), (3, (0, 1))]


def test_a_plas_unknowns_follow_sv(mem):
    from pijl.logic import Logic

    c, i, p, o = _pla_board("1-0 100\n-11 010\n0-- 001\n--- 000\n11- 100\n", 3, 3)
    one, zero, x = 2, 1, 3  # (the engine's codes, lane 0 first)

    def run(lanes):
        i.outputs[0].state = Logic.of_codes(np.array(lanes, np.uint8))
        c.run_until_stable(20)
        return _levels(o.inputs[0])

    assert run([zero, x, one]) == "100"  # (term 0 is 1: term 4's X doesn't matter)
    assert run([x, one, one]) == "1x0"  # (terms 0, 1 X; term 4 is 1, so out[2] is anyway)
    assert run([zero, one, x]) == "x0x"  # (lane 2 decides terms 0, 2, 4; term 1 misses)
    p.props["planes"] = "1-0 1\n"  # (a table that doesn't read: all X)
    assert run([zero, zero, zero]) == "xxx"


def test_a_pla_decodes_rv32e_opcodes(mem):
    """What it's for: opcode[6:2] in, control lines out, one row an instruction."""
    table = """\
.i 5
.o 6
# opcode[6:2]  reg_wr mem_rd mem_wr branch jump imm
01100          100000   # R-type
00100          100001   # OP-IMM
00000          110001   # LOAD
01000          001001   # STORE
11000          000100   # BRANCH
11-11          100011   # JAL, JALR (11011, 11001: one row, a don't-care)
11001          100011
"""
    c, i, _p, o = _pla_board(table, 5, 6)
    for opcode, want in ((0b0110011, 0b100000), (0b0000011, 0b110001),
                         (0b0100011, 0b001001), (0b1101111, 0b100011), (0b0010111, 0)):
        i.outputs[0].state = opcode >> 2
        c.run_until_stable(20)
        assert value(o.inputs[0]) == want, bin(opcode)


def test_the_panel_edits_a_plas_table_and_marks_the_terms_that_are_1(ed):
    ui = sys.modules["pijl_mods.mem.ui"]
    fresh(ed)
    pla_v, a = ed.add_parts([("PLA", 0, 0, None, "", {"ibits": 3, "obits": 2}),
                             ("IN", -240, 0, None, "", {"width": 3})])  # fmt: skip
    ed.connect(a.part.outputs[0], pla_v.part.inputs[0])
    ed._record()
    ed._run_action([pla_v], "show")
    s = ed._mem
    assert s.panel.text_only and s.panel.mode == "asm" and s.template
    assert not s.panel.tab_hex.visible and "3 input bits, 2 output bits" in s.panel.source
    s.panel.focus(True)
    s.panel.caret.select_all()
    ed.dispatch_event("on_text", "1-- 10\n-11 01\n")
    frames(ed, 1)
    s.due = time.monotonic() - 1
    frames(ed, 2)
    part = pla_v.part
    assert part.props["planes"] == part.props["source"] == "1-- 10\n-11 01\n"
    ed.dispatch_event("on_text", "1z")  # (a broken edit keeps the old planes)
    frames(ed, 1)
    s.due = time.monotonic() - 1
    frames(ed, 2)
    assert s.panel.summary.text.startswith("line 3:") and part.props["planes"] == "1-- 10\n-11 01\n"
    assert s.panel.asm_marks == {2: ui.C_ERROR}
    s.panel.focus(False)
    ed._undo() if hasattr(ed, "_undo") else ed.dispatch_event("on_key_press", 122, 2)
    frames(ed, 3)
    part = ed.circuit.part_by_uid[part.uid]
    assert part.props.get("planes", "") == "" and s.template  # (one undo step, back to the starter)
    part.props["planes"] = part.props["source"] = "1-- 10\n-11 01\n"
    a = ed.circuit.part_by_uid[a.part.uid]
    a.outputs[0].state = 0b111
    frames(ed, 4)
    assert s.panel.asm_marks == {0: ui.C_PC, 1: ui.C_PC} and "1 now: lines 1, 2" in s.panel.summary.text
    (title, info), _labels = ed._mem_labels[part]
    assert title == "PLA 3:2" and info == "2 terms  t0 t1"


def test_loading_a_pla_table_sets_its_sizes_and_saving_keeps_comments(ed, tmp_path):
    ui = sys.modules["pijl_mods.mem.ui"]
    fresh(ed)
    v = ed.add_part("PLA", 0, 0)
    ed._record()
    note = ui.load_table(ed, [v.part], ".i 5\n.o 3\n# jal\n11011 101\n")
    assert note == "1 term"
    part = ed.circuit.part_by_uid[v.part.uid]
    assert (part.props["ibits"], part.props["obits"]) == (5, 3)
    assert part.inputs[0].width == 5 and part.outputs[0].width == 3
    ui.save_table(part, tmp_path / "t.pla")
    assert (tmp_path / "t.pla").read_text() == ".i 5\n.o 3\n# jal\n11011 101\n"
    part.props["planes"] = part.props["source"] = "1---- 001"
    ui.save_table(part, tmp_path / "u.pla")
    assert (tmp_path / "u.pla").read_text() == ".i 5\n.o 3\n1---- 001\n"
    with pytest.raises(ValueError, match="1 to 32"):
        ui.load_table(ed, [part], ".i 40\n")


def test_a_pla_exports_to_sv_that_simulates_the_same(ed, tmp_path):
    """Differential, as for the memories: every input value through both planes."""
    from pijl.ui.sv_export import live

    regressions, testbench, toolchain = _sv_tools()
    tool = toolchain.find()
    if tool is None:
        pytest.skip(toolchain.why_not())
    fresh(ed)
    table = "1-0 100\n-11 010\n0-- 001\n--- 000\n11- 110\n"
    specs = [("IN", -300, 0, None, "i", {"width": 3}), ("OUT", 300, 0, None, "o", {"width": 3}),
             ("IN", -300, -200, None, "j", {"width": 2}), ("OUT", 300, -200, None, "k", {"width": 2}),
             ("PLA", 0, 0, None, "", fresh_props(ed.catalog.get("PLA")) | {"ibits": 3, "obits": 3, "planes": table}),
             ("PLA", 0, -200, None, "e", fresh_props(ed.catalog.get("PLA")) | {"ibits": 2, "obits": 2})]  # fmt: skip
    views = ed.add_parts(specs)
    by = {v.part.label or v.part.type.kind: v.part for v in views}
    assert ed.connect(by["i"].outputs[0], by["PLA"].inputs[0]) is not None
    assert ed.connect(by["PLA"].outputs[0], by["o"].inputs[0]) is not None
    assert ed.connect(by["j"].outputs[0], by["e"].inputs[0]) is not None  # (no terms: 0)
    assert ed.connect(by["e"].outputs[0], by["k"].inputs[0]) is not None
    ed._record()
    by = {k: ed.circuit.part_by_uid[p.uid] for k, p in by.items()}
    vectors = [{"i": v, "j": v & 3} for v in range(8)]
    ex = live(ed.catalog, ed.history.current, None)
    assert "unmapped" not in ex.text and "_t[4]" in ex.text
    ports = regressions.port_widths(ex.text, ex.top)
    pijl = []
    for vec in vectors:
        for name, v in vec.items():
            by[name].outputs[0].state = v
        ed.circuit.run_until_stable(50)
        pijl.append(" ".join(f"{n}={_levels(by[n].inputs[0])}" for n, _w, d in ports if d == "output"))
    tb = regressions._bus_tb(ex.top, ports, vectors)
    got, _log = testbench.run(tool, tmp_path / "build", tb, ex.text, stem="pla")
    assert got == pijl, "\n".join(f"{a}   |   {b}" for a, b in zip(pijl, got)) + "\n" + ex.text
    assert "o=110" in pijl[6] and "o=001" in pijl[0] and all("k=00" in line for line in pijl)  # (not a trivial pass)
