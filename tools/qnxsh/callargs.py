#!/usr/bin/env python3
"""List the constant arguments passed to imported functions in an SH (QNX) binary.

  callargs.py BINARY [FUNC ...]            constants per call site
  callargs.py --compare OURS THEIRS        per function: constant arguments only in one side

Call sites: in an executable, every `jsr @rN` whose rN was loaded with a PLT address; in a
shared object (PIC), every `bsrf rN` whose rN was loaded with a PC-relative offset to a PLT
entry (target = address of the bsrf + 4 + rN). The PLT entries are mapped to names through
the GOT slot each one jumps through and the JMP_SLOT relocation of that slot. Also, in a
shared object, `jsr/jmp @rN` with rN = @(r0,r12) loaded from a GOT slot that an
R_SH_GLOB_DAT relocation names (QNX's GCC 3.3 called, and tail-called, some functions so).
The (up to 16) instructions on the straight path before the call, plus its delay slot, are
scanned for the last constant written to the argument registers r4-r7: `mov #imm,rK` or a
literal-pool load (`mov.l/mov.w @(..,pc),rK`, objdump prints the value). The path stops at
an earlier call, at a return/unconditional jump (unless a conditional branch before it
targets the call's block) and at literal-pool data. Arguments computed at run time show as
'?'.

Used to check tools/qnxsh/include/ against QNX-built binaries of the same source: the
compiler differs (register allocation, scheduling), but the constant values QNX's
headers produced (flags, clock ids, signal numbers, struct sizes for memset...) do not.
Heuristic: it does not follow branches back to their source, so a constant set on another
path (in a branch's delay slot, in the prologue more than 16 instructions earlier) is missed.
"""
import collections
import os
import re
import struct
import subprocess
import sys
from pathlib import Path

OBJDUMP = str(Path(os.environ.get('QNXSH_TOOLS', Path.home() / 'tools' / 'shnto' / 'bin'))
              / 'sh-unknown-nto-qnx6.3.0-objdump')
LINE = re.compile(r'^\s*([0-9a-f]+):\s+(?:[0-9a-f]{2} ){2}\s*\t(\S+)\s*([^!]*)(?:!\s*(\S+)(?:\s*<([^>]+)>)?)?')


def parse(binary):
    out = subprocess.run([OBJDUMP, '-d', '-j', '.text', binary], capture_output=True, text=True,
                         check=True).stdout
    ins = []
    for line in out.splitlines():
        m = LINE.match(line)
        if m:
            addr, mn, ops, val, sym = m.groups()
            ins.append((int(addr, 16), mn, ops.strip(), val, sym))
    return ins


def _elf(binary):
    """Minimal ELF32 little-endian reader: {section name: (addr, offset, size, link, entsize)}."""
    data = Path(binary).read_bytes()
    e_type = struct.unpack_from('<H', data, 16)[0]
    shoff, = struct.unpack_from('<I', data, 32)
    shentsize, shnum, shstrndx = struct.unpack_from('<HHH', data, 46)
    hdrs = [struct.unpack_from('<IIIIIIIIII', data, shoff + k * shentsize) for k in range(shnum)]
    strtab = hdrs[shstrndx]
    def name(off):
        b = data[strtab[4] + off:]
        return b[:b.index(0)].decode()
    secs = {name(h[0]): (h[3], h[4], h[5], h[6], h[9]) for h in hdrs}
    return data, e_type, secs, hdrs


def _pic_plt(binary):
    """Shared object: PLT entry address -> name. Each entry starts `mov.l LIT,r0;
    mov.l @(r0,r12),r0` (QNX's 12-byte entries and GNU ld's both do), r12 = the GOT
    (DT_PLTGOT), so the entry uses GOT slot DT_PLTGOT + LIT; .rela.plt names that slot."""
    data, _, secs, hdrs = _elf(binary)
    if '.plt' not in secs or '.rela.plt' not in secs or '.dynamic' not in secs:
        return {}
    a, off, size, _, _ = secs['.dynamic']
    pltgot = None
    for k in range(0, size, 8):
        tag, val = struct.unpack_from('<II', data, off + k)
        if tag == 3:
            pltgot = val
    _, roff, rsize, link, _ = secs['.rela.plt']
    dsym = hdrs[link]                                  # .dynsym
    dstr = hdrs[dsym[6]]                               # .dynstr
    def symname(idx):
        st_name = struct.unpack_from('<I', data, dsym[4] + idx * 16)[0]
        b = data[dstr[4] + st_name:]
        return b[:b.index(0)].decode()
    slot = {}
    for k in range(0, rsize, 12):
        r_off, r_info, _ = struct.unpack_from('<IIi', data, roff + k)
        slot[r_off] = symname(r_info >> 8)
    paddr, poff, psize, _, _ = secs['.plt']
    names = {}
    for k in range(0, psize - 2, 2):
        h0, h1 = struct.unpack_from('<HH', data, poff + k)
        if (h0 & 0xff00) == 0xd000 and h1 == 0x00ce:     # mov.l @(disp,pc),r0 ; mov.l @(r0,r12),r0
            pc = paddr + k
            lit = ((pc & ~3) + 4 + (h0 & 0xff) * 4) - paddr + poff
            got_off = struct.unpack_from('<I', data, lit)[0]
            n = slot.get((pltgot + got_off) & 0xffffffff) if pltgot is not None else None
            if n:
                names[pc] = n
    return names


