# DSP codec interface map (BMW video driver ↔ Ittiam codec layer)

Date: 2026-12-14. This is step 2 ("finish the interface map") of
`reports/DSP decoder swap feasibility.md`.

Inputs:
- the C13 image (`out/dspdumps/issue50/...`), which is the primary source;
- the older image from issue #42, used as a cross-check;
- raw disassembly with GNU objdump (tic6x) and Ghidra's function list.

The decompiler was not used for any finding.

Addresses are C13 addresses unless they are marked #42. Confidence is given per finding:
- **H**: read directly from the instructions, including the delay slots;
- **M**: the reading is consistent, but part of it is inferred;
- **L**: a plausible interpretation only.

Scratch listings are in `out/spike/map/`:
- `drv50.s` and `cal50.s`: annotated disassembly of the driver and of the codec layer (CAL);
- `fn50.txt`: functions with their callers and callees;
- `cinit.py`, `words.py` and `findword.py`: small readers for the image.

## 0. Summary

| Question | Answer | Conf. |
|---|---|---|
| Data structures | The structures are XDM 0.9/1.0-shaped. The buffer descriptor is `{bufs, numBufs, bufSizes}`. inArgs is 16 bytes: `{size, numBytes, inputID, flags*}`. outArgs is 44 bytes. The driver reads only these outArgs fields: `extendedError` (+4), `bytesConsumed` (+8), picture type (+12), `outputID` (+16) and the flags word (+20). Bit 0x100 of the flags word means "picture returned". | H |
| H.264 input | **One NAL unit per `process` call**, without its length prefix and without a start code. `inputID` is a pointer to the driver's frame-info struct. `outBufs` is NULL. | H |
| Picture fetch | A separate `process` call: inBufs = NULL, and outBufs = 3 planes (Y, U, V) owned by the driver. The codec copies the picture out. `outputID` gives back the `inputID` of that picture. | H |
| control commands | 1 (SETPARAMS) ×3 call sites, 3 (SETDEFAULT, a no-op), 5 (Ittiam-specific, used as "flush" before the last fetch), and the Ittiam extensions 0x402 (DMA/ACPY function table) and 0x403 (cache-maintenance callback). XDM numbering holds for 0, 1 and 3, but not for 2, 4 or 5. `algControl` (+0x0c) is never called. | H (IDs), M (meaning of 5) |
| Slot +0x2c | Called once, through `handle->fxns`, in `initIDMA`. It returns the codec's DMA channel configuration, which the driver then programs. | M |
| Slot +0x30 | Called once in `CreateDecoder`. It writes the library version text, and the driver logs it. | H |
| Output format | Planar YUV 4:2:0 (I420 layout), progressive frame. There are 10 frame buffers of 720×576 (pitch 720), each one allocation of w×h×1.5. The tvo heap is exactly 10 × 622,080 = 6,220,800 bytes. | H (format and sizes), M (pitch rule) |
| Memory requests | `algNumAlloc` = 200 (a maximum, not a count). The real count comes from `algAlloc`: 3 fixed records (12, 864 and 2200 bytes, external) plus a codec-specific number computed by the library from the creation parameters. | H (mechanism), sizes unknown |
| vdecHeap | **12.5 MB** (0xC80000), allocated with 128-byte alignment from a DSP/BIOS segment at init. It is created at run time; the segment ID is kept in 0x8191e214. | H |
| Internal memory for the codec | **Scratch**: 0x500–0xFD00 (63,488 bytes), for `attrs` = SCRATCH. **State**: 0xFE00–0x17200 (29,696 bytes), for `attrs` = PERSIST. Both are bump-allocated by the driver itself. DMA manager area: 0x17200–0x1CE00 (23,552 bytes). The whole of 0x400–0x1CE00 is filled with 0xDD in the image (free RAM). | H |
| Biggest swap traps | (1) A **second function table** (IDMA2, at 0x81983434) and slot +0x2c are called with the codec handle, so they must be wrapped too. (2) Table word 0 is a **global variable** of the codec layer, not a constant. (3) The driver's **own SPS parser** has no High-profile branch. (4) `outputID` is dereferenced as a driver pointer. (5) `fetch` is called after every NAL. | H/M |

Both images have the same structure. See section 7 for the cross-check.

## 1. `process` (slot +0x24)

### 1.1 Common layouts

The codec layer's `process` (0x8197cfe0) reads its arguments as follows.

**Buffer descriptor** (inBufs, outBufs), 12 bytes. This is the XDM `XDM_BufDesc`.

