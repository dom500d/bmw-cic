# Can a High-profile H.264 decoder replace BMW's on the CIC DSP? (feasibility spike)

Date: 2026-12-14. Inputs:
- two user-posted `dvd_dm642.bin` images, from upstream issues #42 (2,026,684 bytes) and
  #50 (2,356,132 bytes, CIC software C13). They are kept only in `out/dspdumps/` and are
  never committed.
- upstream issue #20, the in-car CarPlay test.
- the tools in `tools/dsp/`.

The supported 2,363,004-byte image has not been looked at yet. Run
`dm642img.py caltable` on the user's own dump when it is available.

## Why this is needed

CarPlay (through the Carlinkit dongle) sends H.264 **High** profile: CABAC, 8x8 transform,
4 reference frames. The dongle does not lower the profile. BMW's DSP decoder is Ittiam's
`IS_H264_MP_Dec_C64x`, a **Main**-profile decoder:
- The only H.264 stream types it knows are `ITT_DEC_STR_H264_MP` and `_BP`.
- The CABAC tables are present.
- There are no 8x8-transform tables, error codes or strings.

In the car it fails with `0x0818` = `ERROR_REFIDX_ORDER_T`, entry 24 of its error table.

## Result

| Question | Answer | Confidence |
|---|---|---|
| Is there a clean place to plug in our own decoder? | **Yes.** It is a 13-word function table. | High |
| Is the interface documented? | **Mostly.** It is TI xDAIS IALG plus XDM-style `process`/`control`. | High for IALG, medium for the extra slots |
| Is there memory for it? | **Probably.** It would replace Ittiam's decoder, not run beside it. | Medium. The heap size has not been read yet. |
| Can it run in real time? | **Unknown, and this is the main risk.** The budget is tight at 30 fps; a lower frame rate helps a lot. | Low |

### 1. The seam: the codec layer's function table

BMW's video-decoder driver (`vddSelectDecoder`, `vddSetupDecoder`, `vddStartDecoder`,
`vddAssembleDecodeUnit_H264`, `vddGetPicture`, `vddAllocAlgMem`, in task
`tskVideoDecode`) never calls Ittiam's code directly. It only goes through a table of 13
function pointers in RAM. The C runtime fills the table at boot from a `.cinit` record.

| Slot | Function | How BMW's driver uses it |
|---|---|---|
| +0x00 | implementationId | 0 |
| +0x04 / +0x10 | algActivate / algDeactivate | around every `process` call (xDAIS rule) |
| +0x08 | algAlloc | gets the memory requests: the count from +0x20, 20-byte IALG_MemRec each |
| +0x14 | algFree | teardown |
| +0x18 | algInit | after `vddAllocAlgMem` has allocated the requests from `vdecHeap` |
| +0x1c / +0x0c | algMoved / algControl | not traced yet |
| +0x20 | algNumAlloc | number of memory requests |
| +0x24 | process | 5 arguments (handle, inBufs, outBufs, inArgs, outArgs) in A4/B4/A6/B6/A8. inArgs begins with size = 16. It is called with input to decode, and with input = NULL and outBufs set to fetch pictures (`vddGetPicture`). |
| +0x28 | control | several call sites |
| +0x2c, +0x30 | Ittiam extensions | not traced yet |

| Image | Record | Table |
|---|---|---|
| #50 (C13) | `.cinit` record at 0x8197a6a8 | table at 0x81983400 |
| #42 (older) | record at 0x8196b2d0 | table at 0x81973f80 |

The layout is the same in both. `tools/dsp/dm642img.py caltable IMG` finds it.

**What this enables:**
- `dspload` already builds a patched DSP image at install time. It can also:
  1. add one boot-table section with our code;
  2. point the 13 words at our wrappers.
- The wrappers handle H.264 themselves and pass every other stream type (MPEG-2 DVDs,
  MPEG-4, ...) to the original codec layer.
- BMW's firmware keeps doing everything else: the IPC with the SH4, A/V sync,
  scaling/video port and AAC audio.
- The same patch also gives a safe first experiment: wrappers that only forward and count.