def got_names(binary):
    """Shared object: GOT offset (from r12 = DT_PLTGOT) -> name, from the R_SH_GLOB_DAT
    relocations. QNX's GCC 3.3 also called (and tail-called, `jmp`) functions through the
    GOT: `mov.l LIT,r0; mov.l @(r0,r12),rN; jsr/jmp @rN`."""
    data, e_type, secs, hdrs = _elf(binary)
    if e_type != 3 or '.dynamic' not in secs:
        return {}
    a, off, size, _, _ = secs['.dynamic']
    pltgot = None
    for k in range(0, size, 8):
        tag, val = struct.unpack_from('<II', data, off + k)
        if tag == 3:
            pltgot = val
    names = {}
    for name, (_, roff, rsize, link, _) in secs.items():
        if not name.startswith('.rela') or pltgot is None:
            continue
        dsym = hdrs[link]
        if link == 0 or dsym[1] != 11:                 # SHT_DYNSYM
            continue
        dstr = hdrs[dsym[6]]
        for k in range(0, rsize, 12):
            r_off, r_info, _ = struct.unpack_from('<IIi', data, roff + k)
            if r_info & 0xff == 163:                   # R_SH_GLOB_DAT
                st_name = struct.unpack_from('<I', data, dsym[4] + (r_info >> 8) * 16)[0]
                b = data[dstr[4] + st_name:]
                names[(r_off - pltgot) & 0xffffffff] = b[:b.index(0)].decode()
    return names


def plt_names(binary):
    """PLT entry address -> imported function. An executable gives each UND function the
    address of its PLT entry in the dynamic symbol table; a shared object does not (value 0),
    there the PLT itself is decoded (_pic_plt)."""
    if _elf(binary)[1] == 3:                           # ET_DYN
        return _pic_plt(binary)
    rd = OBJDUMP.replace('objdump', 'readelf')
    out = subprocess.run([rd, '--dyn-syms', '-W', binary], capture_output=True, text=True,
                         check=True).stdout
    names = {}
    for line in out.splitlines():
        f = line.split()
        if len(f) >= 8 and f[6] == 'UND' and f[3] == 'FUNC' and int(f[1], 16):
            names[int(f[1], 16)] = f[7].split('@')[0]
    return names


UNCOND = ('rts', 'bra', 'braf', 'jmp')
CALLEE_SAVED = ('r8', 'r9', 'r10', 'r11', 'r12', 'r13', 'r14')
CALL = ('jsr', 'bsr', 'bsrf')
COND = ('bt', 'bf', 'bt.s', 'bf.s')


def _pool(ins):
    """Addresses of literal-pool data (targets of PC-relative mov.w/mov.l/mova): objdump
    decodes those words as instructions too, which must not be taken for code."""
    def targets(skip):
        data = set()
        for addr, mn, ops, _, _ in ins:
            if addr not in skip and mn in ('mov.l', 'mov.w', 'mova') and re.match(r'^[0-9a-f]+ <', ops):
                a = int(ops.split()[0], 16)
                data.update(range(a, a + (2 if mn == 'mov.w' else 4), 2))
        return data
    # pool words that happen to decode as PC-relative loads point anywhere (into code too):
    # a second pass ignores loads that are themselves pool data
    return targets(targets(set()))