| Off | Field |
|---|---|
| +0 | `bufs`: pointer to an array of buffer pointers |
| +4 | `numBufs` |
| +8 | `bufSizes`: pointer to an array of Int32 |

Evidence (H):
- 0x8197d164 loads numBufs from +4;
- 0x8197d1cc and 0x8197d1dc load `bufs[i]`;
- 0x8197d1f0 and 0x8197d1f8 load `bufSizes[i]`;
- the driver builds these descriptors at 0x81f1b4dc–0x81f1b504 and 0x81f1ba30–0x81f1ba84.

**inArgs**, 16 bytes:

| Off | Field | Use |
|---|---|---|
| +0 | size = 16 | Set by the driver at 0x81f1ba54 (decode) and 0x81f1b4c4 (fetch). H |
| +4 | numBytes | Used by the codec only in single-buffer stream mode (flag 128, the MPEG-2 path): 0x8197d438. For H.264 the driver sets it to the NAL length. H |
| +8 | inputID | An opaque 32-bit tag. The codec layer widens it to 64 bits and stores it with the input (call 0x81faa540 at 0x8197d25c, stored into the decode-in struct at +80). It comes back as `outArgs.outputID` when that picture is fetched (0x81fa9c40 at 0x8197d5bc). **The driver passes a pointer to its frame-info struct** (0x81f1ba68). H |
| +12 | flags* | A pointer to an Int32 array with one entry per input buffer (0x8197d230–0x8197d258). The value 128 in `[0]`, together with numBufs = 1, selects "stream mode" (0x8197d0e0, 0x8197d11c), which reports bytes consumed. The driver uses 128 for MPEG-2 (0x81f1c1d4) and 32 for H.264 and for the fetch (0x81f1ba08, 0x81f1b458). H for the values; the meaning of 32 is L |

**outArgs**, 44 bytes (size = 44 at 0x81f1ba20 and 0x81f1b4d0):

| Off | Written by the codec layer | Read by the driver |
|---|---|---|
| +0 | size | — |
| +4 | **extendedError**: XDM error bits plus Ittiam's error index in the low byte. Mapped at 0x8197d688 and stored at 0x8197d6a4. `process` returns −1 if it is not 0, else 0 (0x8197d6c4). | Decode: bit 15 (XDM_FATALERROR) = fatal (0x81f1bb8c); every error is logged by 0x81f1b774 as "Video Decode Error=0x%04x: %s" with Ittiam's name for the low 7 bits (clamped to 52). Fetch: copied to ctx+100 on failure (0x81f1b6d8); bit 11 (XDM_CORRUPTEDDATA) goes to frame-info+17 (0x81f1b65c–0x81f1b664). H |
| +8 | bytesConsumed, summed over the input buffers (0x8197d370). | MPEG-2 path only (0x81f1c318). H |
| +12 | Picture-type code `ctx2[458]` (0x8197d3d8). The default is 0xFFFF (0x8197d058). | H.264 decode: the low byte goes to frame-info+12 (0x81f1bc20), and is tested against 0 and 3 for trick-mode re-arming (0x81f1bc30–0x81f1bc9c). The value −1 skips this. M |
| +16 | **outputID**: the inputID of the returned picture (0x8197d5cc). In stream mode it is the bytes consumed instead (0x8197d480). | Fetch: a frame-info pointer, written to `*arg4` (0x81f1b660). H |
| +20 | **Flags**: 0x100 = a picture was output (0x8197d5b4); 0x40 (0x8197d4a0), 0x200 (0x8197d664) and 0x400 (0x8197d608) come from the codec's internal flags. | Fetch: no 0x100 means "no picture", return −8 (0x81f1b590–0x81f1b5b0). Decode: 0x200 means the decode returns 1, which the driver logs as "Decoder detected EOS" (0x81f1bcd0, 0x81f1f0b4). MPEG-2: 0x40 (0x81f1c31c). H for the bits; the meaning of 0x200 is M |
| +24 | Number of input buffers processed (0x8197d4b0) | not read |
| +28 | 4th-output-buffer info (0x8197d350) | not read |
| +32/36/40 | `ctx2[459..461]` (0x8197d5dc–0x8197d5f4) | not read |

The 4th output buffer (`bufs[3]`, `bufSizes[3]`) is passed to the codec when numBufs ≥ 4
(0x8197d2c0–0x8197d2f4). The driver always passes 3. (H)

`process` also:
- calls the codec's set-control with 0xFF00001D first (0x8197d0b4);
- calls it with 0xFF00001A and the output `bufs` when both input and output are given
  (0x8197d180).

### 1.2 Decode call (H.264): `vddDecode_H264` (0x81f1b960)

