#!/usr/bin/env python3
"""A tiny C64x simulator for testing hand-written DSP shims on the host.

It runs only the instruction subset our shims use, decoded from GNU objdump's listing
(objdump is the authority on encodings), with the timing that matters for correctness:
  - LDW results land 4 delay slots after issue: reading the register earlier gives the OLD
    value, so a missing NOP shows up as a wrong result;
  - branches take effect after 5 delay slots; a multi-cycle NOP ends when a branch lands;
  - every listed instruction is its own execute packet (the shims have no || packets;
    the loader refuses them).

"Magic" addresses stand in for firmware functions: when the PC reaches one, a Python
handler runs (it can read arguments, set A4, and it clobbers the caller-saved registers
with junk, like a real C function may), then the PC returns to B3.
"""
import random
import re
import struct
import subprocess

CALLER_SAVED = (['a%d' % i for i in range(10)] + ['b%d' % i for i in range(10)] +
                ['a%d' % i for i in range(16, 32)] + ['b%d' % i for i in range(16, 32)])
CALLEE_SAVED = ['a%d' % i for i in range(10, 16)] + ['b%d' % i for i in range(10, 15)]


class SimError(Exception):
    pass


def load_listing(objdump, elf):
    """{addr: (word, mnemonic, operands, cond)} from `objdump -d`."""
    out = subprocess.run([objdump, '-d', elf], check=True, capture_output=True, text=True).stdout
    prog = {}
    for line in out.splitlines():
        m = re.match(r'\s*([0-9a-f]+):\s+([0-9a-f]{8})\s+(.*)$', line)
        if not m:
            continue
        addr, word, text = int(m.group(1), 16), int(m.group(2), 16), m.group(3).strip()
        if text.startswith('||'):
            prog[addr] = (word, '||', text, None)   # data or a parallel packet: fails if run
            continue
        cond = None
        mc = re.match(r'\[(!?)([ab]\d+)\]\s*(.*)$', text)
        if mc:
            cond = (mc.group(1) == '!', mc.group(2))
            text = mc.group(3)
        parts = text.split(None, 2)
        mnem = parts[0]
        ops = parts[2] if len(parts) > 2 and parts[1].startswith('.') else (
            ' '.join(parts[1:]) if len(parts) > 1 else '')
        prog[addr] = (word, mnem, re.sub(r'\s*<[^>]*>', '', ops), cond)
    return prog


