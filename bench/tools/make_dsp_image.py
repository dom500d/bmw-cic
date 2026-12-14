#!/usr/bin/env python3
"""Write a synthetic stand-in for the car's dvd_dm642.bin: right size (2 363 004 bytes),
a valid TI boot table (entry 0x81000000, one section at 0x81000000 holding pseudo-random
filler, then the 0 terminator), and the original big-endian words at the three offsets
dspload patches. It is NOT the BMW image (none is distributed) and only exercises
dspload's file logic. File offset o (12 <= o < SIZE-4) is DSP address BASE + o - 12.

usage: make_dsp_image.py OUT [--patched] [--corrupt]
  --patched  write the already-patched words (idempotence test)
  --corrupt  put an unknown word at the second offset (must be rejected)
"""
import random
import struct
import sys

SIZE = 2363004
BASE = 0x81000000
# offset, original word, patched word  (src/dspload/dspload.c kPatch)
PATCHES = [(0x094518, 0x02016829, 0x02019029),
           (0x1ddcfc, 0x02801728, 0x028019a8),
           (0x09ba68, 0x000c0275, 0x00000001)]


def main():
    out = sys.argv[1]
    rnd = random.Random(642)
    img = bytearray(rnd.getrandbits(8) for _ in range(SIZE))
    struct.pack_into('>III', img, 0, BASE, SIZE - 16, BASE)   # entry, section size, address
    struct.pack_into('>I', img, SIZE - 4, 0)                    # terminator
    for off, old, new in PATCHES:
        struct.pack_into('>I', img, off, new if '--patched' in sys.argv else old)
    if '--corrupt' in sys.argv:
        struct.pack_into('>I', img, PATCHES[1][0], 0x588019a8)
    with open(out, 'wb') as f:
        f.write(img)


if __name__ == '__main__':
    main()