### 2. Memory

- **SDRAM** starts at 0x80000000 and is at least 32 MB (the image reaches 0x81ff2990).
  - The static image only occupies about 0x81894300–0x81ff2990.
  - The ~24.6 MB below it is presumably the run-time heaps: `vdecHeap`, video frame
    buffers and the stream ring.
  - 0x819f30e0–0x81ec0000 (~4.8 MB) is not loaded at boot, but it may be `.bss` or heap.
- **Internal L2 SRAM:** about 220 KB of 0x0–0x37800 is used by fast code and data. The
  codecs also request internal scratch (`MEM_ALLOC_ISRAM_T`). Fast decoder kernels need L2.
- **What a High-profile decoder needs at 720x480** (rough figures):
  - a DPB of about 5–6 frames of 518 KB (4 reference frames plus the current one) ≈ 3 MB;
  - code of a few hundred KB;
  - tens of KB of internal scratch.

  The memory requests go through the same IALG path. Ittiam's H.264 decoder would no longer
  allocate its own, and its code space (roughly 0x8191e280–0x81965260) would no longer be used.
- **Not yet known:** the size of `vdecHeap` and how much of it is free.
  - Off the car: read the DSP/BIOS MEM configuration in Ghidra.
  - In the car: the firmware logs `Heap(%d) %s` / `vdecHeap:%s`, and cicaalive's debug
    level 10 passes these messages up.

### 3. Speed (the main risk)

These are estimates, not measurements. TI's public H.264 user guides (SPRUEB0, SPRUEA1)
give no cycle tables, and no published C64x cycles/MB figure for CABAC was found.

- **Today:** Ittiam's tuned decoder runs Android Auto's 800x480 at 30 fps.
  - That is 1500 MB × 30 = 45,000 MB/s of Baseline/CAVLC video.
  - DSP load is 60–100%, measured in the car; see `docs/ARCHITECTURE.md`.
  - At 600 MHz that is roughly 8,000–13,000 cycles per macroblock for the whole DSP,
    audio and output included. The CIC's actual DM642 clock (500, 600 or 720 MHz parts
    exist) has not been confirmed.
- **CarPlay at 720x480** (the dongle accepts it, per upstream #20):
  - 1350 MB per frame;
  - 40,500 MB/s at 30 fps, 27,000 at 20 fps, 20,250 at 15 fps.
- **High profile costs more per macroblock than Baseline/CAVLC.** CABAC parsing, 8x8 intra
  prediction and more references all add work.

  Example: suppose a new decoder is as well optimised as Ittiam's and costs 1.5× more per
  macroblock on this content. It would then need about 1.35× today's load at 30 fps (over
  budget), but about 0.9× at 20 fps.
- **The frame rate is the main lever.**
  - The dongle's open command carries a frame-rate field, which node-carplay sends.
  - Whether the iPhone honours a low value has not been tested.
  - CarPlay screens are mostly static, which favours cheap skipped macroblocks.
- **The decoder must be hand-optimised C64x code.** A plain-C port (ffmpeg-style) compiled
  for C64x would be several times too slow; its motion compensation, inverse transforms,
  deblocking and CABAC need intrinsics or assembly.
- **Licensing:**
  - ffmpeg is LGPL;
  - the JM reference decoder is too slow;
  - OpenH264 (BSD) may not cover High profile.

  The choice of starting point needs a licence check against this project's PolyForm
  Noncommercial licence.

## Next steps (in order, no extra hardware)

