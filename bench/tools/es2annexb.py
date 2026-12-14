import struct, sys
d = open(sys.argv[1], 'rb').read(); o = 0; out = bytearray(); hdr = nal = fill = 0
while o < len(d):
    if len(d) - o >= 92 and struct.unpack_from('<I', d, o)[0] == 0x0805f258:      # cicaalive send_header blob
        n = struct.unpack_from('<I', d, o + 0x54)[0]; a = d[o + 92:o + 92 + n]; o += 92 + n; hdr += 1
        sl = struct.unpack_from('>H', a, 6)[0]; sps = a[8:8 + sl]; pl = struct.unpack_from('>H', a, 9 + sl)[0]; pps = a[11 + sl:11 + sl + pl]
        out += b'\0\0\0\1' + sps + b'\0\0\0\1' + pps; continue
    l = struct.unpack_from('>I', d, o)[0]; t = d[o + 4] & 31; o += 4
    if t == 12: fill += 1
    else: out += b'\0\0\0\1' + d[o:o + l]; nal += 1
    o += l
open(sys.argv[2], 'wb').write(out); print(f'headers={hdr} nals={nal} filler={fill} -> {sys.argv[2]}')