The call is at 0x81f1bb20 (address load at 0x81f1bb08). The function is called from the
decode task `vdecRun` (0x81f1eec0, call at 0x81f1f08c).

The data comes from `vddAssembleDecodeUnit_H264` (0x81f1bf80), which is called through
the dispatcher 0x81f1c18c when ctx+36 = 2 (H.264):
- It reads the big-endian NAL length; the length size is ctx+76, which `vddStartDecoder`
  sets at 0x81f1926c.
- It rejects sizes ≤ 0 or ≥ 0x40000 ("%s Stream Error Nal Size=%d", 0x81f1bfe8–0x81f1c040).
- It stores the payload pointer, past the length prefix, in ctx+112, and the NAL length in
  ctx+116 (0x81f1c094–0x81f1c09c).
- Helper 0x81f1bee4 classifies the NAL header byte.

So **each `process` call gets exactly one NAL unit, with no start code** (H).

| Argument | Contents (decode) |
|---|---|
| handle | ctx+64 |
| inBufs | SP+8: `bufs` = &{ctx+112}, `numBufs` = 1, `bufSizes` = &{ctx+116} |
| outBufs | **NULL** (a6 = 0 at 0x81f1bb2c) |
| inArgs | SP+20: {16, NAL length, inputID = frame-info pointer (ctx+4), &{32}} |
| outArgs | SP+36: size 44, with +20 cleared beforehand |

Before the call, the driver writes into the frame-info struct (0x81f1ba18–0x81f1bab0):
- +20 = session counter ctx+12. This counter is incremented by every `vddStartDecoder`
  (0x81f19240).
- +24 = ctx+108.
- For H.264, the fixed bytes +13 = 3, +14 = 1, +15 = 0, +16 = 0. Read as MPEG-2-style
  picture_structure, progressive_frame, top_field_first and repeat_first_field, that means
  "frame picture, progressive, no TFF, no RFF". For MPEG-2 these bytes are copied from
  ctx+152..168. (H for the values, M for the meaning.)

After the call:
- The global counter 0x8191c878 is incremented.
- On error, the error is logged. Only bit 15 (fatal) aborts: return −7, with ctx+100 =
  extendedError (0x81f1bb48–0x81f1bbd0).
- On success: ctx+100 = 0, ctx+72 = 1, ctx+88 = length, ctx+20 = 1, and **ctx+4 = 0**.
  Clearing ctx+4 means the frame-info struct now belongs to the codec until it comes back
  as an outputID.
- Return value: 1 if outArgs+20 bit 0x200 is set, otherwise 0 (0x81f1bcd0). (H)

### 1.3 Fetch call: `vddGetPicture(ctx, flush, planes, &info)` (0x81f1b414)

The call is at 0x81f1b544 (address load at 0x81f1b530). Callers:
- `vdecRun` at 0x81f1f1d0, right after every decode call, with flush = the "EOS seen" flag;
- the stop path 0x81f1d3c0 at 0x81f1d464, with flush = 1 and info = NULL.

| Argument | Contents (fetch) |
|---|---|
| handle | ctx+64 |
| inBufs | **NULL** (b4 = 0 at 0x81f1b540) |
| outBufs | SP+16: `bufs` = the caller's 3 plane pointers, `numBufs` = 3, `bufSizes` = the caller's 3 sizes. When the scaler is active (ctx+192 ≠ 0), the driver's scaler buffers ctx+196..204 and sizes ctx+208..216 are used instead (0x81f1b4dc–0x81f1b504). |
| inArgs | SP+28: {16, sum of the 3 plane sizes, (not set), &{32}} |
| outArgs | SP+44: size 44, +20 cleared |

The 3 planes are `fb+8/+12/+16`, with sizes `fb+44/+48/+52`, of a tvo video frame buffer
that `vdecRun` took from `tvoGetVidBuffer` (0x81f562a8). See 0x81f1f180–0x81f1f1b8 and
0x81f1d448–0x81f1d47c. (H)

Sequence:
1. If flush ≠ 0, the driver calls `control(h, 5, NULL, NULL)` (0x81f1b490).
2. Activate, `process`, deactivate.
3. If `process` fails: ctx+100 = extendedError, return −4.
4. If bit 0x100 is clear: return −8 ("no picture").
5. If scaling: 0x81f687b8 scales or copies into the caller's planes (0x81f1b5e0).
6. If ctx+40 is 1 or 3: 0x81f1b1c0 processes `outputID+15/+16`.
7. `*info = outputID`, and the bit-11 flag goes to `outputID+17`.
8. If `outputID+20` ≠ ctx+12 (a picture from before the last restart): log
   "%s: Old picture discarded" and fetch again (0x81f1b670–0x81f1b6cc).
