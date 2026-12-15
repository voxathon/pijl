# Memory and assembly

The bundled **mem** mod ("Memory") adds `ROM`, `RAM`, `DPRAM`, `REGFILE` and `PLA` to the part picker, under
MEMORY. Like the other bundled mods it starts out disabled; turn it on in the
launcher. The assembler (`pijl.asm`) and the file formats (`pijl.memfile`) are part
of pijl itself, so `pijl asm` works whether the mod is on or not.

## The parts

| part | pins | what it does |
|---|---|---|
| `ROM` | `addr` in, `data` out | `data` is the word at `addr`, on the same step. An address with an X or Z lane reads all X. |
| `RAM` | `addr`, `din`, `we`, `clk` in, `dout` out | on a rising edge of `clk` with `we` at 1, stores `din` at `addr` (first, so `dout` shows the new word right away). `dout` always reads `addr`. |
| `DPRAM` | `addr_a`, `din_a`, `we_a`, `addr_b`, `din_b`, `we_b`, `clk` in, `dout_a`, `dout_b` out | two RAM ports on one memory and one clock. Both can read and write on the same edge; if they write the same address, port b's word is kept. Good for video memory a display reads while a CPU writes, and FIFOs. |
| `REGFILE` | per write port: `wa`, `wd`, `we`; then `ra0`..`ra3` and `clk` in; `rd0`..`rd3` out | a CPU's registers. 1 to 4 **read ports**, each showing register `raN` on the same step, and 1 or 2 **write ports** (with two, the pins are `wa0`/`wd0`/`we0`, `wa1`/... and the second port wins a clash). With **r0 is always 0**, register 0 reads 0 and writes to it are dropped, like RISC-V's `x0`. Register bits are 1 to 6 (up to 64 registers). |
| `PLA` | `in` in, `out` out | a programmable logic array: `out` follows `in` on the same step, through a table of product terms (see [PLA tables](#pla-tables)). |

The memories have **Address bits** (1 to 16: up to 64K words) and **Data bits** (1 to 64)
in their right-click menu. Changing a size keeps the contents, cut or padded with
zeros.

- A ROM's words are **saved in the board**, so sharing a board shares its programs.
  A ROM written in assembly keeps its source in the board too.
- A RAM or DPRAM **starts with** the words saved in the board (none: all zeros) and keeps
  what it's written while it runs. **Keep these contents** makes what it holds now
  its starting contents. **Reset** goes back to them. **Start unknown** makes every
  word read X until it's written, which catches reads of memory that was never
  set. A word written while `din` had X or Z lanes reads back as X.

They're drawn to be recognizable from across the board. The ROM is a UV-erasable
EPROM: a ceramic body with a gold edge and DIP legs, and a quartz window. Its die
glows while idle and goes dark in a lit window while the ROM is being read. The RAM
is a green memory stick: its eight chips each stand for an eighth of the address
space and light up while that part is touched. The DPRAM is the same stick on a
blue board, like old video memory. The REGFILE is a burgundy CPU-core tile that
shows the first 16 registers' values in their cells, live. A cell flashes amber
when its register is written. Both show their size and the
address being read, with its word, on their body.

## PLA tables

A PLA is combinational logic written as a table instead of gates: each row is one
product term (an AND of some input bits, the **AND plane**) and the outputs it drives
(the **OR plane**). An output is 1 when any of its terms is. It's what an
instruction decoder is: `opcode` in, control lines out, one row an instruction.
**Input bits** (1 to 32) and **Output bits** (1 to 64) are its settings.

The table is Berkeley espresso's `.pla` format:

```
.i 5               # (optional) must match Input bits
.o 6               # (optional) must match Output bits
# opcode[6:2]  reg_wr mem_rd mem_wr branch jump imm
01100          100000   # R-type
00000          110001   # LOAD
11-11          100011   # JAL and JALR (11011, 11001) in one row
.e                 # (optional) the end
```

- Inputs: `1` / `0` is a bit the term needs, `-` (or `x`) a bit it doesn't care
  about. Outputs: `1` means the term drives that output; `0`, `-` and `~` mean it
  doesn't.
- Both are written **most significant bit first**, like binary numbers: the
  leftmost input is `in[ibits-1]`.
- Spaces and `_` are only for reading. `#` and `//` start comments. `.p`, `.ilb`,
  `.ob` and `.type f` are accepted (other `.type`s aren't: a table here is an ON-set).
- Unknowns are SystemVerilog's: a term is 0 if a known input bit it needs differs,
  X if one it needs is X or Z, else 1; an output is 1 if any of its terms is, X if
  any is X, else 0. A table that doesn't read drives every output X.

**Show table** opens it in the memory panel as a text editor (no HEX). It's read a
moment after you stop typing, and kept in the board as you typed it. The rows of the
terms that are 1 right now are marked, and lines that don't read are red (the PLA
keeps its last table that did). On the board, a black PAL-like package lights one
of 16 lamps per term that is 1 (term k on lamp k mod 16) and lists them, `t0 t3`.

**Load from a .pla file** reads an espresso file; a `.i` / `.o` in it sets the
PLA's sizes. **Save to a .pla file** writes the table as you wrote it (comments
included), with `.i` / `.o` first if it doesn't have them, so espresso can minimize
it and give it back.

## The memory panel

**Show contents** in a memory part's right-click menu opens the memory panel along
the right edge (it shares that spot with the SystemVerilog preview). While it's
open, selecting another memory part switches the panel to it.

- **HEX** shows the words, live. The word being read is marked, and the view
  follows it as it moves unless you've just scrolled. A RAM's last write flashes
  green, and words that are X show as `XX`.
- **ASM** (ROMs only) is the ROM's program in assembly. Click in it to type: the
  editor's shortcuts are off while you do (Ctrl+S still saves), and Esc or a click
  on the board ends it. A moment after you stop typing, the program is assembled.
  The source is always kept, but the words change only when it assembles without
  errors, so a half-typed edit never stops a running board. Lines with errors are
  red, and the status line says what's wrong. While the board runs, the line that
  made the word being read is marked. A spell of typing is one undo step.

Click a line number to put a breakpoint on that line (see
[debugging.md](debugging.md)).

A ROM with no program yet shows a starter in ASM: a small instruction set and a
countdown loop. Typing in it makes it the ROM's program.

## Files

**Load from a file...** and **Save to a file...** are in the right-click menu. Names
without a folder are in the project's folder.

| format | reading | writing |
|---|---|---|
| plain hex (`$readmemh` style) | hex words separated by spaces or newlines; `@addr` moves to a word address; `//`, `;` and `#` start comments | any name but the ones below |
| Intel HEX | lines starting with `:`; a byte stream, multi-byte words little-endian | |
| Logisim | a `v2.0 raw` first line; `N*word` runs | |
| raw binary | `.bin`, `.rom` or `.img`, or anything that isn't text; little-endian words | `.bin`, `.rom`, `.img` |
| assembly (ROM) | `.asm`, `.s`, `.pasm`: becomes the ROM's program | its source |

## The assembler

The instruction set is yours. It's defined in the source with rules, and the same
source then uses them. The ideas are borrowed from
[customasm](https://github.com/hlorenzi/customasm), which does all of this far more
thoroughly.

```asm
#ruledef {
    nop                 => 0x00
    lda #{value: u8}    => 0x10 @ value
    lda {addr: u16}     => 0x11 @ addr
    add {r: reg}        => 0b0010 @ 0b00 @ r
    jmp {addr: u16}     => 0x40 @ addr
    bne {to}            => 0x50 @ (to - $ - 2)`8   ; relative to the next one
}
#subruledef reg {
    a => 0b00
    b => 0b01
}

