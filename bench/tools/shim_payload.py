#!/usr/bin/env python3
"""Synthetic dspload shim payloads for the bench (no BMW image, no DSP toolchain).

  shim_payload.py make IMG PAYLOAD [--bad-old|--overlap|--other-image]
      12 words of IMG (from make_dsp_image.py) get new values, plus a 64-byte section
      at 0x81ebfb00, in the AAPSHIM1 format build_shim.py writes for the car.
      --bad-old      one "old" value is wrong      (dspload must skip the payload)
      --overlap      the section overlaps the image (must skip)
      --other-image  built for another image size   (must skip)
  shim_payload.py check PLAIN SHIMMED PAYLOAD
      SHIMMED must be PLAIN (dspload output without payload) with exactly the payload's
      words changed and its section added before the terminator.
"""
import struct
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / 'tools' / 'dsp'))
sys.path.insert(0, str(REPO / 'tools' / 'dsp' / 'shim'))
import dm642img as d  # noqa: E402
from build_shim import write_payload, add_section, patch_word  # noqa: E402

SEC_ADDR = 0x81ebfb00
SEC = bytes(range(64))


def read_payload(path):
    p = Path(path).read_bytes()
    size, entry, cnt = struct.unpack_from('>III', p, 8)
    words = [struct.unpack_from('>III', p, 20 + 12 * i) for i in range(cnt)]
    at = 20 + 12 * cnt
    sec_addr, sec_len = struct.unpack_from('>II', p, at)
    data = p[at + 8: at + 8 + sec_len]
    n = sec_len // 4
    mem = struct.pack('<%dI' % n, *struct.unpack('>%dI' % n, data))
    return words, sec_addr, mem


def make(img, out, flags):
    raw = Path(img).read_bytes()
    entry, secs = d.parse(raw)
    words = []
    for i in range(12):
        a = 0x81000000 + 0x2000 + 0x40 * i
        words.append((a, d.word_at(secs, a), 0xA0000000 + i))
    if '--bad-old' in flags:
        a, o, v = words[5]
        words[5] = (a, o ^ 1, v)
    sec_addr = 0x81000100 if '--overlap' in flags else SEC_ADDR
    size = len(raw) + 4 if '--other-image' in flags else len(raw)
    write_payload(out, size, entry, words, sec_addr, SEC)


def check(plain, shimmed, payload):
    raw = Path(plain).read_bytes()
    _, secs = d.parse(raw)
    words, sec_addr, mem = read_payload(payload)
    want = raw
    for a, _, v in words:
        want = patch_word(want, secs, a, v)
    want = add_section(want, sec_addr, mem)
    got = Path(shimmed).read_bytes()
    entry, secs2 = d.parse(got)
    ok = got == want and len(secs2) == len(secs) + 1
    print('shimmed image: %d bytes (+%d), %d sections, %s'
          % (len(got), len(got) - len(raw), len(secs2), 'matches the reference' if ok else 'DIFFERS'))
    return 0 if ok else 1


if __name__ == '__main__':
    if sys.argv[1] == 'make':
        make(sys.argv[2], sys.argv[3], sys.argv[4:])
        sys.exit(0)
    sys.exit(check(sys.argv[2], sys.argv[3], sys.argv[4]))
