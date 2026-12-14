# Building for the CIC without QNX Momentics (open-source toolchain)

This folder builds QNX 6.3 SH4 programs and libraries for the CIC with GNU tools on macOS (or
Linux). It builds `dspload`, `cicaalive` and `libcicaa.so` (with mbed TLS, as `tools/build.py`
does). Nothing from QNX is included or needed. The pieces that would normally come from QNX's
SDK are small, and they are written here from QNX's documented API plus what the upstream
(QNX-built) binaries show.

| Piece | Here | What it is |
|---|---|---|
| Compiler | GCC 16.2, target `sh4le-elf`, C only | SH4 little-endian code generator. QNX uses the standard GCC SH calling convention. |
| Assembler, linker | GNU binutils 2.47, target `sh-unknown-nto-qnx6.3.0` | Keeps the QNX Neutrino SH linker mode (`shlelf_nto`, base 0x08040000). |
| Headers | `include/` | Only what the sources use. Values are checked against upstream binaries. Each header notes its evidence. Examples: `O_CREAT` 0x100, `O_TRUNC` 0x200, `PROT_READ`/`PROT_WRITE` 0x100/0x200 (not Linux's 1/2), `MAP_SHARED` 1, `CLOCK_MONOTONIC` 2, `SIGBUS`/`SIGSEGV`/`SIGPIPE` 10/11/13, 16-byte `struct sigaction`, `si_addr` at offset 20, 8-byte mutex and condvar with QNX's static initializers. |
| `libc.so.2` | generated from `libc.syms` | A link-time stub with names only; the car's real `libc.so.2` is used at run time. Data objects have their real sizes (`_Stdout` 80, `errno` 4) for copy relocations. |
| `libusbdi.so.2`, `libasound.so.2` | generated from `libusbdi.syms`, `libasound.syms` | The same for io-usb's and io-audio's client libraries: exactly the functions upstream `libcicaa.so` imports, sonames as its NEEDED entries. |
| USB and audio API | `include/sys/usbdi.h`, `include/sys/asoundlib.h` | Only the types, fields and constants `libcicaa` uses, each read from upstream `libcicaa.so` (table below). Bytes nobody uses are anonymous padding; sizes and offsets are enforced at compile time. |
| Start-up | `crt/crt1.S` (our code) | The same sequence as QNX's crt1 (`__set_fpscr(0xc0000)`, `_init_libc(argc, argv, envp, auxv, exitf)`, `exit(main())`), read from upstream binaries. |

## Use

```
python3 tools/qnxsh/build.py [--ref out/upstream112/x/AAP]
    # -> out/qnxsh/dspload, out/qnxsh/cicaalive, out/qnxsh/libcicaa.so
```

Every build is checked:
- ELF32 SH with SH4 flags, not SH-4A;
- programs: type EXEC, interpreter `/usr/lib/ldqnx.so.2`, first LOAD at 0x08040000;
- `libcicaa.so`: type DYN, soname `libcicaa.so`, no interpreter, no text relocations;
- NEEDED exactly as upstream, in upstream's order (`libcicaa.so`: `libusbdi.so.2`,
  `libasound.so.2`, `libc.so.2`);
- every import listed in a `.syms` file;
- page-aligned LOAD segments.

With `--ref`, each output is also compared with the QNX-built binary of the same source:
- its imports;
- for `libcicaa.so`, its exported symbols (must be identical: the plugin `dlsym()`s the
  `cicaa_*` API);
