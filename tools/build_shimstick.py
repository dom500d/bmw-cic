#!/usr/bin/env python3
"""Stage the "step 2" install stick: measure the DSP decoder in the car with the
pass-through shim (tools/dsp/shim, reports/DSP decoder swap feasibility.md).

  python3 tools/build_shimstick.py --payload out/shim/dspshim.bin [--base ZIP] [--dspload FILE]

The stick is the released AAPlugin 1.1.2 USB zip, with three changes:
  AAP/dspload      our build from tools/qnxsh (open-source toolchain; reads dspshim.bin)
  AAP/dspshim.bin  the shim payload, built from YOUR car's dvd_dm642.bin:
                   python3 tools/dsp/shim/build_shim.py dvd_dm642.bin out/shim/car.bin --payload out/shim/dspshim.bin
  copie_scr.sh     our installer: identical to the 1.1.2 one plus the dspshim.bin step

Get the base zip with:
  gh release download 1.1.2 -R josemalm32/bmw-cic-androidauto -p 'AAPlugin-1.1.2-usb.zip' -D out/upstream112
Without --payload the stick still installs (and so tests the open-source dspload in a
full install), but measures nothing.
"""
import argparse
import shutil
import struct
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tools'))
from encdec_sh import transform  # noqa: E402
from build import version  # noqa: E402

EXPECT_AAP = ['AAPlugin.manifest', 'AAPlugin.so', 'AAPlugin.xml', 'aapsplash', 'cicaalive',
              'dspload', 'libcicaa.so']
IMG_SIZE = 2363004          # the only DSP image dspload patches (src/dspload/dspload.c)

STEPS = """AAPlugin {ver} + DSP pass-through shim (measurement stick)
===========================================================

What it does: the normal AAPlugin {ver} install, plus a small piece of our own code on the
video DSP that forwards every decoder call unchanged and logs how long each one takes.
Android Auto must work exactly as before. A CIC reboot never loses the stock DSP image;
to remove the shim, install again from a stick without AAP/dspshim.bin.

0. Only after the read-only dump stick (tools/build_dspdump.py) showed the open-source
   dspload working on this car: QNXSH_VERIFY rc=0, QNXSH_DIFFER rc=1, QNXSH_LINKED rc=1
   and QNXSH_USAGE rc=1 in its AADSPDUMP.TXT.
1. Copy everything in this folder to the root of an empty FAT32 stick.
2. With the CIC fully started, plug it in. It installs and reboots the CIC once
   (AAINSTALL.TXT on the stick: look for "SHIM_OK" and "INSTALLED_REBOOTING").
   "SHIM_SKIPPED ..." means the payload does not match this car's DSP image.
3. In the CIC menu open Android Auto and press "Logging" (logs on).
4. Use Android Auto for 5-10 minutes: maps moving, scrolling lists, music.
5. Plug the same stick in again. The installer copies the logs to AALOGS/ on the
   stick (nothing changed, so no reboot).
6. The lines to look for are in AALOGS/cicaalive*.log:
     AAPSHIM dec n=256 sum=... max=... t=...   (decode calls: one per NAL unit)
     AAPSHIM get n=256 sum=... max=... t=...   (picture fetches: one after each NAL)
   All values are 62.5 MHz ticks (62.5 ticks = 1 microsecond).
   - average time per decode call = sum / 256 / 62.5 us (Android Auto: about one
     slice NAL per frame, so close to the time per frame)
   - the decoder's share of the DSP = sum of a line / (its t - the previous line's t)
     for the same kind; dec + get together is the codec's total load.
   Copy the whole log; the numbers are worked out on the PC.
"""


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--base', default=str(ROOT / 'out/upstream112/AAPlugin-1.1.2-usb.zip'))
    ap.add_argument('--dspload', default=str(ROOT / 'out/qnxsh/dspload'))
    ap.add_argument('--payload')
    ap.add_argument('--out', default=str(ROOT / 'out/shimstick'))
    a = ap.parse_args()
    ver = version()
    base, dspload, out = Path(a.base), Path(a.dspload), Path(a.out)
    if not base.exists():
        raise SystemExit('base zip %s missing; see --help for the download command' % base)
    if not dspload.exists():
        raise SystemExit('%s missing: python3 tools/qnxsh/build.py' % dspload)
    if a.payload:
        p = Path(a.payload).read_bytes()
        if p[:8] != b'AAPSHIM1':
            raise SystemExit('%s is not a shim payload' % a.payload)
        size = struct.unpack_from('>I', p, 8)[0]
        if size != IMG_SIZE:
            raise SystemExit('payload built for a %d-byte DSP image; dspload only patches the %d-byte '
                             'one, so the car would skip it' % (size, IMG_SIZE))
    with zipfile.ZipFile(base) as z:
        names = z.namelist()
        missing = [n for n in EXPECT_AAP if 'AAP/' + n not in names]
        if missing or 'copie_scr.sh' not in names:
            raise SystemExit('%s does not look like an AAPlugin USB zip (missing %s)' % (base, missing))
        note = z.read('AAPLUGIN-INSTALL.txt').decode('latin-1') if 'AAPLUGIN-INSTALL.txt' in names else ''
        if note and ('AAPlugin %s ' % ver) not in note:
            raise SystemExit('base zip is not AAPlugin %s (our installer is %s)' % (note.split('\n')[0], ver))
        if out.exists():
            shutil.rmtree(out)
        z.extractall(out)
    shutil.copyfile(dspload, out / 'AAP' / 'dspload')
    if a.payload:
        shutil.copyfile(a.payload, out / 'AAP' / 'dspshim.bin')
    script = (ROOT / 'installer/copie_scr.plain.sh').read_text().replace('@VERSION@', ver)
    (out / 'copie_scr.sh').write_bytes(transform(script.replace('\r\n', '\n').encode()))
    (out / 'SHIMSTICK-README.txt').write_text(STEPS.format(ver=ver).replace('\n', '\r\n'))
    zpath = out.parent / ('AAPlugin-%s-shim-usb.zip' % ver)
    with zipfile.ZipFile(zpath, 'w', zipfile.ZIP_DEFLATED) as z:
        for f in sorted(out.rglob('*')):
            if f.is_file():
                z.write(f, f.relative_to(out).as_posix())
    print('stick ready: %s (and %s)' % (out, zpath))
    print('  AAP/dspload     <- %s' % dspload)
    print('  AAP/dspshim.bin <- %s' % (a.payload or 'NONE (installs, measures nothing)'))
    print('  copie_scr.sh    <- installer/copie_scr.plain.sh (%s)' % ver)
    return 0


if __name__ == '__main__':
    sys.exit(main())
