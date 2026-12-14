# Codebase host-testability inventory (bmw-cic, AAPlugin 1.1.2)

Scope: what in this repository can be built and run on a macOS/Linux host for a test bench, and where the seams for mocking the CIC hardware are. All sources are files in the repo (links are relative to this notes file, line numbers are from the working tree at commit 79cc3bc + uncommitted doc renames). "Experiment" sources are runs I made on this Mac (Apple Silicon, macOS 25.6 / Darwin arm64, Apple clang 21, Python 3.11, ffmpeg with libx264, `/bin/ksh`). Every build output went to the scratchpad `/private/tmp/claude-501/s/666520339616/scratchpad/hostbuild/`. No tracked file was modified (checked with `git status` afterwards).

Scratchpad artefacts the report writer can point to (they are reusable as a bench prototype, but the scratchpad can be wiped):
- `/private/tmp/claude-501/s/666520339616/scratchpad/hostbuild/build_host.py`: host build of libcicaa + mbed TLS with `-DCICAA_HOST_TEST`.
- `/private/tmp/claude-501/s/666520339616/scratchpad/hostbuild/fake_phone.c`: an in-process fake phone (TLS server) that drives `aa_session()` through every stage.
- `/private/tmp/claude-501/s/666520339616/scratchpad/hostbuild/live/` (`hostpaths.h`, `host_shm.c`, `fake_dspipc.c`, `ringfeed.c`, `es2annexb.py`, `build.sh`, `run.sh`): cicaalive running against a fake dspipc that dumps the stream it would send to the DSP.
- `/private/tmp/claude-501/s/666520339616/scratchpad/hostbuild/dsp/` (fake QNX headers, `dspload_host`, `inst_host.sh`): dspload and the installer on a fake root.
- `/private/tmp/claude-501/s/666520339616/scratchpad/hostbuild/plugin/test_state.cpp`: the plugin's state machine and i18n on the host.

## 1. Is there an existing host/test build? How is it invoked, what does it compile and test?

### Takeaway
No host build *harness* is in the repo: no Makefile, no test `main`, no target in `tools/build.py`, and git history has no deleted test files. What does exist is a set of compile-time seams (`CICAA_HOST_TEST`, `CICTLS_HOST_TEST`) in libcicaa. They swap io-audio, the shared-memory rings and the native video backend for files in the current directory. On this Mac I built libcicaa + mbed TLS 3.6.7 with `-DCICAA_HOST_TEST` with no warnings in project code. Driven by a fake phone, it went through the full AA session: version, TLS 1.2, service discovery, video, audio, input and ByeBye (stage 7/7). The output H.264 decodes with ffmpeg.

