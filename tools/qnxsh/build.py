#!/usr/bin/env python3
"""Build QNX 6.3 SH4 programs and libcicaa.so for the CIC with GNU tools only (no QNX Momentics).

  tools/qnxsh/build.py [--out out/qnxsh] [--ref REF_BINARY_DIR]

Toolchain (see tools/qnxsh/README.md; defaults under ~/tools/shnto):
  compiler  sh4le-elf-gcc            GCC 16, C only, -m4 -ml (SH4 little-endian)
  binutils  sh-unknown-nto-qnx6.3.0-*  GNU binutils with the QNX Neutrino SH linker (shlelf_nto)
QNX pieces we provide ourselves:
  tools/qnxsh/include/   minimal headers, values checked against QNX-built binaries
  tools/qnxsh/libc.syms  names the link-time stub libc.so.2 exports (the car has the real one)
  tools/qnxsh/libusbdi.syms, libasound.syms   the same for libusbdi.so.2 and libasound.so.2
  tools/qnxsh/crt/crt1.S program start-up (same sequence as QNX's)
Builds now: dspload, cicaalive, libcicaa.so (with mbed TLS, as tools/build.py does). Every
output is checked: ELF class/machine/flags, interpreter /usr/lib/ldqnx.so.2 (programs) or
type DYN + soname + no text relocations (library), NEEDED, every import declared in a .syms
file, page-aligned segments; with --ref also against the QNX-built binary of the same source:
imports, exports (library) and the constant arguments of every library call (callargs.py).
"""
import argparse
import concurrent.futures
import importlib.util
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


def read_syms(name='libc.syms'):
    funcs, objs = [], []
    for line in (HERE / name).read_text().splitlines():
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


# libcicaa.so: the source list, flags and mbed TLS patch of tools/build.py build_libcicaa().
# Additions, each because QNX's ntosh-gcc 3.3.5 behaved that way:
#  -mdalign              64-bit types 8-byte aligned. checked: upstream's calloc(1, sizeof)
#                        of mbedtls_sha512_context is 216 and of mbedtls_gcm_context 392
#                        (md_setup, gcm_ctx_alloc); without -mdalign GCC 16 makes them 212
#                        and 388. With it every constant calloc size matches upstream.
#                        (dspload/cicaalive are left without it: no 64-bit type crosses
#                        their interfaces, and their output stays byte-identical.)
#  -D__unix__ -D__unix   ntosh-gcc predefines them; mbed TLS then includes <unistd.h> and
#                        uses clock_gettime(CLOCK_MONOTONIC) in mbedtls_ms_time(), as
#                        upstream does (0x20c0a)
#  -U__has_builtin       GCC 3.3 has no __has_builtin, so mbed TLS used its portable C
#                        (clz/ctz loops, byte swaps); GCC 16 would call __clzsi2/__ctzsi2,
#                        which only a non-PIC libgcc provides here
#  -fno-isolate-erroneous-paths-dereference   GCC 16 would replace provable NULL dereferences
#                        with abort() (SH has no trap pattern); GCC 3.3 did not
LIBCICAA_FLAGS = ['-std=c99', '-fPIC', '-mdalign', '-D__unix__', '-D__unix', '-U__has_builtin',
                  '-Wno-builtin-macro-redefined', '-fno-isolate-erroneous-paths-dereference',
                  '-DMBEDTLS_CONFIG_FILE=<cicaa_config.h>']
# GCC 16 helper renamed to the QNX libc.so.2 export upstream imports (see libc.syms)
LIBGCC_TO_LIBC = {'__udivdi3': '__udivdi3_i4'}