start:
    lda #'A'
    add b
    jmp start
msg:
    #d "hi\n", 0
```

**Rules.** A rule is `pattern => output`. The pattern is the instruction as written,
with `{name}` slots for operands, and the output is an expression for its bits.
Matching ignores letter case and how much space sits around punctuation, but two
words need a space between them (`ldab` doesn't match `lda {x}`). Rules are tried in
order and the first that fits wins, so put short forms before long ones.

**Slots.** A slot can have a type:

- `{v: u8}` takes 0 to 255, `{v: s8}` takes -128 to 127, and `{v: i8}` takes either.
  The value comes out as 8 bits. Any width from 1 to 64 works.
- A slot typed with a `#subruledef`'s name matches one of its patterns, and its
  value is that rule's output. This is handy for registers.
- An untyped slot is any expression, unsized: give it a size where it's used.

**Values have sizes.**

- `0x1F` is 8 bits (4 per hex digit), `0b101` is 3 bits, and `'A'` is 8 bits.
  Decimals, labels and arithmetic results are unsized.
- `a @ b` joins sized values, with `a`'s bits on top.
- `` x`8 `` sizes a value. It's an error if the value doesn't fit in 8 bits as
  either signed or unsigned.
- `x[7:4]` takes bits 7 down to 4. The result is sized, and it's never an error.
- Arithmetic is `+ - * / % << >> & | ^ ~` with C's precedence. `@` binds loosest.

**Words.** Each instruction's output must be a whole number of words. The word size
comes from `#bits`, and defaults to the ROM's data width (8 for `pijl asm`). A
multi-word instruction is stored high word first. Addresses count words, and `$` is
the address the current line starts at.

