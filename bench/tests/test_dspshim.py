#!/usr/bin/env python3
"""Run tools/dsp/shim/passthru.S in the C64x simulator (bench/tools/c6x_sim.py) against
fake firmware functions. No BMW image is needed: the shim is assembled with made-up
addresses for the originals, CLK_gethtime and the log function.

Checks:
  - every forwarding wrapper reaches its original with all argument registers, B3 and
    B15 unchanged, and counts the call;
  - the process wrapper passes the 5 arguments through, returns the original's result,
    restores B3 and B15, keeps the callee-saved registers, survives the callees
    clobbering every caller-saved register, and times the call with CLK_gethtime;
  - every 256th call it logs once, with level, the format text, n, the window's sum and
    max; then the window restarts.

usage: test_dspshim.py BINUTILS_BIN_DIR
"""
import os
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / 'bench' / 'tools'))
from c6x_sim import Sim, load_listing, CALLEE_SAVED  # noqa: E402

AT = 0x81ebfb00
ORIG = {i: 0x90000000 + 0x100 * i for i in range(1, 13)}
HTIME, LOGF, RET = 0x90010000, 0x90020000, 0x9fff0000
STACK_TOP = 0x88000000
ARGS = ['a4', 'b4', 'a6', 'b6', 'a8', 'b8', 'a10', 'b10', 'a12', 'b12']

fails = []


def check(cond, what):
    print('  %s  %s' % ('ok  ' if cond else 'FAIL', what))
    if not cond:
        fails.append(what)


def build(bindir, work):
    tool = lambda n: str(Path(bindir) / ('tic6x-elf-' + n))  # noqa: E731
    obj, elf, raw = work / 's.o', work / 's.elf', work / 's.bin'
    defs = ['--defsym=ORIG%d=0x%x' % (i, a) for i, a in ORIG.items()]
    defs += ['--defsym=HTIME=0x%x' % HTIME, '--defsym=LOGF=0x%x' % LOGF, '--defsym=LOGLVL=1']
    subprocess.run([tool('as'), '-march=c64x', '-mlittle-endian', '-o', str(obj),
                    os.environ.get('SHIM_SRC', str(REPO / 'tools/dsp/shim/passthru.S'))] + defs, check=True)
    subprocess.run([tool('ld'), '-EL', '-Ttext=0x%x' % AT, '-e', 'w_proc', '-o', str(elf), str(obj)],
                   check=True)
    subprocess.run([tool('objcopy'), '-O', 'binary', '-j', '.text', str(elf), str(raw)], check=True)
    syms = {}
    for line in subprocess.run([tool('nm'), str(elf)], check=True, capture_output=True,
                               text=True).stdout.splitlines():
        f = line.split()
        if len(f) == 3:
            syms[f[2]] = int(f[0], 16)
    return load_listing(tool('objdump'), str(elf)), raw.read_bytes(), syms


def fresh(prog, blob):
    sim = Sim(prog)
    sim.load_bytes(AT, blob)
    return sim


def setup_regs(sim, seed):
    for i, reg in enumerate(sorted(sim.r)):
        sim.r[reg] = (seed * 0x01010101 + i * 0x11111) & 0xffffffff
    sim.r['b3'] = RET
    sim.r['b15'] = STACK_TOP