def _path_to(ins, i, n=16, data=frozenset()):
    """Indices of the (up to n) instructions before ins[i] that lie on a straight path to it.
    Going back, an unconditional jump or return ends the path (what precedes it reaches i
    only through a conditional branch to an address after it: the path then resumes at that
    branch); an earlier call ends it too (it clobbers r4-r7). A delay slot belongs to its
    branch."""
    lo, on, j = max(0, i - n), [], i - 1
    while j >= lo:
        mn = ins[j][1]
        if ins[j][0] in data:                          # a literal pool: code ends here
            break
        if mn in CALL:
            if on and on[-1] == j + 1:
                on.pop()                               # its delay slot ran before that call
            break
        if mn in UNCOND:
            if on and on[-1] == j + 1:
                on.pop()
            first = ins[j + 2][0] if j + 2 < len(ins) else None
            k = j - 1
            while k >= lo:
                if ins[k][1] in COND:
                    try:
                        t = int(ins[k][2].split()[0], 16)
                    except ValueError:
                        t = None
                    if t is not None and first is not None and first <= t <= ins[i][0]:
                        break
                if ins[k][1] in UNCOND + CALL:
                    k = lo - 1
                    break
                k -= 1
            if k < lo:
                break
            if ins[k][1].endswith('.s'):
                on.append(k + 1)                       # delay slot of bt.s/bf.s: both paths
            j = k - 1
            continue
        on.append(j)
        j -= 1
    return sorted(on)


def calls(binary):
    ins = parse(binary)
    plt = plt_names(binary)
    got = got_names(binary)
    pool = _pool(ins)
    res = []

    def literal(j, reg, depth=0):
        """(index, mnemonic, value) of the last write to reg before instruction j: value is
        the constant of a literal load, else None. A `mov rX,reg` copy is followed once."""
        crossed = False
        for k in range(j - 1, max(-1, j - 400), -1):
            _, mn2, ops2, val2, _ = ins[k]
            if mn2 == 'rts':
                if reg not in CALLEE_SAVED:
                    return None
                crossed = True                         # a hoisted r8-r14 may be loaded before
            if crossed and ops2 == '@r15+,' + reg:     # an early return: skip its epilogue
                continue
            if ops2.endswith(',' + reg):
                if val2 and re.match(r'^[0-9a-f]+$', val2) and mn2 in ('mov.l', 'mov.w'):
                    return k, mn2, int(val2, 16)
                m = re.match(r'^(r\d+),' + reg + '$', ops2)
                if mn2 == 'mov' and m and not depth:
                    return literal(k, m.group(1), 1) or (k, mn2, None)
                return k, mn2, None
        return None

    for i, (addr, mn, ops, _, _) in enumerate(ins):
        if mn not in ('jsr', 'bsrf', 'jmp'):
            continue
        reg = ops.lstrip('@')
        func = None
        w = literal(i, reg)
        if w and w[1] == 'mov.l' and w[2] is not None:
            # the dynamic symbol table, not objdump's synthetic <x@plt> labels: those
            # are wrong for QNX-linked binaries (seen: memset labelled sleep@plt)
            if mn == 'jsr':
                func = plt.get(w[2])
            elif mn == 'bsrf':
                func = plt.get((addr + 4 + w[2]) & 0xffffffff)
        elif w and got and ins[w[0]][2] == '@(r0,r12),' + reg:
            r0 = literal(w[0], 'r0')                   # through the GOT (shared objects)
            if r0 and r0[2] is not None:
                func = got.get(r0[2])
        if not func:
            continue
        args = {}
        window = _path_to(ins, i, data=pool) + [i + 1]  # before the call + delay slot
        for j in window:
            if j >= len(ins):
                continue
            _, mn2, ops2, val2, _ = ins[j]
            m = re.search(r',(r[4-7])$', ops2)
            if not m:
                continue
            r = m.group(1)
            if mn2 == 'mov' and ops2.startswith('#'):
                args[r] = int(ops2.split(',')[0][1:])
            elif mn2 in ('mov.l', 'mov.w') and ops2.startswith(('@(', '0', '1', '2', '3', '4', '5', '6', '7', '8', '9')) and val2:
                v = int(val2, 16) if re.match(r'^[0-9a-fx]+$', val2) else val2
                args[r] = v
            else:
                args[r] = '?'
        res.append((addr, func, tuple(args.get('r%d' % k, '?') for k in range(4, 8))))
    return res


def fmt(v):
    return '%#x' % v if isinstance(v, int) and abs(v) > 9 else str(v)