### Cited Findings
- `tools/build.py` only cross-builds with the QNX SH4 toolchain (`ntosh-gcc-3.3.5`). `Tool.__init__` exits if `ntosh-gcc-3.3.5` is missing, and there is no host/test target or flag — [tools/build.py L40-L50](../../tools/build.py#L40), [L221-L240](../../tools/build.py#L221).
- The CHANGELOG line "Host test build: microphone stubs" (1.1.2) refers to the `#ifdef CICAA_HOST_TEST` stub block in `aa_mic.h`. The stub refuses the microphone open, and `mic_hold`/`mic_poll`/`mic_session_end` are no-ops — [CHANGELOG.md L27](../../CHANGELOG.md#L27), [src/libcicaa/aa_mic.h L19-L33](../../src/libcicaa/aa_mic.h#L19).
- Every host-test seam in the tree (grep for `HOST_TEST`):
  - `aa_core.c` L716-L725: with `CICAA_HOST_TEST` the session writes `aa_video.h264` (raw Annex-B, max 16 MB) and `aa_video.cap` (a "CICCAP01" framed capture) to the cwd. The car build sets both fds to -1 — [aa_core.c L716-L727](../../src/libcicaa/aa_core.c#L716).
  - `aa_audio.h` L8-L41, L53, L139-L155, L179-L215: the host build drops the `/cicaa_audio` shm ring and writes `aa_audio_<ch>.pcm` files (capped at 1 MiB per channel) instead — [aa_audio.h L5-L41](../../src/libcicaa/aa_audio.h#L5), [L139-L157](../../src/libcicaa/aa_audio.h#L139), [L196-L215](../../src/libcicaa/aa_audio.h#L196).
  - `aa_video.c` L5-L8, L41-L44, L131-L133: the host build does not call `av_native_start/stop`, so nothing drains the 8-slot queue — [aa_video.c L41-L44](../../src/libcicaa/aa_video.c#L41), [L129-L137](../../src/libcicaa/aa_video.c#L129).
  - `cic_entropy.h` L12-L21: `CICTLS_HOST_TEST` or `CICAA_HOST_TEST` replaces QNX `ClockCycles()` (`<sys/neutrino.h>`) with `clock_gettime(CLOCK_MONOTONIC)`. `CICTLS_HOST_TEST` comes from an older "libcictls" TLS lab (see the comment in `cicaa_config.h` L1) — [cic_entropy.h L12-L21](../../src/libcicaa/cic_entropy.h#L12), [cicaa_config.h L1-L5](../../src/libcicaa/cicaa_config.h#L1).
  - `aa_mic.h` L19-L33 (see above).
  - The plugin has a comment that `auto_player.h`'s backend "is the real IBA adapter or the deterministic host test adapter", but that adapter is not in the repo — [src/plugin/auto_player.h L3-L4](../../src/plugin/auto_player.h#L3).
- `git log --all --diff-filter=D` lists no deleted files, and no commit message mentions a host test, so the harness was never committed (Experiment: `git log` on the repo).
- The mbed TLS submodule is **not initialised** in this checkout (`git submodule status` shows `-068ff08… third_party/mbedtls`, and `third_party/mbedtls/library` does not exist). The `.gitmodules` URL is `https://github.com/Mbed-TLS/mbedtls.git` — [.gitmodules](../../.gitmodules). So I cloned tag `v3.6.7` into the scratchpad instead of touching the submodule (Experiment E0).
- **Experiment E1 — host libcicaa build (macOS arm64)**:
  - `python3 build_host.py <mbedtls> out` reuses `tools/build.py`'s `patched_sources()`. Importing `build.py` is safe because `Tool()` is only built in `main()`.
  - It applies `patches/mbedtls-3.6.7-x509-utc-offset.patch` cleanly and compiles all 107 mbed TLS `library/*.c` except `net_sockets.c`/`timing.c`, plus `aa_core.c`, `cicaa.c`, `aa_video.c` and `aa_video_native.c`, with `cc -std=gnu99 -O1 -fPIC -Wall -DCICAA_HOST_TEST -DMBEDTLS_CONFIG_FILE=<cicaa_config.h>`. That is the same source list and config as [tools/build.py L120-L130](../../tools/build.py#L120).
  - Result: `libcicaa_host.a` (111 objects), ~11 s, zero warnings in project code.
  - `aa_usb_qnx.c` cannot be compiled on the host (`fatal error: 'sys/usbdi.h' file not found`). Without `CICAA_HOST_TEST`, `aa_core.c` fails on `sys/asoundlib.h` (pulled in through `aa_mic.h` L37) — [aa_usb_qnx.c L13](../../src/libcicaa/aa_usb_qnx.c#L13), [aa_mic.h L37](../../src/libcicaa/aa_mic.h#L37).
- **Experiment E2 — fake phone end-to-end**:
  - `fake_phone.c` links `libcicaa_host.a`, connects `aa_session()` to an in-process phone over a `socketpair` through an `aa_transport_t`, and loads the HU cert/key from `certs/`. The phone is an mbed TLS server with a self-signed cert that requests the client certificate.
  - Log highlights:
    - `TLS OK TLS-ECDHE-RSA-WITH-AES-256-GCM-SHA384`; the phone saw HU cert subject `C=JP, ST=Tokyo, L=Hachioji, O=JVC Kenwood, OU=01`.
    - `SERVICE_DISCOVERY_RESPONSE 207 bytes`.
    - Video channel open/setup/start, then 60 H.264 AUs (800x480 x264 baseline test pattern) with 60 `AV_ACK`s.
    - Channel 5 PCM opened and ACKed, written to `aa_audio_5.pcm` (3200 bytes).
    - `cicaa_input()` rotary +2 and DPAD_CENTER down/up arrived at the phone as three encrypted `0x8001` InputEventIndications on channel 1.
    - `CICAA_IN_BYEBYE` produced `SHUTDOWN_REQUEST`; the phone answered `SHUTDOWN_RESPONSE` and the session returned `stage=7`.
  - Files written: `aa_video.h264` (46 776 B), `aa_video.cap` (header `CICCAP01`), and the consumer's Annex-B re-export. ffprobe reports `h264 800x480` for both and `ffmpeg -f null` decodes them without errors. (Experiment E2: `…/hostbuild/run1/log.txt`.)
  - The `O_… | 0x8000` open flag in `aa_core.c` L717/L722 and `aa_audio.h` L141 (0x8000 is QNX-specific) did not stop file creation on macOS.
- **Experiment E3 — host mode without a queue consumer**: the same run with no `av_take()` thread ended after 7 video AUs with `V13 VIDEO_REJECTED id=0 bytes=381; no ACK` and summary "V13 video adapter error". The queue has `AV_SLOTS 8`: one avcC config plus 7 frames, then `av_push` returns -1 — [aa_video.c L10](../../src/libcicaa/aa_video.c#L10), [L109](../../src/libcicaa/aa_video.c#L109), [aa_core.c L384-L390](../../src/libcicaa/aa_core.c#L384). `drop_mode`, which would ACK and drop, is declared but never set anywhere — [aa_video.c L18-L20](../../src/libcicaa/aa_video.c#L18), [L104-L108](../../src/libcicaa/aa_video.c#L104).
- `aa_session()` returns the **highest stage reached**, not success. E3 returned stage 7 even though it ended in a video adapter error — [aa_core.h L30-L34](../../src/libcicaa/aa_core.h#L30), [aa_core.c L749-L760](../../src/libcicaa/aa_core.c#L749).

### Inferences
- The original host harness (not in the repo) must have run a consumer thread on `av_take()` (or the native writer). Otherwise any host session would die after 8 video messages. A new bench has to provide one: either the `fake_phone.c` consumer, or by linking `aa_video.c` *without* `CICAA_HOST_TEST` so that `aa_video_native.c` drains into the ring. The macros are per translation unit, so the two modes can be mixed.
- Pass/fail checks should read the summary string or the phone-side observations, not the stage number.
- I did not test Linux (the Docker daemon on this Mac did not respond). The sources only use POSIX for the host-test subset, so the same commands should work with gcc/clang on Linux x86_64/arm64. Expect a few `-D_DEFAULT_SOURCE` style tweaks.

### Gaps
- Who wrote the original `CICAA_HOST_TEST` driver, what it tested, and whether it used a real phone or a replayed capture: not recorded anywhere in the repo.
- Linux build and run were not verified.

## 2. OS/hardware dependencies per component and where the abstraction boundaries are

### Takeaway
libcicaa has the cleanest seams. Transport is a struct of function pointers (`aa_transport_t`) behind a two-function USB API (`aa_usb.h`). Video and audio leave through POSIX shm rings with documented headers (`aa_ring.h`, `aa_aring.h`), and plugin input enters through a mutex queue (`cicaa_input()`). cicaalive's only hardware dependency is 10 `libdspipc` functions, and it reads the same rings. dspload's QNX calls (`devctl`, `pathmgr_*`, `sysmgr_reboot`) sit apart from its pure patch logic. The plugin is the hard part: it calls SH4 firmware code at fixed addresses, assumes 32-bit pointers, and hard-codes QNX constants. Every component hard-codes its absolute paths in `aap_paths.h`, but a forced-include header can redirect them all without editing the source.

### Cited Findings

**Shared: `src/common/aap_paths.h`**
- All paths are absolute QNX paths: `AAP_DIR "/mnt/hbdebug/aap"`, `AAP_STOP "/dev/shmem/aap.stop"`, `AAP_SEED "/dev/shmem/aap.seed"` and `AAP_DSP_ORIG "/mnt/EFS_RO/DSP/DM642/dvd_dm642.bin"`. Most other paths are built from `AAP_DIR` — [aap_paths.h L7-L27](../../src/common/aap_paths.h#L7), [L63-L68](../../src/common/aap_paths.h#L63).
- Shared constants: input kinds `CICAA_IN_KEY 1`, `CICAA_IN_REL 2`, `CICAA_IN_BYEBYE 7` and `CICAA_IN_LOCATION 9`; geometry presets; `AAP_VLEAD_MS 50`; and UI margins 80/120, dpi 140 — [aap_paths.h L40-L62](../../src/common/aap_paths.h#L40).
- Path seam (Experiment E4): a header passed with `-include hostpaths.h` that does `#include "aap_paths.h"` and then `#undef`/`#define AAP_DIR AAP_STOP AAP_SEED AAP_DSP_ORIG` redirects every path. The `AAP_PATHS_H` include guard keeps the overrides, and the derived macros pick up the new `AAP_DIR` where they are used. cicaalive, `aa_video*.c` and dspload all built and ran this way (files in `…/hostbuild/live/hostpaths.h` and `…/hostbuild/dsp/hp.h`).

**libcicaa (`src/libcicaa`)**
- USB/AOA: only in `aa_usb_qnx.c`, using QNX io-usb `libusbdi`:
  - Calls: `usbd_connect` with insert/remove callbacks, `usbd_attach`, `usbd_setup_vendor`+`usbd_io` for AOA requests 51/52/53, `usbd_open_pipe` on bulk endpoints, and asynchronous `usbd_io` with a completion callback and condvar.
  - Identity strings: "Android", "Android Auto", "2.0.1", serial "HU-CIC0000001".
  - Sources: [aa_usb_qnx.c L1-L6](../../src/libcicaa/aa_usb_qnx.c#L1), [L62-L84](../../src/libcicaa/aa_usb_qnx.c#L62), [L115-L141](../../src/libcicaa/aa_usb_qnx.c#L115), [L201-L246](../../src/libcicaa/aa_usb_qnx.c#L201), [L248-L305](../../src/libcicaa/aa_usb_qnx.c#L248).
- **Boundary 1, USB**: `aa_usb.h` is two functions. `int aa_usb_open(aa_log_fn, aa_status_fn, int wait_s, aa_transport_t*)` returns 0 when bulk transport is ready; `void aa_usb_close(void)` — [aa_usb.h L1-L7](../../src/libcicaa/aa_usb.h#L1).
- **Boundary 2, transport**: `aa_transport_t { void *ctx; int (*send)(ctx,b,n); int (*recv)(ctx,b,n,timeout_ms); }`. `send` returns all bytes or <0; `recv` returns >0 bytes, 0 on timeout, <0 on error — [aa_core.h L13-L19](../../src/libcicaa/aa_core.h#L13). `aa_session()` is "transport independent" and takes the transport plus a `aa_pki_t` of PEM buffers — [aa_core.h L1-L8](../../src/libcicaa/aa_core.h#L1), [L24-L34](../../src/libcicaa/aa_core.h#L24). Experiment E2 shows a socketpair is enough.
- Worker/API (`cicaa.c`):
  - `cicaa_start()` starts a detached pthread with a 512 KB stack. The thread reads `AAP_DIR/hu.crt` and `hu.key`, calls `aa_usb_open(…,30,…)` then `aa_session()`, and logs to `AAP_LOGDIR/cicaa.log` only if `logs.on` exists.
  - Exports: `cicaa_status/result/busy`. Elsewhere: `cicaa_input`, `cicaa_projection`, `cicaa_project` ([aa_core.c L224-L233](../../src/libcicaa/aa_core.c#L224)) and `cicaa_mic_hold`, `cicaa_speech_want` ([aa_core.c L237-L238](../../src/libcicaa/aa_core.c#L237)).
  - Sources: [cicaa.c L94-L155](../../src/libcicaa/cicaa.c#L94).
- Entropy: `cicaa_entropy()` tries `/dev/urandom`, then `/dev/random`, then falls back to `cic_jitter_entropy(AAP_SEED…)`. On a host the urandom path is always taken, so the jitter source is never exercised — [cicaa.c L58-L73](../../src/libcicaa/cicaa.c#L58), [cic_entropy.h L24-L63](../../src/libcicaa/cic_entropy.h#L24).
- **Boundary 3, input from the plugin**: `cicaa_input(kind, code, value)` pushes onto a 32-entry mutex-protected queue. The session loop drains it every ≤20 ms in `input_drain()`, which also polls the microphone and answers ring IDR requests — [aa_core.c L214-L233](../../src/libcicaa/aa_core.c#L214), [L431-L496](../../src/libcicaa/aa_core.c#L431), [L730-L748](../../src/libcicaa/aa_core.c#L730).
- **Boundary 4, video**: `aa_video.h` (`av_open/av_push/av_take/av_close/av_failed`, plus `av_native_start/stop/want_idr`). `aa_video.c` validates Annex-B and converts it to avcC plus 4-byte length frames in an 8-slot queue. `aa_video_native.c` is a thread that moves the queue into the POSIX shm ring `/cicaa_live` (`shm_open`/`ftruncate`/`mmap`) — [aa_video.h L1-L18](../../src/libcicaa/aa_video.h#L1), [aa_video.c L48-L118](../../src/libcicaa/aa_video.c#L48), [aa_video_native.c L77-L110](../../src/libcicaa/aa_video_native.c#L77).
- **Boundary 5, video ring layout** (`aa_ring.h`): `RING_NAME "/cicaa_live"`, magic 'LIV1', 2 MiB of data, header {wpos, rpos, reader_pid, want_idr, cfg_gen, cfg_len, counters, w/h, avcC[512]}, records `ring_rec {kind, len, idr, pad, pts_us}` 4-byte aligned, `REC_WRAP 0xffff` — [aa_ring.h L1-L26](../../src/libcicaa/aa_ring.h#L1). Producer rule: drop when full or when no `reader_pid`, then resync on the next IDR — [aa_video_native.c L35-L75](../../src/libcicaa/aa_video_native.c#L35).
- **Boundary 6, audio ring layout** (`aa_aring.h`): `/cicaa_audio`, magic 'AUD1', 3 × 256 KiB byte rings (ch4 media 48k stereo, ch5 speech, ch6 system 16k mono), monotonic `wpos`, `active`, `gen`, `codec0` (2 = AAC records `[u16 LE len][AU]`) — [aa_aring.h L1-L23](../../src/libcicaa/aa_aring.h#L1). Producer: [aa_audio.h L11-L40](../../src/libcicaa/aa_audio.h#L11), [L203-L215](../../src/libcicaa/aa_audio.h#L203).
- Microphone and voice output (car build only): QNX io-audio `snd_pcm_*`.
  - Capture: card 0 device 0 "FACBMIC", 4 voices, 16 kHz.
  - Playback: device 1 "FABSDS" from aring channel 1.
  - Plugin coupling: `cicaa_speech_want()` → the plugin requests audio connection 0x31.
  - Sources: [aa_mic.h L1-L18](../../src/libcicaa/aa_mic.h#L1), [L63-L122](../../src/libcicaa/aa_mic.h#L63), [L232-L296](../../src/libcicaa/aa_mic.h#L232), [L350-L374](../../src/libcicaa/aa_mic.h#L350).
- Link-time dependencies of the car .so: `-lusbdi -lasound -lc` — [tools/build.py L140](../../tools/build.py#L140).
- Global state: `aa_session` uses a single static `g_aa` (two 256 KiB buffers plus TLS buffers) and other static queues, so there is one session per process — [aa_core.c L42-L58](../../src/libcicaa/aa_core.c#L42).

**cicaalive (`src/cicaalive`)**
- Hardware dependency: 10 `libdspipc.so` functions declared in the file "from decompile":
  - `dspipc_create`, `dspipc_destroy`, `dspipc_alloc`, `dspipc_free`.
  - `dspipc_opencommandchannel_prio`, `dspipc_openstreamchannel_prio`, `dspipc_closechannel`.
  - `dspipc_sendmessage`, `dspipc_senddata`, `dspipc_drain`.
  - Callback signatures `cmd_cb(ch,size,data,user)` and `buf_cb(ch,x,user)`.
  - The build links them against a stub .so generated from `tools/libdspipc_symbols.json`.
  - Sources: [cicaalive.c L28-L43](../../src/cicaalive/cicaalive.c#L28), [tools/libdspipc_symbols.json](../../tools/libdspipc_symbols.json), [tools/build.py L145-L157](../../tools/build.py#L145).
- DSP protocol constants:
  - Device `/dev/dspipc/dm642.0/`, 0x840c shared buffer, command channels 0x15 (debug) and 0x14 (cmd), stream channel 0x20.
  - 128-byte command blocks with a word checksum; commands SetDbgLvl 0x82, GetBinInfo 0x80, Mute* 0xa2-0xa4, Start 0xe1, SetPlaySpeed 0xed, Resume 0xe8, Stop 0xe2.
  - Sources: [cicaalive.c L212-L270](../../src/cicaalive/cicaalive.c#L212).
- Packet format: 0x8400-byte 'MPEG' packet. Data at +8 (≤0x7ff8). Entry table at +0x8024 (≤123 entries): data entries `(offset, len)` and property entries `(val, 0x80000000|type<<24|sub)`. Two-region descriptor; one packet in flight until the buffer-return callback — [cicaalive.c L272-L327](../../src/cicaalive/cicaalive.c#L272).
- DSP → host messages it parses (from the callbacks):
  - `0xe7` events: type 3 error (session restart), 4 started, 5 stopped, 1 time update with the shown PTS at offset 20 in 45 kHz.
  - Text debug messages containing "StartRefClk", "AVPipeReady" and "Audio Pipe ES buffer is Full".
  - Sources: [cicaalive.c L81-L108](../../src/cicaalive/cicaalive.c#L81), [L145-L198](../../src/cicaalive/cicaalive.c#L145).
- Other OS dependencies:
  - POSIX `shm_open` for both rings ([live.inc L19-L29](../../src/cicaalive/live.inc#L19), [L188-L198](../../src/cicaalive/live.inc#L188)).
  - `getppid()` parent watch ([live.inc L206](../../src/cicaalive/live.inc#L206), [L218](../../src/cicaalive/live.inc#L218)).
  - Stop file `AAP_STOP` ([cicaalive.c L60](../../src/cicaalive/cicaalive.c#L60)).
  - `vlead_ms.txt` ([live.inc L340-L350](../../src/cicaalive/live.inc#L340)).
- **`live.inc` boundary**: the whole audio+video loop (ring reader, AAC selection and silence, `live_once`/`live_session`/`live`) is a textual include into `cicaalive.c`. It shares that file's statics (`d`, `pk`, `g_clk`, `prop()`, `data()`, `video_data()`) — [cicaalive.c L387-L392](../../src/cicaalive/cicaalive.c#L387), [live.inc L1-L370](../../src/cicaalive/live.inc#L1).
- Host portability (Experiment E4): `cicaalive.c` + `live.inc` compile with clang on arm64 with one warning. `(unsigned)si->si_addr` in the SIGSEGV handler is a pointer-to-int truncation on 64-bit — [cicaalive.c L203-L210](../../src/cicaalive/cicaalive.c#L203).
- macOS-specific issue (my inference from POSIX shm semantics, worked around rather than tested directly): both producer and consumer call `ftruncate()` on the shm object ([aa_video_native.c L83-L89](../../src/libcicaa/aa_video_native.c#L83), [live.inc L190-L196](../../src/cicaalive/live.inc#L190), [aa_audio.h L16-L18](../../src/libcicaa/aa_audio.h#L16)). macOS POSIX shm only allows one `ftruncate`, so whichever process opens second would fail. In E4 I used a forced-include `#define shm_open host_shm_open` that maps to a regular file under the bench root. Linux `/dev/shm` does not have this restriction.

**dspload (`src/dspload`)**
- QNX-only APIs: `devctl(fd, DSPIPC_REBOOT 0x8004050c)` on `/dev/dspipc/dm642.0/ctrl`, `pathmgr_symlink/unlink` (RAM prefix link) and `sysmgr_reboot`. Headers `<devctl.h> <sys/pathmgr.h> <sys/sysmgr.h>` — [dspload.c L38-L47](../../src/dspload/dspload.c#L38), [L56-L65](../../src/dspload/dspload.c#L56), [L161-L178](../../src/dspload/dspload.c#L161).
- Pure logic: `patch()` reads `AAP_DSP_ORIG`, checks size 2 363 004, then checks/replaces three big-endian words and is idempotent. `same()` does a byte compare; `read_full/write_full` loop on short I/O — [dspload.c L49-L54](../../src/dspload/dspload.c#L49), [L67-L143](../../src/dspload/dspload.c#L67).
- Experiment E5: with three one-line fake headers (`devctl.h`, `sys/pathmgr.h`, `sys/sysmgr.h`), a `fakeqnx.c` (devctl/pathmgr/sysmgr that print or `symlink`) and the path override, `dspload.c` compiled unchanged on macOS.
  - `patch` on a synthetic 2 363 004-byte image produced words `0x02019029, 0x028019a8, 0x00000001` at the three offsets.
  - Patching an already patched image gives an identical file (`verify` rc=0).
  - A corrupted word gives `PATCH unknown DSP image (0x1ddcfc = 0x588019a8)` rc=1.

**aapsplash (`src/aapsplash`)**
- Uses only standard headers plus its own `extern` declarations of 12 `libgf` and 7 layer-manager (`lmgr*`) functions. It reads `/tmp/aap_progress` — [aapsplash.c L1-L22](../../src/aapsplash/aapsplash.c#L1), [L48-L69](../../src/aapsplash/aapsplash.c#L48), [tools/build.py L170-L187](../../tools/build.py#L170). `cc -fsyntax-only` passes on macOS (Experiment).

**Plugin (`src/plugin`)**
- Framework ABI: hand-written `bmw::PluginApp/BasicString/Map/Variant/Delegate` declarations and the `pluginAppInfo {create, destroy}` descriptor — [AAPlugin.cpp L29-L67](../../src/plugin/AAPlugin.cpp#L29), [L1545-L1599](../../src/plugin/AAPlugin.cpp#L1545). Link stubs come from `tools/link_providers.json` (libCoreFramework.A 8 symbols, libAppFramework.A 12, libecpp-ne 1, libc.so.2 24) — [tools/link_providers.json](../../tools/link_providers.json), [tools/build.py L201-L218](../../tools/build.py#L201).
- Runtime `dlsym` of framework symbols:
  - `BasicString<ushort>` ctor/dtor ([L196-L202](../../src/plugin/AAPlugin.cpp#L196)).
  - `addDataUpdateHandler`, `activateDataUpdate`, `Parcel::readWString/readUInt32` ([L1389-L1413](../../src/plugin/AAPlugin.cpp#L1389)).
  - Layer-manager `lmgrShowDisplayables` via `dlopen` ([L692-L698](../../src/plugin/AAPlugin.cpp#L692)).
  - HmiMain vtable symbols for the key hooks ([L1509](../../src/plugin/AAPlugin.cpp#L1509), [L1523-L1539](../../src/plugin/AAPlugin.cpp#L1523)).
- Fixed firmware addresses: about 45 HmiMain function and data addresses are called or dereferenced directly (e.g. `iba_a(0x08b9d308UL)` connection request, `0x08ce48e0` SetSource, `0x08d5f9a4` executor add, `0x091fda28` a static). They are gated by 32-byte code fingerprints (`kIbaAnchors`, `kIbaMarshalSigs`) and translated per build by `iba_profiles.h` (E60, F30, C16A, F10) — [AAPlugin.cpp L336-L365](../../src/plugin/AAPlugin.cpp#L336), [L434-L477](../../src/plugin/AAPlugin.cpp#L434), [L776-L846](../../src/plugin/AAPlugin.cpp#L776), [iba_firmware.h L1-L50](../../src/plugin/iba_firmware.h#L1), [iba_marshal.h](../../src/plugin/iba_marshal.h), [iba_profiles.h L1-L20](../../src/plugin/iba_profiles.h#L1), [L294-L301](../../src/plugin/iba_profiles.h#L294).
- It reads firmware memory even at create time: `aap_create()` → `iba_capture_pu()` → `iba_profile_select()` → `iba_sig_ok()` dereferences the absolute addresses — [AAPlugin.cpp L345-L351](../../src/plugin/AAPlugin.cpp#L345), [L866-L873](../../src/plugin/AAPlugin.cpp#L866), [L1569](../../src/plugin/AAPlugin.cpp#L1569).
- Host-ABI blockers:
  - Static asserts `pointer_must_be_32_bits`, `delegate_must_be_two_words` and `descriptor_must_be_20_bytes` — [AAPlugin.cpp L109-L111](../../src/plugin/AAPlugin.cpp#L109), [L1597](../../src/plugin/AAPlugin.cpp#L1597).
  - Its own libc prototypes and `struct timespec` with QNX constant values: `O_CREAT 0x0100`, `O_TRUNC 0x0200`, `O_APPEND 0x0008`, `WNOHANG 0x0040`, `P_NOWAIT 1`, `errno` via `__get_errno_ptr()` — [L71-L107](../../src/plugin/AAPlugin.cpp#L71).
  - `clock_gettime(2 /* CLOCK_MONOTONIC */)` at [L147-L150](../../src/plugin/AAPlugin.cpp#L147); `mmap(…, 0x100 /* QNX PROT_READ */, 1 /* MAP_SHARED */)` at [L1153-L1165](../../src/plugin/AAPlugin.cpp#L1153); `spawnl(P_NOWAIT, …)` for cicaalive and dspload at [L654-L660](../../src/plugin/AAPlugin.cpp#L654) and [L1131-L1151](../../src/plugin/AAPlugin.cpp#L1131).
- Experiment E6:
  - `clang++ -fsyntax-only -fno-exceptions -fno-rtti` passes for targets `i686-linux-gnu` and `armv7-linux-gnueabihf`, with no system headers needed.
  - For `x86_64-linux-gnu` it fails exactly on the three static asserts (L109, L111, L1597).
  - `clang++ -target i686-linux-gnu -c` produces an ELF32 object whose undefined symbols are the complete external surface of the plugin. The 12 `bmw::` framework symbols are `PluginApp` ctor/`addHandler`/`addHandlerWithMap`×2/`updateModel`×2/`triggerEvent`, `BasicString<char>` ctor/dtor, `Map::getAssocAt`, `Variant::type`, and `operator new`. The libc/QNX symbols are `access clock_gettime close dlopen dlsym memset mkdir mmap nanosleep open pthread_* read shm_open sleep spawnl strlen unlink waitpid write __get_errno_ptr`.
- **Pure plugin seams already split into headers**:
  - `iba_state.h`: `IbaState`, the request/ACK/expiry state machine for the native video route.
  - `auto_player.h`: `AutoPlayer`, the start/playing/stop policy, templated on a backend `B`.
  - `aap_i18n.h`: language mapping and text table.
  - The real backend is `NativeBackend` in AAPlugin.cpp.
  - Sources: [iba_state.h L1-L85](../../src/plugin/iba_state.h#L1), [auto_player.h L1-L73](../../src/plugin/auto_player.h#L1), [aap_i18n.h L1-L152](../../src/plugin/aap_i18n.h#L1), [AAPlugin.cpp L1022-L1052](../../src/plugin/AAPlugin.cpp#L1022).

**Installer (`installer/`)**
- ksh scripts with absolute paths: `USB=/fs/usb0`, `DIR=/mnt/hbdebug/aap`, `PLUG=/mnt/EFS_RO/...`, `V=/tmp/aap_dspload`, plus `/dev/fs0`, `/mnt/hbuser`.
- `PATH` is forced to QNX directories, so PATH-prepended fakes do not work unless that line is rewritten.
- Uses `mount -uw/-ur`, `typeset -u`, and the dspload helper for `verify` and `patch`.
- The CIC runs an XOR-encoded copy (`tools/encdec_sh.py`).
- Sources: [copie_scr.plain.sh L19-L29](../../installer/copie_scr.plain.sh#L19), [L55-L68](../../installer/copie_scr.plain.sh#L55), [L134-L140](../../installer/copie_scr.plain.sh#L134), [L160-L191](../../installer/copie_scr.plain.sh#L160), [uninstall_scr.plain.sh L12-L19](../../installer/uninstall_scr.plain.sh#L12), [tools/encdec_sh.py L13-L26](../../tools/encdec_sh.py#L13).

### Inferences
- Ranked by how cheaply each runs on a host: libcicaa protocol core (seams already exist and are proven), dspload (three fake headers), installer (path rewrite + ksh), cicaalive (fake dspipc + shm shim), aapsplash (fake gf/lmgr would be needed; only syntax-checked), and last the plugin (pure headers easy; AAPlugin.cpp itself needs a 32-bit target plus a QNX-ABI shim and cannot run its firmware route at all).
- The plugin's QNX constant values (`O_CREAT 0x100`, `WNOHANG 0x40`, clock id 2) differ from Linux values: Linux `O_CREAT=0x40`, `WNOHANG=1`, `CLOCK_MONOTONIC=1` (2 = `CLOCK_PROCESS_CPUTIME_ID` on Linux). So a 32-bit Linux run of AAPlugin.cpp needs a shim library that translates these arguments, not just stubs.

### Gaps
- Exact libdspipc semantics beyond what `cicaalive.c` uses (buffer descriptor layout, threading of callbacks) are only known from the decompile comments in the file. No libdspipc header or docs in the repo.
- Whether the plugin can be loaded under a real HmiMain in an emulator: out of scope here (see the parallel notes `qnx_sh4_cic_emulation.md`).

## 3. Which pure-logic pieces are testable in isolation

### Takeaway
Most of the logic that has failed in the car (according to the code comments) is pure and host-testable today: AA framing/reassembly/encryption, protobuf writers/readers, TLS handshake, Annex-B→avcC conversion and queue policy, both ring protocols, the DSP packet builder with the 1 MiB filler-NAL padding, the PTS/vlead/fresh-start/backlog watchdog, settings-file parsers, the plugin's IBA state machine and AutoPlayer, i18n, the DSP patcher, the script encoder and the installer. I ran nine of these on the Mac (list below). The pieces that live as `static` functions inside large .c files can only be tested by `#include`-ing the .c into a test TU or by going through the public API.

### Cited Findings
- **AA framing + reassembly + per-frame TLS**: `put_frame`, `send_msg`, `read_msg` (FIRST/MIDDLE/LAST, 8-byte FIRST header, stale-encrypted-frame skip) — [aa_core.c L120-L199](../../src/libcicaa/aa_core.c#L120). Tested end-to-end in E2, including 16 000-byte multi-fragment encrypted video messages sent by `fake_phone.c`.
- **Protobuf encoding**: `pb_var/pb_u/pb_bytes/pb_str/pb_msg` ([L83-L89](../../src/libcicaa/aa_core.c#L83)); `pb_s32` with a hand-rolled 10-byte negative varint ([L239-L249](../../src/libcicaa/aa_core.c#L239)); decoder `audio_var/audio_uint` that rejects truncated and overflow input ([aa_audio.h L64-L95](../../src/libcicaa/aa_audio.h#L64)). The service discovery content depends on `video.txt`, `gps.txt`, `driver.txt` and `aaaudio.on` ([aa_core.c L313-L372](../../src/libcicaa/aa_core.c#L313), [aa_audio.h L106-L133](../../src/libcicaa/aa_audio.h#L106)). These functions are `static`, so a unit test has to `#include "aa_core.c"` or decode the bytes seen by the fake phone. E2 received a 207-byte SD response (BT-audio mode).
- **Location encoding**: CIC units (2^32 = 360°) → e7 via `(raw*1.8e9)>>31`, sent only after video has started and not when `gps.txt` is "off" — [aa_core.c L450-L471](../../src/libcicaa/aa_core.c#L450).
- **TLS handshake**: HU is the TLS 1.2 client; `verify_any` accepts any phone cert; four cipher suites; a 60-step handshake loop over `M_SSL` messages — [aa_core.c L201-L209](../../src/libcicaa/aa_core.c#L201), [L658-L707](../../src/libcicaa/aa_core.c#L658). E2 completed it against an mbed TLS server with the same `cicaa_config.h`. The x509 UTC-offset patch is applied by the build — [patches/mbedtls-3.6.7-x509-utc-offset.patch](../../patches/mbedtls-3.6.7-x509-utc-offset.patch), [cicaa_config.h L11-L12](../../src/libcicaa/cicaa_config.h#L11). `MBEDTLS_SELF_TEST` is enabled, so the mbed TLS self-tests can run on a host with the same config — [cicaa_config.h L15](../../src/libcicaa/cicaa_config.h#L15).
- **Annex-B → avcC + length4 converter and acceptance policy**: start-code scan; NAL validation (type 1-23, forbidden bit); SPS/PPS change detection; need-IDR gate; rejection of standalone SEI/AUD and of untimestamped media; 256 KiB / 4 KiB limits — [aa_video.c L29-L118](../../src/libcicaa/aa_video.c#L29). E2's consumer re-exported avcC + length4 as Annex-B and ffmpeg decoded it.
- **Video ring writer/reader**:
  - Writer: `ring_put` (4-byte gap, `REC_WRAP` marker, drop if `need > size/2`, drop when no reader) and `frame_is_idr` — [aa_video_native.c L24-L75](../../src/libcicaa/aa_video_native.c#L24).
  - Reader in `live_once`: wrap/corrupt handling and `want_idr` re-request every 3 s — [live.inc L271-L311](../../src/cicaalive/live.inc#L271).
- **Audio ring**: `aring_put` with the overwrite rule ([aa_audio.h L27-L40](../../src/libcicaa/aa_audio.h#L27)). Reader side: `aring_take` (prime and max-lag), `aac_take` (records, ADTS strip, 24 000-byte cushion, lag skip), `aac_has_au`, and `mix_frame` (16k→48k linear upsample, ducking to 30 %) — [live.inc L30-L73](../../src/cicaalive/live.inc#L30), [L126-L161](../../src/cicaalive/live.inc#L126).
- **DSP packet builder + filler NAL / 1 MiB wrap logic**: `pkt_reset/pkt_flush/ent/prop/data` ([cicaalive.c L272-L327](../../src/cicaalive/cicaalive.c#L272)). `video_data()` pads with a type-12 filler NAL when a frame ends within 60 KB (`VBUF_GUARD 0xf000`) of a 1 MiB boundary, running 4 KB past it (`VBUF_OVER`); `g_vpos` is reset at the first packet of a DSP session ([cicaalive.c L329-L364](../../src/cicaalive/cicaalive.c#L329), [L381-L382](../../src/cicaalive/cicaalive.c#L381)). The header blob and avcC come from `send_header` ([L366-L385](../../src/cicaalive/cicaalive.c#L366)). E4 parsed this output back into decodable H.264, but in 8 s (124 KB) the padding path was not reached. A test needs either >1 MiB of input or a direct call to `video_data`.
- **PTS / vlead / watchdog**:
  - Video PTS = `h.pts_us - g_clk_us + vlead` (default 50 ms, `vlead_ms.txt` 50-2000 or "nopts"/"pts-1"/"dbg100") — [live.inc L281-L284](../../src/cicaalive/live.inc#L281), [L329-L351](../../src/cicaalive/live.inc#L329).
  - Audio pacing `g_apts < (now - g_clk_us) + alead` with `alead` 300 ms — [live.inc L245-L253](../../src/cicaalive/live.inc#L245).
  - Fresh start once 2.5 s after the clock starts; backlog watchdog (delay > 350 ms for 2 s, not in the first 6 s, at most every 30 s); drain-then-IDR with a 2.7 s timeout — [cicaalive.c L109-L171](../../src/cicaalive/cicaalive.c#L109).
  - DSP debug level drops to 1 one second after the clock when logs are off — [live.inc L230-L244](../../src/cicaalive/live.inc#L230).
  - These depend on `now_us()` and the DSP messages, so a deterministic test needs an injectable clock (not present) or a fake DSP that sends type-1 time-update messages with controlled PTS.
- **Settings parsers**:
  - `video.txt` (margins ≤600×320, dpi 60-400, "topleft") — [aa_core.c L265-L294](../../src/libcicaa/aa_core.c#L265).
  - `gps.txt`, `driver.txt` — [aa_core.c L295-L312](../../src/libcicaa/aa_core.c#L295).
  - `geom.txt`/`full_geom.txt` (8 ints, negatives allowed, else built-in) — [AAPlugin.cpp L582-L600](../../src/plugin/AAPlugin.cpp#L582).
  - `fullscreen.txt` → writes `full_video.txt` + `full_geom.txt` — [AAPlugin.cpp L547-L571](../../src/plugin/AAPlugin.cpp#L547).
  - `keymap.txt` ("cic_key android_key" lines) — [AAPlugin.cpp L260-L277](../../src/plugin/AAPlugin.cpp#L260).
  - `mic_voice.txt` — [aa_mic.h L257-L266](../../src/libcicaa/aa_mic.h#L257).
  - Screen-mode file cycling — [AAPlugin.cpp L531-L581](../../src/plugin/AAPlugin.cpp#L531).
  - The libcicaa ones read through `AAP_*` paths, so the path seam (section 2) makes them testable via the public API. The plugin ones are `static` inside AAPlugin.cpp.
- **iDrive key mapping** (`aa_forward_key`, rotary 13/14 → `CICAA_IN_REL 65536 ±steps`) and `key_forward` for skip keys — [AAPlugin.cpp L278-L292](../../src/plugin/AAPlugin.cpp#L278), [L1453-L1464](../../src/plugin/AAPlugin.cpp#L1453).
- **Plugin state machine**: Experiment E7 (`plugin/test_state.cpp`) compiled `iba_state.h` + `auto_player.h` + `aap_i18n.h` natively on arm64 64-bit with a fake backend that ACKs each native request one tick later.
  - Start sequence observed: AUDIO(1) → CONNECT(3) → START(4) → SHOW(5) → RELEASE(8, because `g_iba_keep_audio=0` = BT Audio) → `PLAYING`.
  - Stop: STOP(6) → DISCONNECT(7) → `IDLE`, with `held()=0`.
  - Dropped ACK: about 10 s of "Waiting for the CIC..." then the 10 s `expire()` fires and the player goes to STOPPING (BLOCKED would follow after the 20 s close timeout).
  - Matches [iba_state.h L44-L83](../../src/plugin/iba_state.h#L44) and [auto_player.h L30-L71](../../src/plugin/auto_player.h#L30).
- **i18n**: `aap_lang_from_cic(1)=DE, (17)=PT, (8)=EN`; `tr()` and `tr_stage()` work on the host (E7) — [aap_i18n.h L25-L36](../../src/plugin/aap_i18n.h#L25), [L123-L151](../../src/plugin/aap_i18n.h#L123). `build.py` also checks that the file is UTF-8 without a BOM — [tools/build.py L190-L202](../../tools/build.py#L190).
- **dspload patch** — E5 (section 2).
- **encdec_sh.py**: `transform()` is its own inverse. E8: `transform(transform(copie_scr.plain.sh)) == original` → True — [tools/encdec_sh.py L13-L26](../../tools/encdec_sh.py#L13).
- **hmi_profile.py**:
  - Pure Python ELF parsing: masked fingerprint search, shift and order disambiguation, vtable checks through typeinfo, `--extract` from a flash dump. It reads the plugin's own headers (`plugin_inputs()`) as input.
  - Run without arguments it prints its docstring. Real tests need an HmiMain binary or flash image, and the repo has none.
  - Sources: [tools/hmi_profile.py L1-L50](../../tools/hmi_profile.py#L1), [L133-L351](../../tools/hmi_profile.py#L133).
- **Installer logic**: Experiment E9 rewrote the absolute paths of `copie_scr.plain.sh` with `sed` (`/tmp/` first, then `PATH=`, `/fs/usb0`, `/mnt/hbdebug`, `/mnt/EFS_RO`, `/mnt/hbuser`, `/dev/fs0`, `@VERSION@`) into a scratch root. A fake `mount` and the host `dspload` were placed there, and the script ran under macOS `/bin/ksh`.
  - Log: `INSTALLED …libcicaa.so/cicaalive/dspload/hu.crt/hu.key`, `SETTING_INSTALLED video.txt: 80 210 116 topleft` (uppercase `VIDEO.TXT` was matched), `PATCH_OK`, `INSTALLED …dvd_dm642_aa.bin`, `LEGACY_BACKED_UP`, `[fake mount -uw …]`, `LEGACY_REMOVED`, `PLUGIN_INSTALLED`, `INSTALLED_REBOOTING`, `[fake reboot]`, progress file "100 DONE - RESTARTING CIC".
  - A second run printed `UP_TO_DATE_NO_REBOOT` (idempotent, no reboot loop) — [copie_scr.plain.sh L83-L105](../../installer/copie_scr.plain.sh#L83), [L204-L213](../../installer/copie_scr.plain.sh#L204).
  - Caution for rewriters: the scratch path itself contains `/tmp/`, so naive ordered `sed` double-rewrites paths. That happened on my first attempt.
- `tools/build_uninstaller.py` needs no toolchain (it imports only `transform` and `version`), so it runs on a host as-is. It writes `out/uninstall/` and a zip — [tools/build_uninstaller.py L20-L42](../../tools/build_uninstaller.py#L20). I did not run it.

### Inferences
- The biggest testability gap is time: libcicaa and cicaalive call `clock_gettime(CLOCK_MONOTONIC)` directly (`mono_us`, `now_us`, `mic_ms`) — [aa_core.c L250-L254](../../src/libcicaa/aa_core.c#L250), [cicaalive.c L61-L62](../../src/cicaalive/cicaalive.c#L61). Deterministic watchdog and prefill tests would need a link-time or `-D` time seam (e.g. `-Dclock_gettime=fake_clock_gettime` in a forced include), or run in real time with a scripted fake DSP.
- Because most helpers are `static`, the cheapest unit-test pattern is a test TU that `#include`s the .c file (`aa_core.c`, `cicaalive.c` + `live.inc`) with the same `-D`/`-include` seams, then calls the statics directly.

### Gaps
- No existing unit tests, so there is no ground truth for expected byte sequences (e.g. a reference SD response) other than what the code produces. The aasdk/openauto references in comments ([aa_core.h L2](../../src/libcicaa/aa_core.h#L2), [aa_core.c L3](../../src/libcicaa/aa_core.c#L3)) would be the external oracle.

## 4. What a minimal mock layer needs for (a) libcicaa ↔ real phone over libusb, (b) cicaalive → fake dspipc, (c) plugin state machine without HmiMain

### Takeaway
(a) Write one new file, `aa_usb_libusb.c`, that implements the two `aa_usb.h` functions on libusb-1.0 (AOA 51/52/53 handshake, re-enumeration wait, bulk transport with timeouts), and redirect `AAP_DIR` to find `hu.crt`/`hu.key`. Everything else already works on the host (E1/E2). (b) A ~90-line fake `libdspipc` was enough to run the unmodified cicaalive against libcicaa's real ring producer and get back decodable H.264 (E4). A realistic version needs paced buffer returns, time-update/error messages and per-entry audio lengths. (c) The plugin's policy is testable today through `iba_state.h`/`auto_player.h` with a fake backend (E7). Running AAPlugin.cpp itself needs a 32-bit target, a mock `libAppFramework` (12 symbols + 7 dlsym'd ones), a QNX-libc shim, and stubbing or skipping the whole fixed-address firmware route.

### Cited Findings
**(a) libcicaa on libusb (Linux/macOS)**
- Contract to implement: `aa_usb_open(lg, st, wait_s, t)` must leave a ready bulk transport in `*t` and return 0, or return <0 — [aa_usb.h L4-L6](../../src/libcicaa/aa_usb.h#L4).
  - `t->send` must write all bytes or return <0; the car uses a 5 s timeout, then aborts the pipe — [aa_usb_qnx.c L201-L221](../../src/libcicaa/aa_usb_qnx.c#L201).
  - `t->recv` returns 0 on timeout without losing data. The car keeps one IN URB outstanding across timeouts and buffers leftovers bigger than the caller's room (`g_rem_off/g_rem_len`) — [aa_usb_qnx.c L166-L246](../../src/libcicaa/aa_usb_qnx.c#L166). With libusb that means asynchronous transfers, or a reader thread plus a byte FIFO.
  - Callers ask for at most 100 ms per `recv` slice, 20 ms in the main loop — [aa_core.c L190-L197](../../src/libcicaa/aa_core.c#L190), [L738](../../src/libcicaa/aa_core.c#L738).
- AOA steps to reproduce:
  - Candidate filter: not Apple, class 0x00/0x06/0xff/0xef, interface 0 — [aa_usb_qnx.c L96-L113](../../src/libcicaa/aa_usb_qnx.c#L96).
  - Requests: GET_PROTOCOL (vendor IN 51, 2 bytes), SEND_STRING 52 for indexes 0..5, START 53 — [L115-L141](../../src/libcicaa/aa_usb_qnx.c#L115).
  - Wait for `18d1:2d00/2d01` interface 0; take the first bulk IN/OUT endpoints — [L143-L164](../../src/libcicaa/aa_usb_qnx.c#L143).
  - "V59" rule: if the accessory is already present at open, send AOA START again and wait 8 s — [L268-L283](../../src/libcicaa/aa_usb_qnx.c#L268).
- Session-level needs already met on the host: entropy from `/dev/urandom` ([cicaa.c L64-L72](../../src/libcicaa/cicaa.c#L64)), PEM loading by `slurp()` from `AAP_DIR "/hu.crt"`/`"/hu.key"` ([cicaa.c L107-L108](../../src/libcicaa/cicaa.c#L107)) redirected with the path seam, and logs in `AAP_LOGDIR` when `logs.on` exists ([cicaa.c L42-L55](../../src/libcicaa/cicaa.c#L42), [L104-L105](../../src/libcicaa/cicaa.c#L104)).
- Output sinks to choose per test:
  - (i) `CICAA_HOST_TEST` files (`aa_video.h264`, `aa_video.cap`, `aa_audio_N.pcm`) plus a consumer thread on `av_take()`.
  - (ii) Car-mode `aa_video.c` + `aa_video_native.c` + car-mode `aa_audio.h` rings feeding a real cicaalive (b). Car-mode `aa_audio.h` pulls in `aa_mic.h`'s io-audio code, so mixing still needs `CICAA_HOST_TEST` for `aa_core.c` (files for audio) or a fake `<sys/asoundlib.h>`.
  - Sources: [aa_audio.h L134](../../src/libcicaa/aa_audio.h#L134), [aa_mic.h L34-L37](../../src/libcicaa/aa_mic.h#L34).
- The fake-phone transport in E2 (socketpair + `poll` timeout) is a drop-in `aa_transport_t` for phone-less CI, and `fake_phone.c` doubles as a protocol fixture generator.
- The HU certificate is needed: the phone rejects TLS without one ([cicaa.c L10-L12](../../src/libcicaa/cicaa.c#L10)). The repo's `certs/AAHU.CRT` was accepted by mbed TLS in E2. Whether a real phone accepts it was not tested here.

**(b) cicaalive → fake dspipc that dumps/decodes**
- Experiment E4 ran unmodified `src/cicaalive/cicaalive.c` + `live.inc`, built with `-include hostpaths.h` (paths + `shm_open` → file-backed) and linked to `fake_dspipc.c`, fed by `ringfeed.c`, which uses libcicaa's car-mode `aa_video.c` + `aa_video_native.c` to push the 3 s test clip at 30 fps for 9 s.
  - cicaalive log: `RING attached size=2097152 cfg_len=40 … audio_ring=ok`, `START wait started=1`, `HEADER avcC=40 800x480`, `FIRST IDR sent len=8250`, `AUDIO HEADER M4AC 48k 2ch`, `CLOCK STARTED (DSP pipe ready) -> live PTS`, `FRESH START 1` at 3.1 s, `RESYNC: drain backlog, IDR request delayed`, `LIVE end stop=1 … frames=180 … rc=0`.
  - Producer log: `reader asked for IDR` twice (the `want_idr` handshake), `pushed=270 rejected=0`.
  - `es2annexb.py` turned the fake's `video.es` (92-byte header blob + avcC + length4 NALs) into Annex-B: `headers=2 nals=189 filler=0`. ffprobe reports `h264 800x480`, and `ffmpeg -f null` decodes cleanly.
  - The property log matches the code: 121/0x20=0x80000002, 0x21=0x41564331 ('AVC1'), 0x24=0x1f, 30=2 for video; 9/0=0x8fa5; 30=1 and per-frame prop 15 (audio PTS) for audio.
- Minimum fake surface (all used in E4):
  - `dspipc_create/destroy/alloc/free` (alloc must return `ptr` and `id`).
  - `opencommandchannel_prio` for 0x15 and 0x14, storing callback and user.
  - `openstreamchannel_prio` for 0x20, storing the buf_cb.
  - `sendmessage`: on Start 0xe1, deliver a `0xe7` type-4 message from another thread; `dsp_start` waits up to 2 s for it — [cicaalive.c L244-L259](../../src/cicaalive/cicaalive.c#L244).
  - `senddata`: walk the entries, split streams on prop 121/3 vs 121/4, call `buf_cb`.
  - `closechannel/drain`.
  - Emit the text "Audio Pipe ES buffer is Full" and "StartRefClk" on channel 0x15, otherwise cicaalive waits about 2 s and assumes the clock started — [live.inc L287-L306](../../src/cicaalive/live.inc#L287).
- Fidelity gaps of the E4 fake, all visible in the code:
  - Instant buffer return let the silent-AAC prefill push 380 frames (8.1 s of audio PTS) before the logger thread (50 ms cadence) set `g_clk` — [cicaalive.c L199](../../src/cicaalive/cicaalive.c#L199), [live.inc L292-L301](../../src/cicaalive/live.inc#L292). A realistic fake must pace buffer returns like a 1 MiB ES pipe.
  - No type-1 time updates, so `backlog_watch`/DRAIN never ran (the drain fell back to the 3 s IDR re-request) — [cicaalive.c L145-L171](../../src/cicaalive/cicaalive.c#L145).
  - No type-3 errors to exercise `live_session` restarts — [live.inc L320-L327](../../src/cicaalive/live.inc#L320).
  - Audio data entries were concatenated without lengths. To decode AAC the fake must record each entry length while stream 4 is selected, skip the 5-byte ASC `{0x11,0x90,0x56,0xe5,0x00}`, and wrap each AU in ADTS (AAC-LC 48 kHz stereo) for ffmpeg — [live.inc L74-L87](../../src/cicaalive/live.inc#L74), [L163-L185](../../src/cicaalive/live.inc#L163).
  - Testing the 1 MiB filler-NAL fix needs a fake that models the DSP's 1 MiB video ring and flags any NAL that straddles a boundary (the car symptom) — [cicaalive.c L329-L341](../../src/cicaalive/cicaalive.c#L329).
- Other process-level seams cicaalive needs: `AAP_STOP` file to stop ([cicaalive.c L60](../../src/cicaalive/cicaalive.c#L60)); the parent-exit check means it must be started by the long-lived harness process ([live.inc L206](../../src/cicaalive/live.inc#L206), [L218](../../src/cicaalive/live.inc#L218)); usage `cicaalive live [logfile]` ([cicaalive.c L394-L409](../../src/cicaalive/cicaalive.c#L394)).

**(c) Plugin state machine without HmiMain**
- Already isolated: `AutoPlayer::begin/stop/fail/tick` are templates over a backend. They need `state()`, `held()`, `busy()`, `unlimited()`, `preflight()`, `select()`, `prepare()`, `restart()`, `step(stopping, now)`, `last_message()`, `message()` and `helper_status()` — exactly what `NativeBackend` provides — [auto_player.h L13-L71](../../src/plugin/auto_player.h#L13), [AAPlugin.cpp L1022-L1052](../../src/plugin/AAPlugin.cpp#L1022). `IbaState` encodes request/ACK/handle matching and 10 s expiry — [iba_state.h L20-L84](../../src/plugin/iba_state.h#L20). E7 is a working 64-bit fake backend.
- Not isolated:
  - Threads and marshalling: `auto_request/auto_worker/auto_tick` and `iba_queue`/`aux_queue` post to the HMI executor at `iba_a(0x08d5f9a4)` with a fake runnable vtable — [AAPlugin.cpp L883-L907](../../src/plugin/AAPlugin.cpp#L883), [L950-L965](../../src/plugin/AAPlugin.cpp#L950), [L1053-L1129](../../src/plugin/AAPlugin.cpp#L1053).
  - The AA poll thread (`aa_poll_thread`), which bridges libcicaa status and ring readiness (`live_video_ready` reads `ring_hdr` words 0 and 7) to display start/stop — [AAPlugin.cpp L1153-L1200](../../src/plugin/AAPlugin.cpp#L1153).
  - Button handlers `onConnect/onDisconnect/onSwitchAudio/onZoom/onAuto/onLogs`, plus autoconnect and speech-route logic — [AAPlugin.cpp L909-L992](../../src/plugin/AAPlugin.cpp#L909), [L1203-L1319](../../src/plugin/AAPlugin.cpp#L1203).
  - To exercise those without firmware, a test TU could `#include "AAPlugin.cpp"` for an i686/armv7 target (E6 shows it compiles). It would provide mock `bmw::PluginApp` methods and a QNX-constant-translating libc shim, and avoid every `iba_*` path, because `iba_profile_select()` dereferences absolute addresses as soon as `aap_create()` runs (L1569).
- A cleaner seam for a "plugin simulator" (my inference, not code that exists): reimplement the plugin's *libcicaa-facing* behaviour, which is small and fully visible:
  - `dlopen(AAP_LIB)` and the 9 dlsym names ([AAPlugin.cpp L1223-L1238](../../src/plugin/AAPlugin.cpp#L1223)).
  - Poll `cicaa_status` every 1 s and `cicaa_projection` ([L1175-L1199](../../src/plugin/AAPlugin.cpp#L1175)).
  - Start the display when the ring's `cfg_len > 0`; spawn `cicaalive live <log>` ([L654-L660](../../src/plugin/AAPlugin.cpp#L654)); stop with the `aap.stop` file ([L675-L685](../../src/plugin/AAPlugin.cpp#L675)).
  - Forward keys through `cicaa_input`, and call `cicaa_mic_hold`/`cicaa_speech_want` from the aux thread ([L974-L992](../../src/plugin/AAPlugin.cpp#L974)).

### Inferences
- For (a) on macOS: an Android phone in MTP mode is normally not claimed by a macOS kernel driver, so libusb control transfers should work without detaching drivers. On Linux, udev permissions for the phone and the 18d1:2d00 accessory are needed. Both are general libusb/AOA knowledge, not verified in this task.
- For (b), "decode via ffmpeg" can be offline (dump → `es2annexb.py` + ADTS wrap → ffmpeg) or live (pipe Annex-B to `ffplay`). The offline path is proven for video (E4).
- For (c), effort is better spent on the pure headers plus a libcicaa-facing plugin simulator than on running AAPlugin.cpp. Its firmware route (`iba_do`, ~70 lines of fixed-address calls) cannot be executed without SH4 HmiMain.

### Gaps
- No libusb transport exists in the repo and I did not write one, so (a) with a real phone is untested.
- DSP pacing, message rates (≈11 msgs/s at debug level 10, ~20/s progress messages) and buffer-return timing for a realistic fake come only from code comments — [cicaalive.c L193](../../src/cicaalive/cicaalive.c#L193), [docs/ARCHITECTURE.md L116-L120](../../docs/ARCHITECTURE.md#L116). There are no recorded dspipc traces in the repo.

## 5. Test data, logs, fixtures or sample files in the repo

### Takeaway
There are no captures, car logs, H.264/AAC samples, HmiMain/flash images, DSP images or unit-test fixtures in the repo. The only reusable "fixtures" are (1) a committed AA head-unit certificate + private key in `certs/` (despite `.gitignore` and the build's comments calling it private), (2) the code-embedded constants (32-byte firmware fingerprints, a 92-byte DSP header blob, a 546-byte silent AAC frame), and (3) capture *formats* the host build can produce (`CICCAP01`, rings). Car logs are cited in comments (`car_logs/v46`), but the logs themselves are not committed.

### Cited Findings
- Tracked files (51) are sources, docs, two installer scripts, one mbed TLS patch, tools, and `certs/AAHU.CRT` + `certs/AAHU.KEY` (Experiment: `git ls-files`).
- `certs/` is in `.gitignore` (and so are `AAHU.CRT`/`AAHU.KEY`), but both files are tracked (`git ls-files -s certs` shows them; added in commit 9c6a433 "README: certs folder in build…") — [.gitignore](../../.gitignore).
  - `build.py` calls them "Optional: certs/*.crt + certs/*.key (private, git-ignored)" and prints "do not publish this zip" when it bundles them — [tools/build.py L255-L262](../../tools/build.py#L255), [L280-L281](../../tools/build.py#L280).
  - `openssl x509` shows subject `C=JP, ST=Tokyo, L=Hachioji, O=JVC Kenwood, OU=01`, issuer `O=Google Automotive Link`, valid 2014-07-04 to 2045-04-29; RSA-2048 key (Experiment; key not printed).
  - E2 used them as the HU PKI.
- Embedded constants usable as golden data:
  - 47 firmware fingerprints + 4 per-build profiles — [iba_firmware.h](../../src/plugin/iba_firmware.h), [iba_marshal.h](../../src/plugin/iba_marshal.h), [iba_profiles.h](../../src/plugin/iba_profiles.h).
  - DSP header blob "exact 92-byte blob from capture" — [cicaalive.c L366-L385](../../src/cicaalive/cicaalive.c#L366).
  - `aac_sil[546]` silent AAC-LC frame — [src/cicaalive/aac_sil.h](../../src/cicaalive/aac_sil.h).
  - DSP patch words and offsets — [dspload.c L49-L53](../../src/dspload/dspload.c#L49).
  - Key getter signature words — [AAPlugin.cpp L1441](../../src/plugin/AAPlugin.cpp#L1441).
  - PTT FNV-1a hashes — [AAPlugin.cpp L1508-L1521](../../src/plugin/AAPlugin.cpp#L1508).
- References to data not in the repo: `car_logs/v46 capture` — [cicaalive.c L366](../../src/cicaalive/cicaalive.c#L366), [L387-L391](../../src/cicaalive/cicaalive.c#L387); "Car log E9x C1A: speech peaks 32499 on voice 1" — [aa_mic.h L44-L46](../../src/libcicaa/aa_mic.h#L44). The installer can collect device data onto the stick (AALOGS, AADUMP/dvd_dm642.bin, fs0.img when `AAP/dumpflash` exists), but none of it is committed — [copie_scr.plain.sh L43-L52](../../installer/copie_scr.plain.sh#L43), [L109-L152](../../installer/copie_scr.plain.sh#L109).
- Capture format the host build writes: `aa_video.cap` = `"CICCAP01"`, then per AA video message `'V' id(1) ts(8 raw BE) len(4 BE) payload` (32 MiB cap); `aa_video.h264` = raw payloads (16 MiB cap) — [aa_core.c L395-L407](../../src/libcicaa/aa_core.c#L395), [L716-L727](../../src/libcicaa/aa_core.c#L716). This is a natural replay-fixture format (E2 produced one).
- The docs disagree with the code in places that matter for expected values in tests:
  - ARCHITECTURE says "160/160 margins (AA draws its UI in 640x320)", "vlead (300 ms)", "microphone advertised but not implemented", "If the DSP reports a stream error, it resends the header and waits for an IDR", and lists two DSP patches — [docs/ARCHITECTURE.md L43-L46](../../docs/ARCHITECTURE.md#L43), [L55-L65](../../docs/ARCHITECTURE.md#L55), [L69-L76](../../docs/ARCHITECTURE.md#L69).
  - The code has margins 80/120 → 720x360 and `AAP_VLEAD_MS 50` ([aap_paths.h L40-L57](../../src/common/aap_paths.h#L40)); a working microphone (aa_mic.h); a new DSP session on every error ([cicaalive.c L96-L100](../../src/cicaalive/cicaalive.c#L96), [live.inc L318-L327](../../src/cicaalive/live.inc#L318)); and three patches ([dspload.c L15-L30](../../src/dspload/dspload.c#L15)).

### Inferences
- A bench needs its own fixture set. The cheapest one to build now is to record `CICCAP01` captures and ring dumps from the host build (synthetic) or from a phone via the future libusb transport (real). Car-side DSP/HmiMain artefacts can only come from the installer's dump paths on a real car.
- The committed JVC Kenwood certificate/key is convenient for the bench but is a licensing/security concern given the repo's own "private, git-ignored" intent. The report should flag this rather than rely on it.

### Gaps
- No `car_logs/` corpus, no AALOGS samples, no DSP or HmiMain images, and no recorded phone sessions exist in the repo. Whether maintainers keep such data elsewhere is unknown.
