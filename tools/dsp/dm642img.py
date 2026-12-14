#!/usr/bin/env python3
"""Look inside the CIC's DM642 DSP image (dvd_dm642.bin) on a PC.

The file is a TI boot table: entry point, then sections {size, address, data},
then a 0 size. Every 32-bit word is stored big-endian, but the DSP's memory is
little-endian, so each data word is byte-reversed to get the real memory bytes.

  dm642img.py info   IMG             sections, entry point, known-patch check
  dm642img.py elf    IMG OUT.elf     ELF32 (EM_TI_C6000) for Ghidra / objdump
  dm642img.py strings IMG [REGEX]    strings with their DSP addresses
  dm642img.py h264   IMG             which H.264 decoder tables are present
  dm642img.py refs   IMG ADDR...     code that builds these addresses (mvk/mvkh)
  dm642img.py targets IMG            addresses worth a look, for the Ghidra report
  dm642img.py caltable IMG           the codec layer's xDAIS/XDM function table (the seam
                                     where a replacement H.264 decoder would plug in)
  dm642img.py xrefs  IMG             every mvk/mvkh address constant that points into
                                     the image, as 'FROM TO' (Ghidra gets these as refs)
  dm642img.py selftest               checks this script on a synthetic image

The h264 scan looks for the constant tables a decoder cannot work without:
CABAC tables mean Main/High profile entropy decoding exists, the 8x8 transform
tables mean High profile. A table that is missing in every layout we try is
strong evidence; a table that is present only says the code exists, not that it
is reachable (Ghidra has to show who uses it).
"""
import re
import struct
import sys

ENTRY_KNOWN = 0x819de0a0
# (file offset, DSP address, original word) of the three dspload patches
KNOWN_PATCHES = [
    (0x094518, 0x81f147e4, 0x02016829),
    (0x1ddcfc, 0x819527ec, 0x02801728),
    (0x09ba68, 0x81f1bd34, 0x000c0275),
]
EM_TI_C6000 = 140


class Section:
    def __init__(self, addr, size, file_off, data):
        self.addr, self.size, self.file_off, self.data = addr, size, file_off, data

    def __repr__(self):
        return 'Section(0x%08x, %d bytes, file 0x%06x)' % (self.addr, self.size, self.file_off)


