#!/usr/bin/env python3
"""Build QNX 6.3 SH4 executables for the CIC with GNU tools only (no QNX Momentics).

  tools/qnxsh/build.py [--out out/qnxsh] [--ref REF_BINARY_DIR]

Toolchain (see tools/qnxsh/README.md; defaults under ~/tools/shnto):
  compiler  sh4le-elf-gcc            GCC 16, C only, -m4 -ml (SH4 little-endian)
  binutils  sh-unknown-nto-qnx6.3.0-*  GNU binutils with the QNX Neutrino SH linker (shlelf_nto)
QNX pieces we provide ourselves:
  tools/qnxsh/include/   minimal headers, values checked against QNX-built binaries
  tools/qnxsh/libc.syms  names the link-time stub libc.so.2 exports (the car has the real one)
  tools/qnxsh/crt/crt1.S program start-up (same sequence as QNX's)
Builds now: dspload, cicaalive. Every output is checked: ELF class/machine/flags, interpreter
/usr/lib/ldqnx.so.2, only libc.so.2 needed, every import declared in libc.syms, and,
with --ref, the imports compared to a QNX-built binary of the same program.
"""
import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HERE = ROOT / 'tools' / 'qnxsh'
TOOLS = Path(os.environ.get('QNXSH_TOOLS', Path.home() / 'tools' / 'shnto' / 'bin'))
GCC = TOOLS / 'sh4le-elf-gcc'
BU = TOOLS / 'sh-unknown-nto-qnx6.3.0-'
CFLAGS = ['-m4', '-ml', '-fno-leading-underscore', '-Wa,--isa=sh4', '-Os', '-Wall', '-Wextra', '-Wno-unused-parameter', '-std=gnu99',
          '-D__QNX__', '-D__QNXNTO__', '-D_QNX_SOURCE', '-ffreestanding', '-fno-builtin',
          '-nostdinc', '-I' + str(HERE / 'include'), '-I' + str(ROOT / 'src' / 'common')]


def run(cmd, **kw):
    r = subprocess.run([str(c) for c in cmd], capture_output=True, text=True, **kw)
    if r.returncode:
        raise SystemExit('FAILED: %s\n%s%s' % (' '.join(map(str, cmd)), r.stdout, r.stderr))
    if r.stderr.strip():
        print(r.stderr.rstrip())
    return r.stdout


def read_syms():
    funcs, objs = [], []
    for line in (HERE / 'libc.syms').read_text().splitlines():
        f = line.split('#')[0].split()
        if not f:
            continue
        if f[0] == 'func':
            funcs.append(f[1])
        elif f[0] == 'object':
            objs.append((f[1], int(f[2])))
    return funcs, objs


def stub_libc(out):
    """Link-only libc.so.2: functions as tiny bodies, data objects with their real sizes
    (an executable that uses _Stdout/errno gets copy relocations sized from these)."""
    funcs, objs = read_syms()
    return stub_lib(out, 'libc.so.2', funcs, objs)


def stub_lib(out, soname, funcs, objs=()):
    asm = ['.text', '.align 2']
    for n in funcs:
        asm += ['.global %s' % n, '.type %s,@function' % n, '%s:' % n, ' rts', ' nop',
                '.size %s, . - %s' % (n, n)]
    asm += ['.data', '.align 3']
    for n, size in objs:
        asm += ['.global %s' % n, '.type %s,@object' % n, '.size %s,%d' % (n, size),
                '%s:' % n, ' .space %d' % size]
    stubs = out / 'stubs'
    stubs.mkdir(exist_ok=True)
    s, o, so = stubs / (soname + '.s'), stubs / (soname + '.o'), stubs / soname
    s.write_text('\n'.join(asm) + '\n')
    run([str(BU) + 'as', '--little', '-o', o, s])
    run([str(BU) + 'ld', '-EL', '-m', 'shlelf_nto', '-shared', '-soname', soname, '-o', so, o])
    return so


def libgcc():
    return Path(run([GCC, '-m4', '-ml', '-print-libgcc-file-name']).strip())


def build_exe(name, sources, out, libs, extra_cflags=()):
    objs = []
    for src in sources:
        o = out / (Path(src).stem + '.o')
        run([GCC] + CFLAGS + list(extra_cflags) + ['-c', src, '-o', o])
        objs.append(o)
    crt1 = out / 'crt1.o'
    run([str(BU) + 'as', '--little', '--isa=sh4', '-o', crt1, HERE / 'crt' / 'crt1.S'])
    exe = out / name
    run([str(BU) + 'ld', '-EL', '-m', 'shlelf_nto', '--dynamic-linker', '/usr/lib/ldqnx.so.2',
         '-z', 'now', '-z', 'max-page-size=0x1000', '-z', 'common-page-size=0x1000',
         '--no-undefined', '-o', exe, crt1] + objs + [libgcc()] + list(libs))
    run([str(BU) + 'strip', exe])
    return exe


