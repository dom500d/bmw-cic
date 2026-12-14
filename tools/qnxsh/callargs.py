#!/usr/bin/env python3
"""List the constant arguments passed to imported functions in an SH (QNX) binary.

  callargs.py BINARY [FUNC ...]            constants per call site
  callargs.py --compare OURS THEIRS        per function: constant arguments only in one side

For every `jsr @rN` whose rN was loaded with a PLT address (<func@plt>), the instructions
before the call (and its delay slot) are scanned for the last constant written to the
argument registers r4-r7: `mov #imm,rK` or a literal-pool load (`mov.l/mov.w @(..,pc),rK`,
objdump prints the value). Arguments computed at run time show as '?'.

Used to check tools/qnxsh/include/ against QNX-built binaries of the same source: the
compiler differs (register allocation, scheduling), but the constant values QNX's
headers produced (flags, clock ids, signal numbers, struct sizes for memset...) do not.
Heuristic: it does not follow branches, so a constant set on another path may be missed.
"""
import collections
import os
import re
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


def plt_names(binary):
    """PLT entry address -> imported function, from the dynamic symbol table (an
    executable gives each UND function the address of its PLT entry)."""
    rd = OBJDUMP.replace('objdump', 'readelf')
    out = subprocess.run([rd, '--dyn-syms', '-W', binary], capture_output=True, text=True,
                         check=True).stdout
    names = {}
    for line in out.splitlines():
        f = line.split()
        if len(f) >= 8 and f[6] == 'UND' and f[3] == 'FUNC' and int(f[1], 16):
            names[int(f[1], 16)] = f[7].split('@')[0]
    return names


def calls(binary):
    ins = parse(binary)
    plt = plt_names(binary)
    res = []
    for i, (addr, mn, ops, _, _) in enumerate(ins):
        if mn != 'jsr':
            continue
        reg = ops.lstrip('@')
        func = None
        for j in range(i - 1, max(-1, i - 400), -1):      # back to the function start
            _, mn2, ops2, val2, sym2 = ins[j]
            if mn2 == 'rts':
                break
            if ops2.endswith(',' + reg):
                # the dynamic symbol table, not objdump's synthetic <x@plt> labels: those
                # are wrong for QNX-linked binaries (seen: memset labelled sleep@plt)
                if val2 and re.match(r'^[0-9a-f]+$', val2):
                    func = plt.get(int(val2, 16))
                break
        if not func:
            continue
        args = {}
        window = list(range(max(0, i - 16), i)) + [i + 1]     # before the call + delay slot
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


def compare(ours, theirs):
    """Lines for functions whose constant arguments differ. Only functions called in both
    binaries are compared (each build may call some functions the other does not)."""
    a, b = _consts(ours), _consts(theirs)
    out = []
    for f in sorted(set(a) & set(b)):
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
