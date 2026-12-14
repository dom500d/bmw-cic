#!/usr/bin/env python3
"""Host build of libcicaa + mbed TLS 3.6.7 as a static library, for the bench.

Same sources, mbed TLS config and x509 patch as tools/build.py, but compiled with the host
compiler and -DCICAA_HOST_TEST (microphone stubbed, video/audio dumped to files in the
working directory, native video backend not started). Our own sources also get
bench/host/hostpaths.h so every /mnt/hbdebug/aap path points into the sandbox.

usage: build_libcicaa.py --out DIR --hostroot DIR [--mbedtls DIR] [--cc CC]
"""
import argparse
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

BENCH = Path(__file__).resolve().parents[1]
REPO = BENCH.parent
sys.path.insert(0, str(REPO / 'tools'))
import build  # noqa: E402  (only patched_sources() is used; importing has no side effects)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', required=True, type=Path)
    ap.add_argument('--hostroot', required=True)
    ap.add_argument('--mbedtls', type=Path, default=Path(os.environ.get('MBEDTLS_DIR', REPO / 'third_party' / 'mbedtls')))
    ap.add_argument('--cc', default=os.environ.get('CC', 'cc'))
    a = ap.parse_args()
    mbed = a.mbedtls.resolve()
    if not (mbed / 'library' / 'ssl_tls.c').exists():
        sys.exit(f'mbed TLS not found at {mbed}: run  git submodule update --init third_party/mbedtls')
    out = a.out.resolve()
    (out / 'obj').mkdir(parents=True, exist_ok=True)
    src = REPO / 'src'
    base = ['-std=gnu99', '-O1', '-g', '-fPIC', '-DCICAA_HOST_TEST', '-DMBEDTLS_CONFIG_FILE=<cicaa_config.h>',
            '-I' + str(src / 'libcicaa'), '-I' + str(src / 'common'),
            '-I' + str(mbed / 'include'), '-I' + str(mbed / 'library')]
    own_flags = base + ['-Wall', '-include', str(BENCH / 'host' / 'hostpaths.h'), f'-DHOSTROOT="{a.hostroot}"']

    patched = build.patched_sources(out, mbed)
    lib = [patched.get(f.name, f) for f in sorted((mbed / 'library').glob('*.c'))
           if f.name not in ('net_sockets.c', 'timing.c')]
    own = [src / 'libcicaa' / (n + '.c') for n in ('aa_core', 'cicaa', 'aa_video', 'aa_video_native', 'ccpa_core')]
    own.append(BENCH / 'host' / 'host_shm.c')

    def compile_one(f):
        o = out / 'obj' / (f.stem + '.o')
        flags = own_flags if f in own else base
        r = subprocess.run([a.cc] + flags + ['-c', str(f), '-o', str(o)], capture_output=True, text=True)
        return f, o, r

    objs, failed = [], False
    with ThreadPoolExecutor(os.cpu_count() or 4) as ex:
        for f, o, r in ex.map(compile_one, lib + own):
            if f in own and r.stderr:
                print(f'--- {f.name}\n{r.stderr}', end='')
            if r.returncode:
                print(f'FAILED {f}\n{r.stderr[:2000]}')
                failed = True
            objs.append(str(o))
    if failed:
        sys.exit(1)
    libpath = out / 'libcicaa_host.a'
    if libpath.exists():
        libpath.unlink()
    subprocess.run(['ar', 'rcs', str(libpath)] + objs, check=True)
    print(f'ok {libpath} ({len(objs)} objects)')


if __name__ == '__main__':
    main()
