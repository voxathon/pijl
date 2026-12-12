"""The assembler (pijl.asm): rules from the source, sized values, labels found by
assembling again, directives, and errors that name their lines instead of raising."""

import subprocess
import sys

import pytest

from pijl.asm import (
    Env,
    Val,
    assemble,
    evaluate,
    fits,
    hex_text,
    listing_text,
    parse_expr,
)

ISA = """
#ruledef {
    nop                 => 0x00
    lda #{v: u8}        => 0x10 @ v
    lda {a: u16}        => 0x11 @ a
    add {r: reg}        => 0b0010_00 @ r
    mov {d: reg}, {s: reg} => 0b01 @ 0b00 @ d @ s
    jmp {a: u16}        => 0x40 @ a
    bne {to}            => 0x50 @ (to - $ - 2)`8
}
#subruledef reg {
    a => 0b00
    b => 0b01
}
"""


def words(src, bits=8):
    res = assemble(src, bits)
    assert res.ok, res.errors
    return res.array()


def value(text, **names):
    return evaluate(parse_expr(text), Env(names=names))


def test_rules_turn_instructions_into_words():
    assert words(ISA + "nop\nlda #0x41\nlda 0x1234\nadd b\nmov a, b") == [
        0x00, 0x10, 0x41, 0x11, 0x12, 0x34, 0b0010_0001, 0b0100_0001,
    ]  # fmt: skip


def test_matching_ignores_case_and_extra_space_but_needs_a_space_between_words():
    assert words(ISA + "LDA   #  7\n  MOV A,B") == [0x10, 7, 0b0100_0001]
    res = assemble(ISA + "ldab 3")
    assert not res.ok and "no rule matches" in res.errors[0][1]


def test_the_first_rule_that_fits_wins():
    # (lda #v comes first; plain lda takes the address form)
    assert words(ISA + "lda #1\nlda 1") == [0x10, 1, 0x11, 0, 1]


def test_labels_forward_and_back_local_labels_and_relative_jumps():
    src = ISA + """
start:
    jmp end
.loop:
    bne .loop
    bne end
end:
    jmp start
"""
    res = assemble(src)
    assert res.ok, res.errors
    assert res.labels["start"] == 0 and res.labels["start.loop"] == 3 and res.labels["end"] == 7
    assert res.array() == [0x40, 0, 7, 0x50, 0xFE, 0x50, 0x00, 0x40, 0, 0]


def test_typed_slots_check_their_range_and_report_the_line():
    res = assemble(ISA + "nop\nlda #256")
    assert [line for line, _ in res.errors] == [ISA.count("\n") + 2]
    assert "doesn't fit in 8 bits" in res.errors[0][1]
    assert assemble("#ruledef {\n x {v: s4} => v`4 @ 0`4\n}\nx -8\nx 7").ok
    assert not assemble("#ruledef {\n x {v: s4} => v`4 @ 0`4\n}\nx 8").ok


def test_values_have_sizes():
    assert value("0x1F") == Val(0x1F, 8)
    assert value("0b101") == Val(5, 3)
    assert value("12").width is None
    assert value("0xA @ 0b11") == Val(0b1010_11, 6)
    assert value("0xABCD[11:4]") == Val(0xBC, 8)
    assert value("-1`8").bits() == 0xFF
    assert value("(3 + 4) * 2 << 1") == Val(28)
    assert value("x - 1", x=10) == Val(9)
    with pytest.raises(Exception, match="fit"):
        value("300`8")
    with pytest.raises(Exception, match="sized"):
        value("5 @ 0x1")


def test_fits():
    assert fits(255, 8, "u") and not fits(256, 8, "u") and not fits(-1, 8, "u")
    assert fits(-128, 8, "s") and not fits(128, 8, "s")
    assert fits(-128, 8) and fits(255, 8) and not fits(-129, 8)


def test_data_directives_strings_and_constants():
    src = """
#d "Hi\\n", 0x00
#d16 0xBEEF, msg
#d8 'A', k * 2
k = 3
msg:
"""
    assert words(src) == [72, 105, 10, 0, 0xBE, 0xEF, 0x00, 0x0A, 65, 6]


def test_addr_align_and_res():
    assert words("#d8 1\n#align 4\n#d8 2\n#res 2\n#d8 3\n#addr 0x0C\n#d8 4") == [
        1, 0, 0, 0, 2, 0, 0, 3, 0, 0, 0, 0, 4,
    ]  # fmt: skip


def test_wide_words_and_multiword_instructions():
    src = """
#bits 16
#ruledef {
    ld {r: u4}, {v: u8} => 0x1 @ r @ v
    jmp {a: u16} => 0xF000 @ a
}
ld 2, 0x34
jmp 0xABCD
"""
    res = assemble(src)
    assert res.ok and res.bits == 16
    assert res.array() == [0x1234, 0xF000, 0xABCD]
    assert assemble("#ruledef {\n x => 0x1\n}\nx", 8).errors[0][1].startswith("4 bits")