def elf_info(path):
    rd = str(BU) + 'readelf'
    h = run([rd, '-h', '-l', '-d', '-W', path])
    syms = run([rd, '--dyn-syms', '-W', path])
    und = sorted({l.split()[-1].split('@')[0] for l in syms.splitlines()
                  if re.search(r'\bUND\b', l) and l.split()[-1] not in ('UND',)})
    return {
        'class': re.search(r'Class:\s+(\S+)', h).group(1),
        'machine': re.search(r'Machine:\s+(.+)', h).group(1).strip(),
        'flags': re.search(r'Flags:\s+(\S+?),?\s', h).group(1),
        'interp': (re.search(r'program interpreter: ([^\]]+)\]', h) or [None, None])[1],
        'needed': re.findall(r'\(NEEDED\)\s+Shared library: \[([^\]]+)\]', h),
        'imports': und,
        'entry': int(re.search(r'Entry point address:\s+(0x[0-9a-fA-F]+)', h).group(1), 16),
        'loads': [(int(m.group(1), 16), int(m.group(2), 16), int(m.group(3), 16))
                  for m in re.finditer(r'LOAD\s+(0x[0-9a-f]+)\s+(0x[0-9a-f]+)\s+\S+\s+\S+\s+\S+\s+.*?(0x[0-9a-f]+)\s*$', h, re.M)],
        'start': run([str(BU) + 'nm', '-D', path]) and None,
    }


def check(name, exe, ref, needed=('libc.so.2',), extra_known=()):
    funcs, objs = read_syms()
    known = set(funcs) | {n for n, _ in objs} | set(extra_known)
    i = elf_info(exe)
    fails = []
    # QNX's own toolchain marked executables 0x8 and libraries 0x9 (sh4); never sh4a (0xc)
    if i['class'] != 'ELF32' or 'SH' not in i['machine'] or i['flags'] not in ('0x8', '0x9'):
        fails.append('ELF header %s %s flags %s (want ELF32, SH, 0x8/0x9 = SH4)' % (i['class'], i['machine'], i['flags']))
    if i['interp'] != '/usr/lib/ldqnx.so.2':
        fails.append('interpreter %s' % i['interp'])
    if sorted(i['needed']) != sorted(needed):
        fails.append('NEEDED %s' % i['needed'])
    for off, vaddr, align in i['loads']:
        if align < 0x1000 or (vaddr - off) % 0x1000:
            fails.append('LOAD segment offset 0x%x / vaddr 0x%x / align 0x%x: not page-aligned (mmap)' % (off, vaddr, align))
    if not i['loads'] or i['loads'][0][1] != 0x08040000:
        fails.append('first LOAD not at 0x08040000 (QNX SH executables load there)')
    unknown = [s for s in i['imports'] if s not in known]
    if unknown:
        fails.append('imports not in libc.syms: %s' % unknown)
    print('%s: %s %s flags %s, interp %s, needs %s, %d imports'
          % (name, i['class'], i['machine'], i['flags'], i['interp'], ','.join(i['needed']), len(i['imports'])))
    if ref and (Path(ref) / name).exists():
        r = elf_info(Path(ref) / name)
        same = ('class', 'machine', 'interp')
        diff = [k for k in same if i[k] != r[k]]
        if sorted(i['needed']) != sorted(r['needed']):
            diff.append('needed')
        if diff:
            fails.append('differs from the QNX-built %s in %s' % (name, diff))
        print('  vs QNX-built: header/interp/needed %s; imports only ours %s, only theirs %s'
              % ('same' if not diff else 'DIFFER', sorted(set(i['imports']) - set(r['imports'])) or '-',
                 sorted(set(r['imports']) - set(i['imports'])) or '-'))
    if ref and (Path(ref) / name).exists():
        # constant arguments at libc call sites must match QNX's headers
        sys.path.insert(0, str(HERE))
        import callargs
        diffs = callargs.compare(str(exe), str(Path(ref) / name))
        print('  constant call arguments vs QNX-built: %s' % ('same' if not diffs else '%d functions differ' % len(diffs)))
        for d in diffs:
            print('    ' + d)
    for f in fails:
        print('  FAIL ' + f)
    return not fails


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', default=str(ROOT / 'out' / 'qnxsh'))
    ap.add_argument('--ref', help='folder with QNX-built binaries to compare with (e.g. an AAP/ folder)')
    a = ap.parse_args()
    if not GCC.exists():
        raise SystemExit('%s not found: build the toolchain (tools/qnxsh/README.md) or set QNXSH_TOOLS' % GCC)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    libc = stub_libc(out)
    ok = True
    exe = build_exe('dspload', [ROOT / 'src' / 'dspload' / 'dspload.c'], out, [libc])
    ok &= check('dspload', exe, a.ref)
    dspipc_names = json.loads((ROOT / 'tools' / 'libdspipc_symbols.json').read_text())
    dspipc = stub_lib(out, 'libdspipc.so', dspipc_names)
    exe = build_exe('cicaalive', [ROOT / 'src' / 'cicaalive' / 'cicaalive.c'], out, [dspipc, libc],
                    ['-I' + str(ROOT / 'src' / 'libcicaa')])
    ok &= check('cicaalive', exe, a.ref, needed=('libdspipc.so', 'libc.so.2'), extra_known=dspipc_names)
    print('built in %s: %s' % (out, 'OK' if ok else 'CHECKS FAILED'))
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
