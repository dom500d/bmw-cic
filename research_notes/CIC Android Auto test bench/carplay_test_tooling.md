# CarPlay test tooling: desktop bench for a Carlinkit-dongle (and later native) CarPlay head unit on BMW CIC

Researched 2026-12-13. Repo metadata (licence, last push, stars) was read live from the GitHub API on that date. The target repo is **PolyForm Noncommercial**, so licences are flagged throughout. GPL-3.0 code can be read for reference but cannot be copied into a PolyForm-NC tree. MIT, Apache-2.0, BSD and Unlicense code can be reused with its notices.

---

## 1. Desktop hosts for the dongle protocol that can serve as a reference implementation (macOS/Linux)

### Takeaway
The landscape changed sharply in 2026. **LIVI dropped the dongle protocol entirely in v9.0.0 (Sept 2026)** and went native CarPlay. **node-carplay and react-carplay are effectively dormant**, and pycarplay and carplay-receiver are from 2020. The best live references for a C head-unit port are now:
- **jwinarske/carlinkit-cxx** (C++/libusb, Apache-2.0)
- **niellun/FastCarPlay** (C++/SDL2/FFmpeg/libusb, GPL-3.0, with a USB-dump decoder script)
- **lvalen91/CPC200-CCPA_resources** (MIT): by far the most complete written protocol specification, including init order, heartbeat/watchdog timing and video header format
- **node-carplay**: still the cleanest small codebase to read (MIT)

### Cited Findings

**Project status table (GitHub API, 2026-12-13)**

| Project | Language / stack | Licence | Last push | Notes |
|---|---|---|---|---|
| rhysmorgan134/node-carplay | TypeScript; node-usb (libusb) in Node, WebUSB in Chrome | MIT | 2025-06-08 | 270 stars |
| rhysmorgan134/react-carplay | Electron/React app on top of node-carplay | MIT | 2026-01-14 | 903 stars |
| electric-monk/pycarplay | Python, pyusb, ffmpeg subprocess | MIT | 2020-12-06 | stale |
| harrylepotter/carplay-receiver | Python, pyusb, ffmpeg, for non-touch OEM screens | MIT | 2020-11-29 | stale |
| f-io/LIVI | Rust + Slint (Electron gone since v10) | GPL-3.0 | 2026-12-14 | 1344 stars; very active |
| jwinarske/carlinkit-cxx | C++17, libusb, libavcodec/VAAPI/V4L2, DRM/KMS | Apache-2.0 | 2026-07-12 | created 2026-06 |
| niellun/FastCarPlay | C++, SDL2, FFmpeg, libusb, Raspberry Pi optimised | GPL-3.0 | 2026-03-30 | 171 stars |
| steelbrain/carplay | Linux/Android receiver | MIT | 2026-11-30 | brand new (created 2026-11-28), 4 stars |
| OneMakerShow/round-carplay | Cross-platform via Carlinkit, Linux ARM/x86 and macOS ARM | MIT | 2026-10 | per GitHub search |
| lvalen91/carlink | Kotlin AAOS host app for CPC200-CCPA | Unlicense | 2026-10-14 | has capture/replay |