**Names.** `name:` is a label, and `.name:` is local to the label before it.
`name = expr` is a constant. Comments start with `;` or `//`. A label used before
it's defined is fine: the assembler runs again until every address stays put.

**Macros.** `#macro pattern` ... `#endmacro` defines a macro. A line that matches
the pattern is replaced by the macro's body. The pattern uses the same `{slot}`
syntax as rules, but without types.

- In the body, each `{slot}` is replaced by the text it matched.
- `{@}` becomes a number unique to each use, which keeps a macro's labels apart
  (`.loop{@}:`).
- Macros are tried before rules, can use other macros, and must be defined before
  they're used.
- A macro's words count as the line that used it, for errors and for the panel's
  run-line marker. Messages say where inside the macro the problem is
  (`in macro push, line 2: ...`).

```asm
#macro wait {n}
    lda #{n}
.w{@}:
    dec
    jnz .w{@}
#endmacro

    wait 10
```

**Includes.** `#include "file"` reads another file in its place, relative to the
including file. The usual use is one file with the instruction set (rules and
macros) that every program includes. Messages from an included file name it:
`isa.asm:12: ...`.

- In the editor, a ROM's source can include only files inside the project's
  folder: no absolute paths and no `..`. That way, a board shared with you can't
  make your editor read files elsewhere.
- The ROM keeps its assembled words, so the board runs anywhere. Re-assembling
  (any edit in the ASM view) needs the included files, and an edit to an included
  file takes effect the next time the ROM's source is edited or loaded.

**Directives.**

| directive | does |
|---|---|
| `#bits n` | words of n bits from here on |
| `#addr a` | continue at address a |
| `#align n` | continue at the next multiple of n |
| `#res n` | n zero words |
| `#d a, b, ...` | sized values and `"strings"` (8 bits a character), joined |
| `#d8` / `#d16` / `#d32` / `#d64 a, b, ...` | each item that many bits |

Errors are collected, not raised. Each one names its line, and the panel colors the
line.

### From the command line

```sh
pijl asm cpu.asm prog.asm              # hex words on stdout
pijl asm cpu.asm prog.asm -o prog.hex  # a hex file the ROM can load
pijl asm prog.asm -o prog.bin --size 256   # raw binary, padded to 256 words
pijl asm prog.asm --bits 16 --listing  # addresses and words beside the source
```

The last file is the program. Any files before it are read first, as if included,
which is another way to keep the instruction set in its own file. Includes are
relative to the including file. Errors name the file and line, and the exit status
is 1 if there were any.

## SystemVerilog

`pijl export-sv` and the editor's SV preview write each memory as an array:

```systemverilog
// RAM u17
logic [7:0] ram_u17 [0:255];
initial begin
  for (int i = 0; i < 256; i++) ram_u17[i] = '0;
  ram_u17[7] = 8'h5;
end
always_ff @(posedge w16) begin
  if (w15) ram_u17[{w6, w5, w4}] <= {w14, w13, w12, w11, w10, w9, w8, w7};
end
assign w42 = ram_u17[{w6, w5, w4}];
```

- A ROM gets its words in the `initial` block.
- A RAM gets its starting words there, or none with **Start unknown**, so the
  words read `x` the way they read X in pijl.
- Writes happen in an `always_ff` on the RAM's own `clk` pin.
- A DPRAM has one `always_ff` with both ports' writes, port b last, so port b
  still wins a clash.
- A REGFILE is the same, with one `assign` for each read port. A zero r0 is a
  `wa != 0` in the write condition.
- A PLA is a wire for each term, `(in & care) == want`, and each output the `|` of
  its terms' wires: the same X behavior as in pijl.

`tests/test_mem_mod.py` runs boards with all five through iverilog and pijl with
the same inputs, and requires the same outputs.

Parts from other mods can do the same: a part type with an
`sv(props, ins, outs, name)` method writes its own SystemVerilog (see
`pijl/parts/contract.py`).

## Not yet

- A sample CPU board.
