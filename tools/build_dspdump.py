"""Stage the read-only DSP dump USB stick: out/dspdump/ (+ zip).

Copy the content of out/dspdump/ to the root of a FAT32 stick (no other
copie_scr.sh / AAP folder on it) and plug it in once the CIC has fully started.
After a minute or so AADSPDUMP.TXT on the stick ends with DONE and
AADSPDUMP/DSP/DM642/dvd_dm642.bin is the car's DSP image, for tools/dsp/analyze.sh.
Nothing on the CIC is changed.

If out/qnxsh/dspload exists (tools/qnxsh/build.py, the open-source QNX toolchain), it is
added as AADSPDUMP/dspload and the stick also runs it in read-only modes, logging
QNXSH_* lines: the first test of that toolchain on the car.
"""
import shutil
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
from encdec_sh import transform  # noqa: E402
from build import version  # noqa: E402


def main():
    ver = version()
    out = ROOT / 'out'
    usb = out / 'dspdump'
    if usb.exists():
        shutil.rmtree(usb)
    (usb / 'AADSPDUMP').mkdir(parents=True)
    qnxsh = out / 'qnxsh' / 'dspload'
    if qnxsh.exists():
        shutil.copyfile(qnxsh, usb / 'AADSPDUMP' / 'dspload')
        print(f'  + toolchain smoke test: {qnxsh}')
    script = (ROOT / 'installer/dspdump_scr.plain.sh').read_text().replace('@VERSION@', ver)
    (usb / 'copie_scr.sh').write_bytes(transform(script.replace('\r\n', '\n').encode()))
    rel = out / f'AAPlugin-{ver}-dspdump-usb.zip'
    with zipfile.ZipFile(rel, 'w', zipfile.ZIP_DEFLATED) as z:
        z.write(usb / 'copie_scr.sh', 'copie_scr.sh')
        if qnxsh.exists():
            z.write(usb / 'AADSPDUMP' / 'dspload', 'AADSPDUMP/dspload')
        z.writestr('AADSPDUMP/README.txt',
                   'Copy everything to the root of a FAT32 USB stick and plug it in\r\n'
                   'after the CIC has fully started. Read only: nothing is installed.\r\n'
                   'Done when AADSPDUMP.TXT ends with DONE.\r\n')
    print(f'DSP dump stick ready in {usb} and {rel}')


if __name__ == '__main__':
    main()