def qnx_build_module():
    """tools/build.py (the QNX Momentics recipe), for its source list helpers."""
    spec = importlib.util.spec_from_file_location('qnx_build_recipe', ROOT / 'tools' / 'build.py')
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def build_libcicaa(out, libs):
    mbedtls = Path(os.environ.get('MBEDTLS_DIR', ROOT / 'third_party' / 'mbedtls'))
    if not (mbedtls / 'library' / 'ssl_tls.c').exists():
        raise SystemExit('mbed TLS 3.6.7 not found at %s (git submodule update --init third_party/mbedtls)' % mbedtls)
    b = out / 'libcicaa'
    obj = b / 'obj'
    obj.mkdir(parents=True, exist_ok=True)
    patched = qnx_build_module().patched_sources(b, mbedtls)     # same patch, copies in out/
    srcs = [patched.get(f.name, f) for f in sorted((mbedtls / 'library').glob('*.c'))
            if f.name not in ('net_sockets.c', 'timing.c')]
    own = [ROOT / 'src' / 'libcicaa' / (n + '.c')
           for n in ('aa_core', 'aa_usb_qnx', 'ccpa_core', 'cicaa', 'aa_video', 'aa_video_native')]
    inc = ['-I' + str(ROOT / 'src' / 'libcicaa'), '-I' + str(mbedtls / 'include'),
           '-I' + str(mbedtls / 'library')]

    def cc(src):
        o = obj / (Path(src).stem + '.o')
        r = subprocess.run([str(c) for c in [GCC] + CFLAGS + LIBCICAA_FLAGS + inc + ['-c', src, '-o', o]],
                           capture_output=True, text=True)
        return src, o, r

    warn = {'own': 0, 'mbedtls': 0}
    objs = []
    with concurrent.futures.ThreadPoolExecutor(os.cpu_count() or 4) as ex:
        for src, o, r in ex.map(cc, srcs + own):
            if r.returncode:
                raise SystemExit('FAILED: compiling %s\n%s' % (src, r.stderr))
            mine = src in own
            warn['own' if mine else 'mbedtls'] += r.stderr.count('warning:')
            if mine and r.stderr.strip():
                print(r.stderr.rstrip())
            objs.append(o)
    for o in objs:
        syms = run([str(BU) + 'nm', '-u', o])
        ren = [x for x in LIBGCC_TO_LIBC if re.search(r'\b%s$' % re.escape(x), syms, re.M)]
        if ren:
            run([str(BU) + 'objcopy'] + ['--redefine-sym=%s=%s' % (x, LIBGCC_TO_LIBC[x]) for x in ren] + [o, o])
    print('libcicaa.so: %d objects, warnings: %d in our code, %d in mbed TLS (not shown)'
          % (len(objs), warn['own'], warn['mbedtls']))
    lib = out / 'libcicaa.so'
    # -z text: no text relocations (everything PIC; libgcc's members used here have none);
    # --exclude-libs ALL: libgcc helpers stay local; NEEDED order = libs order (as upstream)
    run([str(BU) + 'ld', '-EL', '-m', 'shlelf_nto', '-shared', '-soname', 'libcicaa.so',
         '-z', 'defs', '-z', 'now', '-z', 'text', '-z', 'max-page-size=0x1000', '-z', 'common-page-size=0x1000',
         '--exclude-libs', 'ALL', '-o', lib] + objs + list(libs) + [libgcc()])
    run([str(BU) + 'strip', '--strip-unneeded', lib])
    return lib


# Defined by the linkers, not by the source: ignored when the exports are compared.
LINKER_SYMS = {'_DYNAMIC', '_GLOBAL_OFFSET_TABLE_', '_init', '_fini', '_btext', '__bss_start',
               '_edata', '_end', '__lshrdi3'}