class Sim:
    def __init__(self, prog, mem_init=None, seed=1):
        self.prog = prog
        self.mem = dict(mem_init or {})        # byte address -> byte
        self.r = {('a%d' % i): 0 for i in range(32)}
        self.r.update({('b%d' % i): 0 for i in range(32)})
        self.magic = {}
        self.cycle = 0
        self.pending = []                       # (ready_cycle, reg, value)
        self.branch = None                      # (taken_cycle, target)
        self.rng = random.Random(seed)

    # ---- memory
    def rd32(self, a):
        if a & 3:
            raise SimError('unaligned load 0x%x' % a)
        return struct.unpack('<I', bytes(self.mem.get(a + i, 0) for i in range(4)))[0]

    def wr32(self, a, v):
        if a & 3:
            raise SimError('unaligned store 0x%x' % a)
        for i, b in enumerate(struct.pack('<I', v & 0xffffffff)):
            self.mem[a + i] = b

    def load_bytes(self, addr, data):
        for i, b in enumerate(data):
            self.mem[addr + i] = b

    def cstr(self, a):
        s = bytearray()
        while self.mem.get(a, 0):
            s.append(self.mem[a])
            a += 1
        return s.decode()

    # ---- timing
    def _tick(self, n=1):
        for _ in range(n):
            self.cycle += 1
            keep = []
            for rc, reg, val in self.pending:
                if rc <= self.cycle:
                    self.r[reg] = val
                else:
                    keep.append((rc, reg, val))
            self.pending = keep
            if self.branch and self.branch[0] <= self.cycle:
                return True
        return False

    def _set_branch(self, target):
        if self.branch:
            raise SimError('branch issued while another is pending')
        self.branch = (self.cycle + 6, target)  # 5 delay slots, then the target

    # ---- operands
    @staticmethod
    def _cst16(word):
        c = (word >> 7) & 0xffff
        return c

    def _mem_operand(self, op, size_bytes=4):
        """'*+b15(4)', '*b15--(48)', '*++b15(48)', '*a5', '*+a5(0)' -> (addr, writeback)"""
        m = re.match(r'\*(\+\+|--|\+|-)?([ab]\d+)(\+\+|--)?(?:\((-?\d+)\))?$', op.strip())
        if not m:
            raise SimError('memory operand %r' % op)
        pre, base, post, off = m.group(1), m.group(2), m.group(3), int(m.group(4) or 0)
        b = self.r[base]
        if pre == '+':
            return b + off, None
        if pre == '-':
            return b - off, None
        if pre == '++':
            return b + off, (base, b + off)
        if pre == '--':
            return b - off, (base, b - off)
        if post == '++':
            return b, (base, b + off)
        if post == '--':
            return b, (base, b - off)
        return b, None

    def _val(self, tok):
        tok = tok.strip()
        if re.match(r'^[ab]\d+$', tok):
            return self.r[tok]
        return int(tok, 0)

    # ---- run
    def call(self, entry, ret_magic, max_cycles=100000):
        """Run from `entry` until the PC reaches `ret_magic` (the B3 we planted)."""
        pc = entry
        start = self.cycle
        while True:
            if self.cycle - start > max_cycles:
                raise SimError('runaway at 0x%x' % pc)
            if self.branch and self.branch[0] <= self.cycle:
                pc, self.branch = self.branch[1], None
            if pc == ret_magic:
                if self.pending:
                    self._tick(5)
                return
            if pc in self.magic:
                if self.branch:
                    raise SimError('call into 0x%x with a branch pending' % pc)
                self.magic[pc](self)
                for reg in CALLER_SAVED:
                    if reg != 'a4' and reg != 'b3':
                        self.r[reg] = self.rng.getrandbits(32)
                pc = self.r['b3']
                continue
            if pc not in self.prog:
                raise SimError('PC 0x%x is not in the program' % pc)
            word, mn, ops, cond = self.prog[pc]
            if mn == '||':
                raise SimError('parallel execute packet (or data) executed at 0x%x' % pc)
            run = True
            if cond:
                v = self.r[cond[1]]
                run = (v == 0) if cond[0] else (v != 0)
            nxt = pc + 4
            o = [x.strip() for x in ops.split(',')] if ops else []
            cycles = 1
            if mn == 'nop':
                cycles = int(o[0]) if o else 1
                if self._tick(cycles):
                    pass
                pc = nxt
                continue
            if run:
                if mn == 'mvk':
                    # objdump prints the (sign-extended) constant correctly for every
                    # unit; the .L/.D forms (e.g. `zero`) do not keep it in bits 7-22
                    self.r[o[1]] = int(o[0], 0) & 0xffffffff
                elif mn == 'mvkh':
                    # .S only; objdump shows the high half rounded, so take the bits
                    if (word >> 2) & 0x1f != 0b11010:
                        raise SimError('mvkh encoding at 0x%x' % pc)
                    self.r[o[1]] = (self.r[o[1]] & 0xffff) | (self._cst16(word) << 16)
                elif mn == 'ldw':
                    a, wb = self._mem_operand(o[0])
                    self.pending.append((self.cycle + 5, o[1], self.rd32(a)))
                    if wb:
                        self.r[wb[0]] = wb[1] & 0xffffffff
                elif mn == 'stw':
                    a, wb = self._mem_operand(o[1])
                    self.wr32(a, self.r[o[0]])
                    if wb:
                        self.r[wb[0]] = wb[1] & 0xffffffff
                elif mn == 'b':
                    tgt = self.r[o[0]] if re.match(r'^[ab]\d+$', o[0]) else int(o[0], 16)
                    self._set_branch(tgt)
                elif mn == 'addkpc':
                    tgt = int(o[0].split()[0], 16)
                    self.r[o[1]] = tgt
                    cycles = 1 + int(o[2])
                elif mn == 'add':
                    self.r[o[2]] = (self._val(o[0]) + self._val(o[1])) & 0xffffffff
                elif mn == 'sub':
                    self.r[o[2]] = (self._val(o[0]) - self._val(o[1])) & 0xffffffff
                elif mn == 'or':
                    self.r[o[2]] = (self._val(o[0]) | self._val(o[1])) & 0xffffffff
                elif mn == 'cmpgtu':
                    self.r[o[2]] = 1 if self._val(o[0]) > self._val(o[1]) else 0
                elif mn == 'extu':
                    v, csta, cstb = self._val(o[0]), int(o[1]), int(o[2])
                    self.r[o[3]] = ((v << csta) & 0xffffffff) >> cstb
                else:
                    raise SimError('instruction %r at 0x%x not supported' % (mn, pc))
            elif mn == 'addkpc':
                cycles = 1 + int(o[2])
            self._tick(cycles)
            pc = nxt
