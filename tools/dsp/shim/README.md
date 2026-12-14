# DSP pass-through shim (experimental)

This is step 3 of `reports/DSP decoder swap feasibility.md`. Our own code runs on the DSP
between BMW's video driver and Ittiam's codec layer. It forwards every call unchanged
and measures how long each `process` call takes. It proves that code injection works,
and it measures the real decode-time budget before anyone writes a decoder.

## How it works

- BMW's driver reaches the codec layer only through a 13-word function table. The
  C runtime fills it at boot from a `.cinit` record.
- `build_shim.py`:
  - assembles `passthru.S` for a free spot in DSP memory;
  - adds it as one new boot-table section;
  - points 12 of the record's words at the wrappers. Word 0, `implementationId`, stays.
- Each wrapper counts its calls and jumps to the original.
- `process` is also timed with the firmware's own `CLK_gethtime`.
  - Decode calls (with input) and picture fetches (input = NULL) are counted separately.
  - Every 256 calls of a kind it logs one line through the firmware's log function:

    ```
    AAPSHIM dec n=256 sum=... max=... t=... (62.5 MHz ticks)
    AAPSHIM get n=256 sum=... max=... t=...
    ```

  - The driver calls `process` once per NAL unit and fetches a picture after each
    (`reports/DSP codec interface map.md`). So the average decode time per call,
    sum/256 ticks (62.5 ticks = 1 µs), is per NAL. For Android Auto that is close to
    per frame.
  - `t` is the clock at the moment of logging. So for two lines of the same kind,
    `sum / (t2 - t1)` is that kind's share of DSP time. dec + get together is the codec's
    load, the budget a replacement decoder must fit into.
  - On a 500 MHz DSP, one tick is 8 CPU cycles. The 500 MHz figure is inferred from
    the timer period of 62,500 per 1 ms tick.

Everything image-specific is found in the image itself. The same tool works on every CIC
build we have seen (C13, older ones and, presumably, C16A):
- the table: `dm642img.py caltable`;
- `CLK_gethtime`: by its code;
- the log function: by which code address is built next to known log messages;
- the free spot: the top of the largest gap that nothing references.

## Use

```
python3 tools/dsp/shim/build_shim.py /path/to/dvd_dm642.bin out/shim/car.bin --payload out/shim/dspshim.bin
```

- `out/shim/car.bin` is the whole patched image, with `car.lst` as the shim's disassembly
  at its final address. It is for inspection on the PC. It contains BMW code, so keep it
  in `out/`.
- `out/shim/dspshim.bin` is what the car needs. It holds only our code and the words to
  change, and no BMW bytes.

For the car:
1. Put `dspshim.bin` into the `AAP/` folder of the normal install stick.
2. The installer copies it to `/mnt/hbdebug/aap/`.
3. `dspload patch` applies it to the car's own image after the usual 3 patches.
   - It checks every word's old value and that the section lands in free memory.
   - On any mismatch it logs `SHIM_SKIPPED ...` and builds the plain image.
4. To remove the shim, install again from a stick without `dspshim.bin`.
5. A CIC reboot always restores the stock DSP image, because the link lives in RAM.

The results are in `cicaalive.log` (with `logs.on`), as the `AAPSHIM` lines.

**What the car test still needs:**
- **Your car's own `dvd_dm642.bin`**, from the dump stick. `dspload` only accepts the
  2,363,004-byte C16A/C1A image, so a payload built from another version is skipped.
- **An SH4 build of the new `dspload`.** It supports the payload and accepts the larger
  image in `on`. Building it needs QNX Momentics 6.3 (see the README's build section).

## Tests (bench)

- `dspshim`: `passthru.S` runs in a cycle-level C64x simulator (`bench/tools/c6x_sim.py`)
  against fake firmware functions.
  - It checks argument pass-through, return values, B3/B15 and callee-saved registers,
    survival of clobbered scratch registers, and the decode/fetch statistics and log
    windows.
  - The simulator models load and branch delay slots, so a missing NOP reads a stale
    register and fails. Mutations (a shortened branch slot, a missing argument reload, an
    inverted condition, an early register read) are all caught.
- `dspload_shim`: `dspload` with synthetic payloads.
  - A valid one is applied exactly like the Python reference.
  - A wrong old value, an overlapping section or another image's payload is skipped, and
    the output stays byte-identical to the plain image.
  - `on` accepts the larger image and refuses a truncated one.
- `installer`: runs 3 and 4 install and then remove a payload, with one reboot each.

Not covered: the real DSP. The memory spot is the main assumption. Nothing in the image
points into that gap, but a heap built at run time could still use it.
