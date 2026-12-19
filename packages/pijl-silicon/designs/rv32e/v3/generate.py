#!/usr/bin/env python3
"""Generate/check the immutable RV32E v3 pijl macro and generic export.

This is a candidate generator, not a physical-flow or benchmark runner.  The
CPU has Harvard-style combinational read ports and a masked synchronous data
write port.  Storage is external so the same program bytes can drive every
future consumer.  Only generic pijl primitives are used.

Initial creation (refuses existing files):
  PYTHONPATH=src python designs/rv32e/v3/generate.py --write
Re-export check:
  PYTHONPATH=src python designs/rv32e/v3/generate.py --check
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[4]
sys.path.insert(0, str(REPO / "packages/pijl-silicon/designs/tools"))
from build_ladder import export_netlist as _base_export_netlist  # noqa: E402


def export_netlist(path, project, name):
    """RV32E-local CONST-preserving wrapper; shared ladder files are untouched."""
    doc = _base_export_netlist(path, project, name)
    from pijl.storage import load_file
    from pijl.engine import Engine
    macro = load_file(path, Engine(project).catalog)
    constants = {f"{name}/{uid}": int(part[4].get("value", "0"), 0) & 1
                 for uid, part in macro.snapshot.parts.items() if part[0] == "CONST"}
    for cell in doc["cells"]:
        if cell["id"] in constants:
            cell["value"] = constants[cell["id"]]
    return doc


class Board:
    def __init__(self):
        self.parts, self.wires, self.widths, self.uid = {}, {}, {}, 0

    def part(self, kind, label="", width=1, **props):
        self.uid += 1
        p = {"width": width} if width > 1 else {}
        p.update(props)
        self.parts[self.uid] = (kind, label, float(100 * (self.uid % 16)), float(80 * (self.uid // 16)), p)
        return self.uid

    def wire(self, src, dst, width=1):
        self.uid += 1
        self.wires[self.uid] = (("p", src[0], False, src[1]), ("p", dst[0], True, dst[1]), (), None, None)
        if width > 1:
            self.widths[self.uid] = width

    def input(self, name, width=1):
        return (self.part("IN", name, width), 0)

    def output(self, name, value, width=1):
        out = (self.part("OUT", name, width), 0)
        self.wire(value, out, width)
        return out

    def gate(self, kind, *args):
        uid = self.part(kind)
        for i, arg in enumerate(args):
            self.wire(arg, (uid, i))
        return (uid, 0)

    def const(self, value, width):
        return (self.part("CONST", value=str(value), width=width), 0)

    def split(self, source, width):
        uid = self.part("SPLIT", width=width, pattern=f"1x{width}")
        self.wire(source, (uid, 0), width)
        return [(uid, i) for i in range(width)]

    def merge(self, bits):
        uid = self.part("SPLIT", width=len(bits), pattern=f"1x{len(bits)}", flip=True)
        for i, bit in enumerate(bits):
            self.wire(bit, (uid, i))
        return (uid, 0)

    def wide(self, source, dst):
        self.wire(source, dst, 32)


def inv(b, a):
    return b.gate("NOT", a)


def land(b, *args):
    if len(args) == 1:
        return args[0]
    result = args[0]
    for arg in args[1:]:
        result = b.gate("AND", result, arg)
    return result


def lor(b, *args):
    if len(args) == 1:
        return args[0]
    result = args[0]
    for arg in args[1:]:
        result = b.gate("OR", result, arg)
    return result


def mux(b, select, zero, one):
    return b.gate("OR", b.gate("AND", zero, inv(b, select)), b.gate("AND", one, select))


def eq(b, bits, value):
    assert len(bits) >= value.bit_length()
    return land(b, *[bit if (value >> i) & 1 else inv(b, bit) for i, bit in enumerate(bits)])


def add(b, a, c, carry=None):
    result, carries = [], []
    cy = carry or b.const(0, 1)
    for x, y in zip(a, c):
        xy = b.gate("XOR", x, y)
        result.append(b.gate("XOR", xy, cy))
        carries.append(b.gate("OR", b.gate("AND", x, y), b.gate("AND", xy, cy)))
        cy = carries[-1]
    return result, cy


def reduce_nor(b, bits):
    result = inv(b, bits[0])
    for bit in bits[1:]:
        result = land(b, result, inv(b, bit))
    return result


def build():
    b = Board()
    clk = b.input("clk")
    rst = b.input("rst")
    instruction = b.input("instruction", 32)
    dmem_rdata = b.input("dmem_rdata", 32)
    for name, value in (("pc", None),):
        pass

    ibits = b.split(instruction, 32)
    zero32 = [b.const(0, 1) for _ in range(32)]
    one = b.const(1, 1)

    def field(lo, width):
        return ibits[lo:lo + width]

    opcode, rd, funct3 = field(0, 7), field(7, 5), field(12, 3)
    rs1, rs2, funct7 = field(15, 5), field(20, 5), field(25, 7)
    # RV32E: only the low four register-address bits participate; bit 4 of any
    # register specifier must be zero or the instruction is illegal.
    base32 = land(b, ibits[0], ibits[1])
    op = {name: eq(b, opcode, value) for name, value in {
        "lui": 0x37, "auipc": 0x17, "jal": 0x6f, "jalr": 0x67,
        "branch": 0x63, "load": 0x03, "store": 0x23, "opimm": 0x13,
        "reg": 0x33, "misc": 0x0f, "system": 0x73,
    }.items()}
    high_reg = lor(b,
        land(b, rd[4], lor(b, op["jalr"], op["lui"], op["auipc"], op["jal"], op["load"], op["opimm"], op["reg"])),
        land(b, rs1[4], lor(b, op["jalr"], op["branch"], op["load"], op["store"], op["opimm"], op["reg"])),
        land(b, rs2[4], lor(b, op["branch"], op["store"], op["reg"])))
    f0, f1, f2 = (eq(b, funct3, i) for i in range(3))
    f3, f4, f5, f6, f7 = (eq(b, funct3, i) for i in range(3, 8))

    # Register bank, asynchronous two-read mux trees and rising-edge writes.
    # All registers have synchronous active-high reset. x0 is hard-wired zero.
    regs = [zero32]
    write_select = []
    # write enable is completed below, after legality is known; placeholders
    # are wired once, not driven twice.

    def immediate(mapping):
        sign = ibits[31]
        return [sign if src == "sign" else (b.const(0, 1) if src is None else ibits[src]) for src in mapping]

    imm_i = immediate([20 + i if i < 11 else "sign" for i in range(12)] + ["sign"] * 20)
    imm_s = immediate(([7 + i for i in range(5)] + [25 + i for i in range(6)] + ["sign"]) + ["sign"] * 20)
    imm_b = immediate([None, 8, 9, 10, 11, 25, 26, 27, 28, 29, 30, 7] + ["sign"] * 20)
    imm_u = immediate([None] * 12 + list(range(12, 32)))
    imm_j = immediate([None] + list(range(21, 31)) + [20] + list(range(12, 20)) + ["sign"] * 12)
    shamt = ibits[20:25]

    pc_next_reg = b.part("REG", width=32, en=True, rst=True)
    # State Q is connected after next-PC logic is formed.
    pc_bus = (pc_next_reg, 0)
    pc = b.split(pc_bus, 32)
    pc4, _ = add(b, pc, [one if i == 2 else b.const(0, 1) for i in range(32)])

    # Register read muxes. Selection is one-hot at each tree level.
    def read_port(address):
        level = regs
        for bit in address:
            level = [[mux(b, bit, level[i][lane], level[i + 1][lane]) for lane in range(32)] for i in range(0, len(level), 2)]
        return level[0]

    # Allocate all state before read mux construction.
    register_uids = []
    for index in range(1, 16):
        uid = b.part("REG", width=32, en=True, rst=True)
        register_uids.append(uid)
        regs.append(b.split((uid, 0), 32))
    a = read_port(rs1[:4])
    c = read_port(rs2[:4])

    sub_b = [b.gate("XOR", bit, one) for bit in c]
    difference, sub_carry = add(b, a, sub_b, one)
    unsigned_less = inv(b, sub_carry)
    overflow = land(b, b.gate("XOR", a[31], c[31]), b.gate("XOR", difference[31], a[31]))
    signed_less = b.gate("XOR", difference[31], overflow)
    equal = reduce_nor(b, difference)

    def right_shift(source, arithmetic):
        level = source
        for stage, amount in enumerate((1, 2, 4, 8, 16)):
            fill = source[31] if arithmetic else b.const(0, 1)
            shifted = [level[i + amount] if i + amount < 32 else fill for i in range(32)]
            level = [mux(b, shamt[stage], level[i], shifted[i]) for i in range(32)]
        return level

    def left_shift(source):
        level = source
        for stage, amount in enumerate((1, 2, 4, 8, 16)):
            shifted = [level[i - amount] if i >= amount else b.const(0, 1) for i in range(32)]
            level = [mux(b, shamt[stage], level[i], shifted[i]) for i in range(32)]
        return level

    sum_i, _ = add(b, a, imm_i)
    imm_sub_b = [b.gate("XOR", bit, one) for bit in imm_i]
    imm_difference, imm_sub_carry = add(b, a, imm_sub_b, one)
    imm_unsigned_less = inv(b, imm_sub_carry)
    imm_overflow = land(b, b.gate("XOR", a[31], imm_i[31]),
                        b.gate("XOR", imm_difference[31], a[31]))
    imm_signed_less = b.gate("XOR", imm_difference[31], imm_overflow)
    sum_r, _ = add(b, a, c)
    srl = right_shift(c, False)
    sra = right_shift(c, True)
    sll = left_shift(c)
    # Immediate shifts share the barrel shifters; their low five immediate bits
    # are already wired as shamt. Register shifts use rs2, so select its low bits.
    # Build separate shift networks for the two source-select cases.
    def shifts(source, amount_bits, arithmetic):
        level = source
        for stage, amount in enumerate((1, 2, 4, 8, 16)):
            fill = source[31] if arithmetic else b.const(0, 1)
            shifted = [level[i + amount] if i + amount < 32 else fill for i in range(32)]
            level = [mux(b, amount_bits[stage], level[i], shifted[i]) for i in range(32)]
        return level

    def shifts_left(source, amount_bits):
        level = source
        for stage, amount in enumerate((1, 2, 4, 8, 16)):
            shifted = [level[i - amount] if i >= amount else b.const(0, 1) for i in range(32)]
            level = [mux(b, amount_bits[stage], level[i], shifted[i]) for i in range(32)]
        return level

    imm_srl = shifts(a, shamt, False)
    imm_sra = shifts(a, shamt, True)
    imm_sll = shifts_left(a, shamt)
    shift_amount = c[:5] + [b.const(0, 1) for _ in range(27)]
    reg_srl = shifts(a, c[:5], False)
    reg_sra = shifts(a, c[:5], True)
    reg_sll = shifts_left(a, c[:5])

    # OP-IMM legality: shifts have exact funct7 encodings; all other funct3
    # values use the full immediate. ADD/SUB and register shifts have exact f7.
    f7zero, f7twenty = eq(b, funct7, 0), eq(b, funct7, 0x20)
    opimm_choice = [
        sum_i,
        imm_sll,
        [imm_signed_less] + zero32[1:],
        [imm_unsigned_less] + zero32[1:],
        [b.gate("XOR", a[i], imm_i[i]) for i in range(32)],
        imm_srl,
        [b.gate("OR", a[i], imm_i[i]) for i in range(32)],
        [land(b, a[i], imm_i[i]) for i in range(32)],
    ]
    imm_srl_selected = [mux(b, f7twenty, imm_srl[i], imm_sra[i]) for i in range(32)]
    opimm_choice[4] = imm_srl_selected
    opimm_legal = lor(b, f0, f1 and False if False else f0)  # replaced below; keeps no shared Python state
    opimm_legal = lor(b, f0, f2, f3, f4, f6, f7,
                      land(b, f1, f7zero), land(b, f5, lor(b, f7zero, f7twenty)))

    reg_choice = [
        sum_r,
        reg_sll,
        [signed_less] + zero32[1:],
        [unsigned_less] + zero32[1:],
        [b.gate("XOR", a[i], c[i]) for i in range(32)],
        reg_srl,
        [b.gate("OR", a[i], c[i]) for i in range(32)],
        [land(b, a[i], c[i]) for i in range(32)],
    ]
    reg_sub, _ = add(b, a, sub_b, one)
    reg_add_sub = [mux(b, f7twenty, sum_r[i], reg_sub[i]) for i in range(32)]
    reg_choice[0] = reg_add_sub
    reg_choice[4] = [mux(b, f7twenty, reg_srl[i], reg_sra[i]) for i in range(32)]
    reg_legal = lor(b, *(land(b, f, f7zero) for f in (f1, f2, f3, f4, f6, f7)),
                    land(b, lor(b, f0, f5), lor(b, f7zero, f7twenty)))

    # Effective address and load extraction.
    address_s, _ = add(b, a, imm_s)
    address_i, _ = add(b, a, imm_i)
    address = [mux(b, op["load"], address_i[i], address_s[i]) for i in range(32)]
    load_data = []
    dmem_bits = b.split(dmem_rdata, 32)
    byte = [[mux(b, address[1] if j >= 2 else address[0], dmem_bits[8 * j + lane], dmem_bits[8 * (j + 1) + lane]) for lane in range(8)] for j in range(3)]
    # Four-way byte selection: low address bits select 0,1,2,3 respectively.
    byte01 = [mux(b, address[0], dmem_bits[lane], dmem_bits[8 + lane]) for lane in range(8)]
    byte23 = [mux(b, address[0], dmem_bits[16 + lane], dmem_bits[24 + lane]) for lane in range(8)]
    selected_byte = [mux(b, address[1], byte01[lane], byte23[lane]) for lane in range(8)]
    half_lo = dmem_bits[0:16]
    half_hi = dmem_bits[16:32]
    selected_half = [mux(b, address[1], half_lo[i], half_hi[i]) for i in range(16)]
    byte_signed = selected_byte + [selected_byte[7]] * 24
    byte_unsigned = selected_byte + [b.const(0, 1)] * 24
    half_signed = selected_half + [selected_half[15]] * 16
    half_unsigned = selected_half + [b.const(0, 1)] * 16
    load_choices = {0: byte_signed, 1: half_signed, 2: dmem_bits, 4: byte_unsigned, 5: half_unsigned}
    load_data = [b.const(0, 1)] * 32
    for code, value in load_choices.items():
        select = eq(b, funct3, code)
        load_data = [mux(b, select, load_data[i], value[i]) for i in range(32)]
    load_legal = lor(b, f0, f1, f2, f4, f5)
    load_aligned = lor(b, land(b, lor(b, f0, f4)),
                       land(b, lor(b, f1, f5), inv(b, address[0])),
                       land(b, f2, inv(b, address[0]), inv(b, address[1])))
    store_legal = lor(b, f0, f1, f2)
    store_aligned = lor(b, f0, land(b, f1, inv(b, address[0])),
                        land(b, f2, inv(b, address[0]), inv(b, address[1])))
    aligned = lor(b, land(b, op["load"], load_aligned), land(b, op["store"], store_aligned),
                  inv(b, lor(b, op["load"], op["store"])))

    # Branch condition selection.
    branch_conditions = {0: equal, 1: inv(b, equal), 4: signed_less,
                         5: inv(b, signed_less), 6: unsigned_less, 7: inv(b, unsigned_less)}
    branch_taken = b.const(0, 1)
    for code, condition in branch_conditions.items():
        branch_taken = lor(b, branch_taken, land(b, eq(b, funct3, code), condition))
    branch_legal = lor(b, f0, f1, f4, f5, f6, f7)
    branch_target, _ = add(b, pc, imm_b)
    jal_target, _ = add(b, pc, imm_j)
    jalr_sum, _ = add(b, a, imm_i)
    jalr_target = [b.const(0, 1)] + jalr_sum[1:]
    target = [pc4[i] for i in range(32)]
    target = [mux(b, land(b, op["branch"], branch_taken), target[i], branch_target[i]) for i in range(32)]
    target = [mux(b, op["jal"], target[i], jal_target[i]) for i in range(32)]
    target = [mux(b, op["jalr"], target[i], jalr_target[i]) for i in range(32)]
    target_aligned = inv(b, lor(b, target[0], target[1]))

    # SYSTEM is deliberately limited to exact ECALL/EBREAK halt instructions.
    # FENCE (funct3=0) is a NOP in this single-core, no-cache candidate.
    all_i_except_opcode = land(b, *[inv(b, bit) for bit in ibits[7:32]])
    ecall = land(b, op["system"], all_i_except_opcode)
    ebreak = land(b, op["system"], ibits[20], *[inv(b, bit) for bit in ibits[7:20] + ibits[21:32]])
    fence_plain = land(b, op["misc"], f0, eq(b, rd, 0), eq(b, rs1, 0))
    fence_i = land(b, op["misc"], eq(b, ibits, 0x0000100F))
    fence = lor(b, fence_plain, fence_i)
    legal = land(b, base32, inv(b, high_reg), lor(b, 
        op["lui"], op["auipc"], op["jal"], land(b, op["jalr"], f0),
        land(b, op["branch"], branch_legal), land(b, op["load"], load_legal),
        land(b, op["store"], store_legal), land(b, op["opimm"], opimm_legal),
        land(b, op["reg"], reg_legal), fence, ecall, ebreak))
    target_check = lor(b, op["jal"], op["jalr"], land(b, op["branch"], branch_taken))
    halt_request = lor(b, inv(b, legal), ebreak,
                       land(b, lor(b, op["load"], op["store"]), inv(b, aligned)),
                       land(b, legal, target_check, inv(b, target_aligned)))
    halt_code = []
    # 0=running, 1=ECALL/EBREAK, 2=illegal, 3=misaligned/trap target.
    halt_code.append(lor(b, land(b, legal, inv(b, ebreak)), inv(b, legal)))
    halt_code.append(lor(b, inv(b, legal), land(b, legal, inv(b, ebreak), lor(b,
                         land(b, lor(b, op["load"], op["store"]), inv(b, aligned)),
                         land(b, target_check, inv(b, target_aligned))))))
    halt_state = b.part("REG", width=1, en=True, rst=True)
    halted = (halt_state, 0)
    active = land(b, inv(b, halted), inv(b, halt_request))
    b.wire(lor(b, halted, halt_request), (halt_state, 0))

    # Architectural register write selection.
    result = [zero32[i] for i in range(32)]
    choices = [
        (op["lui"], imm_u), (op["auipc"], [None]), (op["jal"], pc4), (op["jalr"], pc4),
        (op["load"], load_data), (op["opimm"], None), (op["reg"], None),
    ]
    auipc_result, _ = add(b, pc, imm_u)
    choices[1] = (op["auipc"], auipc_result)
    opimm_result = [b.const(0, 1)] * 32
    for code, value in enumerate(opimm_choice):
        select = eq(b, funct3, code)
        opimm_result = [mux(b, select, opimm_result[i], value[i]) for i in range(32)]
    reg_result = [b.const(0, 1)] * 32
    for code, value in enumerate(reg_choice):
        select = eq(b, funct3, code)
        reg_result = [mux(b, select, reg_result[i], value[i]) for i in range(32)]
    choices[5] = (op["opimm"], opimm_result)
    choices[6] = (op["reg"], reg_result)
    for select, value in choices:
        result = [mux(b, select, result[i], value[i]) for i in range(32)]
    rd_nonzero = lor(b, *rd[:4])
    reg_write = land(b, active, rd_nonzero, lor(b, op["lui"], op["auipc"], op["jal"], op["jalr"],
                                                op["load"], op["opimm"], op["reg"]))

    # Complete register and PC sequential connections after combinational settle.
    for index in range(1, 16):
        reg_uid = register_uids[index - 1]
        selected = land(b, reg_write, eq(b, rd[:4], index))
        b.wide(b.merge(result), (reg_uid, 0))
        b.wire(selected, (reg_uid, 1))
        b.wire(rst, (reg_uid, 2))
        b.wire(clk, (reg_uid, 3))
    architectural_target = [mux(b, active, pc[i], target[i]) for i in range(32)]
    b.wide(b.merge(architectural_target), (pc_next_reg, 0))
    b.wire(active, (pc_next_reg, 1))
    b.wire(rst, (pc_next_reg, 2))
    b.wire(clk, (pc_next_reg, 3))
    b.wire(one, (halt_state, 1))
    b.wire(rst, (halt_state, 2))
    b.wire(clk, (halt_state, 3))

    # Masked data write bus. Data memory uses word address data_addr[31:2] and
    # applies data_wmask at the rising edge iff data_we=1.
    store_data = [b.const(0, 1)] * 32
    store_mask = [b.const(0, 1)] * 4
    for offset in range(4):
        byte_selected = eq(b, address[:2], offset)
        for lane in range(8):
            store_data[8 * offset + lane] = lor(b, store_data[8 * offset + lane],
                                                land(b, f0, byte_selected, c[lane]))
        store_mask[offset] = lor(b, store_mask[offset], land(b, f0, byte_selected))
        if offset < 2:
            half_selected = land(b, f1, eq(b, address[:2], offset * 2))
            for lane in range(16):
                store_data[16 * offset + lane] = lor(b, store_data[16 * offset + lane],
                                                     land(b, half_selected, c[lane]))
            store_mask[2 * offset] = lor(b, store_mask[2 * offset], half_selected)
            store_mask[2 * offset + 1] = lor(b, store_mask[2 * offset + 1], half_selected)
    for lane in range(32):
        store_data[lane] = lor(b, store_data[lane], land(b, f2, c[lane]))
    word_selected = land(b, f2, eq(b, address[:2], 0))
    store_mask = [lor(b, store_mask[i], word_selected) for i in range(4)]
    data_we = land(b, active, op["store"], store_legal)

    b.output("pc", pc_bus, 32)
    b.output("next_pc", b.merge(architectural_target), 32)
    b.output("retire_we", reg_write)
    b.output("retire_addr", b.merge([land(b, reg_write, bit) for bit in rd[:4]]), 4)
    b.output("retire_data", b.merge(result), 32)
    b.output("data_addr", b.merge(address), 32)
    b.output("data_wdata", b.merge(store_data), 32)
    b.output("data_wmask", b.merge(store_mask), 4)
    b.output("data_we", data_we)
    b.output("halted", halted)
    b.output("halt_code", b.merge(halt_code), 2)
    b.output("instruction_addr", pc_bus, 32)

    from pijl.snapshot import Snapshot
    return Snapshot(dict(b.parts), dict(b.wires), wire_widths=b.widths)


# Independent encoding helpers used only to create the immutable stimulus.
def enc_r(f7, rs2, rs1, f3, rd, op=0x33):
    return (f7 << 25) | (rs2 << 20) | (rs1 << 15) | (f3 << 12) | (rd << 7) | op


def enc_i(imm, rs1, f3, rd, op=0x13):
    return ((imm & 0xFFF) << 20) | (rs1 << 15) | (f3 << 12) | (rd << 7) | op


def enc_s(imm, rs2, rs1, f3):
    imm &= 0xFFF
    return ((imm >> 5) << 25) | (rs2 << 20) | (rs1 << 15) | (f3 << 12) | ((imm & 31) << 7) | 0x23


def enc_b(imm, rs2, rs1, f3):
    assert imm % 2 == 0 and -4096 <= imm < 4096
    imm &= 0x1FFF
    return (((imm >> 12) & 1) << 31) | (((imm >> 5) & 63) << 25) | (rs2 << 20) | (rs1 << 15) | (f3 << 12) | (((imm >> 1) & 15) << 8) | (((imm >> 11) & 1) << 7) | 0x63


def enc_u(imm, rd, op):
    return (imm & 0xFFFFF000) | (rd << 7) | op


def enc_j(imm, rd):
    assert imm % 2 == 0 and -(1 << 20) <= imm < (1 << 20)
    imm &= 0x1FFFFF
    return (((imm >> 20) & 1) << 31) | (((imm >> 1) & 0x3FF) << 21) | (((imm >> 11) & 1) << 20) | (((imm >> 12) & 0xFF) << 12) | (rd << 7) | 0x6F


def self_check_program():
    w, labels, fixups = [], {}, []
    def label(name): labels[name] = 4 * len(w)
    def emit(word, text): w.append((word, text))
    def branch(f3, a, c, target):
        fixups.append((len(w), target, lambda imm, a=a, c=c, f3=f3: enc_b(imm, c, a, f3), 0))
        emit(0, f"branch f3={f3} x{a} x{c} {target}")
    def jump(rd, target):
        fixups.append((len(w), target, lambda imm, rd=rd: enc_j(imm, rd), 0))
        emit(0, f"jal x{rd} {target}")
    def load_imm(rd, value):
        value &= 0xFFFFFFFF
        upper = ((value + 0x800) >> 12) & 0xFFFFF
        lower = value - (upper << 12)
        if upper:
            emit(enc_u(upper << 12, rd, 0x37), f"lui x{rd},0x{upper:x}")
        if lower or not upper:
            emit(enc_i(lower, rd if upper else 0, 0, rd), f"addi x{rd},{lower}")
    def check(reg, value, tag):
        load_imm(15, value)
        emit(enc_b(8, 15, reg, 0), f"beq x{reg},x15,+8 # check {tag}")
        emit(enc_i(tag, 1, 0, 1), f"addi x1,x1,{tag} # unique failure")
    emit(enc_u(0x80000000, 2, 0x37), "lui x2,0x80000")
    emit(enc_i(-1, 0, 0, 3), "addi x3,x0,-1")
    emit(enc_i(0, 2, 2, 4), "slti x4,x2,0"); check(4, 1, 1)
    emit(enc_i(0, 3, 3, 4), "sltiu x4,x3,0"); check(4, 0, 2)
    emit(enc_r(0, 3, 0, 3, 4), "sltu x4,x0,x3"); check(4, 1, 3)
    emit(enc_i(0x55, 0, 0, 5), "addi x5,x0,85")
    emit(enc_i(-1, 5, 4, 6), "xori x6,x5,-1")
    emit(enc_i(15, 6, 7, 6), "andi x6,x6,15"); check(6, 10, 4)
    emit(enc_i(1, 0, 0, 5), "addi x5,x0,1")
    emit(enc_i(1, 5, 1, 5), "slli x5,x5,1")
    emit(enc_i(1, 0, 0, 6), "addi x6,x0,1")
    emit(enc_r(0, 6, 5, 1, 5), "sll x5,x5,x6"); check(5, 4, 5)
    emit(enc_i(31, 2, 5, 7), "srli x7,x2,31"); check(7, 1, 6)
    emit(enc_i((0x20 << 5) | 31, 3, 5, 7), "srai x7,x3,31"); check(7, -1, 7)
    emit(enc_i(4, 0, 0, 6), "addi x6,x0,4")
    emit(enc_r(0, 6, 2, 5, 7), "srl x7,x2,x6"); check(7, 0x08000000, 8)
    emit(enc_r(0x20, 6, 3, 5, 7), "sra x7,x3,x6"); check(7, -1, 9)
    emit(enc_i(0x123, 0, 0, 8), "addi x8,x0,291")
    emit(enc_s(0, 8, 0, 2), "sw x8,0(x0)")
    emit(enc_i(0, 0, 2, 9, 0x03), "lw x9,0(x0)"); check(9, 0x123, 10)
    emit(enc_i(3, 0, 0, 10), "addi x10,x0,3")
    emit(enc_s(4, 10, 0, 0), "sb x10,4(x0)")
    emit(enc_i(4, 0, 0, 9, 0x03), "lb x9,4(x0)"); check(9, 3, 11)
    emit(enc_i(4, 0, 4, 9, 0x03), "lbu x9,4(x0)"); check(9, 3, 12)
    emit(enc_s(6, 3, 0, 1), "sh x3,6(x0)")
    emit(enc_i(6, 0, 1, 11, 0x03), "lh x11,6(x0)"); check(11, -1, 13)
    emit(enc_i(6, 0, 5, 11, 0x03), "lhu x11,6(x0)"); check(11, 0xFFFF, 14)
    emit(enc_r(0, 3, 0, 0, 0), "add x0,x0,x3"); check(0, 0, 15)
    jump(13, "jump_target")
    emit(enc_i(16, 1, 0, 1), "addi x1,x1,16 # skipped")
    label("jump_target")
    emit(enc_u(0, 14, 0x17), "auipc x14,0")
    # Resolve against the AUIPC instruction PC, not its link value PC+4.
    fixups.append((len(w), "after_jalr", lambda imm: enc_i(imm, 14, 0, 14, 0x67), -4))
    emit(0, "jalr x14,x14,after_jalr")
    emit(enc_i(17, 1, 0, 1), "addi x1,x1,17 # skipped")
    label("after_jalr")
    emit(enc_i(0, 0, 0, 5), "addi x5,x0,0")
    emit(enc_b(8, 5, 0, 0), "beq x5,x0,+8")
    emit(enc_i(18, 1, 0, 1), "addi x1,x1,18 # skipped")
    emit(enc_b(8, 5, 0, 1), "bne x5,x0,+8 # not taken")
    emit(enc_r(0, 3, 2, 2, 4), "slt x4,x2,x3"); check(4, 1, 19)
    emit(enc_r(0, 2, 3, 3, 4), "sltu x4,x3,x2"); check(4, 0, 20)
    emit(enc_r(0, 5, 5, 6, 6), "or x6,x5,x5")
    emit(enc_r(0, 0, 6, 7, 6), "and x6,x6,x0"); check(6, 0, 21)
    emit(enc_r(0x20, 5, 3, 0, 4), "sub x4,x3,x5"); check(4, -1, 22)
    branch(1, 1, 0, "bad")
    load_imm(5, 0xC0DE0001)
    jump(0, "finish")
    label("bad")
    load_imm(5, 0xBAD00000)
    emit(enc_r(0, 1, 5, 0, 5), "add x5,x5,x1")
    label("finish")
    emit(enc_s(8, 5, 0, 2), "sw x5,8(x0)")
    emit(enc_s(12, 1, 0, 2), "sw x1,12(x0)")
    emit(0x00000073, "ecall")
    emit(0x0000100F, "fence.i")
    emit(0x0000000F, "fence")
    emit(0x00100073, "ebreak")
    for index, target, encoder, pc_bias in fixups:
        displacement = labels[target] - (4 * index + pc_bias)
        w[index] = (encoder(displacement), w[index][1])
    return [word for word, _ in w], labels, [text for _, text in w]


def images():
    words, labels, assembly = self_check_program()
    program_bytes = b"".join(word.to_bytes(4, "little") for word in words)
    data = bytes(32)
    common = {"format": "pijl-silicon-rv32e-image", "version": 1, "immutable": True}
    program = common | {"kind": "instruction_memory", "endianness": "little", "word_bits": 32,
                        "address_unit": "byte", "base_address": 0, "words": words,
                        "bytes": list(program_bytes), "labels": labels, "assembly": assembly}
    memory = common | {"kind": "data_memory", "endianness": "little", "word_bits": 32,
                       "address_unit": "byte", "base_address": 0, "bytes": list(data),
                       "expected_at_ebreak": {"u32@8": 0xC0DE0001, "u32@12": 0}}
    hex_text = "".join(f"{word:08x}\n" for word in words)
    mem_text = "".join(f"{int.from_bytes(data[i:i+4], 'little'):08x}\n" for i in range(0, len(data), 4))
    return {"program.json": program, "memory.json": memory,
            "program_words.hex": hex_text, "memory_words.hex": mem_text}

def make_project(root):
    from pijl.engine import Engine
    from pijl.project import Project
    from pijl.storage import MacroStore
    from pijl.bundled.junk.parts import Reg
    old = os.environ.get("PIJL_DATA")
    os.environ["PIJL_DATA"] = str(root)
    try:
        project = Project.open("rv32e-candidate")
        engine = Engine(project.path)
        if "REG" not in engine.catalog.registry:
            engine.catalog.registry.add(Reg)
        store = MacroStore(project.macros_dir)
        store.save("rv32e", build(), engine.catalog, title="RV32E single-cycle candidate v3")
        return project.path
    finally:
        if old is None:
            os.environ.pop("PIJL_DATA", None)
        else:
            os.environ["PIJL_DATA"] = old


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--output", type=Path, default=HERE,
                        help="write generated files here; use a clean temp directory for new candidates")
    args = parser.parse_args()
    if args.write == args.check:
        parser.error("choose exactly one of --write/--check")
    image_docs = images()
    with tempfile.TemporaryDirectory(prefix="rv32e-candidate-") as tmp:
        project = make_project(Path(tmp))
        macro_bytes = (project / "macros/rv32e.json").read_bytes()
        doc = export_netlist(project / "macros/rv32e.json", project, "rv32e")
    outputs = {"macro.json": macro_bytes,
               "generic.json": (json.dumps(doc, indent=2, sort_keys=True) + "\n").encode()}
    for name, content in image_docs.items():
        outputs[name] = (content if name.endswith(".hex") else
                         json.dumps(content, indent=2, sort_keys=True) + "\n").encode()
    if args.check:
        if args.output != HERE:
            raise SystemExit("--check verifies files beside this source; omit --output")
        mismatches = [str(HERE / name) for name, content in outputs.items()
                      if not (HERE / name).is_file() or (HERE / name).read_bytes() != content]
        if mismatches:
            raise SystemExit("stale or missing generated files: " + ", ".join(mismatches))
    else:
        args.output.mkdir(parents=True, exist_ok=True)
        conflicts = [str(args.output / name) for name in outputs if (args.output / name).exists()]
        if conflicts:
            raise SystemExit("append-only: refusing to replace " + ", ".join(conflicts))
        for name, content in outputs.items():
            with (args.output / name).open("xb") as stream:
                stream.write(content)
    print(json.dumps({"cells": len(doc["cells"]), "nets": len(doc["nets"]),
                      "mode": "check" if args.check else "write", "output": str(args.output),
                      "status": "ok"}, sort_keys=True))


if __name__ == "__main__":
    raise SystemExit(main())
