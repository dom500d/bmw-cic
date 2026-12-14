# DSP image analysis (dvd_dm642.bin)

Tools to look inside the CIC's video DSP firmware on a PC. The main question for
CarPlay: can BMW's DM642 decoder handle the H.264 that CarPlay sends (usually
High profile, CABAC, several reference frames), or only the Constrained Baseline
that Android Auto sends?

The firmware is BMW's: it is not in this repository and must never be committed.
`out/` is ignored by git; keep the image there or outside the repo.

## 1. Get the image from the car (read only)

```
python3 tools/build_dspdump.py          # -> out/dspdump/ and out/AAPlugin-*-dspdump-usb.zip
```

Copy the content of `out/dspdump/` to the root of an empty FAT32 stick. Plug it in
after the CIC has fully started and wait for about a minute. The stick then has:

- `AADSPDUMP.TXT`: the log. It ends with `DONE` when the copy is complete.
- `AADSPDUMP/DSP/`: a copy of `/mnt/EFS_RO/DSP`. The image is `DSP/DM642/dvd_dm642.bin`.

The script only reads. It installs nothing, writes nothing on the CIC and does not
reboot. The bench test `dspdump` checks this in a fake CIC.

There are two other ways to get the image:
- If the AA installer ever met an image it did not know, it already put a copy in
  `AADUMP/dvd_dm642.bin` on its stick.
- Over telnet: `cp /mnt/EFS_RO/DSP/DM642/dvd_dm642.bin /fs/usb0/`.

## 2. Analyse it

```
tools/dsp/analyze.sh /path/to/dvd_dm642.bin          # -> out/dsp/
```

| File | Contents |
|---|---|
| `info.txt` | the boot-table sections, and whether the three dspload patch sites are where the docs say (if not, it is a different image) |
| `h264.txt` | which H.264 constant tables are in the image, and the code that loads each one |
| `strings.txt` | every string with its DSP address |
| `report.txt` | Ghidra: disassembly and decompiled C around the patch sites, the tables and the interesting strings |
| `dm642.elf`, `ghidra/` | the image as an ELF, and the analysed Ghidra project, to open in the GUI |

The H.264 scan looks for tables a decoder cannot work without:

| Table | It proves |
|---|---|
| CABAC `rangeTabLPS`, `transIdxLPS`, context init (m,n) | CABAC entropy decoding (Main and High profile) |
| 8x8 dequant, default 8x8 scaling lists | the 8x8 transform (High profile) |
| 4x4 dequant, 4x4 zigzag | controls: every H.264 decoder has them |

The scan tries `u8`, `s8`, `u16`, `s16` and `s32` storage, and the transposed layout
for the 2-D tables. If the controls are not found either, the tables are stored in
a form the scan does not know and nothing can be concluded from it. Then use
Ghidra on the SPS/PPS parser: the second dspload patch (0x819527ec) is inside it.

A table that is present only shows that the code exists. Check in `report.txt`
that the code using it is reachable, and that the SPS/PPS parser does not reject
`profile_idc` 77/100 or `entropy_coding_mode_flag` = 1.

Other commands:
- `dm642img.py strings IMG REGEX`
- `dm642img.py refs IMG ADDR...`: code that builds an address with mvk/mvkh
- `dm642img.py caltable IMG`: the codec layer's 13-entry xDAIS/XDM function table, where a
  replacement decoder would plug in (see `reports/DSP decoder swap feasibility.md`)
- `dm642img.py selftest`
- `tools/dsp/fndump.sh out/dsp REPORT ADDR...`: callers, callees and decompiled C of the
  functions at these addresses, from the project `analyze.sh` made

## Pass-through shim

`tools/dsp/shim/` contains:
- our own code, put in front of the codec layer, which measures decode time per frame;
- a payload that the car's `dspload` applies at install.

See `tools/dsp/shim/README.md`. It needs GNU binutils for tic6x; build them once:

```
cd ~/tools/src && curl -LO https://ftp.gnu.org/gnu/binutils/binutils-2.47.tar.bz2   # sha256 3068128c...00e8
tar xjf binutils-2.47.tar.bz2 && mkdir build-tic6x && cd build-tic6x
../binutils-2.47/configure --target=tic6x-elf --prefix=$HOME/tools/tic6x --disable-nls --disable-werror --disable-gdb --disable-sim --disable-gprofng
make -j8 && make install
```

## Setup (once)

`analyze.sh` needs:
- **Ghidra 12.2** with the **geepot/ghidra-c6000** extension (Apache-2.0) unpacked
  into `Ghidra/Extensions/`.
- **A JDK 25.**

Default locations, which you can override with environment variables:

| What | Default location | Variable |
|---|---|---|
| Ghidra | `~/tools/ghidra_12.2_PUBLIC` | `GHIDRA_HOME` |
| JDK 25 | `~/tools/jdk25/Contents/Home` | `JAVA_HOME` |

On Apple Silicon the Ghidra release has no decompiler binary. Build it once:

```
cd $GHIDRA_HOME/Ghidra/Features/Decompiler/src/decompile/cpp
make -j8 ghidra_opt ARCH_TYPE="-arch arm64"
mkdir -p ../../../os/mac_arm_64 && cp ghidra_opt ../../../os/mac_arm_64/decompile
```

The extension's ELF opinion does not match on its own, so `analyze.sh` forces
`-processor C6000:LE:32:default`. Ghidra does not turn the code's mvk/mvkh address
pairs into references. `analyze.sh` adds them from `dm642img.py xrefs`, so
"references to" works in the GUI too.