1. **Talk to upstream first.** The maintainer (issues #20/#50) is "reworking the DSP" for
   CarPlay. They may already have used this seam.
2. **Finish the interface map** (days, off-car, in Ghidra). It needs:
   - the in/out structure layouts for `process` and `control`;
   - how pictures come out and are released (`vddGetPicture`);
   - which control commands the driver sends;
   - slots +0x2c and +0x30;
   - the `vdecHeap` size and the ISRAM budget.
3. **A pass-through shim** (about 1–2 weeks):
   - Build 13 forwarding wrappers with TI's free C6000 compiler.
   - Teach `dspload` to add the section and patch the `.cinit` words, and test the image
     build on the bench.
   - In the car, Android Auto must behave exactly as before, and the wrappers report call
     counts and time per `process` call.

   That proves code injection works and gives the **real** decode budget. It is
   low-risk: a CIC reboot always restores the stock DSP image.
4. **A performance experiment off the car:**
   - compile a candidate High-profile decoder for C64x;
   - run it on recorded CarPlay streams in a cycle-level simulator, such as tic6x-emu
     (C64x+, approximate) or TI's old CCS simulator;
   - get cycles per macroblock.
5. **Go or no-go**, on the numbers from steps 3 and 4.

## Progress (2026-12-14, steps 2 and 3)

### Interface map (step 2), from the C13 image unless noted

- **DSP clock: probably 500 MHz, not 600.**
  - DSP/BIOS's `CLK_gethtime` (0x81999ec0) computes `ticks × 62,500 + timer0.CNT`.
  - The DM642 timer runs at CPU/8, so a 1 ms BIOS tick means a 62.5 MHz timer and a
    500 MHz CPU.
  - So the budget above shrinks: Android Auto today is about **6,700–11,100 cycles per
    macroblock** for the whole DSP, not 8,000–13,000.
- **`process` (slot +0x24) has two uses:**
  - decode, with input, from `vddAssembleDecodeUnit_H264`;
  - fetching a picture, with inBufs = NULL and an output descriptor, from `vddGetPicture`.

  Each call is wrapped in `algActivate` / `algDeactivate` (slots +0x04 / +0x10). The
  inArgs struct starts with size 16.
- **Memory requests** go through `vddAllocAlgMem`. It calls DSP/BIOS `MEM_alloc`
  (0x8199ad80) with the heap ID held in a global (0x8191e214) and each request's
  size and alignment.
- **Log function** (0x81f96b80): `log(level, fmt, ...)`, with level in A4 and the format
  and values on the stack from SP+4. Its messages reach `cicaalive.log`.
- **Memory layout:**
  - the stack is at 0x819a85a0 (20 KB);
  - the C global-data pointer (DP) is 0x819dc200;
  - `.cinit` is at 0x81970e00 (1164 records);
  - the heap table is built at run time, so heap placement has not been read statically.
- **Still open:**
  - the layouts of the in/out structures, beyond what the call sites show;
  - the control command IDs;
  - slots +0x2c and +0x30;
  - how big `vdecHeap` is and where it lies.

### Pass-through shim (step 3): built and tested off the car

- **`tools/dsp/shim/passthru.S`** has 12 wrappers. `process` is timed, and decode and
  fetch calls are counted separately, with an `AAPSHIM` log line every 256 calls.
- **`build_shim.py`** finds every address in the image and checks its output. It
  builds for both upstream images:
  - the code goes at 0x81ebfb00, the top of the unreferenced 4.9 MB gap;
  - the shim is 928 bytes;
  - the payload is 1,100 bytes.
- **`dspload` changes:**
  - it applies an optional payload (`/mnt/hbdebug/aap/dspshim.bin`) after its patches,
    checking every old word and that the new section doesn't overlap the image, and
    skipping cleanly on any mismatch;
  - `on` now accepts a larger image if it is a valid boot table with the same entry
    point.
- **Installer:** it copies the payload from `AAP/` on the stick, and removes it when the
  stick has none.
- **Bench, 10 of 10 tests pass:**
  - `dspshim` runs the shim in a cycle-level C64x simulator; delay-slot mutations are
    caught;
  - `dspload_shim`;
  - the installer test's runs 3 and 4.

**Before the car test:**
1. The user's own `dvd_dm642.bin`, from the dump stick. `dspload` only accepts the
   2,363,004-byte image.
2. An SH4 build of the changed `dspload`, which needs QNX Momentics 6.3.
3. Then, in the car, look for the `AAPSHIM dec` lines in `cicaalive.log` while Android
   Auto runs. Their average is the real per-frame decode time of Ittiam's decoder.