# register arguments per function (r4..r7); calls not listed keep all four
ARITY = {'__get_errno_ptr': 0, 'getpid': 0, 'getppid': 0, 'sched_yield': 0, 'sync': 0,
         'close': 1, 'malloc': 1, 'free': 1, 'usleep': 1, 'sleep': 1, 'exit': 1, '_exit': 1,
         'unlink': 1, 'fsync': 1, 'puts': 1, 'putchar': 1, 'fclose': 1, 'fileno': 1, 'fflush': 1,
         'pthread_mutex_lock': 1, 'pthread_mutex_unlock': 1, 'pthread_cond_broadcast': 1,
         'pthread_cond_signal': 1, 'sysmgr_reboot': 0, 'pathmgr_unlink': 1, 'strlen': 1,
         'time': 1, 'strerror': 1, 'atexit': 1, 'dspipc_closechannel': 1, 'dspipc_drain': 1,
         'dspipc_destroy': 1,
         'open': 3, 'access': 2, 'signal': 2, 'clock_gettime': 2, 'fopen': 2, 'fputc': 2,
         'strcmp': 2, 'strstr': 2, 'strchr': 2, 'pathmgr_symlink': 2, 'pthread_join': 2,
         'pthread_cond_wait': 2, 'nanosleep': 2, 'ftruncate': 2, 'dspipc_create': 2,
         'dspipc_free': 2, 'dspipc_senddata': 2,
         'rand': 0, 'pthread_detach': 1, 'pthread_attr_init': 1, 'mkdir': 2, 'calloc': 2,
         'pthread_attr_setdetachstate': 2, 'pthread_attr_setstacksize': 2, 'getpid': 0,
         'vsnprintf': 4,
         'usbd_alloc_urb': 1, 'usbd_alloc': 1, 'usbd_free': 1, 'usbd_free_urb': 1,
         'usbd_close_pipe': 1, 'usbd_abort_pipe': 1, 'usbd_detach': 1, 'usbd_disconnect': 1,
         'usbd_connect': 2, 'usbd_hcd_info': 2, 'usbd_device_descriptor': 2, 'usbd_attach': 4,
         'usbd_open_pipe': 3, 'usbd_urb_status': 3, 'usbd_setup_bulk': 4, 'usbd_io': 4,
         'usbd_setup_vendor': 4, 'usbd_interface_descriptor': 4, 'usbd_parse_descriptors': 4,
         'snd_pcm_open': 4, 'snd_pcm_close': 1, 'snd_pcm_plugin_set_disable': 2,
         'snd_pcm_plugin_params': 2, 'snd_pcm_plugin_prepare': 2, 'snd_pcm_plugin_setup': 2,
         'snd_pcm_plugin_status': 2, 'snd_pcm_plugin_write': 3, 'snd_pcm_plugin_read': 3,
         'snd_pcm_plugin_playback_drain': 1, '__udivdi3_i4': 4,
         'memset': 3, 'memcpy': 3, 'memmove': 3, 'memcmp': 3, 'read': 3, 'write': 3, 'lseek': 3,
         'readlink': 3, 'shm_open': 3, 'sigaction': 3, 'pthread_cond_timedwait': 3,
         'strncmp': 3, 'dspipc_alloc': 3, 'dspipc_sendmessage': 3}


def _consts(binary):
    """{func: set of (reg, value)} for small constants (addresses differ between builds)."""
    res = collections.defaultdict(set)
    for _, f, args in calls(binary):
        for k, x in enumerate(args[:ARITY.get(f, 4)]):
            if isinstance(x, int) and abs(x) < 0x1000000:
                res[f].add(('r%d' % (k + 4), x))
    return res


def compare(ours, theirs, only=None):
    """Lines for functions whose constant arguments differ. Only functions called in both
    binaries are compared (each build may call some functions the other does not); with
    `only`, only those functions (e.g. the imports: the ones whose constants come from the
    QNX headers)."""
    a, b = _consts(ours), _consts(theirs)
    out = []
    for f in sorted(set(a) & set(b) & (set(only) if only is not None else set(a))):
        if a[f] != b[f]:
            out.append('%-24s only ours %s   only theirs %s'
                       % (f, sorted(a[f] - b[f]), sorted(b[f] - a[f])))
    return out


def main(argv):
    if len(argv) == 4 and argv[1] == '--compare':
        for line in compare(argv[2], argv[3]):
            print(line)
        return 0
    want = set(argv[2:])
    for addr, f, args in calls(argv[1]):
        if not want or f in want:
            print('%08x %-28s %s' % (addr, f, ' '.join(fmt(x) for x in args)))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
