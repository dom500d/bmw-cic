# Host test bench

Builds the project's own code for this computer (macOS or Linux) with fakes in place of the
CIC hardware, runs it, and checks the results. Use it before and after every change.

```bash
git submodule update --init third_party/mbedtls   # once
bench/run.sh                                       # build + all tests (~30 s)
bench/run.sh aa_session cicaalive                  # only some tests
bench/run.sh --list
```

Output goes to `out/bench/` (git-ignored): `logs/<test>.log` for each test and
`work/<test>/` for what it produced (decoded streams, installer reports, DSP packets).

Needs `cc`/`c++` (clang or gcc), `python3`, `openssl` and `ksh` (for the installer test).
`ffprobe` is optional; without it the video decode checks are skipped.
Tested on macOS (Apple Silicon). Linux should work but has not been run yet.

## What runs

| Test | Real code under test | Fakes | Checks |
|---|---|---|---|
| `aa_session` | libcicaa + mbed TLS (`-DCICAA_HOST_TEST`) | `fakes/fake_phone.c`: an Android Auto phone over a socketpair | version 1.7, TLS 1.2, service discovery, 60 H.264 frames all ACKed, speech PCM, iDrive input, ByeBye; the frames libcicaa hands on decode |
| `carplay` | `ccpa_core.c` (Carlinkit CarPlay dongle backend) + libcicaa video queue and audio ring | `fakes/fake_dongle.c`: a CPC200-CCPA dongle over a socketpair; High-profile CarPlay-like clip | start sequence, plug/unplug/replug, video through the same queue as AA (decodes, High profile), USB-audio ring contents, iDrive → knob/buttons, heartbeat spacing, Disconnect → DisconnectPhone |
| `cicaalive` | `cicaalive.c` + `live.inc` unmodified, fed by libcicaa's real ring writer (`aa_video.c`, `aa_video_native.c`) | `fakes/fake_dspipc.c`: the DSP behind libdspipc; `fakes/ringfeed.c` pushes the fixture clip at 30 fps | DSP header, first IDR, audio prefill, clock start, clean stop, no DSP errors; the H.264 the DSP received decodes |
| `dspload` | `dspload.c` | `fakes/fake_qnx.c` + `host/qnx/` headers; a synthetic DSP image (`tools/make_dsp_image.py`) | the 3 patched words, re-patching is identical, an unknown image is refused |
| `dspload_shim` | `dspload.c` with an optional DSP code payload (`AAP_DSP_SHIM`) | synthetic boot-table image + payloads (`tools/shim_payload.py`) | a valid payload is applied exactly like the Python reference; wrong old word, overlapping section or another image's payload are skipped (output byte-identical to the plain image); `on` accepts the larger image, refuses a truncated one |
| `installer` | `installer/copie_scr.plain.sh` under ksh | fake CIC + USB stick tree (`tools/installer_sandbox.py`), fake `mount`, host dspload | installs everything incl. settings, DSP patch, legacy plugin migration, alt HmiMain folder, reboots once; the second run changes nothing; runs 3/4 add and remove a DSP shim payload (one reboot each) |
| `dspdump` | `installer/dspdump_scr.plain.sh` under ksh | fake CIC + stick tree | a stick without `AADSPDUMP/` is ignored; with it, `/mnt/EFS_RO/DSP` is copied byte-identical, the CIC side is unchanged, the log ends with DONE |
| `plugin_state` | `iba_state.h`, `auto_player.h`, `aap_i18n.h` | fake HmiMain backend (`tests/test_plugin_state.cpp`) | start/stop sequence, 10 s missing-ACK expiry, 20 s close timeout, language mapping and translations |
| `encdec` | `tools/encdec_sh.py` | none | the copie_scr.sh encoding round-trips |
| `dspshim` | `tools/dsp/shim/passthru.S` (DSP assembly) | cycle-level C64x simulator (`tools/c6x_sim.py`) with fake firmware functions; needs tic6x binutils, else skipped | argument pass-through, return value, B3/B15/callee-saved registers, decode/fetch statistics and log windows; delay slots modelled, so a missing NOP fails |
| `dsptools` | `tools/dsp/dm642img.py` | synthetic boot table | boot-table parsing and byte order, file offset to DSP address, strings, H.264 table scan, mvk/mvkh cross references, the ELF for Ghidra |

## How the seams work

Nothing in `src/` is edited for the bench, so it tests the exact code that goes to the car.

- **`-DCICAA_HOST_TEST`** (already in libcicaa): microphone stubbed, video/audio written to
  files in the working directory, native video backend not started.
- **`host/hostpaths.h`**, force-included with `-include`: every `/mnt/hbdebug/aap`,
  `/dev/shmem` and `/mnt/EFS_RO` path from `src/common/aap_paths.h` points into a sandbox
  under `out/bench/`. `shm_open` becomes a regular file (`host/host_shm.c`), because macOS
  allows only one `ftruncate` per shared-memory object and both ring ends call it.
- **Link-time fakes** stand in for QNX/BMW libraries: `fake_dspipc.c` (libdspipc),
  `fake_qnx.c` (devctl, pathmgr, sysmgr).
- **Throwaway certificates**: `run.sh` makes a self-signed head-unit and phone pair in
  `out/bench/certs/`. The bench never uses the real head-unit key in `certs/`.

## What it does not cover

No host test can say anything about the real DM642 decoder, HmiMain, the CIC's io-usb stack
or the plugin's firmware calls (`AAPlugin.cpp` itself is not run). The fake DSP accepts every
packet at once and starts its clock after 40 audio entries; it does not model the DSP's
timing, 1 MiB ring or frame skipping yet. See `reports/CIC Android Auto test bench.md` for
the staged plan (TCP transport to real/simulated phones, calibrated DSP mock, libusb backend,
physical CIC).

## Fixture

`fixtures/aa_800x480_baseline.h264`: 3 s of 800x480 Constrained Baseline H.264 (level 3.1),
the shape Android Auto sends. An equivalent clip can be made with:

```bash
ffmpeg -f lavfi -i testsrc2=size=800x480:rate=30 -t 3 -c:v libx264 -profile:v baseline \
  -level 3.1 -g 30 -bf 0 -pix_fmt yuv420p bench/fixtures/aa_800x480_baseline.h264
```