9. Return 0. (H)

The `info` argument is dereferenced even when it is NULL, at 0x81f1b668; this is
harmless. (H)

### 1.4 MPEG-2 path, for comparison (0x81f1c18c, call at 0x81f1c2cc)

- One input buffer holding the whole chunk;
- flags = {128}, which selects stream mode;
- inputID = 0;
- the driver reads +4, +8, +16 (bytes consumed in this mode) and +20 bit 0x40.

ctx+116 = +8 − +16 and ctx+120 = +16 (0x81f1c348–0x81f1c350). (H)

## 2. `control` (slot +0x28) and `algControl` (slot +0x0c)

Every driver call passes a NULL status pointer. Every call site is listed below; #42 has
the same 7 sites (address loads at 0x81ee4ac8, 0x81ee4b04, 0x81ee4b1c, 0x81ee548c,
0x81ee5978, 0x81ee6884 and 0x81ee70f8).

| Call | In | cmd | params | Conf. |
|---|---|---|---|---|
| 0x81f18a4c | `CreateDecoder` | 1 | 24 bytes from template 0x818cbf90: {24, 0, 0, 0, 0, 0} | H |
| 0x81f18a7c | `CreateDecoder` | 0x402 | params+20 → 60-byte table copied from 0x818cbfa8. It holds the ACPY/DMA helpers 0x819ce980, 0x819cfa48, 0x819cfa14, 0x819cea44, 0x819ce9f0, 0x81f9ae00 and 0x819cea2c, and the L2 addresses 0x3636c, 0x37680, 0x36300, 0x37740, 0x36350, 0x36364 and 0x36358 (0x37680 and 0x37740 are the 0xC0-byte boot sections 12 and 13). | H (contents), M (purpose) |
| 0x81f18aa4 | `CreateDecoder` | 0x403 | params+20 → {8, **0x81f17680**}: registers a callback (see below) | H |
| 0x81f19340 | 0x81f192c4 (no caller found) | 1 | template 0x818cc080: {24, 0, 0, 0, **2**, 0}; also sets ctx+108 = 1 | H |
| 0x81f19834 | 0x81f197c0. Called from `vddSetupDecoder` at 0x81f19e34, from 0x81f1acc0 at 0x81f1b15c, and after an I picture in trick mode at 0x81f1bc9c. | 1 | template 0x818cc068, with **+12 = output pitch**: ctx+92 (the picture width) when scaling, otherwise ctx+172 (the display width, 720 or 704). +16 = 0. Clears ctx+100/104/108. | H (values), M (+12 = pitch) |
| 0x81f1ac24 | 0x81f1abd4, on the stop path (0x81f1d510) | 3 | NULL | H |
| 0x81f1b490 | `vddGetPicture` when flush ≠ 0 | 5 | NULL | H |

What the codec layer's `control` (0x8197d6d4) does with each command (H for the dispatch):

| cmd | Action | XDM 1.0 name |
|---|---|---|
| 0 | Gets the config with 0x02000001 sub-id 6 and 0xFF00001C, then fills a 168-byte status block cached at inner+688 (0x8197d904–0x8197d984) | GETSTATUS ✓ |
| 1 | Compares `params+12` with the current value and sets it with 0x02000001 sub-id 6 if it changed; stores `params+16`, then calls 0xFF00001B (0x8197d844–0x8197d8fc) | SETPARAMS ✓ |
| 2 | Writes a current value into `params+12` (0x8197d7f8–0x8197d83c): a getter | RESET ✗ |
| 3, 4 | No-op (only the status copy) | SETDEFAULT ✓ (no-op) / FLUSH ✗ (no-op) |
| 5 | Inner command 0xFF000016 with argument 0 (0x8197d9c8). The driver uses it as "drain" before the last fetch | GETBUFINFO ✗ (M: flush/drain) |
| 0x401 / 0x402 / 0x403 | Inner commands 0xFF000007 / 0xFF00000B / 0xFF00000E with `*(params+20)` (0x8197d7a0–0x8197d7e8, 0x8197d98c–0x8197d9c4) | Ittiam extensions |
| other | No-op | — |

So XDM numbering holds for 0, 1 and 3, but not for 2, 4 or 5 (H). The driver never sends 0
(GETSTATUS); it takes the picture size from the host instead (see section 4).

**`algControl` (+0x0c)** = 0x8197bdfc returns 0 and does nothing. The driver never
references it (no mvk/mvkh load of 0x8198340c). **`algMoved` (+0x1c)** = 0x8197bcdc does
nothing and is not referenced either. (H)

