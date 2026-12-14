#!/usr/bin/env python3
"""Build a dvd_dm642.bin with the pass-through shim (passthru.S) wired into the codec
layer's function table. PC-side reference for what dspload will do in the car.

  build_shim.py IMG OUT.bin [--payload dspshim.bin] [--loglvl N] [--at 0xADDR]

OUT.bin is the whole patched image, for looking at on the PC (it holds BMW's code: keep
it in out/, never commit or share it). --payload writes what the car needs instead: only
our section and the words to change, which dspload applies to the car's own image
(AAP_DSP_SHIM, src/dspload/dspload.c). It holds no BMW bytes.

Everything image-specific is found in IMG, so the same tool works on any CIC build:
  - the CAL function table and its .cinit record (dm642img.find_cal_table)
  - CLK_gethtime, by its first four instructions (timer 0 CNT + the tick counter)
  - the firmware log function, by voting: the code address built next to the most
    references to known log format strings
  - a spot for the shim: the top of the largest gap between boot sections that no
    mvk/mvkh constant points into (override with --at)

Writes OUT.bin, OUT.lst (disassembly of the shim at its address) and prints what it did.
Needs GNU binutils for tic6x (tic6x-elf-as/ld/objcopy/objdump), by default from
~/tools/tic6x/bin (override with TIC6X_BIN).
"""
import argparse
import collections
import os
import re
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import dm642img as d  # noqa: E402

BIN = Path(os.environ.get('TIC6X_BIN', Path.home() / 'tools' / 'tic6x' / 'bin'))
HTIME_PATTERN = bytes.fromhex('2b040002280000026bca000268c20002')
LOG_FORMATS = ['Unable to alloc mem size', 'Decoder Library Version', 'Video Decode Error=',
               'SelectDecoder(', 'AVP_EVENT_ERROR', 'Header decode error',
               'Unable to allocate DMA tcc']
PROCESS_SLOT = 9


def find_htime(secs):
    hits = []
    for s in secs:
        i = s.data.find(HTIME_PATTERN)
        while i >= 0:
            hits.append(s.addr + i)
            i = s.data.find(HTIME_PATTERN, i + 1)
    if len(hits) != 1:
        raise SystemExit('CLK_gethtime: expected 1 match, found %d' % len(hits))
    return hits[0]


