#!/usr/bin/env python3
"""Build a fake CIC + USB stick under ROOT and a copy of installer/copie_scr.plain.sh whose
absolute paths point into it, so the real installer logic runs under the host's ksh.

usage: installer_sandbox.py ROOT DSPLOAD_HOST_BINARY DSP_IMAGE
writes ROOT/copie_scr.sh (run it with ksh) and the tree below.

All paths are rewritten in ONE regex pass: ROOT itself may contain "/tmp/", and a sequence
of sed replacements would rewrite paths it had already rewritten.
"""
import re
import shutil
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]


def rewrite(text, root):
    subs = {
        '/fs/usb0': f'{root}/usb',
        '/mnt/hbdebug': f'{root}',          # /mnt/hbdebug/aap -> ROOT/aap, as bench/host/hostpaths.h
        '/mnt/EFS_RO': f'{root}/EFS_RO',
        '/mnt/hbuser': f'{root}/hbuser',
        '/dev/fs0': f'{root}/fs0',          # also /dev/fs0p3 -> ROOT/fs0p3
        '/tmp/': f'{root}/tmp/',
        '@VERSION@': 'bench',
    }
    text = re.sub(r'^PATH=.*$', f'PATH={root}/fakebin:/bin:/usr/bin:/sbin:/usr/sbin', text, count=1, flags=re.M)
    pat = re.compile('|'.join(re.escape(k) for k in sorted(subs, key=len, reverse=True)))
    return pat.sub(lambda m: subs[m.group(0)], text)


def main():
    root = Path(sys.argv[1]).resolve()
    dspload, image = Path(sys.argv[2]), Path(sys.argv[3])
    if root.exists():
        shutil.rmtree(root)
    usb, pay = root / 'usb', root / 'usb' / 'AAP'
    plug = root / 'EFS_RO' / 'Hmi' / 'data' / 'ro' / 'Plugins'
    for d in (pay, root / 'tmp', root / 'fakebin', plug / 'CMD',
              root / 'EFS_RO' / 'DSP' / 'DM642', root / 'hbuser' / 'f30' / 'ro' / 'Plugins'):
        d.mkdir(parents=True)
    # stick payload: dummy binaries (content only matters for compare/copy) + the host dspload
    for name in ('libcicaa.so', 'cicaalive', 'AAPlugin.so', 'AAPlugin.xml', 'AAPlugin.manifest'):
        (pay / name).write_text(f'bench payload {name}\n')
    shutil.copy2(dspload, pay / 'dspload')
    (usb / 'AAHU.CRT').write_text('bench certificate\n')
    (usb / 'AAHU.KEY').write_text('bench key\n')
    (usb / 'VIDEO.TXT').write_text('80 210 116 topleft\n')      # upper case: must still be found
    # the car: its own DSP image and an old development plugin to migrate
    shutil.copy2(image, root / 'EFS_RO' / 'DSP' / 'DM642' / 'dvd_dm642.bin')
    (plug / 'CMD' / 'CicMenuDemo.so').write_text('legacy\n')
    mount = root / 'fakebin' / 'mount'
    mount.write_text('#!/bin/sh\necho "[fake mount $*]"\n')
    mount.chmod(0o755)
    script = rewrite((REPO / 'installer' / 'copie_scr.plain.sh').read_text(), root)
    (root / 'copie_scr.sh').write_text(script)
    print(root / 'copie_scr.sh')


if __name__ == '__main__':
    main()