**Callback 0x81f17680 (cmd 0x403)** has the signature `cacheOp(addr, bytes, mode)`:
- it rounds `bytes` up to 4 and works in chunks of up to 0x3FF80 bytes;
- mode 0: L1D invalidate (0x81fa73a0, register 0x01844048), then L2 invalidate (0x81fa62a0,
  0x01844018) for external addresses;
- modes 1 and 2: L1D writeback-invalidate (0x81fa6ea0, 0x01844030), then L2
  writeback-invalidate (0x81fa61a0, 0x01844010);
- modes 3 to 5: L1P invalidate (0x81fa6fa0, 0x01844020), then L2 invalidate;
- the L2 operation is skipped for internal addresses (below 0x80000000).

The mode meanings are M; the cache registers themselves are H.

## 3. Slots +0x2c and +0x30, and the second table

**+0x30 = 0x8197da74, "get version / select codec"** (H). It is called once, in
`CreateDecoder`: the address load is at 0x81f1894c and the call at 0x81f18ae8, as
`ext30(NULL, ctx+228, &createParams)`. It:
1. stores `createParams+240` (the stream type) into **table word 0** and into 0x81983598;
2. tail-calls the library object's function 0x8197e440 (through 0x81983460) on object
   0x81983448, with the buffer.

The driver then logs the text in ctx+228 as "Decoder Library Version: %s" and a second line
(0x81f18af0–0x81f18bfc).

**+0x2c = 0x8197da3c, "get DMA channel configuration"** (M). It is called once, through
the handle's own function table: `handle->fxns->+0x2c(handle, &buf)` at 0x81f18078–0x81f18080
in `initIDMA` (0x81f17f70). This is the only indirect fxns+44 load in the driver. The codec
layer forwards it to the inner control with command 0xFF00000A. The driver then:
- loops over a count at buf+4;
- for each entry, calls the helpers 0x819cea44, 0x819ce9f0, 0x81f9ae00 and 0x819cea2c with
  per-channel bytes from the buffer (0x81f18140–0x81f181ec).

**A second table, IDMA2-like, at 0x81983434** (5 words, filled from `.cinit` record
0x8197a6e8):

| Word | Value | Use by the driver |
|---|---|---|
| +0 | 0 | — |
| +4 | 0x8197bc34 | not used |
| +8 | 0x8197dac0 | `dmaGetChannelCnt`: used in `initIDMA` (0x81f17f8c) and in teardown (0x81f17980) |
| +0xc | 0x8197db04 | `dmaGetChannels(handle, recs)`: 0x81f18048 |
| +0x10 | 0x8197db3c | `dmaInit(handle, recs)`: 0x81f18340 (address saved at 0x81f18278) |

The word values are H; the TI IDMA2 slot names are M.

`initIDMA`:
1. allocates `count × 8` bytes of channel records (logs "Memory allocation failed 1" if that
   fails);
2. creates a 28-byte DMA handle per channel with 0x819cea6c;
3. checks that the DMA manager needs at most 23,552 bytes (0x81f9acd0, checked at 0x81f18208);
4. clears **0x17200–0x1CE00** and initialises it (0x81f9abc0, 0x819ceac0);
5. calls `dmaInit`. (H)

The string "acpy2 malloc error" suggests that the helpers are TI's ACPY2/DMAN-style
framework. (L)

## 4. Pictures: format, buffers, path to output

**Frame buffers** (H). `tvoAllocVidBuffers` (0x81f56628):
- allocates **10 frames**: the loop is at 0x81f5683c;
- each frame is one `MEM_alloc` of **1.5 × w × h** bytes, aligned to 128, from the tvo heap
  segment held in 0x8191e218. h = 576 if the requested height is above 480, otherwise 480.

Each frame is planar 4:2:0:

| Plane | Start | Size | Initial value |
|---|---|---|---|
| Y | base | w × h | cleared to 0 |
| U | base + Y | Y/4 | set to 128 |
| V | base + 5Y/4 | Y/4 | set to 128 |

The pointers go to the frame record at +8/+12/+16 and the sizes at +44/+48/+52. These are
exactly what `vddGetPicture` receives. The record also gets the pointers `Y + w`, `U + w`
and `V + w` at +20/+24/+28; their purpose is not known (L: second-field starts).

The tvo heap is created at init with **0x5EEC00 = 6,220,800 bytes = 10 × 720 × 576 × 1.5**
(0x81f56e24, stored at 0x81fa5b80). So the display buffers are 720×576 4:2:0 with pitch
720. (H)