def elf_info(path):
    rd = str(BU) + 'readelf'
    h = run([rd, '-h', '-l', '-d', '-W', path])
    syms = run([rd, '--dyn-syms', '-W', path])
    und = sorted({l.split()[-1].split('@')[0] for l in syms.splitlines()
                  if re.search(r'\bUND\b', l) and l.split()[-1] not in ('UND',)})
    exp = sorted({l.split()[7].split('@')[0] for l in syms.splitlines()
                  if len(l.split()) >= 8 and l.split()[6] != 'UND' and l.split()[4] in ('GLOBAL', 'WEAK')
                  and l.split()[3] != 'SECTION'})
    return {
        'type': re.search(r'Type:\s+(\S+)', h).group(1),
        'soname': (re.search(r'\(SONAME\)\s+Library soname: \[([^\]]+)\]', h) or [None, None])[1],
        'textrel': bool(re.search(r'\(TEXTREL\)', h) or re.search(r'Flags:.*TEXTREL', h)),
        'exports': exp,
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


def check(name, exe, ref, needed=('libc.so.2',), extra_known=(), soname=None):
    """soname: check a shared library with that soname instead of an executable."""
    funcs, objs = read_syms()
    known = set(funcs) | {n for n, _ in objs} | set(extra_known)
    i = elf_info(exe)
    fails = []
    # QNX's own toolchain marked executables 0x8 and libraries 0x9 (sh4); never sh4a (0xc)
    if i['class'] != 'ELF32' or 'SH' not in i['machine'] or i['flags'] not in ('0x8', '0x9'):
        fails.append('ELF header %s %s flags %s (want ELF32, SH, 0x8/0x9 = SH4)' % (i['class'], i['machine'], i['flags']))
    if soname:
        if i['type'] != 'DYN':
            fails.append('ELF type %s (want DYN)' % i['type'])
        if i['soname'] != soname:
            fails.append('soname %s (want %s)' % (i['soname'], soname))
        if i['interp']:
            fails.append('a library with an interpreter (%s)' % i['interp'])
        if i['textrel']:
            fails.append('text relocations (TEXTREL): not position-independent')
    else:
        if i['type'] != 'EXEC':
            fails.append('ELF type %s (want EXEC)' % i['type'])
        if i['interp'] != '/usr/lib/ldqnx.so.2':
            fails.append('interpreter %s' % i['interp'])
        if not i['loads'] or i['loads'][0][1] != 0x08040000:
            fails.append('first LOAD not at 0x08040000 (QNX SH executables load there)')
    if list(i['needed']) != list(needed):
        fails.append('NEEDED %s (want %s)' % (i['needed'], list(needed)))
    for off, vaddr, align in i['loads']:
        if align < 0x1000 or (vaddr - off) % 0x1000:
            fails.append('LOAD segment offset 0x%x / vaddr 0x%x / align 0x%x: not page-aligned (mmap)' % (off, vaddr, align))
    unknown = [s for s in i['imports'] if s not in known]
    if unknown:
        fails.append('imports not in the .syms files: %s' % unknown)
    print('%s: %s %s %s flags %s, %s, needs %s, %d imports%s'
          % (name, i['class'], i['type'], i['machine'], i['flags'],
             'soname %s' % i['soname'] if soname else 'interp %s' % i['interp'], ','.join(i['needed']),
             len(i['imports']), ', %d exports' % len(i['exports']) if soname else ''))
    if ref and (Path(ref) / name).exists():
        r = elf_info(Path(ref) / name)
        same = ('class', 'machine', 'type', 'interp', 'soname', 'needed')
        diff = [k for k in same if i[k] != r[k]]
        if diff:
            fails.append('differs from the QNX-built %s in %s' % (name, diff))
        print('  vs QNX-built: header/%s/needed %s; imports only ours %s, only theirs %s'
              % ('soname' if soname else 'interp', 'same' if not diff else 'DIFFER',
                 sorted(set(i['imports']) - set(r['imports'])) or '-',
                 sorted(set(r['imports']) - set(i['imports'])) or '-'))
        if soname:
            # the API: every symbol the source exports (the plugin dlsym()s cicaa_*), mbed TLS's too
            ours, theirs = set(i['exports']) - LINKER_SYMS, set(r['exports']) - LINKER_SYMS
            api = sorted(x for x in theirs if not x.startswith('mbedtls_'))
            print('  exports vs QNX-built: %d of theirs (%d API: %s), only ours %s, only theirs %s'
                  % (len(theirs), len(api), ' '.join(api), sorted(ours - theirs) or '-', sorted(theirs - ours) or '-'))
            # the plugin built against the reference needs every symbol it exports; new
            # functions (e.g. the CarPlay backend's) are fine, a missing one is not
            if theirs - ours:
                fails.append('exports missing compared with the QNX-built %s' % name)
        # constant arguments at library call sites must match QNX's headers
        sys.path.insert(0, str(HERE))
        import callargs
        diffs = callargs.compare(str(exe), str(Path(ref) / name), only=set(i['imports']) if soname else None)
        print('  constant call arguments vs QNX-built%s: %s'
              % (' (imported functions)' if soname else '', 'same' if not diffs else '%d functions differ' % len(diffs)))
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
    usbdi_names, asound_names = read_syms('libusbdi.syms')[0], read_syms('libasound.syms')[0]
    usbdi = stub_lib(out, 'libusbdi.so.2', usbdi_names)
    asound = stub_lib(out, 'libasound.so.2', asound_names)
    lib = build_libcicaa(out, [usbdi, asound, libc])
    ok &= check('libcicaa.so', lib, a.ref, needed=('libusbdi.so.2', 'libasound.so.2', 'libc.so.2'),
                extra_known=usbdi_names + asound_names, soname='libcicaa.so')
    print('built in %s: %s' % (out, 'OK' if ok else 'CHECKS FAILED'))
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