- the constant arguments at every library call (`callargs.py`). Those come from QNX's
  headers in both builds, so they must agree even though the compilers differ.
  `callargs.py` reads PIC code too: `bsrf` calls through the PLT, and calls and tail calls
  through GOT slots (QNX's GCC 3.3 used both).

Against upstream 1.1.2 `dspload`, the header, interpreter and needed list are the same, and
the constant call arguments are the same. The imports differ only as expected:
- `memcpy` is ours: the DSP shim code uses it;
- upstream's `atexit` came from QNX's `.fini` handling;
- upstream's `puts` came from GCC 3.3 rewriting `printf("..\n")`;
- upstream's `stat` came from the old size check.

`cicaalive`: imports the same except upstream's `atexit`. One call-argument line remains:
upstream's `memset(.., 72)` and `memset(.., 592)` are `sizeof(aring_hdr)` and
`sizeof(ring_hdr)` in `live.inc`; ours calls the same memsets through a register loaded in
the function prologue, too far back for the scanner. Our extra `memset(.., 48)` was not
traced to its source line. It is probably GCC 16 merging zero stores into one call, as
found in `libcicaa` (below).

## libcicaa.so

Built from the same sources, flags and mbed TLS patch as `build_libcicaa()` in
`tools/build.py` (the patch is applied by its `patched_sources()`, to copies in
`out/qnxsh/libcicaa/patched`), with `-fPIC`, linked `-shared -soname libcicaa.so -z defs
-z now -z text` with 4 KB pages against the three stubs. Changes to the flags, each so that
GCC 16 does what QNX's GCC 3.3.5 did:

| Flag | Why |
|---|---|
| `-mdalign` | QNX aligns 64-bit types to 8 bytes. Upstream allocates `calloc(1, 216)` for `mbedtls_sha512_context` and `calloc(1, 392)` for `mbedtls_gcm_context`; GCC 16 without `-mdalign` gives 212 and 388. With it, every constant `calloc` size matches. Not used for `dspload`/`cicaalive`: no 64-bit type crosses their interfaces, and their output stays byte-identical. Code added to them later that passes `long long` to libc (e.g. `printf("%lld")`) needs it. |
| `-D__unix__ -D__unix` | QNX's compiler predefines them. mbed TLS then uses `clock_gettime(CLOCK_MONOTONIC)` in `mbedtls_ms_time()`, as upstream does. |
| `-U__has_builtin` | GCC 3.3 had none, so mbed TLS used its portable C for clz/ctz. GCC 16 would call `__clzsi2`/`__ctzsi2`, which only a non-PIC libgcc provides here. |
| `-fno-isolate-erroneous-paths-dereference` | GCC 16 would replace a provable NULL dereference with `abort()`; GCC 3.3 did not. |
| `-fno-builtin` (all builds) | Small constant `memset`/`memcpy` stay library calls. QNX's GCC 3.3 expanded some inline and others not, so a few sizes appear on one side only (below). |

GCC helper routines: upstream imports `__udivsi3_i4`, `__udivdi3_i4` and `__movstrSI12_i4`
from QNX's `libc.so.2` and links `__lshrdi3` statically. Here, the objects' calls to
`__udivdi3` are renamed to `__udivdi3_i4` and imported from `libc.so.2` like upstream (same
C ABI: upstream's `mic_ms()` passes the dividend in r4:r5 and the divisor in r6:r7, and
takes the result from r0:r1). `__udivsi3_i4i`, `__movmemSI12_i4` and `__lshrdi3` come from
our `libgcc.a`; those members have no relocations, so they are safe in a shared object
(`-z text` would fail otherwise), and `--exclude-libs ALL` keeps them local.

Result against upstream 1.1.2 `libcicaa.so`:
- ELF header, type, soname and NEEDED (in order) the same.
- Exports: the same 610 symbols. That is the 23-function C API (`cicaa_*`, `aa_*`, `av_*`)
  and 587 `mbedtls_*` functions. Upstream also exports `__lshrdi3` (static libgcc) and the
  linker symbols `_init`, `_fini`, `_btext`, `_DYNAMIC`... These are ignored in the comparison.
- Imports: ours are a subset of upstream's. Only upstream imports `__movstrSI12_i4` and
  `__udivsi3_i4` (above). It also imports `puts`/`putchar`, from GCC 3.3 rewriting `printf`
  in the self-tests. Its `strncmp` is in `mbedtls_version_check_feature()`: the feature list
  is empty in this configuration, and GCC 16 folds the function to `return -2`.
- Constant call arguments: all the QNX API calls agree. Examples:
  `usbd_setup_bulk` 2/5 and 16384, `usbd_setup_vendor` 0x40, `usbd_parse_descriptors` 5,
  `usbd_alloc` 16384/16448, `snd_pcm_open` (0, 1, 1), `snd_pcm_plugin_prepare` 0/1,
  `open` 0x109/0x301 with 0644/0600, `shm_open` 0x102 0666, `mmap` 0x300, `mkdir` 0755,
  `clock_gettime` 0/2, `pthread_attr_setdetachstate` 1, `pthread_attr_setstacksize`
  0x80000, `__udivdi3_i4` divisor 1000.
  Four lines remain. Each was checked by hand; none is a header value:
  - `memset`: our 752 is the `snd_pcm_channel_params_t` clear. Upstream passes the same
    0x2f0 from a register loaded before an earlier call (0x391b8). Our 4 is rsa.c
    `mgf_mask()`'s `memset(counter, 0, 4)`, which upstream does as one word store (0x22acc).
    Our 28 is in ecp.c `ecp_mul_restartable_internal()`, where the source has no memset:
    GCC 16 merged inlined zero-initialisation stores into one call. Upstream's 7 is
    `char tag[8] = ""` in `mic_thread`, which GCC 16 clears inline.
  - `mmap` flags 1 (`MAP_SHARED`): ours sets r7 in the delay slot of the branch to the call
    (`bra`/`bt.s ..; mov #1,r7`), which the scanner does not follow back.
  - `usbd_setup_vendor` flags 2: GCC 16 specialised `ctl()` for the OUT calls and passes
    `URB_DIR_OUT` as a constant. Upstream computes `dir_in ? 1 : 2` with `negc`.
  - `write` 14 (`sizeof h` in `aa_core.c`): upstream loads it 18 instructions before the
    call, beyond the scanner's window.
  Checked by hand because the scanner misses them on one side:
  `snd_pcm_plugin_set_disable(.., 2)` in both (ours in a `bt.s` delay slot),
  `usbd_attach(.., .., 0, ..)` in both, and `nanosleep(.., 0)` in both.

### Evidence for `sys/usbdi.h`, `sys/asoundlib.h` and the other additions

All of these were read from upstream 1.1.2 `libcicaa.so` (QNX headers, same source). Each
header's "checked:" comments give the addresses.

| Item | Value / layout | Evidence in upstream `libcicaa.so` |
|---|---|---|
| `usbd_device_ident_t` | 20 bytes: vendor, device, dclass, subclass, protocol (u32) | `memcpy(&any, .rodata, 20)`, five 0xffffffff words; `ins()` loads them as words at instance +4..+20 in log order |
| `USBD_CONNECT_WILDCARD` | 0xffffffff | the same `.rodata` |
| `usbd_device_instance_t` | 36 bytes: path u8 @0, devno u8 @1, ident @4, config u32 @24, iface u32 @28, alternate @32 | `ins()` copies it with `memcpy(.., 36)` (array stride 36); byte loads with `extu.b` at 0/1 (also compared in `rem()`); `open_accessory()` reads the low bytes at 24/28/32 for `usbd_interface_descriptor` |
| `usbd_funcs_t`, `_USBDI_NFUNCS` | 16 bytes {nentries, insertion, removal, event}; 3 | `memcpy(&funcs, .data, 16)` = {3, ins, rem, 0}, with R_SH_RELATIVE relocations at +4/+8 |
| `usbd_connect_parm_t` | 48 bytes: vusb u16 @4, vusbd u16 @6, ident @24, funcs @28, connect_wait u16 @32 | `memset(&cp, 0, 48)`, then 16-bit stores of 0x110 @4, 0x101 @6 and 60 @32, and pointer stores of &any @24 and &funcs @28 |
| `USB_VERSION`, `USBD_VERSION`, `USBD_CONNECT_WAIT` | 0x110, 0x101, 60 | the stores above. Which of vusb/vusbd is at +4 cannot be told; a swap gives the same bytes. |
| `usbd_hcd_info_t` | 36 bytes: controller char[8] @4, capabilities u32 @12, ndev u8 @16 | `memset(&hi, 0, 36)`; the log passes hi+4 ("%.8s"), the word at +12 and the byte at +16 |
| endpoint descriptor | bEndpointAddress @2, bmAttributes @3, wMaxPacketSize u16 @4 | `open_accessory()` loads them from the `usbd_parse_descriptors()` result (the USB 2.0 layout) |
| `USB_DESC_ENDPOINT`, `USB_ATTRIB_BULK`, `USB_ENDPOINT_IN` | 5, 2, 0x80 | `usbd_parse_descriptors(.., 5, ..)`; `(attr & 3) == 2`; `addr & 0x80` |
| `USB_TYPE_VENDOR \| USB_RECIPIENT_DEVICE` | 0x40 (0x40 \| 0) | `usbd_setup_vendor(.., .., .., 0x40, ..)`. Only the sum is in the binary; the split is USB 2.0's bmRequestType. |
| `URB_DIR_IN`, `URB_DIR_OUT`, `URB_SHORT_XFER_OK` | 1, 2, 4 | `ctl()`: `dir_in ? 1 : 2`; `t_send` passes 2; `t_recv` passes 5 |
| `USBD_TIME_INFINITY` | 0xffffffff | 5th (stack) argument of `usbd_io` in `t_send`/`t_recv` |
| `USBD_URB_STATUS_MASK`, `USBD_STATUS_CMP` | 0xff000000, 0x01000000 | `(st & 0xff000000) == 0x01000000` in `ctl`, `t_send`, `t_recv` |
| `usbd_setup_vendor` argument widths | request, value, index: u16; len: u32 | the caller zero-extends them with `extu.w` |
| `snd_pcm_channel_params_t` | 752 bytes: channel @0, mode @4, format @24 (interleave bit 0, format @28, rate @32, voices @36), start_mode @472, stop_mode @476, buf.block.frag_size/frags_min/frags_max @488/492/496 | `memset(&pp, 0, 0x2f0)` and the stores of both threads (playback: 0, 1, S16LE, 16000, 1 voice, 1024/1/12; capture: 1, .., 4 voices, 2048/1/-1) |
| `snd_pcm_channel_setup_t` | 728 bytes: channel @0, format.format/rate/voices @12/16/20, buf.block.frag_size @456 | `memset(&su, 0, 0x2d8)`, channel store, read of +456, the capture log's reads |
| `snd_pcm_channel_status_t` | 184 bytes: channel @0, status @8, overrun @48 | `memset(&st, 0, 0xb8)`, channel = 1, the MICDBG log's reads |
| `SND_PCM_OPEN_PLAYBACK`/`_CAPTURE` | 1 / 2 | `snd_pcm_open(&pcm, 0, 1, 1)` and `(&pcm, 0, 0, 2)` |
| `SND_PCM_CHANNEL_PLAYBACK`/`_CAPTURE` | 0 / 1 | `.channel` stores, `snd_pcm_plugin_prepare(pcm, 0/1)` |
| `SND_PCM_MODE_BLOCK`, `SND_PCM_SFMT_S16_LE` | 1, 4 | params +4 and +28 |
| `SND_PCM_START_DATA`, `SND_PCM_STOP_STOP` | 1, 1 | params +472/+476. Both are 1, so the order of the two fields cannot be told; the bytes are the same either way. |
| `PLUGIN_DISABLE_MMAP` | 2 | `snd_pcm_plugin_set_disable(pcm, 2)` |
| `pthread_attr_t` | 76 opaque bytes | `cicaa_start`: an 80-byte frame with `a` at sp+0 and `t` at sp+76, so at most 76. It is only passed by pointer, so 76 is always enough. |
| `PTHREAD_CREATE_DETACHED` | 1 | `pthread_attr_setdetachstate(&a, 1)` |
| `O_APPEND` | 8 | `open(log, 0x109)` = `O_WRONLY\|O_CREAT\|O_APPEND` |
| `ClockCycles()` | inline: `(u64)(*(u32*)0x7bff8014 - *(u32*)0x7bff8018) << 32` | no import; `cic_jitter_entropy` does these two loads, and the difference becomes the high word |
| `_POSIX_VERSION` | 199309L (lower bound) | upstream's `mbedtls_ms_time()` takes the `_POSIX_VERSION >= 199309L` branch (`clock_gettime(2)`). The exact value is not visible. |
| `limits.h` | from GCC's predefined macros (SH ILP32) | compiler ABI; ILP32 is enforced by a check |

Not verified, so not declared:
- the QNX names and types of every padding byte;
- the 4th `usbd_funcs_t` callback's signature (only NULL is passed);
- the size of `usbd_descriptors_t` (only the `endpoint` member is declared: never allocate
  one);
- QNX's `snd_pcm_format_t` and the other sub-structure type names;
- `assert()` (`assert.h` is empty on purpose: nothing calls it, and upstream imports no
  assert routine).
Code that needs any of these fails to compile instead of building with a guess. The one
exception is `sizeof(usbd_descriptors_t)`, which compiles but is not QNX's.

The bench test `qnxsh` runs the build and its checks whenever the toolchain is installed.

## Status: not yet run on a car

The structure matches QNX's own output. What only the car can confirm is the run-time
handshake with QNX's loader and libc: `_init_libc`, stdio through `_Stdout`, and `errno`.

For `libcicaa.so`, only the car can confirm:
- that QNX's `ldqnx.so.2` loads a GNU-ld shared object. It differs from QNX's own: GNU's
  28-byte PLT entries (only their first half is used with `BIND_NOW`), `DT_BIND_NOW` next to
  `FLAGS_1 NOW`, a `.data.rel.ro` section, and no `DT_INIT`/`DT_FINI`/`.note` (there is no
  constructor to run);
- the libc helper `__udivdi3_i4` behaving as `__udivdi3`. The ABI is checked, the semantics
  follow from the name and from upstream's use;
- the io-usb and io-audio behaviour itself: the struct layouts match upstream, which works;
- `-mdalign` against the plugin. `libcicaa`'s C API passes only ints and pointers, so it
  does not depend on it.

The read-only dump stick (`tools/build_dspdump.py`) carries `out/qnxsh/dspload`. It runs
that binary in harmless modes and logs the results in `AADSPDUMP.TXT`:

| Line | Expected | What it runs |
|---|---|---|
| `QNXSH_VERIFY rc=0` | 0 | compares itself with itself |
| `QNXSH_DIFFER rc=1` | 1 | compares itself with the DSP image |
| `QNXSH_LINKED rc=1` | 1 | link query |
| `QNXSH_USAGE rc=1` | 1, after the usage line | runs with no arguments |

If those lines appear with these values, the toolchain works on the CIC. If they don't,
the stick still finishes its copy and changes nothing.

Not covered yet:
- `aapsplash`.
- The C++ plugin. `AAPlugin.so` must match the GCC 3.3 C++ conventions of BMW's HmiMain,
  which GCC 16 does not produce.

## Building the toolchain (about 30 minutes, about 2 GB while building)

These are the steps that worked on macOS arm64 on 2026-12-14. Homebrew needs `gmp`, `mpfr`
and `libmpc`. Check the downloads against the SHA-256 sums Homebrew records:
- binutils 2.47: `3068128c…00e8`
- GCC 16.2.0: `e6738e29…5c3e`

```
P=$HOME/tools/shnto; T=sh-unknown-nto-qnx6.3.0; B=$P/bin/$T
# binutils (QNX Neutrino SH)
mkdir build-shnto && cd build-shnto
../binutils-2.47/configure --target=$T --prefix=$P --disable-nls --disable-werror --disable-gdb --disable-sim --disable-gprofng
make -j8 && make install && cd ..
# GCC, C only, SH4 little-endian. To save space the source can be unpacked without test
# suites and the other front ends, but then restore: */testsuite/Makefile.in,
# gcc/testsuite/selftests/, and gcc/{d,rust,go,fortran,m2}/*.def (the hook generator
# reads them even for C).
mkdir build-gcc-sh && cd build-gcc-sh && mkdir -p gcc/d gcc/rust gcc/go gcc/fortran gcc/m2
../gcc-16.2.0/configure --target=sh4le-elf --prefix=$P --enable-languages=c --without-headers --with-newlib \
  --disable-shared --disable-threads --disable-libssp --disable-libquadmath --disable-libatomic --disable-nls \
  --disable-libgomp --disable-libvtv --disable-lto --disable-plugin --disable-bootstrap --disable-libitm --disable-libffi \
  --with-cpu=m4 --with-endian=little --with-multilib-list=m4 \
  --with-gmp=$(brew --prefix gmp) --with-mpfr=$(brew --prefix mpfr) --with-mpc=$(brew --prefix libmpc) \
  --with-as=$B-as --with-ld=$B-ld AS_FOR_TARGET=$B-as LD_FOR_TARGET=$B-ld AR_FOR_TARGET=$B-ar \
  RANLIB_FOR_TARGET=$B-ranlib NM_FOR_TARGET=$B-nm OBJDUMP_FOR_TARGET=$B-objdump READELF_FOR_TARGET=$B-readelf \
  STRIP_FOR_TARGET=$B-strip OBJCOPY_FOR_TARGET=$B-objcopy
make -j8 all-gcc
# libgcc: serial (a parallel build races on libgcc_tm.h), and WITHOUT the bare-metal
# leading underscore: QNX names have none (printf, __set_fpscr, __udivsi3_i4)
make -j1 all-target-libgcc CFLAGS_FOR_TARGET='-g -O2 -fno-leading-underscore'
make install-gcc install-target-libgcc
```

`build.py` compiles with `-fno-leading-underscore` for the same reason, and with
`-Wa,--isa=sh4`; otherwise the assembler marks the output as SH-4A. It links with 4 KB pages
(`-z max-page-size=0x1000`): the linker's default of 0x80 would give segments the QNX
loader cannot `mmap`.