def main():
    bindir = sys.argv[1]
    with tempfile.TemporaryDirectory() as tmp:
        prog, blob, syms = build(bindir, Path(tmp))
    counts = syms['counts']

    # ---- forwarding wrappers
    for i in [1, 2, 3, 4, 5, 6, 7, 8, 10, 11, 12]:
        sim = fresh(prog, blob)
        setup_regs(sim, i)
        before = {r: sim.r[r] for r in ARGS + ['b3', 'b15'] + CALLEE_SAVED}
        seen = {}

        def orig(s, seen=seen):
            seen.update({r: s.r[r] for r in before})
        sim.magic[ORIG[i]] = orig
        sim.call(syms['pass_%d' % i], RET)
        check(seen == before, 'slot %d: original reached with arguments, B3, B15, callee-saved intact' % i)
        check(sim.rd32(counts + 4 * i) == 1, 'slot %d: call counted' % i)

    # ---- process wrapper: every 3rd call is a picture fetch (inBufs = B4 = NULL)
    sim = fresh(prog, blob)
    clock = [1000]
    deltas = {'dec': [], 'get': []}
    logs, orig_calls, errors = [], [], []
    expect_args = {}

    def htime(s):
        s.r['a4'] = clock[0] & 0xffffffff

    def proc(s):
        k = len(orig_calls)
        got = {r: s.r[r] for r in expect_args}
        if got != expect_args:
            errors.append('call %d args %s != %s' % (k, got, expect_args))
        orig_calls.append(k)
        d = 700 + (k * 37) % 500                  # this call "takes" d ticks
        deltas['get' if s.r['b4'] == 0 else 'dec'].append(d)
        clock[0] += d
        s.r['a4'] = 0xC0DE0000 + k

    def logf(s):
        sp = s.r['b15']
        logs.append((s.r['a4'], s.cstr(s.rd32(sp + 4)), s.rd32(sp + 8), s.rd32(sp + 12),
                     s.rd32(sp + 16), len(deltas['dec']), len(deltas['get']), s.rd32(sp + 20), clock[0]))

    sim.magic.update({ORIG[9]: proc, HTIME: htime, LOGF: logf})
    keep_ok, ret_ok, frame_ok = True, True, True
    for k in range(900):
        setup_regs(sim, 1000 + k)
        for j, r in enumerate(['a4', 'b4', 'a6', 'b6', 'a8']):
            sim.r[r] = ((k + 1) * 0x101 + j) & 0xffffffff
        if k % 3 == 2:
            sim.r['b4'] = 0
        expect_args.clear()
        expect_args.update({r: sim.r[r] for r in ['a4', 'b4', 'a6', 'b6', 'a8']})
        saved = {r: sim.r[r] for r in CALLEE_SAVED}
        sim.call(syms['w_proc'], RET)
        ret_ok &= sim.r['a4'] == 0xC0DE0000 + k
        frame_ok &= sim.r['b15'] == STACK_TOP and sim.r['b3'] == RET
        keep_ok &= all(sim.r[r] == saved[r] for r in CALLEE_SAVED)
    check(not errors, 'process: the 5 arguments reach the original unchanged (%s)' % (errors[:1] or 'all 900'))
    check(ret_ok, "process: returns the original's result")
    check(frame_ok, 'process: B3 and B15 restored')
    check(keep_ok, 'process: callee-saved registers A10-A15, B10-B14 kept')
    kinds = [(txt.split()[1], n) for _, txt, n, *_ in logs]
    check(kinds == [('dec', 256), ('dec', 512), ('get', 256)],   # 512th dec = call 767, 256th get = call 768
          'logs: dec 256, dec 512, get 256, in call order (%s)' % kinds)
    for lvl, text, n, total, mx, ndec, nget, t, now in logs:
        kind = text.split()[1]
        win = deltas[kind][n - 256:n]
        check(lvl == 1 and text.startswith('AAPSHIM %s n=%%d' % kind), '%s %d: level 1 and format text' % (kind, n))
        check((ndec if kind == 'dec' else nget) == n, '%s %d: logged on that call' % (kind, n))
        check(total == sum(win), '%s %d: window sum %d == %d ticks' % (kind, n, total, sum(win)))
        check(mx == max(win), '%s %d: window max %d == %d ticks' % (kind, n, mx, max(win)))
        check(t == now & 0xffffffff, '%s %d: logged clock t=%d is the time of that call' % (kind, n, t))
    for kind in ('dec', 'get'):
        n, s_, m = struct.unpack('<3I', bytes(sim.mem.get(syms['stats_' + kind] + i, 0) for i in range(12)))
        d = deltas[kind]
        tail = d[len(d) // 256 * 256:]
        check(n == len(d) and s_ == sum(tail) and m == (max(tail) if tail else 0),
              'stats_%s after 900 calls (n=%d)' % (kind, n))
    print('dspshim: %s' % ('PASS' if not fails else '%d FAILED' % len(fails)))
    return 1 if fails else 0


if __name__ == '__main__':
    sys.exit(main())