Sources: [node-carplay](https://github.com/rhysmorgan134/node-carplay), [react-carplay](https://github.com/rhysmorgan134/react-carplay), [pycarplay](https://github.com/electric-monk/pycarplay), [carplay-receiver](https://github.com/harrylepotter/carplay-receiver), [LIVI](https://github.com/f-io/LIVI), [carlinkit-cxx](https://github.com/jwinarske/carlinkit-cxx), [FastCarPlay](https://github.com/niellun/FastCarPlay), [steelbrain/carplay](https://github.com/steelbrain/carplay), [round-carplay](https://github.com/OneMakerShow/round-carplay), [carlink](https://github.com/lvalen91/carlink).

**Per-project findings**

- **node-carplay.** Works in Node.js through native USB bindings ([node-usb](https://github.com/node-usb/node-usb), libudev) or in Chrome through WebUSB. It forwards H.264 video and PCM audio from the dongle. It warns that **wired-to-wireless dongles do NOT work**: you need the "Autokit"-type CPC200-Autokit or CPC200-CCPA. Its README credits jMuxer for browser playback. — [node-carplay README](https://github.com/rhysmorgan134/node-carplay)
- **node-carplay's protocol structure** (`src/modules/messages/common.ts`, `DongleDriver.ts`):
  - **Header:** 16 bytes, little-endian: `magic 0x55aa55aa`, `length`, `type`, `typeCheck = type XOR 0xFFFFFFFF`.
  - **Message types:** Open=0x01, Plugged=0x02, Phase=0x03, Unplugged=0x04, Touch=0x05, VideoData=0x06, AudioData=0x07, Command=0x08, LogoType=0x09, BluetoothAddress=0x0a, BluetoothPIN=0x0c, BluetoothDeviceName=0x0d, WifiDeviceName=0x0e, DisconnectPhone=0x0f, BluetoothPairedList=0x12, ManufacturerInfo=0x14, CloseDongle=0x15, MultiTouch=0x17, HiCarLink=0x18, BoxSettings=0x19, MediaData=0x2a, SendFile=0x99, HeartBeat=0xaa, SoftwareVersion=0xcc.
  - **USB IDs:** matches 0x1314:0x1520 and 0x1314:0x1521.
  - **Init order:** SendNumber(DPI → `/tmp/screen_dpi`), SendOpen(config), SendBoolean(night mode), SendNumber(hand-drive mode), SendBoolean(charge mode), SendString(box name), SendBoxSettings, `wifiEnable`, `wifi5g`/`wifi24g`, mic type (`boxMic`/`mic`), optionally SendBoolean(androidWorkMode → `/etc/android_work_mode`), then `wifiConnect`.
  - **Heartbeat:** `setInterval(HeartBeat, 2000)`.
  - Source: [common.ts](https://github.com/rhysmorgan134/node-carplay/blob/main/src/modules/messages/common.ts), [DongleDriver.ts](https://github.com/rhysmorgan134/node-carplay/blob/main/src/modules/DongleDriver.ts)
- **node-carplay unit tests.** These use Jest mocks of the WebUSB device (`src/modules/__tests__/mocks/usbMocks.ts`: a bulk IN/OUT endpoint with packetSize 512). This is a working example of the "mock transport" test approach. — [usbMocks.ts](https://github.com/rhysmorgan134/node-carplay/blob/main/src/modules/__tests__/mocks/usbMocks.ts)
- **react-carplay.**
  - Targets Raspberry Pi with CPC200-CCPA or CPC200-CCPM, "upto 60fps @ 1080p".
  - Adds CAN-bus camera trigger and PiMost.
  - udev rule: `ATTR{idVendor}=="1314", ATTR{idProduct}=="152*"`.
  - Source: [react-carplay README](https://github.com/rhysmorgan134/react-carplay)
- **pycarplay.** Uses pyusb with a reader thread and a writer thread. `decoder.py` pipes H.264 into an `ffmpeg` subprocess to make PNGs. The author notes it "maxes out a Raspberry Pi model B". — [pycarplay README](https://github.com/electric-monk/pycarplay)
- **LIVI history.**
  - **v7.0.0 (2026-06-10):** moved video decode from Chromium WebCodecs to native GStreamer.
  - **v8.0.0 (2026-07-28):** added **native wired and wireless CarPlay** with MFi coprocessor authentication (CP2.0b/2.0c/3.0).
  - **v9.0.0 (2026-09-30):** "The proprietary projection path is removed. Projection through the vendor firmware is gone ... Supported dongles are reflashed to LIVI Link." node-usb was also removed in v9.0.0.
  - **v10.0.0 (2026-10-22):** removed Electron; the UI is now Slint.
  - Sources: [v7.0.0](https://github.com/f-io/LIVI/releases/tag/v7.0.0), [v8.0.0](https://github.com/f-io/LIVI/releases/tag/v8.0.0), [v9.0.0](https://github.com/f-io/LIVI/releases/tag/v9.0.0), [v10.0.0](https://github.com/f-io/LIVI/releases/tag/v10.0.0)
- **The last LIVI tag with the TypeScript dongle driver is v8.2.1 (2026-08-17).** It is at `src/main/services/projection/driver/dongle/`, with Jest tests such as `dongleDriver.debug.test.ts` and `dongleDriver.micType.test.ts`. It is GPL-3.0. — [LIVI v8.2.1 tree](https://github.com/f-io/LIVI/tree/v8.2.1/src/main/services/projection/driver/dongle)
- **carlinkit-cxx.**
  - **Pipeline:** "dongle ──USB bulk──► libusb async DMA ring ──► H.264 ──► decode (VAAPI ▸ V4L2 M2M ▸ CPU)". The CPU path is libavcodec + libswscale.
  - **`carlinkit-probe`:** "Headless capture: run init handshake, dump the CarPlay stream → out.h264 (H.264) + out.pcm (PCM audio)". This is directly useful to produce test vectors.
  - **Configurable session parameters:** `CARLINKIT_RESOLUTION`, `CARLINKIT_FPS`, `CARLINKIT_DPI`, `CARLINKIT_MEDIA_DELAY` (default 300 ms), `CARLINKIT_DRIVE_POSITION`, `CARLINKIT_GNSS`, `CARLINKIT_DASHBOARD`, `CARLINKIT_BT_PHONE`.
  - **Mass-storage quirk:** the dongle also exposes a small mass-storage partition that auto-mounts as "APK".
  - Source: [carlinkit-cxx README](https://github.com/jwinarske/carlinkit-cxx)
- **FastCarPlay.**
  - Built on "SDL2, FFMPEG, LIBUSB", with `src/protocol/{connection,usb_buffer,aes_cipher}.cpp`.
  - Its status list has "[x] Protocol debugging option + python script to decode usb dumps". The script is `decoder.py`, which imports `Crypto.Cipher.AES` to decrypt encrypted sessions.
  - Source: [FastCarPlay](https://github.com/niellun/FastCarPlay)
- **Full init sequence from the vendor app.** CPC200-CCPA_resources documents it from decompiling the vendor AutoKit app (v2025.03.19.1126):
  1. AppInfo (type 160/0xA0, JSON)
  2. EnableCrypt (type 240/0xF0, 4-byte random nonce for AES key)
  3. SendFile `/tmp/screen_dpi`
  4. SendFile `/etc/android_work_mode` (1=AA, 2=CarLife, 3=Mirror, 4=HiCar, 5=ICCOA)
  5. Open (type 1). Then wait for the Open response.
  6. BoxSettings (type 25, JSON: syncTime, mediaDelay, drivePosition, androidAutoSizeW/H, GNSSCapability, DashboardInfo, UseBTPhone)
  7. AppInfo again
  8. Icons (`/etc/icon_120x120.png` …)
  9. `/tmp/night_mode`
  10. `/tmp/charge_mode`
  11. BT/WiFi name (0x0D/0x0E)
  12. `/etc/box_name`
  13. Commands (mic/wifi/audio mode)

  The doc notes captures from simpler hosts showed encryption not active. Encryption is optional for the host. — [initialization.md](https://github.com/lvalen91/CPC200-CCPA_resources/blob/main/documentation/01_Firmware_Architecture/initialization.md)
- **Open message:** 28 bytes = width, height, fps, format, packetMax (e.g. 49152), boxVersion (e.g. 2), phoneMode (e.g. 2). The format field: 1 = "Basic Mode, minimal IDR insertion"; 5 = "Full H.264 Mode, responsive to Frame sync, aggressive IDR". — [initialization.md](https://github.com/lvalen91/CPC200-CCPA_resources/blob/main/documentation/01_Firmware_Architecture/initialization.md)
- **Heartbeat and watchdog:**
  - The adapter has a **~10 s watchdog** (15 s in the binary, ~10 s in practice). Init plus the first heartbeat must finish within it.
  - Recommended interval is **2000 ms**. Start the timer *before* init, but send the first heartbeat only after one interval (not at t=0).
  - Firmware send-to-host USB write timeout is 4,500 ms.
  - Startup procedure: USB reset, then a mandatory 3 s wait, then open.
  - Source: [heartbeat_analysis.md](https://github.com/lvalen91/CPC200-CCPA_resources/blob/main/documentation/01_Firmware_Architecture/heartbeat_analysis.md), [initialization.md](https://github.com/lvalen91/CPC200-CCPA_resources/blob/main/documentation/01_Firmware_Architecture/initialization.md)
- **Wider documentation set in CPC200-CCPA_resources** (all MIT-licensed; the repo also redistributes vendor APKs and flash dumps, which are not MIT in substance):
  - `02_Protocol_Reference/usb_protocol.md` (130 KB), `command_ids.md`, `command_details.md`, `video_protocol.md`, `audio_protocol.md`, `inbound_session_sequence.md`
  - `04_Implementation/host_app_guide.md`, `session_examples.md`, `capture_playback.md`
  - `01_Firmware_Architecture/usb_zlp_bug.md`
  - Source: [documentation tree](https://github.com/lvalen91/CPC200-CCPA_resources/tree/main/documentation)

**Video decoding approaches seen across hosts**

| Approach | Used by |
|---|---|
| jMuxer, then WebCodecs | node-carplay, react-carplay |
| GStreamer | LIVI v7+ |
| libavcodec with VAAPI, V4L2 M2M or CPU | carlinkit-cxx |
| FFmpeg | FastCarPlay |
| ffmpeg subprocess | pycarplay |
| VideoToolbox | carlink macOS host |

Sources: [node-carplay](https://github.com/rhysmorgan134/node-carplay), [LIVI v7.0.0](https://github.com/f-io/LIVI/releases/tag/v7.0.0), [carlinkit-cxx](https://github.com/jwinarske/carlinkit-cxx), [FastCarPlay](https://github.com/niellun/FastCarPlay), [video_protocol.md](https://github.com/lvalen91/CPC200-CCPA_resources/blob/main/documentation/02_Protocol_Reference/video_protocol.md).

### Inferences
- For a C port, carlinkit-cxx (Apache-2.0) is the most license-compatible and architecturally closest reference: libusb async bulk, plus a headless probe that dumps raw `.h264`/`.pcm`.
- node-carplay (MIT) is the easiest to read for message layouts.
- FastCarPlay and LIVI ≤v8.2.1 are GPL-3.0. Read them for behaviour, but do not copy code into the PolyForm-NC repo.
- The CPC200-CCPA_resources docs are the de facto spec. Their timing rules (3 s post-reset wait, heartbeat timer armed before init, ~10 s watchdog) matter a lot on a slow SH4/QNX host, where init could overrun the watchdog.
- Because LIVI (the most active community) left the dongle protocol, expect slower community fixes for future Carlinkit firmware changes. Pin a known firmware version (e.g. 2025.10.x) on the bench dongle.

### Gaps
- No README for react-carplay or node-carplay mentions a raw-traffic logging switch. Verify in code (a `debug` flag in LIVI v8 tests suggests LIVI had one).
- pi-carplay/LIVI lineage: I did not confirm whether LIVI was renamed from an earlier "pi-carplay" repo; `f-io/pi-carplay` returned 404.
- I did not check "Open Headunit" or other carplay-receiver forks; none surfaced in the Carlinkit-topic GitHub search.

---

## 2. Dongle emulation and replay: fake 1314:1520 device; public captures and transcripts

### Takeaway
**No public project emulates the dongle (USB-device) side.** GitHub searches for "carlinkit emulator", "carplay dongle emulator", "autobox emulator" and "carlinkit simulator" returned nothing. Replay exists only *above* the transport: lvalen91's carlink app injects recorded packets into its decode pipeline, and three capture formats are documented.

The pragmatic bench has two layers:
1. A **transport abstraction in the C code** (a `read_msg`/`write_msg` interface over libusb, QNX io-usb, or a file/socket replayer).
2. Optionally a **Linux USB gadget** (FunctionFS/configfs on a board with a UDC, or raw-gadget + dummy_hcd on a single Linux box). This presents 1314:1520 with one vendor-class interface and two bulk endpoints, so even the real CIC's QNX USB stack can be exercised against recorded sessions.

### Cited Findings
- **carlink replay ("Capture Playback").** It "allows replaying previously captured USB sessions without requiring a physical adapter connection". It is injection-based: `CaptureReplaySource` reads the packets, then `CapturePlaybackManager` strips headers and feeds the same H.264 renderer and audio manager as live USB. — [capture_playback.md](https://github.com/lvalen91/CPC200-CCPA_resources/blob/main/documentation/04_Implementation/capture_playback.md)
- **Three capture formats are documented:**
  - **carlink_native:** `capture.json` metadata plus `capture.bin` holding raw protocol packets. Each packet is a 16 B header, then a 20 B video header, then Annex-B H.264.
  - **"alternate-host":** the same, plus a 12 B per-record prefix.
  - **carlink_macOS "CLNK":** a 256 B file header, then per-record `dir(1) ts_ms(4) type(4) len(4) payload`. It **truncates video payloads to 512 B**, so these captures cannot be replayed.
  - Source: [capture_playback.md](https://github.com/lvalen91/CPC200-CCPA_resources/blob/main/documentation/04_Implementation/capture_playback.md)
- **Session transcripts are published as documentation.** `session_examples.md` ("VERIFIED via USB capture analysis", Jan 2026 captures) gives packet sequences for CarPlay and AA sessions. It also covers an iPhone↔adapter wireless handshake captured with `wifi.pcap`, `bt.pcap` and `ttyLog.txt`. — [session_examples.md](https://github.com/lvalen91/CPC200-CCPA_resources/blob/main/documentation/04_Implementation/session_examples.md)
- **Per-session video statistics are published.** One example:
  - CarPlay 1280×720: 216 s, 4,733 frames, 1.98 Mbps average, frames from 313 B to 164,824 B, effective 21.9 fps.
  - Only 1 IDR in the whole session.
  - "100% of sessions begin with SPS+PPS+IDR bundle". SPS/PPS are never sent standalone.
  - Source: [video_protocol.md](https://github.com/lvalen91/CPC200-CCPA_resources/blob/main/documentation/02_Protocol_Reference/video_protocol.md)
- **Small binary captures are committed in OCBM** (`docs/ops/captures/2026-07-24_carplay_cmd_capture.bin`, 10.5 KB, and `..._event_capture.bin`). OCBM is Unlicense, except `baseline/` which is GPL. These are command/event captures, not full A/V sessions. — [lvalen91/ocbm](https://github.com/lvalen91/ocbm)
- **Wire-level descriptors of the dongle's host-facing gadget:**
  - Interface class 0xFF, bulk **IN 0x83 / OUT 0x02**, 512-byte max packet size, USB 2.0 High Speed.
  - VID 0x1314, PID 0x1521 "Auto Box". The PID is configurable through `USBPID` in `riddle.conf`, and a different unit measured 0x1520.
  - The dongle runs this as an Android-style AOA accessory gadget on the ChipIdea controller `ci_hdrc.1`.
  - Source: [CPC200-CCPA_SSH_over_USB_NCM.md](https://github.com/lvalen91/CPC200-CCPA_resources/blob/main/documentation/CPC200-CCPA_SSH_over_USB_NCM.md)
- **Raw Gadget vs FunctionFS:**
  - Raw Gadget "can be used to emulate software-controlled USB devices, both physical and virtual ones". Physical emulation needs a board with a UDC (e.g. Raspberry Pi). **Virtual emulation needs no hardware and relies on the Dummy HCD/UDC module**: the device connects to the same kernel.
  - For production emulation of standard classes, the project recommends configfs/FunctionFS over raw-gadget. GadgetFS and the FunctionFS composite function can emulate arbitrary classes but sanity-check responses.
  - Limitations: no SuperSpeed, **dummy_hcd has no isochronous support** (irrelevant here, since the dongle protocol is bulk-only), and no hubs.
  - Raw Gadget's last push was 2026-01-26.
  - Source: [xairy/raw-gadget README](https://github.com/xairy/raw-gadget); kernel docs it links: [raw-gadget.rst](https://git.kernel.org/pub/scm/linux/kernel/git/torvalds/linux.git/tree/Documentation/usb/raw-gadget.rst), [gadget_configfs](https://docs.kernel.org/usb/gadget_configfs.html)
- **Encryption needs handling in a replayer.** The vendor app sends CMD_ENABLE_CRYPT (0xF0) with a nonce for AES session-key derivation. FastCarPlay's `decoder.py` decrypts AES dumps. — [initialization.md](https://github.com/lvalen91/CPC200-CCPA_resources/blob/main/documentation/01_Firmware_Architecture/initialization.md), [FastCarPlay](https://github.com/niellun/FastCarPlay)

### Inferences
- **Recommended layering for the CIC code:**
  - A `dongle_transport` vtable with `open`/`bulk_read`/`bulk_write`/`close`, implemented three ways:
    - (a) libusb on the Linux/macOS host
    - (b) QNX io-usb on the CIC
    - (c) a "replay" implementation that reads a capture file and paces it by timestamp
  - Add a scripted "fake dongle" state machine that answers Open, Plugged and Phase and streams recorded 0x06/0x07 payloads. This gives deterministic CI tests with no hardware.
  - Keep the host's **outgoing** messages too, so replays can assert the init order and heartbeat cadence (2 s, first beat after init, under 10 s).
- **Capture format.** Recording `dir + ts + full 16 B header + full payload` (i.e. the carlink_native style plus direction and time) is strictly more useful than CLNK. Do not truncate video.
- **USB-level emulation for testing the real CIC USB host stack.** Run a configfs gadget with FunctionFS on a Raspberry Pi Zero 2 W, Pi 4 or CM4 USB-C/OTG port. Set idVendor=0x1314, idProduct=0x1520, one interface of class 0xFF with bulk IN 0x83 (or the nearest the UDC allows) and bulk OUT 0x02, at HS 512 B MPS. A userspace program then replays recorded sessions into the CIC. On a single Linux PC, raw-gadget + dummy_hcd lets the libusb host build talk to a fake dongle with no extra hardware.
- **Endpoint numbers.** Endpoint addresses chosen by FunctionFS depend on the UDC. A host implementation should discover endpoints from descriptors rather than hard-code 0x83/0x02. The pyusb/node-carplay hosts already do this.
- **Building your own corpus.** The easiest way is carlinkit-cxx's `carlinkit-probe` (raw `out.h264`/`out.pcm`), or a usbmon pcap on Linux (see §3) parsed into messages.

### Gaps
- **No publicly downloadable full A/V session capture** (pcap or .bin with complete video) of dongle↔host traffic was found. The CPC200 docs describe captures and quote statistics, but the raw Jan 2026 capture files are not in the repo tree I listed. Only OCBM's small command/event captures are public.
- No existing FunctionFS or raw-gadget script for 1314:1520 was found. It would have to be written (straightforward: one vendor interface, two bulk endpoints).
- I did not verify whether the dongle requires any vendor control requests or AOA handshake from the host before the bulk protocol starts. Hosts like node-carplay just claim interface 0 and use bulk. Check `usb_protocol.md` before writing an emulator.

---

## 3. Capturing traffic: usbmon/Wireshark, macOS, hardware analysers, dissectors

### Takeaway
**Linux + usbmon + Wireshark is the only reliable free software capture path.** macOS USB capture (the XHC20 interface trick) needs SIP disabled and is reported broken on macOS 15.x. For capture independent of OS, and for sniffing the real CIC↔dongle link in the car, the open-hardware **Cynthion + Packetry** analyser (USB 2.0 HS, BSD-3-Clause) is the practical tool. Packetry v0.5.0 was released 2025-09-30 and the repo is still active in Nov 2026. **No Wireshark dissector for the Carlinkit 0x55aa55aa protocol was found.** Writing a small Lua dissector, or post-processing with a script, is needed.

### Cited Findings
- **Wireshark's USB capture wiki** covers Linux usbmon and macOS. On macOS, capture "is possible since Wireshark 2.4.0, libpcap 1.9.0, and macOS High Sierra, using the XHC20 interface", which needs `ifconfig XHC20 up` as root first. — [Wireshark wiki: CaptureSetup/USB](https://wiki.wireshark.org/CaptureSetup/USB)
- **macOS caveats:**
  - On Big Sur and later, you "have to disable System Integrity Protection in order to capture USB traffic on macOS". — [ask.wireshark.org Q30854](https://ask.wireshark.org/question/30854/how-do-i-capture-usb-traffic-on-macos)
  - The interface name depends on the controller; `ioreg -w0 -rc AppleUSBHostController` identifies it. — [Apple Developer Forums 95380](https://developer.apple.com/forums/thread/95380)
  - A user report says `sudo ifconfig XHC20 up` "doesn't seem to work anymore in macOS 15.6.1". This is unofficial. — [Apple Developer Forums 124875](https://developer.apple.com/forums/thread/124875)
- **Packetry:**
  - "A fast, intuitive USB 2.0 protocol analysis application for use with Cynthion", written in Rust/GTK4, BSD-3-Clause.
  - Loads `.pcap` with `LINKTYPE_USB_2_0`.
  - v0.5.0 added PcapNG with custom non-packet blocks, VBUS power control and Cynthion non-packet events.
  - Builds on Linux, macOS (Homebrew gtk4) and Windows.
  - Source: [greatscottgadgets/packetry](https://github.com/greatscottgadgets/packetry)
- **Cynthion** is BSD-3-Clause; latest tools release 0.2.5 on 2026-05-22. — [greatscottgadgets/cynthion](https://github.com/greatscottgadgets/cynthion)
- **Dongle-side logs are an alternative capture point.** The dongle's main protocol daemon `ARMadb-driver` logs to `/tmp/userspace.log`. The firmware also has a serial console at 9600 8N1 on UART1. — [initialization.md](https://github.com/lvalen91/CPC200-CCPA_resources/blob/main/documentation/01_Firmware_Architecture/initialization.md), [SSH_over_USB_NCM.md](https://github.com/lvalen91/CPC200-CCPA_resources/blob/main/documentation/CPC200-CCPA_SSH_over_USB_NCM.md)
- **Existing parsers to build on:** FastCarPlay ships a Python USB-dump decoder (`decoder.py`, including AES). The CPC200 docs describe capture formats and header layouts (16 B header, 20 B video header: width, height, encoderState, PTS, flags). — [FastCarPlay](https://github.com/niellun/FastCarPlay), [capture_playback.md](https://github.com/lvalen91/CPC200-CCPA_resources/blob/main/documentation/04_Implementation/capture_playback.md)
- **encoderState is unreliable.** The video doc warns that the `encoderState` field is not a reliable codec selector ("Do not pick a decoder from encoderState — parse the SPS"). — [video_protocol.md](https://github.com/lvalen91/CPC200-CCPA_resources/blob/main/documentation/02_Protocol_Reference/video_protocol.md)

### Inferences
- **Capture recipe for a host bench on Linux:**
  1. `modprobe usbmon`
  2. Capture `usbmonN` in Wireshark or dumpcap, filtered by `usb.idVendor == 0x1314`, or by bus/device address.
  3. Post-process the bulk payloads with a small script that reassembles 0x55aa55aa messages across URBs. Large video messages span many 512 B packets and URBs, and the 49152 `packetMax` from Open is the transfer size.
  4. Emit `.h264` and per-type message logs.
- **Capture recipe on macOS:** skip host capture. Log inside the host app instead, by tapping the transport abstraction. That is portable to QNX too.
- **In-car capture.** Put a Cynthion inline between the CIC USB port and the dongle. It is the only way to see what the real CIC/QNX host sends without modifying the car. Export pcap and feed the same parser. Cynthion is HS-capable and the dongle link is USB 2.0 HS.
- **Wireshark dissector.** A Lua plugin registered on `usb.bulk` with a heuristic on the `aa 55 aa 55` LE magic would be small (16 B header plus type table). None exists publicly, so this is a candidate deliverable.

### Gaps
- No Wireshark dissector or Kaitai spec for the Carlinkit protocol was found.
- I could not confirm the macOS 26 (Tahoe) status of XHC20 capture on Apple Silicon. Only 15.x user reports were found.
- Commercial analysers (Total Phase Beagle, Ellisys) were not researched. Cynthion is sufficient for USB 2.0 HS.

---

## 4. Dongle firmware: Linux on i.MX6UL/Allwinner; root/SSH access; inspecting the dongle's CarPlay stack

### Takeaway
CPC200 dongles are Linux boxes. The classic CCPA/U2W family uses an NXP i.MX6UL (marked with a fake "Atmel AT91SAM9260" label), 16 MB SPI NOR, a Realtek, NXP or Broadcom radio, and kernel 3.14. Newer "Mini Ultra" and C2Air units use an Allwinner V821/V851S/V553, Ingenic X1600 or Axera AX520.

Root access is well documented:
- custom firmware images ([ludwig-v](https://github.com/ludwig-v/wireless-carplay-dongle-reverse-engineering))
- dropbear SSH with a blank root password over the dongle's Wi-Fi or over USB-NCM
- UART at 9600 baud

The dongle's stack (ARMadb-driver, ARMiPhoneIAP2, AppleCarPlay/AirPlay 320.17, mdnsd, boa) has been extensively reverse-engineered. In 2026, three fully **open replacement firmwares** appeared:
- **LIVI Link** (GPL, mainline Linux 7.x)
- **CatPlay** (Rust, from scratch, *no licence file*)
- **OCBM** (Unlicense + GPL baseline)

### Cited Findings
- **ludwig-v hardware notes:** flash Macronix 25L12835F 16 MB; SoC "Freescale i.MX6 UltraLite", ARM Cortex-A7 with a "**Fake** ATMEL AT91SAM9260 marking"; Wi-Fi/BT is RTL8822BS/CS, RTL8733BS, Marvell, Broadcom or IW416 over SDIO.
- **ludwig-v firmware history:**
  - Root access was first gained in 2020 by flashing a custom image.
  - Carlinkit changed firmware packing in 2021.03.06 ("now pwned in 2025") and hardened the kernel against strace.
  - Rooting today: "It is possible to gain root access ... by flashing any Custom Firmware available".
  - Licence GPL-3.0, 985 stars, last push 2026-07-23.
  - Source: [ludwig-v README](https://github.com/ludwig-v/wireless-carplay-dongle-reverse-engineering)
- **Root shell on CPC200-CCPA/A15W, verified 2026-05-30 on firmware 2025.10, kernel `3.14.52`:**
  - `ssh root@192.168.43.1` with a blank password over the dongle's Wi-Fi AP, or a UART root shell at 9600 8N1.
  - After stopping the gadget cycler, switch the external gadget to CDC-NCM and `ssh root@192.168.50.2` over the USB cable.
  - The changes are volatile; a reboot restores normal operation.
  - Source: [CPC200-CCPA_SSH_over_USB_NCM.md](https://github.com/lvalen91/CPC200-CCPA_resources/blob/main/documentation/CPC200-CCPA_SSH_over_USB_NCM.md)
- **Boot chain:**
  - `/etc/init.d/rcS` runs `/script/start_main_service.sh`, which starts `ARMadb-driver` ("Main USB protocol handler", logging to `/tmp/userspace.log`), `mdnsd`, iAP2/NCM drivers, `boxNetworkService` and the `boa` web server.
  - A user hook at `/script/custom_init.sh` runs early.
  - The firmware was originally by "DongGuan HeWei Communication Technologies" (2015).
  - Source: [initialization.md](https://github.com/lvalen91/CPC200-CCPA_resources/blob/main/documentation/01_Firmware_Architecture/initialization.md)
- **CPC200-CCPA_resources contents** (MIT, last push 2026-11-30): stock and custom firmware, **raw 16 MB SPI flash dumps**, decompiled AutoKit APK, security analysis (secure boot/HAB, firmware encryption), binary analysis of `ARMAndroidAuto`/iAP2 and the MFi 2.0C coprocessor spec. The CCPA "has no FEL, no U-Boot console, and no recovery except a kernel-initramfs recovery boot … or an SPI programmer". — [CPC200-CCPA_resources README](https://github.com/lvalen91/CPC200-CCPA_resources)
- **The dongle terminates CarPlay itself** (verified on a wireless pairing capture):
  - It runs BT iAP2 identification and MFi auth (cert 945 B, 128 B RSA signature), then a Wi-Fi credential handover.
  - It then starts AppleCarPlay with AirPlay 320.17, with RTSP on TCP 5000, HomeKit pair-setup/pair-verify and a second MFi signature. There is no FairPlay.
  - The MFi chip is real hardware on I²C bus 1 at address 0x11.
  - "The host app never participates in it."
  - Source: [session_examples.md](https://github.com/lvalen91/CPC200-CCPA_resources/blob/main/documentation/04_Implementation/session_examples.md)
- **LIVI Link:**
  - Reflashes supported dongles (i.MX6UL with IW416/88W8987/RTL8822CS/BS/BCM4354; Allwinner V821B; Axera AX520) with LIVI's own mainline Linux 7.3.x firmware.
  - Provides **"MFi authentication over the network"**, a Wi-Fi AP and Bluetooth to a LIVI host.
  - A backup of the vendor firmware is taken first.
  - Rescue system over USB NCM at `telnet 10.10.10.1`.
  - GPL-3.0.
  - Source: [LIVI-LINK.md](https://github.com/f-io/LIVI/blob/main/LIVI-LINK.md)
- **CatPlay:**
  - "a complete implementation of CarPlay protocol, dual-role (transmitter/receiver) with both USB and WiFi/Bluetooth support … AirPlay, HomeKit, MFi and iAP2 … from scratch - in Rust", running on dongles because "an Apple MFi chip is a requirement".
  - Car-compatibility table includes QNX MIB2 units.
  - **No licence file** (GitHub API returns 404 for the licence), so it is all-rights-reserved by default.
  - Source: [catplay-labs/catplay](https://github.com/catplay-labs/catplay)
- **OCBM:**
  - "an open, modular protocol that carries CarPlay … and Android Auto … between a phone-facing adapter and a host", replacing the closed Carlinkit protocol on the CPC200-CCPA.
  - Wired CarPlay needs the stock kernel's `android_usb` gadget; on the mainline baseline it is wireless-only.
  - Licence: Unlicense, with `baseline/` GPL-3.0 because it derives from LIVI.
  - Source: [lvalen91/ocbm](https://github.com/lvalen91/ocbm)

### Inferences
- **Root on the bench dongle is cheap and very valuable.** `tail -f /tmp/userspace.log` while the head-unit code runs shows the dongle's interpretation of each message: Open parameters accepted, phase changes, why it reset. Stay on stock firmware for protocol fidelity. LIVI Link, CatPlay and OCBM all *replace* the 0x55aa55aa protocol, so a reflashed dongle no longer behaves like a stock Autokit.
- **OCBM, CatPlay and LIVI Link point to an alternative future architecture:** a dongle as "MFi + radio" accessory with a different host protocol. CatPlay's ability to act as a CarPlay *receiver* on dongle hardware is relevant to a possible later native path. Its missing licence means it cannot be reused.

### Gaps
- Not researched in depth (by instruction): XDA/Reddit firmware threads, per-version behaviour differences, and whether newer Carlinkit firmware enforces host-side encryption.

---

## 5. Apple-side tools: Xcode CarPlay Simulator, iOS Simulator CarPlay window, native-path references

### Takeaway
**CarPlay Simulator** is a Mac app (part of Additional Tools for Xcode, and launched from **Device Hub** in the iOS 27 era). It "simulates the CarPlay environment with the help of a connected iPhone". In effect the Mac acts as a CarPlay head unit to a real iPhone over USB, with configurable display size and resolution.

It is a good **behavioural reference**: you see what a correct head unit at 800×480 looks like and which events the phone sends. It is a poor **capture point**:
- Its protocol stack is closed.
- macOS USB capture is broken or needs SIP off.
- No public tooling exposes its decrypted streams.

The Xcode iOS Simulator's CarPlay window is app-dev only, and Apple's iOS 27 docs say CarPlay development "requires an iPhone connected to your Mac and the CarPlay Simulator app".

For native wired CarPlay on Linux/macOS, the open references in 2026 are LIVI (GPL-3.0, needs a real MFi coprocessor or LIVI Link) and CatPlay (no licence).

### Cited Findings
- "CarPlay Simulator is a Mac app that simulates the CarPlay environment with the help of a connected iPhone… The window also provides ways to configure the CarPlay environment, including options to change the size and resolution of the display, change environmental settings, and simulate relevant events." — [Apple: Testing your app in CarPlay Simulator](https://developer.apple.com/documentation/carplay/testing-your-app-in-carplay-simulator.md)
- "In iOS 27 and later, CarPlay development requires an iPhone connected to your Mac and the CarPlay Simulator app." Launch flow: Device Hub, then select the iPhone, then Device > CarPlay Simulator. Otherwise "download the additional tools for Xcode to get the CarPlay Simulator app and run it directly". — [Apple: Testing your app in CarPlay Simulator](https://developer.apple.com/documentation/carplay/testing-your-app-in-carplay-simulator.md)
- Apple says it "is useful as an initial validation step", and recommends also testing "in a vehicle or aftermarket system … that supports Wireless CarPlay so your iPhone can connect wirelessly to the head unit and via cable to your Mac for debugging". — [Apple: Testing your app in CarPlay Simulator](https://developer.apple.com/documentation/carplay/testing-your-app-in-carplay-simulator.md)
- An Apple engineer on the forums: Device Hub does not support CarPlay with simulators, but does support CarPlay for physical devices connected by USB cable. — [Apple Developer Forums 834440](https://developer.apple.com/forums/thread/834440)
- **Reliability problems reported:** "Accessory Not Supported" errors on some Macs, "stuck on Connecting to phone" (one thread dates it from March 2025), and a Personal Hotspot conflict. — [Forums 707164](https://developer.apple.com/forums/thread/707164), [Forums 820460](https://developer.apple.com/forums/thread/820460), [Forums 751738](https://developer.apple.com/forums/thread/751738)
- **LIVI native CarPlay:**
  - Implements "the CarPlay accessory side natively, wired and wireless, on Linux, macOS and Android"; "wired sessions run directly over the USB cable (no OTG required)".
  - H.264 and H.265 hardware decode.
  - MFi routes: an I²C coprocessor, LIVI Link (network MFi) or "Certificate import". It states that the MFi chip "cannot be emulated and that LIVI neither ships nor bypasses".
  - GPL-3.0.
  - Source: [LIVI README](https://github.com/f-io/LIVI)

### Inferences
- **Use CarPlay Simulator as a UX and behaviour oracle, not as protocol tooling.** Set it to 800×480 to preview how CarPlay lays out on a CIC-sized screen, and to check that the phone accepts that size. It does not help with the dongle path, since the dongle terminates CarPlay internally.
- **Capturing native wired CarPlay at the USB level** between a Mac running CarPlay Simulator and an iPhone would need a Cynthion inline. The payload is iAP2 plus NCM/IP carrying encrypted AirPlay (HomeKit-paired), so the capture would show framing and timing only, not decodable video. This is consistent with the dongle analysis, which shows AirPlay secured by HomeKit pairing.
- **For a later native path,** LIVI is the readable reference implementation, but GPL-3.0 prevents reuse in a PolyForm-NC codebase. MFi hardware (coprocessor on I²C) remains a hard requirement for any legitimate native implementation.

### Gaps
- I could not retrieve Apple's older "Using the CarPlay Simulator" page (404) or the Xcode "Simulating an external display or CarPlay" page (timeout). So I cannot quote the exact list of selectable resolutions or confirm whether the iOS Simulator CarPlay window is formally removed in Xcode 27.
- No source confirms which transport CarPlay Simulator uses with the iPhone. Wired USB is implied by "connected iPhone" plus Device Hub USB support.
- No public tool was found that extracts streams from CarPlay Simulator.

---

## 6. Practical CarPlay video bench: can dongle H.264 be constrained to 800×480 "baseline-ish"? Analysis tools

### Takeaway
**Resolution and fps can be constrained** through the Open message (width/height/fps) and the iPhone honours the requested size. **The profile cannot be constrained.** Every documented CarPlay stream through the dongle is **H.264 High profile (100)**:
- Level 3.1 at 720p, rising to 4.0/5.0 for large screens.
- My decode of the published SPS/PPS shows **CABAC, max_num_ref_frames=4, POC type 0, progressive, no B-frames**.
- Only one IDR per session, with IDRs requested on demand ("Frame sync").

Android Auto through the same dongle is **Constrained Baseline L3.1, CAVLC, 1 ref frame**.

So the old CIC decoder must handle High profile with CABAC and 4 reference frames at 800×480. If it is Baseline-only, CarPlay via a dongle needs transcoding and AA does not. Verify with ffprobe, ffmpeg's `trace_headers` bitstream filter and h264_analyze.

### Cited Findings
- The Open message carries width, height, fps, format (1 = basic/minimal IDR, 5 = full H.264 responsive to frame-sync) and packetMax. — [initialization.md](https://github.com/lvalen91/CPC200-CCPA_resources/blob/main/documentation/01_Firmware_Architecture/initialization.md)
- The CarPlay navigation/cluster stream was delivered at the host-configured resolution ("1280×720 @ 24 fps requested → honored"), H.264 **High profile level 3.1** (`27 64 00 1f`). — [video_protocol.md](https://github.com/lvalen91/CPC200-CCPA_resources/blob/main/documentation/02_Protocol_Reference/video_protocol.md)
- **Published CarPlay main-video parameters, 1280×720:** "Profile: High (100) Level: 3.1 SPS: 2764001fac13145014016e9b8086830368221196 PPS: 28ee3cb0". NAL distribution: 1 IDR, 4,732 P-frames. — [video_protocol.md](https://github.com/lvalen91/CPC200-CCPA_resources/blob/main/documentation/02_Protocol_Reference/video_protocol.md)
- **H.264 configuration table:** "Profile: High Profile (100)". "The H.264 level is negotiated per session." The iPhone advertises `h.264Level5.1` capability. Encoded levels: 5.0 at 2400×960@60, 4.0 at 2400×788@30. "no B-frames (I+P only stream confirmed)". — [video_protocol.md](https://github.com/lvalen91/CPC200-CCPA_resources/blob/main/documentation/02_Protocol_Reference/video_protocol.md)
- **"800×480 thumbnail encoder phase":** "Fresh AirPlay sessions start with a low-resolution 800×480 encoder … switching to full resolution within 344ms." The first IDR may be a 1,206 B "boot-screen frame". — [video_protocol.md](https://github.com/lvalen91/CPC200-CCPA_resources/blob/main/documentation/02_Protocol_Reference/video_protocol.md)
- **Android Auto through the dongle:** "Profile: Baseline (66) Level: 3.1 Constraint flags: 0x40 SPS: 6742401fe900a00b74d40404041e100854 PPS: 68ca8f20"; Pixel uses `c2.google.avc.encoder`, "Baseline (66), Constrained Baseline … CAVLC". 800×480 is listed among typical resolutions ("Basic head units"), and AA's own resolution table includes `VIDEO_800x480` at 60 fps. — [video_protocol.md](https://github.com/lvalen91/CPC200-CCPA_resources/blob/main/documentation/02_Protocol_Reference/video_protocol.md)
- **SpsPpsMode options** exist in the adapter config: "Re-inject - prepend cached SPS/PPS before each IDR" and "Repeat - duplicate SPS/PPS in every video packet". — [video_protocol.md](https://github.com/lvalen91/CPC200-CCPA_resources/blob/main/documentation/02_Protocol_Reference/video_protocol.md)
- **Local ffmpeg tooling** (Homebrew ffmpeg on this Mac, checked 2026-12-13) provides the `trace_headers`, `h264_metadata` (which can rewrite level, crop and VUI) and `filter_units` bitstream filters. — local `ffmpeg -bsfs` / `ffmpeg -h bsf=h264_metadata` output
- **h264bitstream / `h264_analyze`:** "A complete set of functions to read and write H.264 video bitstreams, in particular to examine or modify headers". LGPL-2.1, last push 2024-06-20 (stale but functional). — [aizvorski/h264bitstream](https://github.com/aizvorski/h264bitstream)
- carlinkit-cxx's `carlinkit-probe` dumps `out.h264` directly from a live dongle session. `CARLINKIT_RESOLUTION`/`CARLINKIT_FPS` set the Open parameters. — [carlinkit-cxx README](https://github.com/jwinarske/carlinkit-cxx)

### Inferences
**My own SPS/PPS decode** (a small exp-Golomb parser run on the hex strings published in `video_protocol.md`; worth re-verifying with `trace_headers`):

| Stream | Profile / level | Ref frames | Other SPS fields | Entropy (from PPS) |
|---|---|---|---|---|
| CarPlay main 1280×720 | High 100, level 31 | 4 | chroma 4:2:0, no scaling matrix, `log2_max_frame_num`=12, POC type 0, frame_mbs_only=1, VUI present | CABAC (`28ee3cb0` → entropy_coding_mode_flag=1) |
| CarPlay nav 1200×500 | High, level 31 | 4 | same as main | not decoded |
| AA 1280×720 | Baseline 66, level 31 | 1 | constraint flags 0x40 | CAVLC (`68ca8f20` → flag=0) |

**Bench procedure for "will the CIC decoder cope":**
1. Request 800×480 at 30 fps (or lower) in Open, with format 5 so IDRs can be requested after decoder resets.
2. Record with carlinkit-probe or the replay recorder.
3. Run `ffprobe -show_streams -select_streams v -show_entries stream=profile,level,refs,has_b_frames,width,height out.h264`.
4. Run `ffmpeg -i out.h264 -c copy -bsf:v trace_headers -f null -` to see `max_num_ref_frames`, `entropy_coding_mode_flag`, `transform_8x8_mode_flag` and VUI/bumping parameters.
5. Feed the same file through the target decoder (on the CIC, or an SH4/QNX decoder harness) and compare frame CRCs with `ffmpeg -f framemd5`.

**Expect a mid-stream SPS change at session start** (800×480 thumbnail, then the requested size, which is also 800×480 here), plus a possible tiny boot-screen IDR. The CIC decoder must handle re-initialisation on a new SPS.

**If the CIC decoder is Baseline-only or limited to 1 reference frame,** dongle CarPlay at native profile will not decode. Options:
- (a) transcode on an intermediate box, which defeats the purpose of a pure CIC solution
- (b) software decode on the SH4, which is unrealistic for High/CABAC at 800×480@30
- (c) use the dongle's Android Auto mode (Baseline/CAVLC) as the easy first target

`h264_metadata` can rewrite level/VUI flags but **cannot** convert High→Baseline. That needs a full re-encode.

### Gaps
- No source shows the iPhone emitting anything other than High profile for CarPlay, nor any host-side setting (in the dongle protocol or native CarPlay) that requests Baseline or Main. I could not confirm whether native CarPlay lets the accessory declare a maximum profile or level.
- I did not find published SPS hex for an actual 800×480 CarPlay session. The level would presumably drop to ≤3.0, but this is unverified.
- Elecard StreamEye (commercial) was not researched. ffprobe/trace_headers plus h264_analyze cover the needed checks.
- The CIC's own hardware H.264 decoder capabilities (profile, refs, max level) are outside this note's scope and are the key unknown for go/no-go.