**What the codec must write.** In the fetch call, the codec copies the picture into these
3 planes at the pitch set with SETPARAMS +12:
- the display width (720 or 704) when decoding directly;
- the picture width, into the driver's scaler buffers, when the picture size differs from
  the output size. 0x81f687b8 then scales into the 720-wide frame.

See `vddSetupDecoder` 0x81f19a8c–0x81f19e4c (ctx+172/176 = display size, ctx+180/184 = output
size, ctx+192 = scaling on) and the scaler setup 0x81f674ec. (M)

For H.264 the driver hard-codes the frame-info as "frame picture, progressive" (section
1.2). (M)

**There is no buffer-release protocol.** The display buffers belong to the driver; the
codec keeps its reference frames internally and only copies out. The only object whose
ownership passes back and forth is the frame-info struct used as inputID/outputID. (H)

**Picture size comes from the host, not the codec.** `vddStartDecoder` stores the width and
height arguments in ctx+92/96 (0x81f1918c, 0x81f191ac); the default is 720×480
(0x81f18cdc–0x81f18ce4). `vddSetupDecoder` rejects anything wider than 720 or taller than
576 (0x81f199c4–0x81f199f4). This is the check that dspload patch 1 raises to 800 on the
C16A image.

**Path to output** (M/L). `vdecRun` (0x81f1eec0):
1. takes a tvo frame (`tvoGetVidBuffer` 0x81f562a8, at 0x81f1f034) and a frame-info struct;
2. decodes (0x81f1f08c), then fetches (0x81f1f1d0);
3. on success, links the returned frame-info to the decoder context (0x81f1f2a8–0x81f1f2ac);
4. hands the frame on to A/V sync (`StartRefClk`/avSync, 0x81f1341c at 0x81f1f5e4) and the
   video-output queue (`tvoReturnReadyToEmpty`, "Get ready queue/Put empty queue").

This last stage was not traced in detail.

## 5. Memory requests and heaps

**Creation parameters** (H). These are built by `CreateDecoder` (0x81f18490) at SP+20,
248 bytes. The first 7 words match the XDM `IVIDDEC_Params` layout.

| Off | Value | XDM meaning |
|---|---|---|
| +0 | 248 | size |
| +4 | 576 | maxHeight |
| +8 | 720 | maxWidth |
| +12 | 30 | maxFrameRate |
| +16 | 10,800,000 (0x00A4CB80) | maxBitRate |
| +20 | 1 | dataEndianness = BYTE |
| +24 | 1 | forceChromaFormat = YUV_420P |
| +28 | **16** for H.264, 0 for MPEG-2 | Ittiam extension (M: maximum reference frames or DPB size) |
| +240 | **2** for H.264, **3** for MPEG-2 | stream type; also written to table word 0 at 0x81f185ec/0x81f1861c |

`CreateDecoder` accepts only type 1 (MPEG-2) and type 2 (H.264); anything else returns −2
(0x81f184e0, 0x81f18640).

**Request sequence** (H):
1. `algNumAlloc` (0x8197bcd4) **returns the constant 200**. The driver allocates 200 × 20 bytes
   of `IALG_MemRec` (0x81f18690).
2. `algAlloc(params, NULL, memTab)` (0x8197be40) clears the 4000 bytes, then fills:
   - rec 0: 12 bytes (the handle object). It and rec 1 use the template at 0x819835a0:
     alignment 128, space 17 = IALG_EXTERNAL, attrs 1 = PERSIST.
   - rec 1: 864 bytes (the inner object).
   - rec 2: from library command 0xFF000001: 2200 bytes, alignment 128, EXTERNAL, PERSIST
     (0x8197e910).
   - rec 3 onwards: from 0xFF000005 (0x8197ec3c), which is codec-specific.
3. The count comes from 0xFF000004 (0x8197e968): `3·X + D + 8`, where:
   - X is returned by a function pointer read at run time from 0x819d7580;
   - D is the count function (+32) of the codec descriptor that 0x81980bb4 selects by stream
     type.

   `algAlloc` returns that count + 3.
4. It forces every EXTERNAL record to an alignment of at least 128 and size ≥ alignment
   (0x8197c06c–0x8197c1c0).
5. The sizes are computed inside the library from the parameters above (maxWidth, maxHeight,
   +28, chroma format). **They could not be read statically.**

**`vddAllocAlgMem` (0x81f17aec) places each record by `space` and `attrs`** (H):