def parse(raw):
    """Return (entry, [Section]). data is in DSP (little-endian) byte order."""
    if len(raw) < 12 or len(raw) % 4:
        raise ValueError('not a word-aligned boot table (%d bytes)' % len(raw))
    entry = struct.unpack_from('>I', raw, 0)[0]
    pos, secs = 4, []
    while pos + 4 <= len(raw):
        size = struct.unpack_from('>I', raw, pos)[0]
        if size == 0:
            pos += 4
            break
        if pos + 8 > len(raw):
            raise ValueError('section header past end of file at 0x%x' % pos)
        addr = struct.unpack_from('>I', raw, pos + 4)[0]
        start = pos + 8
        padded = (size + 3) & ~3
        if start + padded > len(raw):
            raise ValueError('section at 0x%x (%d bytes to 0x%08x) runs past end of file'
                             % (pos, size, addr))
        words = struct.unpack_from('>%dI' % (padded // 4), raw, start)
        data = struct.pack('<%dI' % len(words), *words)[:size]
        secs.append(Section(addr, size, start, data))
        pos = start + padded
    else:
        raise ValueError('no terminating 0 size')
    if any(b for b in raw[pos:]):
        raise ValueError('%d non-zero bytes after the terminator' % (len(raw) - pos))
    return entry, secs


def file_to_addr(secs, off):
    for s in secs:
        if s.file_off <= off < s.file_off + s.size:
            return s.addr + off - s.file_off
    return None


def word_at(secs, addr):
    for s in secs:
        if s.addr <= addr and addr + 4 <= s.addr + s.size:
            return struct.unpack_from('<I', s.data, addr - s.addr)[0]
    return None


def check_known(raw, secs):
    """Do the dspload patch offsets land on the addresses the docs give?"""
    ok = True
    for off, addr, word in KNOWN_PATCHES:
        got_addr = file_to_addr(secs, off)
        got_word = word_at(secs, addr)
        good = got_addr == addr and got_word == word
        ok &= good
        print('  patch file 0x%06x -> %s (want 0x%08x), word %s (want 0x%08x)  %s'
              % (off, '0x%08x' % got_addr if got_addr is not None else 'none', addr,
                 '0x%08x' % got_word if got_word is not None else 'none', word,
                 'OK' if good else 'MISMATCH'))
    return ok


# ---- ELF writer -----------------------------------------------------------------

def write_elf(entry, secs, path):
    """Minimal little-endian ELF32 executable: one PT_LOAD per section, plus
    section headers so tools show the boot-table layout. Sections that look like
    code (inside the 0x81... ranges the patches sit in) are marked executable;
    Ghidra lets you change that, it only steers auto-analysis."""
    secs = sorted(secs, key=lambda s: s.addr)
    ehsize, phsize, shsize = 52, 32, 40
    nph = len(secs)
    names = b'\0.shstrtab\0' + b''.join(('.boot%02d_%08x\0' % (i, s.addr)).encode()
                                         for i, s in enumerate(secs))
    name_off, cur = [], len(b'\0.shstrtab\0')
    for i, s in enumerate(secs):
        name_off.append(cur)
        cur += len(('.boot%02d_%08x\0' % (i, s.addr)).encode())
    data_off = ehsize + phsize * nph
    offs, blob = [], bytearray()
    for s in secs:
        offs.append(data_off + len(blob))
        blob += s.data
        blob += b'\0' * (-len(blob) % 4)
    strtab_off = data_off + len(blob)
    sh_off = strtab_off + len(names)
    sh_off += -sh_off % 4
    nsh = 2 + len(secs)
    out = bytearray()
    ident = b'\x7fELF' + bytes([1, 1, 1, 0]) + b'\0' * 8
    out += ident + struct.pack('<HHIIIIIHHHHHH', 2, EM_TI_C6000, 1, entry, ehsize, sh_off,
                               0, ehsize, phsize, nph, shsize, nsh, 1)
    for s, o in zip(secs, offs):
        flags = 5 if _looks_like_code(s) else 6           # R+X or R+W
        out += struct.pack('<IIIIIIII', 1, o, s.addr, s.addr, s.size, s.size, flags, 4)
    out += blob
    out += names
    out += b'\0' * (sh_off - len(out))
    out += b'\0' * shsize                                   # null section
    out += struct.pack('<IIIIIIIIII', 1, 3, 0, 0, strtab_off, len(names), 0, 0, 1, 0)
    for s, o, n in zip(secs, offs, name_off):
        flags = 0x6 if _looks_like_code(s) else 0x3       # ALLOC+EXEC / ALLOC+WRITE
        out += struct.pack('<IIIIIIIIII', n, 1, flags, s.addr, o, s.size, 0, 0, 4, 0)
    with open(path, 'wb') as f:
        f.write(out)


def _looks_like_code(s):
    # C64x code is fetched in 32-byte packets; code sections are usually large and
    # aligned. Data with many zero words is the common non-code case.
    if s.size < 64 or s.addr % 32:
        return False
    words = struct.unpack_from('<%dI' % (s.size // 4), s.data)
    zeros = sum(1 for w in words if w == 0)
    return zeros < len(words) * 0.25


# ---- strings ----------------------------------------------------------------------

def strings(secs, minlen=5):
    pat = re.compile(rb'[\x20-\x7e\t]{%d,}' % minlen)
    for s in secs:
        for m in pat.finditer(s.data):
            yield s.addr + m.start(), m.group().decode('ascii')


# ---- address constants (mvk + mvkh pairs) ---------------------------------------------

def _mvk_fields(w):
    """C64x MVK/MVKL (h=0) and MVKH/MVKLH (h=1): creg z dst cst16 h 1010 s p.
    Returns (h, reg, cst16) or None."""
    if (w >> 2) & 0xf != 0b1010:
        return None
    reg = ('B' if (w >> 1) & 1 else 'A') + str((w >> 23) & 0x1f)
    return (w >> 6) & 1, reg, (w >> 7) & 0xffff


def address_constants(secs, window=48):
    """Yield (code_addr_of_mvkh, value, reg) for every mvk/mvkl ... mvkh/mvklh pair on
    the same register. The DSP code builds every data address this way, so this is a
    cross-reference list that does not need Ghidra."""
    for s in secs:
        n = s.size // 4
        words = struct.unpack_from('<%dI' % n, s.data)
        last_lo = {}                                   # reg -> (index, cst16)
        for i, w in enumerate(words):
            f = _mvk_fields(w)
            if f is None:
                continue
            h, reg, cst = f
            if h == 0:
                last_lo[reg] = (i, cst)
            elif reg in last_lo and i - last_lo[reg][0] <= window:
                yield s.addr + 4 * i, (cst << 16) | last_lo[reg][1], reg


def refs_to(secs, targets, slack=0):
    """{target: [code addresses]} for constants in [target, target+slack]."""
    out = {t: [] for t in targets}
    for at, val, _ in address_constants(secs):
        for t in targets:
            if t <= val <= t + slack:
                out[t].append(at)
    return out


# ---- H.264 table fingerprints -------------------------------------------------------

# CABAC (9.3.3.2.1.1, Table 9-44): rangeTabLPS[pStateIdx][qCodIRangeIdx]
RANGE_LPS_ROWS = [
    [128, 176, 208, 240], [128, 167, 197, 227], [128, 158, 187, 216], [123, 150, 178, 205],
    [116, 142, 169, 195], [111, 135, 160, 185], [105, 128, 152, 175], [100, 122, 144, 166],
]
RANGE_LPS_COL0 = [128, 128, 128, 123, 116, 111, 105, 100, 95, 90, 85, 81, 77, 73, 69, 66,
                  62, 59, 56, 53, 51, 48, 46, 43, 41, 39, 37, 35, 33, 32, 30, 29]
# Table 9-45: transIdxLPS
TRANS_IDX_LPS = [0, 0, 1, 2, 2, 4, 4, 5, 6, 7, 8, 9, 9, 11, 11, 12, 13, 13, 15, 15, 16, 16,
                 18, 18, 19, 19, 21, 21, 22, 22, 23, 24, 24, 25, 26, 26, 27, 27, 28, 29, 29]
# Table 9-12: (m, n) for ctxIdx 0..10 (mb_type SI/I), same for every cabac_init_idc
CABAC_INIT_MN = [(20, -15), (2, 54), (3, 74), (20, -15), (2, 54), (3, 74),
                 (-28, 127), (-23, 104), (-6, 53), (-1, 54), (7, 51)]
# High profile only: 8x8 transform dequant (8.5.9, v8 table) and default 8x8 lists
DEQUANT8_V = [[20, 18, 32, 19, 25, 24], [22, 19, 35, 21, 28, 26], [26, 23, 42, 24, 33, 31],
              [28, 25, 45, 26, 35, 33], [32, 28, 51, 30, 40, 38], [36, 32, 58, 34, 46, 43]]
DEFAULT_8x8_INTRA = [6, 10, 10, 13, 11, 13, 16, 16, 16, 16, 18, 18, 18, 18, 18, 23, 23, 23,
                     23, 23, 23, 25, 25, 25, 25, 25, 25, 25, 27, 27, 27, 27]
DEFAULT_8x8_INTER = [9, 13, 13, 15, 13, 15, 17, 17, 17, 17, 19, 19, 19, 19, 19, 21, 21, 21,
                     21, 21, 21, 22, 22, 22, 22, 22, 22, 22, 24, 24, 24, 24]
# the same two lists in raster order (how ffmpeg stores them), first four rows
DEFAULT_8x8_INTRA_RASTER = [6, 10, 13, 16, 18, 23, 25, 27, 10, 11, 16, 18, 23, 25, 27, 29,
                            13, 16, 18, 23, 25, 27, 29, 31, 16, 18, 23, 25, 27, 29, 31, 33]
DEFAULT_8x8_INTER_RASTER = [9, 13, 15, 17, 19, 21, 22, 24, 13, 13, 17, 19, 21, 22, 24, 25,
                            15, 17, 19, 21, 22, 24, 25, 27, 17, 19, 21, 22, 24, 25, 27, 28]
# Every profile (control): 4x4 dequant (v table) and the 4x4 zigzag
DEQUANT4_V = [[10, 13, 16], [11, 14, 18], [13, 16, 20], [14, 18, 23], [16, 20, 25], [18, 23, 29]]
ZIGZAG_4x4 = [0, 1, 4, 8, 5, 2, 3, 6, 9, 12, 13, 10, 7, 11, 14, 15]


def _flat(rows):
    return [v for r in rows for v in r]


def _transpose(rows):
    return [list(c) for c in zip(*rows)]


FINGERPRINTS = [
    # (name, what it proves, [candidate sequences])
    ('cabac rangeTabLPS', 'CABAC (Main/High)',
     [_flat(RANGE_LPS_ROWS), RANGE_LPS_COL0]),
    ('cabac transIdxLPS', 'CABAC (Main/High)', [TRANS_IDX_LPS]),
    ('cabac context init (m,n)', 'CABAC (Main/High)',
     [_flat(CABAC_INIT_MN), [m for m, _ in CABAC_INIT_MN]]),
    ('8x8 dequant (v8)', '8x8 transform (High)', [_flat(DEQUANT8_V), _flat(_transpose(DEQUANT8_V))]),
    ('default 8x8 intra list', 'scaling matrices (High)', [DEFAULT_8x8_INTRA, DEFAULT_8x8_INTRA_RASTER]),
    ('default 8x8 inter list', 'scaling matrices (High)', [DEFAULT_8x8_INTER, DEFAULT_8x8_INTER_RASTER]),
    ('4x4 dequant (v)', 'control: any H.264', [_flat(DEQUANT4_V), _flat(_transpose(DEQUANT4_V))]),
    ('4x4 zigzag', 'control: any H.264', [ZIGZAG_4x4]),
]
_FMTS = [('u8', 'B', 1), ('s8', 'b', 1), ('u16', 'H', 2), ('s16', 'h', 2), ('s32', 'i', 4)]


def _encodings(seq):
    for name, fmt, width in _FMTS:
        try:
            yield name, width, struct.pack('<%d%s' % (len(seq), fmt), *seq)
        except struct.error:
            continue


def find_tables(secs, fingerprints=FINGERPRINTS):
    """Return [(name, proves, [(addr, encoding)])] with every hit."""
    out = []
    for name, proves, seqs in fingerprints:
        hits = []
        for seq in seqs:
            for enc, width, needle in _encodings(seq):
                for s in secs:
                    start = 0
                    while True:
                        i = s.data.find(needle, start)
                        if i < 0:
                            break
                        if (s.addr + i) % width == 0:
                            hits.append((s.addr + i, enc))
                        start = i + 1
        out.append((name, proves, sorted(set(hits))))
    return out


# ---- commands -------------------------------------------------------------------------

def load(path):
    with open(path, 'rb') as f:
        raw = f.read()
    entry, secs = parse(raw)
    return raw, entry, secs


def cmd_info(path):
    raw, entry, secs = load(path)
    print('%s: %d bytes, entry 0x%08x%s, %d sections, %d bytes loaded'
          % (path, len(raw), entry, '' if entry == ENTRY_KNOWN else ' (known image: 0x%08x)'
             % ENTRY_KNOWN, len(secs), sum(s.size for s in secs)))
    for i, s in enumerate(sorted(secs, key=lambda s: s.addr)):
        print('  %2d  0x%08x-0x%08x  %8d bytes  file 0x%06x  %s'
              % (i, s.addr, s.addr + s.size, s.size, s.file_off,
                 'code?' if _looks_like_code(s) else ''))
    print('known patch sites:')
    return 0 if check_known(raw, secs) else 1


def cmd_h264(path):
    _, _, secs = load(path)
    found, tables = {}, find_tables(secs)
    # a table can be addressed from a little before its first matched element
    refs = refs_to(secs, [a for _, _, hits in tables for a, _ in hits], slack=0)
    for name, proves, hits in tables:
        where = ', '.join('0x%08x %s' % h for h in hits[:4]) + (' ...' if len(hits) > 4 else '')
        print('  %-26s %-26s %s' % (name, proves, where or 'not found'))
        for a, _ in hits[:4]:
            if refs.get(a):
                print('  %-26s   used by code at %s' % ('', ', '.join('0x%08x' % r for r in refs[a][:6])))
        found.setdefault(proves, []).append(bool(hits))
    print()
    ctrl = any(any(v) for k, v in found.items() if k.startswith('control'))
    cabac = any(found.get('CABAC (Main/High)', []))
    high = any(found.get('8x8 transform (High)', []) + found.get('scaling matrices (High)', []))
    if not ctrl:
        print('verdict: the control tables were not found either, so the tables are stored in')
        print('         a layout this scan does not know. Nothing can be concluded; use Ghidra.')
    else:
        print('verdict: CABAC tables %s, High-profile 8x8 tables %s.'
              % ('PRESENT' if cabac else 'ABSENT', 'PRESENT' if high else 'ABSENT'))
        print('         Present = the code exists somewhere; check in Ghidra that the SPS/PPS')
        print('         parser lets such streams through. Absent (with the controls found) =')
        print('         this decoder almost certainly cannot decode it.')
    return 0


def cmd_strings(path, regex=None):
    _, _, secs = load(path)
    pat = re.compile(regex, re.I) if regex else None
    for addr, s in strings(secs):
        if pat is None or pat.search(s):
            print('0x%08x  %s' % (addr, s))
    return 0


def cmd_refs(path, addrs):
    _, _, secs = load(path)
    targets = [int(a, 0) for a in addrs]
    for t, at in refs_to(secs, targets).items():
        print('0x%08x  %s' % (t, ', '.join('0x%08x' % a for a in at) or 'no mvk/mvkh reference'))
    return 0


INTERESTING = re.compile(r'sps|pps|profile|cabac|cavlc|entropy|level|slice|unsupport|not supp|'
                         r'transform|scaling|ref_?fr|num_ref|avc|h\.?264|mbs|width|height', re.I)


def cmd_targets(path):
    """Lines 'code|data ADDR LABEL' for tools/dsp/ghidra/DspReport.java."""
    _, entry, secs = load(path)
    print('code 0x%08x entry' % entry)
    for off, addr, _ in KNOWN_PATCHES:
        print('code 0x%08x dspload_patch_file_0x%06x' % (addr, off))
    tables = find_tables(secs)
    hits = list(dict.fromkeys((a, name) for name, _, h in tables for a, _ in h[:4]))
    refs = refs_to(secs, [a for a, _ in hits])
    for a, name in hits:
        label = re.sub(r'\W+', '_', name).strip('_')
        print('data 0x%08x table_%s' % (a, label))
        for r in refs[a][:6]:
            print('code 0x%08x uses_%s' % (r, label))
    strs = [(a, t) for a, t in strings(secs) if INTERESTING.search(t)]
    refs = refs_to(secs, [a for a, _ in strs])
    for a, t in strs:
        print('data 0x%08x str_%s' % (a, re.sub(r'\W+', '_', t)[:40].strip('_')))
        for r in refs[a][:3]:
            print('code 0x%08x uses_str_0x%08x' % (r, a))
    return 0


CAL_SLOTS = ['implementationId', 'algActivate', 'algAlloc', 'algControl', 'algDeactivate',
             'algFree', 'algInit', 'algMoved', 'algNumAlloc', 'process', 'control',
             'ext 0x2c', 'ext 0x30']


def find_cal_table(secs):
    """The Ittiam codec layer (CAL_Dec_C64x) exposes IALG + 4 codec functions as a 13-word
    table that the C runtime fills from a .cinit record {0x34, dest, 13 words} at boot.
    Returns (record_addr, dest_addr, [13 words]) or None."""
    cal = [a for a, t in strings(secs) if t.startswith('CAL_Dec_C64x')]
    if not cal:
        return None
    for s in secs:
        for i in range(0, s.size - 60, 4):
            if struct.unpack_from('<I', s.data, i)[0] != 0x34:
                continue
            dest = struct.unpack_from('<I', s.data, i + 4)[0]
            w = list(struct.unpack_from('<13I', s.data, i + 8))
            if w[0] == 0 and all(abs(x - cal[0]) < 0x20000 for x in w[1:]):
                return s.addr + i, dest, w
    return None


def cmd_caltable(path):
    _, _, secs = load(path)
    t = find_cal_table(secs)
    if t is None:
        print('no CAL function table found')
        return 1
    rec, dest, w = t
    print('.cinit record at 0x%08x fills 0x%08x (13 words):' % (rec, dest))
    for i, (n, v) in enumerate(zip(CAL_SLOTS, w)):
        print('  +0x%02x %-17s 0x%08x' % (4 * i, n, v))
    return 0


def cmd_xrefs(path):
    _, _, secs = load(path)
    spans = [(s.addr, s.addr + s.size) for s in secs]
    for at, val, _ in address_constants(secs):
        if any(lo <= val < hi for lo, hi in spans):
            print('0x%08x 0x%08x' % (at, val))
    return 0


def cmd_elf(path, out):
    _, entry, secs = load(path)
    write_elf(entry, secs, out)
    print('wrote %s (%d sections, entry 0x%08x)' % (out, len(secs), entry))
    return 0


# ---- self test --------------------------------------------------------------------------

def _build_table(entry, sections):
    """sections: [(addr, little-endian memory bytes)] -> boot table file bytes."""
    out = bytearray(struct.pack('>I', entry))
    for addr, mem in sections:
        mem = bytes(mem) + b'\0' * (-len(mem) % 4)
        out += struct.pack('>II', len(mem), addr)
        out += struct.pack('>%dI' % (len(mem) // 4), *struct.unpack('<%dI' % (len(mem) // 4), mem))
    out += b'\0' * 4
    return bytes(out)


def cmd_selftest():
    import os
    import tempfile
    fails = []

    def check(cond, what):
        print('  %s  %s' % ('ok  ' if cond else 'FAIL', what))
        if not cond:
            fails.append(what)

    code = bytearray(64)
    struct.pack_into('<I', code, 4, 0x02016829)             # mvk 0x2d0,a4
    # mvkl 0x0020,b5 ; mvkh 0x8200,b5  -> B5 = 0x82000020 (the rangeTabLPS below)
    struct.pack_into('<I', code, 16, (5 << 23) | (0x0020 << 7) | (0b01010 << 2) | 2)
    struct.pack_into('<I', code, 24, (5 << 23) | (0x8200 << 7) | (0b11010 << 2) | 2)
    data = bytearray(b'hello SPS: profile_idc %d\0\0\0')
    data += b'\0' * (0x20 - len(data))
    data += struct.pack('<%dB' % len(RANGE_LPS_COL0), *RANGE_LPS_COL0) + b'\0' * 4
    data += struct.pack('<%dh' % len(ZIGZAG_4x4), *ZIGZAG_4x4)
    data += b'\0' * (-len(data) % 4)
    img = _build_table(0x81000000, [(0x81000000, code), (0x82000000, data)])
    entry, secs = parse(img)
    check(entry == 0x81000000 and len(secs) == 2, 'parses entry and 2 sections')
    check(word_at(secs, 0x81000004) == 0x02016829, 'word byte order: file BE -> memory LE')
    check(file_to_addr(secs, 4 + 8 + 4) == 0x81000004, 'file offset -> DSP address')
    check(any('profile_idc' in s for _, s in strings(secs)), 'strings read in memory order')
    res = {n: h for n, _, h in find_tables(secs)}
    check(bool(res['cabac rangeTabLPS']), 'finds rangeTabLPS stored as a u8 column')
    check(bool(res['4x4 zigzag']), 'finds the zigzag stored as s16')
    check(not res['8x8 dequant (v8)'], 'no false 8x8 hit')
    zz = [0, 1, 8, 16, 9, 2, 3, 10, 17, 24, 32, 25, 18, 11, 4, 5, 12, 19, 26, 33, 40, 48, 41, 34,
          27, 20, 13, 6, 7, 14, 21, 28]
    check([DEFAULT_8x8_INTRA_RASTER[i] for i in zz[:10]] == DEFAULT_8x8_INTRA[:10] and
          [DEFAULT_8x8_INTER_RASTER[i] for i in zz[:10]] == DEFAULT_8x8_INTER[:10],
          'zigzag and raster 8x8 lists agree')
    check(res['cabac rangeTabLPS'][0][0] == 0x82000020, 'table address')
    check(refs_to(secs, [0x82000020])[0x82000020] == [0x81000018], 'mvkl/mvkh pair gives the xref')
    try:
        parse(img[:-8])
        check(False, 'rejects a truncated image')
    except ValueError:
        check(True, 'rejects a truncated image')
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, 't.elf')
        write_elf(entry, secs, p)
        e = open(p, 'rb').read()
        check(e[:4] == b'\x7fELF' and struct.unpack_from('<H', e, 18)[0] == EM_TI_C6000,
              'ELF header, machine 140')
        check(struct.unpack_from('<I', e, 24)[0] == 0x81000000, 'ELF entry point')
        ph = struct.unpack_from('<IIIIIIII', e, 52)
        check(e[ph[1] + 4:ph[1] + 8] == struct.pack('<I', 0x02016829), 'ELF segment holds memory bytes')
    print('selftest: %s' % ('PASS' if not fails else '%d FAILED' % len(fails)))
    return 1 if fails else 0


def main(argv):
    if len(argv) >= 2 and argv[1] == 'selftest':
        return cmd_selftest()
    if len(argv) == 3 and argv[1] == 'info':
        return cmd_info(argv[2])
    if len(argv) == 3 and argv[1] == 'h264':
        return cmd_h264(argv[2])
    if len(argv) in (3, 4) and argv[1] == 'strings':
        return cmd_strings(argv[2], argv[3] if len(argv) == 4 else None)
    if len(argv) == 3 and argv[1] == 'targets':
        return cmd_targets(argv[2])
    if len(argv) == 3 and argv[1] == 'caltable':
        return cmd_caltable(argv[2])
    if len(argv) == 3 and argv[1] == 'xrefs':
        return cmd_xrefs(argv[2])
    if len(argv) >= 4 and argv[1] == 'refs':
        return cmd_refs(argv[2], argv[3:])
    if len(argv) == 4 and argv[1] == 'elf':
        return cmd_elf(argv[2], argv[3])
    print(__doc__)
    return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv))