def find_log(secs, consts):
    fmts = {a for a, t in d.strings(secs) if any(f in t for f in LOG_FORMATS)}
    sites = [at for at, v, _ in consts if v in fmts]
    votes = collections.Counter()
    for site in sites:
        votes.update({v for at, v, _ in consts
                      if abs(at - site) <= 128 and v & 3 == 0 and v not in fmts and v >= 0x81000000})
    (best, n), = votes.most_common(1)
    if n < max(3, len(sites) // 2):
        raise SystemExit('log function: no clear winner (%s)' % votes.most_common(3))
    return best, n, len(sites)


def find_spot(secs, consts, size):
    targets = sorted(v for _, v, _ in consts)
    ss = sorted(secs, key=lambda s: s.addr)
    best = None
    for a, b in zip(ss, ss[1:]):
        lo, hi = a.addr + a.size, b.addr
        if lo < 0x80000000 or hi - lo < 0x10000:
            continue
        if any(lo <= t < hi for t in targets):
            continue
        if best is None or hi - lo > best[1] - best[0]:
            best = (lo, hi)
    if best is None:
        raise SystemExit('no unreferenced gap of 64 KB or more')
    return (best[1] - size - 0x100) & ~0xff, best


def tool(name):
    p = BIN / ('tic6x-elf-' + name)
    if not p.exists():
        raise SystemExit('%s not found (build binutils --target=tic6x-elf, or set TIC6X_BIN)' % p)
    return str(p)


def assemble(defs, at, work):
    src = HERE / 'passthru.S'
    obj, elf, raw = work / 'shim.o', work / 'shim.elf', work / 'shim.bin'
    args = [tool('as'), '-march=c64x', '-mlittle-endian', '-o', str(obj), str(src)]
    for k, v in defs.items():
        args.append('--defsym=%s=0x%x' % (k, v))
    subprocess.run(args, check=True)
    subprocess.run([tool('ld'), '-EL', '-Ttext=0x%x' % at, '-e', 'w_proc', '-o', str(elf), str(obj)],
                   check=True)
    subprocess.run([tool('objcopy'), '-O', 'binary', '-j', '.text', str(elf), str(raw)], check=True)
    syms = {}
    out = subprocess.run([tool('nm'), str(elf)], check=True, capture_output=True, text=True).stdout
    for line in out.splitlines():
        f = line.split()
        if len(f) == 3:
            syms[f[2]] = int(f[0], 16)
    lst = subprocess.run([tool('objdump'), '-d', str(elf)], check=True, capture_output=True,
                         text=True).stdout
    return raw.read_bytes(), syms, lst


def write_payload(path, img_size, entry, words, sec_addr, sec_mem):
    """dspload's AAPSHIM1 format (all big-endian): magic, image size, entry point,
    count, count x {addr, old, new}, section address, size, data as boot-table words."""
    sec_mem = sec_mem + b'\0' * (-len(sec_mem) % 4)
    n = len(sec_mem) // 4
    out = b'AAPSHIM1' + struct.pack('>III', img_size, entry, len(words))
    out += b''.join(struct.pack('>III', a, o, v) for a, o, v in words)
    out += struct.pack('>II', sec_addr, len(sec_mem))
    out += struct.pack('>%dI' % n, *struct.unpack('<%dI' % n, sec_mem))
    Path(path).write_bytes(out)
    return len(out)


# ---- boot-table editing --------------------------------------------------------------

def terminator_offset(raw):
    pos = 4
    while True:
        size = struct.unpack_from('>I', raw, pos)[0]
        if size == 0:
            return pos
        pos += 8 + ((size + 3) & ~3)


def add_section(raw, addr, mem):
    """Insert a section (memory bytes, little-endian order) before the terminator."""
    mem = mem + b'\0' * (-len(mem) % 4)
    words = struct.unpack('<%dI' % (len(mem) // 4), mem)
    sec = struct.pack('>II', len(mem), addr) + struct.pack('>%dI' % len(words), *words)
    t = terminator_offset(raw)
    return raw[:t] + sec + raw[t:]


def patch_word(raw, secs, addr, value):
    for s in secs:
        if s.addr <= addr and addr + 4 <= s.addr + s.size:
            off = s.file_off + addr - s.addr
            return raw[:off] + struct.pack('>I', value) + raw[off + 4:]
    raise SystemExit('0x%08x is not inside a loaded section' % addr)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('img')
    ap.add_argument('out')
    ap.add_argument('--payload')
    ap.add_argument('--loglvl', type=int, default=1)
    ap.add_argument('--at', type=lambda x: int(x, 0))
    a = ap.parse_args()

    raw, entry, secs = d.load(a.img)
    consts = list(d.address_constants(secs))
    t = d.find_cal_table(secs)
    if t is None:
        raise SystemExit('no CAL function table in this image')
    rec, table, orig = t
    htime = find_htime(secs)
    logf, votes, sites = find_log(secs, consts)
    print('image        %s (%d bytes, entry 0x%08x)' % (a.img, len(raw), entry))
    print('CAL table    0x%08x, filled from .cinit record 0x%08x' % (table, rec))
    print('CLK_gethtime 0x%08x' % htime)
    print('log          0x%08x (%d of %d format-string sites)' % (logf, votes, sites))

    defs = {'ORIG%d' % i: orig[i] for i in range(1, 13)}
    defs.update(HTIME=htime, LOGF=logf, LOGLVL=a.loglvl)
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        blob, _, _ = assemble(defs, 0x81000000, work)            # size probe
        if a.at is not None:
            at, gap = a.at, None
        else:
            at, gap = find_spot(secs, consts, len(blob))
        blob, syms, lst = assemble(defs, at, work)
    if gap:
        print('shim         0x%08x, %d bytes (top of unreferenced gap 0x%08x-0x%08x)'
              % (at, len(blob), gap[0], gap[1]))
    else:
        print('shim         0x%08x, %d bytes (--at)' % (at, len(blob)))

    new = add_section(raw, at, blob)
    wrappers = {}
    for i in range(1, 13):
        w = syms['w_proc'] if i == PROCESS_SLOT else syms['pass_%d' % i]
        wrappers[i] = w
        new = patch_word(new, secs, rec + 8 + 4 * i, w)   # record = {len, dest, words}

    # verify: the image parses, the .cinit record now points at the wrappers, the shim
    # bytes are where they should be, and nothing else changed
    entry2, secs2 = d.parse(new)
    fails = []

    def check(cond, what):
        if not cond:
            fails.append(what)

    check(entry2 == entry, 'entry point unchanged')
    check(len(secs2) == len(secs) + 1, 'exactly one section added')
    words2 = [d.word_at(secs2, rec + 8 + 4 * i) for i in range(13)]
    check(d.word_at(secs2, rec) == 0x34 and d.word_at(secs2, rec + 4) == table, '.cinit record header unchanged')
    check(words2[0] == orig[0], 'slot 0 (implementationId) unchanged')
    check(all(words2[i] == wrappers[i] for i in range(1, 13)), 'slots 1-12 point at the wrappers')
    shim_sec = [s for s in secs2 if s.addr == at]
    check(len(shim_sec) == 1 and shim_sec[0].data == blob + b'\0' * (-len(blob) % 4), 'shim section content')
    old_bytes = {s.addr: s.data for s in secs}
    changed = 0
    for s in secs2:
        if s.addr == at:
            continue
        expect = bytearray(old_bytes.get(s.addr, b''))
        if s.addr <= rec < s.addr + s.size:
            for i in range(1, 13):
                struct.pack_into('<I', expect, rec + 8 + 4 * i - s.addr, wrappers[i])
        if bytes(expect) != s.data:
            changed += 1
    check(changed == 0, 'all other sections byte-identical (%d differ)' % changed)
    check(all(not (s.addr < at + len(blob) and at < s.addr + s.size) for s in secs), 'shim overlaps no section')
    if fails:
        raise SystemExit('verification FAILED (%s): output not written' % '; '.join(fails))

    if a.payload:
        # dspload patches the image after its 3 word patches, so describe the change
        # against the original words (the .cinit record is not one of those)
        words = [(rec + 8 + 4 * i, orig[i], wrappers[i]) for i in range(1, 13)]
        size = write_payload(a.payload, len(raw), entry, words, at, blob)
        print('payload      %s (%d bytes, no BMW data)' % (a.payload, size))
    Path(a.out).write_bytes(new)
    Path(a.out).with_suffix('.lst').write_text(lst)
    print('slots        ' + ' '.join('%d->0x%08x' % (i, wrappers[i]) for i in range(1, 13)))
    print('wrote        %s (%d bytes, +%d), %s; verified'
          % (a.out, len(new), len(new) - len(raw), Path(a.out).with_suffix('.lst')))
    return 0


if __name__ == '__main__':
    sys.exit(main())