| Record | Goes to | Limit | Log name |
|---|---|---|---|
| attrs = 2 (WRITEONCE) | **skipped** (no base) | — | — |
| space 16 or 17 (external) | `MEM_alloc(seg *(0x8191e214), size, align)`, then cleared | heap | "Ext" |
| space ≤ 5, attrs 0 (SCRATCH) | bump allocator from **0x500** | **0xFD00** (63,488 bytes) | "Scratch" |
| space ≤ 5, attrs 1 (PERSIST) | bump allocator from **0xFE00** | **0x17200** (29,696 bytes) | "State" |
| any other space or attrs | skipped | — | — |

On failure the driver logs "%s:(n=%d) Unable to alloc mem size=%dKB" and "Heap(%d) %s".
In every case it logs "%s: Type %s = %dKB" and "Type %s used=%d Bytes, unused=%d Bytes" at
level 30 (0x81f17e60–0x81f17f44). Those log lines would give the real sizes from the car.

The internal regions lie in 0x400–0x1CE00. In the image this range is two boot sections
filled with 0xDDDDDDDD (free RAM). (H)

**Heaps** (H). The init function 0x81fa5a80 creates two heaps:
- **vdecHeap**: `MEM_alloc(seg *(0x819dc528), 0xC80000, 128)`, turned into a segment by
  0x8199a320 (M: `MEM_define`-like). The segment ID is stored in **0x8191e214**
  (0x81f20d28, stored at 0x81fa5b74). That is **12.5 MB**.
- **tvo frame heap**: 0x5EEC00 bytes, ID in **0x8191e218**.

vdecHeap is also used by other modules: references at 0x81f3f168–0x81f3f7cc, with their own
"%vdecHeap:%s" string, and at 0x81f8fff0/0x81f900bc. Only one video decoder exists at a
time: a type change destroys the old one with 0x81f178f0 before `CreateDecoder`.

How much of the 12.5 MB Ittiam's H.264 decoder takes is **unknown**. With +28 = 16, a full
720×576 DPB alone would be about 10 MB (L).

## 6. What makes a swap harder than "replace 13 words"

1. **The IDMA2 table (0x81983434) and slot +0x2c are called with the codec handle** (H).
   - `initIDMA` and teardown call `dmaGetChannelCnt`, `dmaGetChannels(handle)`,
     `fxns->+0x2c(handle)` and `dmaInit(handle)` unconditionally.
   - A replacement H.264 handle given to Ittiam's IDMA2 functions would be misread.
   - The wrapper must therefore also patch those 5 words (the `.cinit` record at 0x8197a6e8),
     and route them by handle.
   - It must also return a count the driver can handle. A count of 0 leads to an 8×0-byte
     allocation whose NULL result is treated as fatal (0x81f18030).
   - The current pass-through shim does not touch this table. That is fine for pass-through,
     but not for a replacement.
2. **Table word 0 is a global variable of the codec layer, not `implementationId`** (H).
   - It is written by `CreateDecoder` before `algNumAlloc` (3 or 2), by `algAlloc`
     (0x8197bfe4) and by +0x30, from `params+240`.
   - It is read in `process` (`*handle->fxns == 9`, at 0x8197d004/0x8197d018) and used to
     pick the codec.
   - The table must stay at 0x81983400 with word 0 writable. `CreateDecoder` writes
     `handle->fxns = 0x81983400` itself (0x81f1879c).
3. **Routing must be decided at creation** (H).
   - The driver has a single table for MPEG-2 and H.264.
   - A wrapper can tell them apart by `params+240` (2 = H.264) or by table word 0.
   - Because the driver sizes the handle object from the wrapper's own rec 0, the wrapper can
     keep a per-handle "mine or Ittiam's" flag.
4. **inputID/outputID are driver pointers** (H).
   - The decoder must return, as `outputID`, exactly an `inputID` it received.
   - The driver dereferences it (+17, +20) and compares the session ID at +20.
   - One frame-info struct is attached per NAL call. The decoder has to keep the ID of the
     NAL that started the picture, in display order, and return it once.
5. **One NAL per call, and a fetch after every NAL** (H).
   - The decoder sees a separate call for each slice, SPS, PPS and SEI. NALs have no start
     code, and the length prefix is already removed.
   - The fetch call must be cheap when nothing is ready: just clear bit 0x100.
   - It must also drain on `control(5)` when the stream stops.
6. **Output is copied into the driver's I420 planes** at the SETPARAMS +12 pitch, and is
   always "progressive frame" for H.264 (H/M).
   - Pictures wider than 720 go through the driver's scaler (0x81f687b8), which costs DSP
     time.
   - CarPlay at 800×480 would take that path, as Android Auto presumably does today; this
     needs dspload patch 1.
   - The decoder writes the picture as delivered, cropping included.
