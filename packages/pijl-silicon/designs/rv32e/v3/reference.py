#!/usr/bin/env python3
"""Independent RV32E interpreter, written from the unprivileged ISA encoding.

No pijl or candidate-netlist code is imported.  The architectural machine has
16 32-bit registers (x0 reads zero), separate byte-addressed instruction and
data memories, and executes one instruction per step.  Unsupported encodings,
register numbers 16..31, misaligned transfers/fetches, and EBREAK halt without
architectural writes.  ECALL and FENCE/FENCE.I are the candidate's documented
no-op instructions.  There are no CSRs, privilege modes, compressed opcodes,
or MMIO side effects in this candidate.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import json
from pathlib import Path

MASK = 0xFFFFFFFF


def signed(value: int, bits: int = 32) -> int:
    value &= (1 << bits) - 1
    return value - (1 << bits) if value & (1 << (bits - 1)) else value


def field32(word: int, lo: int, width: int) -> int:
    return (word >> lo) & ((1 << width) - 1)


@dataclass(frozen=True)
class Event:
    pc: int
    instruction: int
    next_pc: int
    rd: int = 0
    rd_data: int = 0
    mem_address: int | None = None
    mem_data: int | None = None
    mem_size: int = 0
    halted: bool = False
    reason: str | None = None

    def as_dict(self) -> dict:
        return {
            "pc": self.pc, "instruction": self.instruction,
            "next_pc": self.next_pc, "rd": self.rd, "rd_data": self.rd_data,
            "mem_address": self.mem_address, "mem_data": self.mem_data,
            "mem_size": self.mem_size, "halted": self.halted, "reason": self.reason,
        }


@dataclass
class Machine:
    program: bytes
    data: bytes = b""
    pc: int = 0
    regs: list[int] = field(default_factory=lambda: [0] * 16)
    memory: bytearray = field(default_factory=bytearray)
    halted: bool = False
    reason: str | None = None
    retired: int = 0

    def __post_init__(self) -> None:
        if len(self.program) % 4:
            raise ValueError("program length must be a multiple of four")
        self.memory = bytearray(self.data)
        if not self.memory:
            self.memory = bytearray(256)

    def _ensure(self, address: int, size: int) -> None:
        if address < 0 or address + size > 0x100000000:
            raise ValueError("data address wraps 32-bit space")
        if address + size > len(self.memory):
            self.memory.extend(bytes(address + size - len(self.memory)))

    def load(self, address: int, size: int) -> int:
        self._ensure(address, size)
        return int.from_bytes(self.memory[address:address + size], "little")

    def store(self, address: int, value: int, size: int) -> None:
        self._ensure(address, size)
        self.memory[address:address + size] = (value & ((1 << (8 * size)) - 1)).to_bytes(size, "little")

    def fetch(self, pc: int) -> int:
        if pc & 3 or pc < 0 or pc + 4 > len(self.program):
            raise ValueError("instruction fetch outside aligned program")
        return int.from_bytes(self.program[pc:pc + 4], "little")

    def step(self) -> Event:
        if self.halted:
            return Event(self.pc, 0, self.pc, halted=True, reason=self.reason)
        pc, ins = self.pc, self.fetch(self.pc)
        next_pc = (pc + 4) & MASK
        rd, rs1, rs2 = field32(ins, 7, 5), field32(ins, 15, 5), field32(ins, 20, 5)
        f3, f7 = field32(ins, 12, 3), field32(ins, 25, 7)
        opcode, upper = ins & 0x7F, ins >> 7
        a = self.regs[rs1] if rs1 < 16 else 0
        b = self.regs[rs2] if rs2 < 16 else 0
        result = 0
        write = False
        address = mem_data = None
        mem_size = 0
        reason = None
        i_imm = signed(ins >> 20, 12)
        s_imm = signed((field32(ins, 25, 7) << 5) | field32(ins, 7, 5), 12)
        b_imm = signed(
            (field32(ins, 31, 1) << 12) | (field32(ins, 7, 1) << 11)
            | (field32(ins, 25, 6) << 5) | (field32(ins, 8, 4) << 1), 13)
        u_imm = ins & 0xFFFFF000
        j_imm = signed(
            (field32(ins, 31, 1) << 20) | (field32(ins, 12, 8) << 12)
            | (field32(ins, 20, 1) << 11) | (field32(ins, 21, 10) << 1), 21)
        if ins & 3 != 3:
            reason = "not_base_32bit"
        elif ((opcode in (0x67, 0x37, 0x17, 0x6F, 0x03, 0x13, 0x33) and rd >= 16)
              or (opcode in (0x67, 0x63, 0x03, 0x23, 0x13, 0x33) and rs1 >= 16)
              or (opcode in (0x63, 0x23, 0x33) and rs2 >= 16)):
            reason = "rv32e_register_16_to_31"
        elif opcode == 0x37:  # LUI
            result, write = u_imm, True
        elif opcode == 0x17:  # AUIPC
            result, write = (pc + u_imm) & MASK, True
        elif opcode == 0x6F:  # JAL
            result, write, next_pc = (pc + 4) & MASK, True, (pc + j_imm) & MASK
        elif opcode == 0x67 and f3 == 0:  # JALR
            result, write = (pc + 4) & MASK, True
            next_pc = ((a + i_imm) & MASK) & ~1
        elif opcode == 0x63:  # conditional branches
            taken = {
                0: a == b, 1: a != b,
                4: signed(a) < signed(b), 5: signed(a) >= signed(b),
                6: a < b, 7: a >= b,
            }.get(f3)
            if taken is None:
                reason = "illegal_branch_funct3"
            elif taken:
                next_pc = (pc + b_imm) & MASK
        elif opcode == 0x03:  # loads
            address = (a + i_imm) & MASK
            sizes = {0: 1, 1: 2, 2: 4, 4: 1, 5: 2}
            mem_size = sizes.get(f3, 0)
            if not mem_size:
                reason = "illegal_load_funct3"
            elif address & (mem_size - 1):
                reason = "misaligned_load"
            else:
                raw = self.load(address, mem_size)
                result = raw if f3 in (4, 5) else signed(raw, mem_size * 8) & MASK
                write = True
        elif opcode == 0x23:  # stores
            address = (a + s_imm) & MASK
            mem_size = {0: 1, 1: 2, 2: 4}.get(f3, 0)
            if not mem_size:
                reason = "illegal_store_funct3"
            elif address & (mem_size - 1):
                reason = "misaligned_store"
            else:
                mem_data = b & ((1 << (8 * mem_size)) - 1)
        elif opcode == 0x13:  # immediate ALU
            shamt = field32(ins, 20, 5)
            if f3 == 0:
                result, write = (a + i_imm) & MASK, True
            elif f3 == 2:
                result, write = int(signed(a) < i_imm), True
            elif f3 == 3:
                result, write = int(a < (i_imm & MASK)), True
            elif f3 == 4:
                result, write = a ^ (i_imm & MASK), True
            elif f3 == 6:
                result, write = a | (i_imm & MASK), True
            elif f3 == 7:
                result, write = a & (i_imm & MASK), True
            elif f3 == 1 and f7 == 0:
                result, write = (a << shamt) & MASK, True
            elif f3 == 5 and f7 == 0:
                result, write = a >> shamt, True
            elif f3 == 5 and f7 == 0x20:
                result, write = (signed(a) >> shamt) & MASK, True
            else:
                reason = "illegal_op_imm"
        elif opcode == 0x33:  # register ALU
            operations = {
                (0, 0): (a + b) & MASK, (0, 0x20): (a - b) & MASK,
                (1, 0): (a << (b & 31)) & MASK,
                (2, 0): int(signed(a) < signed(b)), (3, 0): int(a < b),
                (4, 0): a ^ b, (5, 0): a >> (b & 31),
                (5, 0x20): (signed(a) >> (b & 31)) & MASK,
                (6, 0): a | b, (7, 0): a & b,
            }
            if (f3, f7) not in operations:
                reason = "illegal_op"
            else:
                result, write = operations[f3, f7], True
        elif opcode == 0x0F and ((f3 == 0 and rd == 0 and rs1 == 0) or (f3 == 1 and ins == 0x0000100F)):
            pass  # FENCE / FENCE.I ordering is immaterial to this single-issue machine.
        elif opcode == 0x73 and f3 == 0 and rs1 == 0 and rd == 0 and field32(ins, 20, 12) == 0:
            pass  # ECALL is deliberately a no-op in this candidate.
        elif opcode == 0x73 and f3 == 0 and rs1 == 0 and rd == 0 and field32(ins, 20, 12) == 1:
            reason = "ebreak"
        else:
            reason = "illegal_encoding"
        if next_pc & 3:
            reason = "misaligned_instruction_target"
        if reason is not None:
            self.pc, self.halted, self.reason = pc, True, reason
            return Event(pc, ins, pc, halted=True, reason=reason)
        if write and rd:
            self.regs[rd] = result & MASK
        if mem_data is not None:
            self.store(address, mem_data, mem_size)
        self.regs[0] = 0
        self.pc, self.retired = next_pc, self.retired + 1
        return Event(pc, ins, next_pc, rd if write else 0, result & MASK if write else 0,
                     address if mem_data is not None else None, mem_data, mem_size)


def run(program: bytes, data: bytes = b"", limit: int = 10000) -> tuple[Machine, list[Event]]:
    machine = Machine(program, data)
    events = []
    for _ in range(limit):
        event = machine.step()
        events.append(event)
        if event.halted:
            return machine, events
    raise RuntimeError(f"program did not halt in {limit} instructions")


def load_image(path: Path) -> bytes:
    """Load either an instruction word image or a data byte image."""
    doc = json.loads(path.read_text())
    if isinstance(doc, dict) and "bytes" in doc:
        raw = bytes(doc["bytes"])
        if "words" in doc:
            from_words = b"".join((word & MASK).to_bytes(4, "little") for word in doc["words"])
            if raw != from_words:
                raise ValueError(f"inconsistent words/bytes in {path}")
        return raw
    words = doc["words"] if isinstance(doc, dict) else doc
    return b"".join((word & MASK).to_bytes(4, "little") for word in words)


def main() -> int:
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("program", type=Path)
    parser.add_argument("--data", type=Path)
    parser.add_argument("--limit", type=int, default=10000)
    parser.add_argument("--trace", type=Path)
    args = parser.parse_args()
    machine, events = run(load_image(args.program), load_image(args.data) if args.data else b"", args.limit)
    report = {"retired": machine.retired, "halted": machine.halted, "reason": machine.reason,
              "pc": machine.pc, "registers": machine.regs, "events": [event.as_dict() for event in events]}
    text = json.dumps(report, indent=2, sort_keys=True) + "\n"
    if args.trace:
        args.trace.write_text(text)
    else:
        print(text, end="")
    return 0 if machine.reason == "ebreak" else 1


if __name__ == "__main__":
    raise SystemExit(main())
