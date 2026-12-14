# Building for the CIC without QNX Momentics (open-source toolchain)

This folder builds QNX 6.3 SH4 executables for the CIC with GNU tools on macOS (or Linux).
So far it builds `dspload` and `cicaalive`. Nothing from QNX is included or needed. The pieces that would
normally come from QNX's SDK are small, and they are written here from QNX's documented API
plus what the upstream (QNX-built) binaries show.

| Piece | Here | What it is |
|---|---|---|
| Compiler | GCC 16.2, target `sh4le-elf`, C only | SH4 little-endian code generator. QNX uses the standard GCC SH calling convention. |
| Assembler, linker | GNU binutils 2.47, target `sh-unknown-nto-qnx6.3.0` | Keeps the QNX Neutrino SH linker mode (`shlelf_nto`, base 0x08040000). |
| Headers | `include/` | Only what the sources use. Values are checked against upstream binaries. Each header notes its evidence. Examples: `O_CREAT` 0x100, `O_TRUNC` 0x200, `PROT_READ`/`PROT_WRITE` 0x100/0x200 (not Linux's 1/2), `MAP_SHARED` 1, `CLOCK_MONOTONIC` 2, `SIGBUS`/`SIGSEGV`/`SIGPIPE` 10/11/13, 16-byte `struct sigaction`, `si_addr` at offset 20, 8-byte mutex and condvar with QNX's static initializers. |
| `libc.so.2` | generated from `libc.syms` | A link-time stub with names only; the car's real `libc.so.2` is used at run time. Data objects have their real sizes (`_Stdout` 80, `errno` 4) for copy relocations. |
| Start-up | `crt/crt1.S` (our code) | The same sequence as QNX's crt1 (`__set_fpscr(0xc0000)`, `_init_libc(argc, argv, envp, auxv, exitf)`, `exit(main())`), read from upstream binaries. |

## Use

```
python3 tools/qnxsh/build.py [--ref out/upstream112/x/AAP]     # -> out/qnxsh/dspload
```

Every build is checked:
- ELF32 SH with SH4 flags, not SH-4A;
- interpreter `/usr/lib/ldqnx.so.2`;
- only `libc.so.2` needed;
- every import listed in `libc.syms`;
- page-aligned LOAD segments starting at 0x08040000.

With `--ref`, each program is also compared with a QNX-built binary of the same program:
- its imports;
- the constant arguments at every library call (`callargs.py`). Those come from QNX's
  headers in both builds, so they must agree even though the compilers differ.
Against upstream 1.1.2 `dspload`, the header, interpreter and needed list are the same.

The imports differ only as expected:
- `memcpy` is ours: the DSP shim code uses it;
- upstream's `atexit` came from QNX's `.fini` handling;
- upstream's `puts` came from GCC 3.3 rewriting `printf("..\n")`;
- upstream's `stat` came from the old size check.

The bench test `qnxsh` runs the build and its checks whenever the toolchain is installed.

## Status: not yet run on a car

The structure matches QNX's own output. What only the car can confirm is the run-time
handshake with QNX's loader and libc: `_init_libc`, stdio through `_Stdout`, and `errno`.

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
- `libcicaa.so`. It needs QNX's USB stack API (`usbd_*`) and audio API (`snd_pcm_*`) with
  their struct layouts, and it is a shared library (PIC).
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