7. **The driver's own SPS parser has no High-profile branch** (H).
   - `ParseAVCCData` (0x81f1a640) calls 0x81f1a20c. That parser reads `profile_idc`,
     constraint bits, reserved bits, `level_idc`, the SPS ID, then directly
     `log2_max_frame_num`, … `frame_mbs_only_flag`.
   - The `chroma_format_idc`, bit-depth and scaling-matrix fields of `profile_idc` 100 are
     not skipped.
   - It keeps only `frame_mbs_only_flag`, in 0x8191c874. That value feeds the picture
     structure that `vddSetupDecoder` reports (0x81f19944–0x81f19998).
   - With a High SPS that value is read from the wrong bit. It is probably harmless, but it
     must be patched or checked in the car.
8. **The 0x402/0x403 extensions and activate/deactivate** (M).
   - A replacement can ignore 0x402 and 0x403, but must not fail on them; the driver does not
     check `control`'s return here.
   - `algActivate`/`algDeactivate` are called lazily and are serialised by the semaphore in
     0x8191c848 (wrappers 0x81f19378 and 0x81f19440). The scaler (0x81f1c468) and other users
     share that semaphore.
   - So internal scratch may be overwritten between calls: the standard xDAIS rule.
9. **The internal memory budget is fixed and small** (H):
   - 62 KB Scratch and 29 KB State;
   - spaces other than 0–5 and 16/17, and WRITEONCE records, are silently not allocated
     (base = 0).
10. **Errors** (H): use XDM bits in `extendedError`. Bit 15 makes the driver drop the decode
    (return −7). The low 7 bits index Ittiam's name table, so 0 gives clean logs.

## 7. Cross-check in the #42 image

Same layout, same constants, shifted addresses (H):

| Item | C13 | #42 |
|---|---|---|
| IALG/XDM table / IDMA2 table | 0x81983400 / 0x81983434 | 0x81973f80 / 0x81973fb4 |
| CAL `process` / `control` | 0x8197cfe0 / 0x8197d6d4 | 0x8196db60 / 0x8196e254 (same offsets: 470, 462, 1768, 2062, 1820, 1852; flags 128/256; outArgs +4…+40) |
| `algNumAlloc` = 200, `algControl` = no-op | 0x8197bcd4, 0x8197bdfc | 0x8196c854, 0x8196c97c |
| +0x2c / +0x30 | 0x8197da3c / 0x8197da74 | 0x8196e5bc / 0x8196e5f4 (same code) |
| `CreateDecoder` control 1 / 0x402 / 0x403 | 0x81f18a4c / 0x81f18a7c / 0x81f18aa4 | 0x81ee4c04 / 0x81ee4c34 / 0x81ee4c58 |
| Cache callback / `initIDMA` (fxns+44 call) | 0x81f17680 / 0x81f18078 | 0x81ee3840 / 0x81ee4238 |
| Fetch: control(5) / `process` load | 0x81f1b478 / 0x81f1b530 | 0x81ee70f8 / 0x81ee71b0 (16/44/256/3 identical) |
| H.264 decode / MPEG-2 decode `process` load | 0x81f1bb08 / 0x81f1c2b4 | 0x81ee7794 / 0x81ee7eac |
| ISRAM regions 0x500 / 0xFE00 / 0x17200 (23,552) | 0x81f17b1c… | 0x81ee3cdc, 0x81ee3cf0, 0x81ee43c0 |
| vdecHeap 0xC80000 / tvo heap 0x5EEC00 | 0x81f20d48 / 0x81f56e44 | 0x81eec4c8 / 0x81f19a24 |

## 8. Still unknown

- **The exact memory requests** (count and sizes). They are computed at run time by the
  library from the creation parameters. The quickest way to get them:
  - in the car, the "Type Ext/Scratch/State" log lines at debug level 30;
  - or a shim that logs `memTab` after `algAlloc`.
- **How full vdecHeap is**, and what else allocates from it while video runs.
- The meaning of the inner commands 0xFF0000xx, and therefore the exact semantics of
  control 5, control 2 and slot +0x2c's buffer layout.
- **outArgs+12** (the picture-type codes) and the flag bits 0x40, 0x200 and 0x400. Only the
  driver's use of 0x200 (EOS) and 0x100 is certain.
- The second-field pointers at frame record +20..+28.
- The tvo → video-port output path past `vdecRun`.
- Whether 0x81f192c4 (SETPARAMS with +16 = 2) is reachable: no caller was found.
- The supported C16A image (2,363,004 bytes) has not been examined. Run
  `dm642img.py caltable` on the user's dump, and check that the IDMA2 table follows the IALG
  table at +0x34.