def test_errors_are_collected_not_raised():
    res = assemble("""
#ruledef {
    a {x} => x
}
a 1
b 2
#bogus
nothing:
""")
    assert not res.ok
    msgs = " / ".join(m for _, m in res.errors)
    assert "unsized" in msgs and "no rule matches 'b 2'" in msgs and "#bogus" in msgs
    assert assemble("#ruledef {\n x => 0x00\n").errors[0][1] == "this rule block has no closing }"
    assert "no instructions are defined" in assemble("hello").errors[0][1]
    assert "defined twice" in assemble("a:\na:").errors[0][1]


def test_listing_and_hex_text():
    src = ISA + "start: lda #1\n jmp start"
    res = assemble(src)
    assert res.line_at(0) == res.line_at(1) == ISA.count("\n") + 1
    assert res.line_at(2) == ISA.count("\n") + 2 and res.line_at(9) is None
    text = listing_text(src, res)
    assert "0: 10 01" in text and "2: 40 00 00" in text
    assert hex_text([1, 0xAB, 0x100], 12, per_line=2) == "001 0ab\n100\n"


def test_the_command_line(tmp_path):
    (tmp_path / "isa.asm").write_text(ISA)
    (tmp_path / "prog.asm").write_text("lda #1\njmp 0\n")
    (tmp_path / "bad.asm").write_text("lda #1\nfrob\n")
    run = [sys.executable, "-m", "pijl", "asm"]
    out = subprocess.run(run + ["isa.asm", "prog.asm"], cwd=tmp_path, capture_output=True, text=True, check=False)
    assert out.returncode == 0 and out.stdout == "10 01 40 00 00\n", out.stderr
    out = subprocess.run(run + ["isa.asm", "bad.asm"], cwd=tmp_path, capture_output=True, text=True, check=False)
    assert out.returncode == 1 and "bad.asm:2: no rule matches 'frob'" in out.stderr
    out = subprocess.run(run + ["isa.asm", "prog.asm", "-o", "p.bin", "--size", "8"], cwd=tmp_path,
                         capture_output=True, text=True, check=False)  # fmt: skip
    assert out.returncode == 0 and (tmp_path / "p.bin").read_bytes() == bytes([16, 1, 64, 0, 0, 0, 0, 0])
    out = subprocess.run(run + ["isa.asm", "prog.asm", "--size", "2"], cwd=tmp_path,
                         capture_output=True, text=True, check=False)  # fmt: skip
    assert out.returncode == 1 and "5 words" in out.stderr


def test_macros_expand_with_their_arguments_and_unique_labels():
    src = ISA + """
#macro twice {v}
    lda #{v}
    lda #{v} + 1
#endmacro
#macro spin {n}
    twice {n}
.s{@}:
    bne .s{@}
#endmacro
top:
    spin 7
    spin 9
"""
    res = assemble(src)
    assert res.ok, res.errors
    assert res.array() == [0x10, 7, 0x10, 8, 0x50, 0xFE, 0x10, 9, 0x10, 10, 0x50, 0xFE]
    use = src.split("\n").index("    spin 7") + 1
    assert res.line_at(0) == res.line_at(5) == use  # (the words count as the line that used it)
    assert "top.s1" in res.labels and "top.s3" in res.labels  # ({@}: one per use)
    bad = assemble(ISA + "#macro put {v}\n  lda #{v}\n#endmacro\nput 999")
    assert bad.errors[0][1].startswith("in macro put, line 1: 999 doesn't fit")
    assert "no #endmacro" in assemble("#macro x\n nop").errors[0][1]
    assert "expands too deep" in assemble("#macro loop\n loop\n#endmacro\nloop").errors[0][1]


def test_includes_are_relative_to_the_including_file(tmp_path):
    from pijl.asm import file_includes

    (tmp_path / "lib").mkdir()
    (tmp_path / "lib" / "isa.asm").write_text(ISA + '#include "more.asm"\n')
    (tmp_path / "lib" / "more.asm").write_text("#macro two\n nop\n nop\n#endmacro\n")
    (tmp_path / "loop.asm").write_text('#include "loop.asm"\n')
    src = '#include "lib/isa.asm"\ntwo\nfrob'
    res = assemble(src, include=file_includes(), file=str(tmp_path / "main.asm"))
    assert res.array() == [0, 0] and res.errors == [(3, "no rule matches 'frob'")]
    assert "#include isn't available here" in assemble(src).errors[0][1]
    inc = file_includes(str(tmp_path))  # (the editor's: only inside that folder)
    assert assemble(src.replace("\nfrob", ""), include=inc).ok
    for name in ("../x.asm", "/etc/passwd"):
        assert "only files in the project's folder" in assemble(f'#include "{name}"', include=inc).errors[0][1]
    assert "includes itself" in assemble('#include "loop.asm"', include=inc).errors[0][1]
    err = assemble('#include "lib/isa.asm"\n', include=inc)
    assert err.ok
    (tmp_path / "lib" / "more.asm").write_text("#macro two\n frob\n#endmacro\ntwo\n")
    err = assemble('#include "lib/isa.asm"\n', include=inc)
    at = ISA.count("\n") + 1  # (the #include line in isa.asm)
    assert err.errors == [(1, f"lib/isa.asm:{at}: more.asm:4: in macro two, line 1: no rule matches 'frob'")]
