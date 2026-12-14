# CarPlay on BMW CIC HIGH: feasibility of reusing the wired Android Auto plugin

Research date: 2026-12-13. Base: the AAPlugin repo (README.md, docs/ARCHITECTURE.md, docs/FINDINGS.md), read locally. Primary external sources: source code of `rhysmorgan134/node-CarPlay` (MIT), the reverse-engineering docs in `lvalen91/CPC200-CCPA-Firmware-Dump` (MIT, docs updated through 2026-11), `ludwig-v/wireless-carplay-dongle-reverse-engineering` (GPL-3.0), the `f-io/LIVI` README and source (GPL-3.0-or-later), and Apple MFi pages.

Repo-local facts used below (from this repo's docs, no URL needed): the DM642 decoder takes `AVC1`/`M4AC` only (PCM fourccs `PCMA`/`DVDA` were rejected in the car); the patched width limit is 800, the macroblock limit is 1620/frame, and the output is 720 px wide. The DSP clock only starts once AAC audio fills its buffer, which is why cicaalive sends silent AAC. Voice is played as 16 kHz PCM on io-audio `FABSDS` (card 0 dev 1) under audio connection `0x31`, and the mic is captured on `FACBMIC` voice 2 at 16 kHz. iDrive keys arrive through `terminalUI` page 210 (13/14 rotary, 8 push, 9..12 directions, 2 back).

---

## Q1. Native wired CarPlay: requirements, transport, and whether it can work without an MFi chip

### Takeaway
Native CarPlay requires (a) Apple MFi authentication, which in practice means a hardware coprocessor (2.0C RSA or 3.0 ECDSA) on I2C, or a remote "signing oracle", and (b) a full AirPlay-derived receiver: iAP2, pairing, ChaCha20-Poly1305 A/V, RTSP/plists, and AAC-LC plus AAC-ELD audio. Wired CarPlay no longer strictly needs a USB role switch: LIVI runs it from a plain USB host. Even so, porting the whole stack to QNX 6.3.2/SH4 with gcc 3.3.5 is a very large job, and there is no legal or software-only way around the MFi chip.

### Cited Findings
- Apple's MFi licensed technologies include both "Authentication coprocessors" and "CarPlay". Apple supplies the authentication IC only to approved manufacturers. Membership is for companies/organizations (USD 99/year). The MFi FAQ says individuals making accessories for personal use need not join, but that does not give them access to chips or CarPlay specs. — [MFi FAQ](https://mfi.apple.com/faqs); [How the Program Works](https://mfi.apple.com/en/how-it-works); [Who Needs to Join](https://mfi.apple.com/en/who-should-join); [What You Need to Enroll](https://mfi.apple.com/enroll)
- LIVI (open-source Rust head unit) states: "CarPlay requires the accessory to authenticate against the phone. The usual way is an Apple MFi authentication coprocessor, a hardware chip that cannot be emulated and that LIVI neither ships nor bypasses." It offers three routes: an MFi coprocessor on I2C, a "LIVI Link" (a reflashed CarPlay dongle that provides MFi authentication over the network), or "Certificate import" (files not shipped). — [LIVI README](https://github.com/f-io/LIVI/blob/main/README.md); [LIVI-LINK.md](https://github.com/f-io/LIVI/blob/main/LIVI-LINK.md)
- LIVI claims native wired and wireless CarPlay on Linux/macOS/Android, with "wired sessions run directly over the USB cable (no OTG required)", knob/d-pad input, mic uplink, Siri, and H.264/H.265. — [LIVI README](https://github.com/f-io/LIVI/blob/main/README.md)
- How LIVI's host-only wired path works (source): Apple VID 0x05ac; it switches the iPhone to USB configuration 6 (`CP_CONFIG = 6`, default 4), runs usbmux plus lockdown with a pair record (the "Trust" pairing), and opens lockdown service `com.apple.carkit.service`. It also bridges a userspace CDC-NCM link (NTB parsing, IPv6) to its own network stack. — [iap2-usbmux/src/lib.rs](https://github.com/f-io/LIVI/blob/main/native/crates/iap2-usbmux/src/lib.rs); [iap2-wired/src/carkit.rs](https://github.com/f-io/LIVI/blob/main/native/crates/iap2-wired/src/carkit.rs); [iap2-usbmux/src/ncm/mod.rs](https://github.com/f-io/LIVI/blob/main/native/crates/iap2-usbmux/src/ncm/mod.rs)
- The classic (dongle) wired-CarPlay model is the role-switched one. On the Carlinkit CPC200-CCPA, the phone-facing Type-A port is OTG dual-role: host by default, then it "switches to peripheral mode to present the `iap2,ncm` gadget (VID 0x08e4)" for a wired iPhone. Stock wired CarPlay runs "the same AirPlay session over USB-CDC-NCM (IPv6), TCP 5000". — [CPC200 hardware_platform.md](https://github.com/lvalen91/CPC200-CCPA-Firmware-Dump/blob/main/documentation/01_Firmware_Architecture/hardware_platform.md); [ncm_carplay_relay_feasibility.md](https://github.com/lvalen91/CPC200-CCPA-Firmware-Dump/blob/main/documentation/06_Reference/ncm_carplay_relay_feasibility.md)
- The CarPlay receiver work: the adapter "runs BT/iAP2, two MFi-chip signatures, HomeKit pair-setup/verify, and decrypts the ChaCha20-Poly1305 A/V". — [ncm_carplay_relay_feasibility.md](https://github.com/lvalen91/CPC200-CCPA-Firmware-Dump/blob/main/documentation/06_Reference/ncm_carplay_relay_feasibility.md)
- The phone-to-receiver audio is compressed: AAC-LC 48 kHz stereo for media, and AAC-ELD for alerts, telephony and speech (mic uplink is also AAC-ELD duplex). — [CPC200 audio_formats.md](https://github.com/lvalen91/CPC200-CCPA-Firmware-Dump/blob/main/documentation/03_Audio_Processing/audio_formats.md)
- The resolution reaches the iPhone only through the AirPlay SETUP `displayInfo`/`viewAreas` plist (`widthPixels`, `heightPixels`, `maxFPS`, `safeArea`, `primaryInputDevice`). iAP2 carries no resolution. — [CPC200 video_protocol.md](https://github.com/lvalen91/CPC200-CCPA-Firmware-Dump/blob/main/documentation/02_Protocol_Reference/video_protocol.md)
- MFi chip generations: `MFI337S3959` (2.0C) uses RSA-1024/SHA-1 with a 20-byte challenge and an expired 2015-2022 cert that the doc says is still accepted. `MFI343S00177` (3.0) uses ECDSA P-256/SHA-256 with a 32-byte challenge, valid to 2049. Both are I2C parts, and an open KiCad Pi HAT (`signalius/MFI_Chip_Rpi_Hat`) carries both. — [CPC200 external_landscape_survey.md](https://github.com/lvalen91/CPC200-CCPA-Firmware-Dump/blob/main/documentation/06_Reference/external_landscape_survey.md)
- Evidence on dongle MFi chips: the CPC200-CCPA has a real chip at `/dev/i2c-1:0x11` that produces valid RSA signatures. Two separate Carlinkit adapters held bit-identical certificates and private-key behaviour, which the author reads as "clone silicon programmed with leaked Apple-issued credentials". — [CPC200 MFi findings.md](https://github.com/lvalen91/CPC200-CCPA-Firmware-Dump/blob/main/documentation/_evidence/MFi_research/docs/findings.md)
- Status of open receivers: as of 2026-06 the CPC200 authors had MFi/iAP2 authentication succeeding through a dongle-as-oracle, but iOS tore the session down before A/V. They found "No one publicly has a committed, working, dongle-free, non-Apple-hardware CarPlay receiver". Much of the field builds on `45clouds/WirelessCarPlay`, which they describe as an open mirror of Apple's AccessorySDK. LIVI's later README (Dec 2026) claims a working native stack, so the June statement looks outdated. — [external_landscape_survey.md](https://github.com/lvalen91/CPC200-CCPA-Firmware-Dump/blob/main/documentation/06_Reference/external_landscape_survey.md); [LIVI README](https://github.com/f-io/LIVI/blob/main/README.md)
- UxPlay (GPL-3.0, "AirPlay Unix mirroring server") is an AirPlay mirroring receiver, not a CarPlay accessory, so it does not cover MFi/iAP2. — [FDH2/UxPlay](https://github.com/FDH2/UxPlay)

### Inferences
- **Transport is not the blocker for native wired CarPlay on the CIC.** The CIC port is host-only, and LIVI shows a host-only path (iPhone config 6 + usbmux/lockdown + userspace NCM). On QNX 6.3.2 all of it would have to be written from scratch over io-usb raw bulk/control pipes, which libcicaa already uses for AOA: an NCM NTB parser, IPv6/TCP/UDP (a userspace stack, or io-net with a custom driver), usbmux, lockdown TLS, and plist.
- **The real blockers are MFi and the size of the receiver.** Without a chip the only "routes" are (a) a dongle used as an MFi signing oracle, whose chips appear to carry cloned/leaked credentials, (b) "certificate import" of credentials from unknown sources, or (c) leaked AccessorySDK code. All three are legally and ethically fraught and cannot be distributed. A genuine chip needs MFi licensing. Pure software emulation is not possible because the chip holds a private key.
- Compute on the SH4: ChaCha20-Poly1305 decrypt of a ~1-4 Mbit/s stream, Curve25519/Ed25519 pairing, and software AAC-ELD decoding (the DSP only takes AAC-LC `M4AC`) are each plausible but together heavy for a ~400-600 MHz SH4 that already hosts HmiMain. mbed TLS 3.6 has ChaCha20-Poly1305 and X25519 but no Ed25519 or SRP.
- One plus of native: media audio arrives as AAC-LC 48 kHz, which could go straight to the DSP as `M4AC` after decryption and RTP depacketisation, just like the AA path.
- Verdict: native CarPlay on the CIC is technically conceivable but is a multi-person-year port with an unsolvable legitimate-MFi problem for a hobby/noncommercial project. It is not recommended.

### Gaps
- Whether iOS (as of iOS 26) requires the newer 3.0 ECDSA chip for new CarPlay accessory identities, or still accepts 2.0C, could only be found in a non-Apple secondary source (CPC200 docs saying expired 2.0C certs are "still accepted").
- No public Apple document (Accessory Interface Specification is NDA) was found that precisely specifies wired-CarPlay role switch versus host-mode NCM. The host-mode claim rests on LIVI's code and README.
- Real-time AAC-ELD decode and ChaCha20 throughput on the CIC's SH4 were not benchmarked. The CIC SH4 clock speed was not verified in this research.

---

## Q2. Dongle path: Carlinkit/Autokit USB protocol and what a CIC host must implement

### Takeaway
A Carlinkit-style dongle (VID 0x1314, PID 0x1520/0x1521) terminates CarPlay itself: MFi, wireless BT/Wi-Fi, AirPlay decryption and AAC decoding. It exposes a simple application protocol over one vendor-class bulk IN/OUT pair, with a 16-byte header (`0x55AA55AA`, length, type, `~type`). The host sends Open with width/height/fps and gets raw H.264 Annex-B plus PCM back. D-pad and rotary-knob commands exist (the dongle registers a "My Knob" HID device with the iPhone), and mic PCM goes upstream. This maps almost one-to-one onto libcicaa's existing io-usb bulk layer and shared-memory rings, and needs no TLS, AOA or protobuf.

### Cited Findings
- **Device IDs:** `{vendorId 0x1314, productId 0x1520}` and `{0x1314, 0x1521}`. The host selects configuration 1, takes `interfaces[0]`, finds one bulk IN and one bulk OUT endpoint, and claims the interface. — [node-CarPlay DongleDriver.ts](https://github.com/rhysmorgan134/node-CarPlay/blob/master/src/modules/DongleDriver.ts)
- **USB level:** interface 0, `bInterfaceClass 0xFF` (vendor), bulk IN `0x83` / bulk OUT `0x02`, both wMaxPacketSize 512 (USB 2.0 high-speed). There is "No Android Open Accessory control handshake (51/52/53)": it is a raw bulk pipe over the dongle's `f_accessory` gadget. — [CPC200 usb_protocol.md](https://github.com/lvalen91/CPC200-CCPA-Firmware-Dump/blob/main/documentation/02_Protocol_Reference/usb_protocol.md)
- **Header:** 16 bytes, little-endian: magic `0x55AA55AA`, payload length, message type, and check = `type XOR 0xFFFFFFFF`. — [node-CarPlay common.ts](https://github.com/rhysmorgan134/node-CarPlay/blob/master/src/modules/messages/common.ts). Magic `0x55BB55BB` marks an AES-encrypted payload, but video (0x06), audio (0x07), media (0x2A) and nav video (0x2C) are always cleartext AA-magic. — [CPC200 usb_protocol.md](https://github.com/lvalen91/CPC200-CCPA-Firmware-Dump/blob/main/documentation/02_Protocol_Reference/usb_protocol.md)
- **Message types:** Open 0x01, Plugged 0x02, Phase 0x03, Unplugged 0x04, Touch 0x05, VideoData 0x06, AudioData 0x07, Command 0x08, LogoType 0x09, BT address 0x0a, BT PIN 0x0c, BT name 0x0d, WiFi name 0x0e, DisconnectPhone 0x0f, BT paired list 0x12, ManufacturerInfo 0x14, CloseDongle 0x15, MultiTouch 0x17, HiCarLink 0x18, BoxSettings 0x19 (JSON), MediaData 0x2a (JSON metadata / album art), SendFile 0x99, HeartBeat 0xaa, SoftwareVersion 0xcc. — [node-CarPlay common.ts](https://github.com/rhysmorgan134/node-CarPlay/blob/master/src/modules/messages/common.ts)
- **Open payload (7 x u32 LE):** width, height, fps, format, packetMax, iBoxVersion, phoneWorkMode. node-carplay defaults: 800x640, 20 fps, format 5, packetMax 49152, iBox 2, phoneWorkMode 2. — [node-CarPlay sendable.ts](https://github.com/rhysmorgan134/node-CarPlay/blob/master/src/modules/messages/sendable.ts), [DongleDriver.ts](https://github.com/rhysmorgan134/node-CarPlay/blob/master/src/modules/DongleDriver.ts). Format "1=basic IDR, 5=full H.264 aggressive IDR". — [CPC200 host_app_guide.md](https://github.com/lvalen91/CPC200-CCPA-Firmware-Dump/blob/main/documentation/04_Implementation/host_app_guide.md)
- **Init sequence (node-carplay):** SendFile `/tmp/screen_dpi`, then Open, then SendFile night_mode, hand_drive_mode, charge_mode and box_name, then BoxSettings JSON `{mediaDelay, syncTime, androidAutoSizeW/H}`, then commands wifiEnable, wifi5g/24g, mic (car mic) or boxMic, and audioTransferOff. After 1 s it sends wifiConnect. A HeartBeat is sent every 2 s. — [DongleDriver.ts](https://github.com/rhysmorgan134/node-CarPlay/blob/master/src/modules/DongleDriver.ts). If the heartbeat stops, the dongle's watchdog fires after 15 s ("Host No Response"). — [CPC200 usb_zlp_bug.md](https://github.com/lvalen91/CPC200-CCPA-Firmware-Dump/blob/main/documentation/01_Firmware_Architecture/usb_zlp_bug.md)
- **Resolution negotiation:** the Open width/height are auto-written into `/etc/RiddleBoxData/HU_VIEWAREA_INFO`, which the dongle's AirPlay server turns into the `viewAreas` it advertises to the iPhone. "The firmware itself accepts any resolution 0-4096". The main-screen safe area can only be set by SendFile to `/etc/RiddleBoxData/HU_SAFEAREA_INFO` (20 B: width, height, originX, originY, drawUIOutsideSafeArea). A safe area that violates `safeArea ⊆ viewArea ⊆ display` makes session negotiation fail (Phase 13). — [CPC200 video_protocol.md](https://github.com/lvalen91/CPC200-CCPA-Firmware-Dump/blob/main/documentation/02_Protocol_Reference/video_protocol.md); [usb_protocol.md](https://github.com/lvalen91/CPC200-CCPA-Firmware-Dump/blob/main/documentation/02_Protocol_Reference/usb_protocol.md). "800x480 @ 30" is listed as the typical "Basic head units" mode. — [video_protocol.md](https://github.com/lvalen91/CPC200-CCPA-Firmware-Dump/blob/main/documentation/02_Protocol_Reference/video_protocol.md)
- **VideoData (0x06):** a 20-byte sub-header (width, height, encoderState, PTS in 1 kHz units, flags) followed by H.264 NAL units with `00 00 00 01` start codes. Its total header is 36 bytes. Do not infer the codec from encoderState; parse the SPS. — [CPC200 video_protocol.md](https://github.com/lvalen91/CPC200-CCPA-Firmware-Dump/blob/main/documentation/02_Protocol_Reference/video_protocol.md). node-carplay labels the same 20 bytes width/height/flags/length/unknown. — [readable.ts](https://github.com/rhysmorgan134/node-CarPlay/blob/master/src/modules/messages/readable.ts)
- **Keyframe request:** Command 12 (`frame`), or bare message type 0x0C. The dongle returns SPS+PPS+IDR in about 100-200 ms (98 ms measured), and on the iPhone this restarts the AVE encoder. — [CPC200 video_protocol.md](https://github.com/lvalen91/CPC200-CCPA-Firmware-Dump/blob/main/documentation/02_Protocol_Reference/video_protocol.md)
- **Input commands (Command 0x08, u32 id):**
  - From the CPC200 docs: 100-106 = CtrlButton Left/Right/Up/Down/Enter/Release/Back; 111-114 = CtrlKnob Left (CCW)/Right (CW)/Up/Down; 5/6 = Siri button down/up; 200-205 = home/play/pause/playpause/next/prev; 300/301 = accept/reject call; 3 = RequestHostUI; 500/501 = request/release video focus. — [CPC200 command_ids.md](https://github.com/lvalen91/CPC200-CCPA-Firmware-Dump/blob/main/documentation/02_Protocol_Reference/command_ids.md)
  - node-carplay maps them differently: 100 left, 101 right, 104 selectDown, 105 selectUp, 106 back, **113 up, 114 down**, 200 home, 5 siri. — [node-CarPlay common.ts](https://github.com/rhysmorgan134/node-CarPlay/blob/master/src/modules/messages/common.ts)
  - The two sources conflict on what 102/103 and 113/114 mean, so this needs testing.
- **The rotary knob is a first-class CarPlay input via the dongle:** during the handshake the dongle "Registers screen … + HID devices `MultiTouchScreen`, `My Knob`, `Music Control`, `PhoneControl`". — [CPC200 carplay_handshake.md](https://github.com/lvalen91/CPC200-CCPA-Firmware-Dump/blob/main/documentation/02_Protocol_Reference/carplay_handshake.md). The AirPlay `displayInfo` carries `primaryInputDevice` (0 in the touch capture). — [video_protocol.md](https://github.com/lvalen91/CPC200-CCPA-Firmware-Dump/blob/main/documentation/02_Protocol_Reference/video_protocol.md). A `KnobMode` config key exists, written by the host but "never read via GetBoxConfig". — [CPC200 configuration.md](https://github.com/lvalen91/CPC200-CCPA-Firmware-Dump/blob/main/documentation/01_Firmware_Architecture/configuration.md)
- **Touch:** type 0x05 (action 14/15/16 down/move/up, x/y scaled 0..10000) or 0x17 multitouch (float x/y, action, id). — [node-CarPlay sendable.ts](https://github.com/rhysmorgan134/node-CarPlay/blob/master/src/modules/messages/sendable.ts)
- **Microphone upstream:** AudioData 0x07 with a 12-byte prefix `[decodeType=5][volume=0.0f][audioType=3]` followed by S16LE PCM (decodeType 5 = 16 kHz mono). — [node-CarPlay sendable.ts](https://github.com/rhysmorgan134/node-CarPlay/blob/master/src/modules/messages/sendable.ts). Siri start/stop reach the host as AudioData commands 8/9 ("Start/Stop microphone capture"). Command 5/6 lets the host *initiate* Siri (for example from a steering-wheel key). — [CPC200 command_ids.md](https://github.com/lvalen91/CPC200-CCPA-Firmware-Dump/blob/main/documentation/02_Protocol_Reference/command_ids.md)
- **Android Auto on the same dongles:** Carlinkit 1.0/2.0/3.0 = U2W (CarPlay only); 4.0 = U2AW (adds wireless AA); 5.0 = U2AC (CarPlay or AA). Inside: i.MX6UL Cortex-A7, 16 MB flash, Realtek/Broadcom/NXP Wi-Fi/BT. — [ludwig-v README](https://github.com/ludwig-v/wireless-carplay-dongle-reverse-engineering/blob/master/README.md). The `Plugged` message reports phoneType: 3 = CarPlay, 5 = AndroidAuto, 6 = HiCar, 1/4 = mirroring. — [node-CarPlay readable.ts](https://github.com/rhysmorgan134/node-CarPlay/blob/master/src/modules/messages/readable.ts). With an AA phone, the AA stream is Baseline L3.1 and "Command FRAME … causes the Pixel to reset its entire projection UI". — [CPC200 video_protocol.md](https://github.com/lvalen91/CPC200-CCPA-Firmware-Dump/blob/main/documentation/02_Protocol_Reference/video_protocol.md)
- **USB bug relevant to the host:** the dongle never sends a Zero Length Packet when a write is an exact multiple of 512 bytes. A host that posts a larger read buffer then hangs waiting, and the session dies until a ~60-70 s reset. This affects both CarPlay and AA (confirmed 2026-06). — [CPC200 usb_zlp_bug.md](https://github.com/lvalen91/CPC200-CCPA-Firmware-Dump/blob/main/documentation/01_Firmware_Architecture/usb_zlp_bug.md). node-carplay reads exactly 16 header bytes, then exactly `length` payload bytes. — [DongleDriver.ts](https://github.com/rhysmorgan134/node-CarPlay/blob/master/src/modules/DongleDriver.ts)
- **Open-source hosts:** node-CarPlay (MIT), react-carplay (MIT), pycarplay (MIT, last push 2020), gocarplay (MIT), carlinkit-cxx (Apache-2.0), FastCarPlay (GPL-3.0), LIVI (GPL-3.0). — GitHub repo metadata: [node-CarPlay](https://github.com/rhysmorgan134/node-CarPlay), [react-carplay](https://github.com/rhysmorgan134/react-carplay), [pycarplay](https://github.com/electric-monk/pycarplay), [gocarplay](https://github.com/mzyy94/gocarplay), [carlinkit-cxx](https://github.com/jwinarske/carlinkit-cxx), [FastCarPlay](https://github.com/niellun/FastCarPlay), [LIVI](https://github.com/f-io/LIVI)

### Inferences
- **Mapping the CIC iDrive onto the dongle:**
  - rotary 13/14 → 111/112 (knob CCW/CW)
  - push 8 → 104 on press, 105 on release
  - directions 9..12 → 100-103, or 113/114 (to be tested)
  - back 2 → 106
  - optionally a long MENU press → 200 (home), and the PTT key (FINDINGS §7) → command 5/6 (Siri)
  - The plugin's `terminalUI` page and key capture can be reused unchanged; only the output table changes.
- **The ZLP bug is avoidable** if the QNX io-usb reader works like node-carplay: post exact-size reads (16 bytes, then `length`), or keep transfers at a known length and use short-packet handling. A generic "read 64 KB" loop would hang on 512-aligned frames.
- **Requested resolution:** Open with 800x480 @ 30 reuses the existing DSP patch (1500 MBs ≤ 1620). Because the dongle accepts any width, asking for **720x480 (1350 MBs) or 720x360** would avoid both the 720 px output crop and the 800-wide DSP patch. Alternatively, keep 800x480 and push UI into a ≤720-wide safe area via `HU_SAFEAREA_INFO`, as the AA path uses margins. Whether the iPhone accepts non-standard view sizes is untested (see Gaps).
- **Bandwidth is not an issue:** the CIC already carries 800x480 AA H.264 over the same port, and the dongle is high-speed bulk.

### Gaps
- No published current draw for Carlinkit dongles. Whether a CIC USB port (via the HSD cable / armrest USB module) delivers enough current for the dongle's Wi-Fi 5 + BT radios without brown-outs was not found. Test with a USB power meter. Also unverified: whether the CIC port enumerates at high-speed or full-speed (if full-speed, 12 Mbit/s would still be enough for ~2-4 Mbit/s CarPlay video plus PCM, but not with much margin).
- The exact semantics of 102/103 versus 113/114 (sources conflict), and whether knob commands produce CarPlay's native focus-ring UI, are not confirmed in a capture. The CPC200 docs only show `My Knob` being registered.
- Whether iOS honours arbitrary sizes such as 720x480 or 720x360 for the CarPlay main view (instead of standard sizes like 800x480) was not confirmed by any capture.
- Dongle firmware is closed and vendor-updated. Carlinkit controls device activation (`/etc/uuid_sign`). — [ludwig-v README](https://github.com/ludwig-v/wireless-carplay-dongle-reverse-engineering/blob/master/README.md). Protocol drift between firmware versions is a maintenance risk.

---

## Q3. H.264 stream characteristics from CarPlay/dongle vs the DM642 DVD decoder

### Takeaway
CarPlay video from the dongle is **H.264 High profile (profile_idc 100)**, I+P only (no B-frames), POC type 0, with SPS/PPS in-band with the IDR. It sends one IDR at stream start and then essentially none unless the host asks. Android Auto, which the CIC path is proven with, is **Constrained Baseline L3.1 with CAVLC**. Whether BMW's DM642 decoder handles High-profile tools (CABAC, 8x8 transform, scaling lists) is **the single biggest technical unknown** of the dongle path, and it has to be tested first.

### Cited Findings
- CarPlay main video SPS/avcC: `profile_idc=100 (High)`, level 3.1 to 5.0 depending on resolution and fps (for example `27 64 00 1f` = High L3.1 for 1280x720@24; `27 64 00 20` = L3.2 for 1200x480@60). Decoded fields: "chroma 4:2:0, bit depth 8/8, pic_order_cnt_type=0, no B-frames (I+P only stream confirmed)". The CarPlay CSD is 33 bytes against AA's 29, because AA's SPS has "no scaling lists/transform_8x8". — [CPC200 video_protocol.md](https://github.com/lvalen91/CPC200-CCPA-Firmware-Dump/blob/main/documentation/02_Protocol_Reference/video_protocol.md)
- There is no host-side codec/profile control: the iPhone encodes in its AVE hardware inside `airplayd`, and a `NotCarPlayH264DecreaseMode` config key is a "DEAD KEY". — [video_protocol.md](https://github.com/lvalen91/CPC200-CCPA-Firmware-Dump/blob/main/documentation/02_Protocol_Reference/video_protocol.md); [configuration.md](https://github.com/lvalen91/CPC200-CCPA-Firmware-Dump/blob/main/documentation/01_Firmware_Architecture/configuration.md). The iPhone advertises `hevc` + `h.264Level5.1` as capabilities. — [carplay_handshake.md](https://github.com/lvalen91/CPC200-CCPA-Firmware-Dump/blob/main/documentation/02_Protocol_Reference/carplay_handshake.md)
- **IDR cadence:** "Main video (0x06) is keyframe-starved by design. It emits one IDR at stream start, then runs on pure P-slices indefinitely… a host decoder … must explicitly request a keyframe (cmd 12) after any loss, decoder reset". Fresh sessions start with an 800x480 "thumbnail" encoder for ~344 ms before switching to the full resolution. The frame rate is content-driven: about 0.3 fps when idle and up to the configured fps when animating. — [video_protocol.md](https://github.com/lvalen91/CPC200-CCPA-Firmware-Dump/blob/main/documentation/02_Protocol_Reference/video_protocol.md)
- Android Auto (as the CIC receives it today, via the phone's `c2.google.avc.encoder`): "Baseline (66), Constrained Baseline, Level 3.1, CAVLC", with a 60 s natural IDR interval. — [video_protocol.md](https://github.com/lvalen91/CPC200-CCPA-Firmware-Dump/blob/main/documentation/02_Protocol_Reference/video_protocol.md)
- TI's own H.264 decoders for the C64x/C64x+ era are Baseline and Main (Main on C64x+, SPRUEB0). TI High-profile CABAC decoders are documented for DM6467/C6678, not DM642. — [TI SPRUEB0](https://www.ti.com/lit/pdf/sprueb0); [TI SPRUEA1](https://www.ti.com/lit/pdf/spruea1); [TI DM6467 H264 decoder datasheet](https://software-dl.ti.com/dsps/dsps_public_sw/codecs/DM6467/exports/H264_Decoder_DM6467_Datasheet_01.10.05.03.pdf). An academic paper reports a Main-profile H.264 decoder doing real-time D1 on a DM642 at 720 MHz. — [core.ac.uk paper](https://core.ac.uk/download/48550365.pdf)

### Inferences
- The BMW `dvd_dm642.bin` decoder is BMW/supplier-specific. Its 720x576 / 1620-MB limits suggest it was built for SD media playback, and whether it parses `profile_idc=100` SPS extensions (`chroma_format_idc`, `transform_8x8_mode_flag`, scaling matrices) and CABAC is unknown. Its existing DSP load of 60-100% on AA *Baseline* 800x480 means that, even if High profile with CABAC decodes, it will cost more cycles: expect more "skip frame" freezes.
- **First test:** capture a CarPlay High-profile Annex-B stream at 800x480 (any Linux host with node-carplay/pycarplay can dump 0x06 payloads), convert it to the avcC plus 4-byte-length format cicaalive already emits, and replay it through cicaalive on the car or bench. If the DSP rejects the SPS or shows artefacts, the dongle path needs a transcoder (not feasible on SH4) or a different decoder, and stops being "reuse the DSP".
- A static-string search of `dvd_dm642.bin` (the repo already knows how to byte-swap and disassemble it) for SPS-parser error strings such as "profile", "cabac", "transform_8x8" or "scaling" would give an early signal before any hardware test.
- **The IDR-starved stream suits the existing design:** cicaalive already resends the header and waits for an IDR after DSP errors, and libcicaa requests an IDR on reader start. With the dongle these map to Command 12, which is cheap (~100 ms) on CarPlay. A/V-sync behaviour (clock drift, `vlead`, `nopts` mode) carries over unchanged, because the dongle's PTS is also host-agnostic.
- Variable frame rate (~0.3 fps when idle) matches the "AA only sends frames when the picture changes" condition that FINDINGS §3 already patched (the skip-counter NOP).

### Gaps
- The H.264 profile and feature support of BMW's DM642 decoder is undocumented and was not found anywhere public. It needs the replay test above.
- Whether a CarPlay session started at 800x480@30 uses level 3.1 with any High-only tools actually enabled (for example `transform_8x8_mode_flag`, CABAC `entropy_coding_mode_flag` in the PPS) was not checked in a capture at that resolution.

---

## Q4. Audio from the dongle and implications for the CIC audio paths

### Takeaway
The dongle decodes all of CarPlay's AAC (LC and ELD) internally and sends only **PCM** to the host: 48 kHz stereo media/nav by default (44.1 kHz with `mediaSound=0`), 16 kHz mono for Siri and voice, and 8 kHz for AA calls. Each stream is tagged with audioType and start/stop commands. The CIC's DSP path accepts only AAC (`M4AC`), so CarPlay media audio needs an AAC re-encode on the SH4, Bluetooth A2DP routing, or PCM through io-audio. Voice-class streams fit the proven FABSDS/`0x31` PCM path.

### Cited Findings
- **decodeType table:** 1 and 2 = 44.1 kHz stereo; 3 = 8 kHz mono; 4 = 48 kHz stereo; 5 = 16 kHz mono; 6 = 24 kHz mono; 7 = 16 kHz stereo. All S16LE. The AudioData payload is `[decodeType u32][volume f32][audioType u32]` followed by PCM; a 1-byte tail means a command instead. — [node-CarPlay readable.ts](https://github.com/rhysmorgan134/node-CarPlay/blob/master/src/modules/messages/readable.ts)
- "The phone→adapter media stream is not PCM … AAC-LC … for media, and AAC-ELD … for the other streams. The adapter decodes AAC→PCM internally before forwarding over USB. The USB decodeType is therefore always PCM — the host never sees AAC." audioType 1 = Media, 2 = Nav, 3 = Mic. Media defaults to 48 kHz (decodeType 4), and 16 kHz mono is used for CarPlay voice. — [CPC200 audio_formats.md](https://github.com/lvalen91/CPC200-CCPA-Firmware-Dump/blob/main/documentation/03_Audio_Processing/audio_formats.md); [usb_protocol.md](https://github.com/lvalen91/CPC200-CCPA-Firmware-Dump/blob/main/documentation/02_Protocol_Reference/usb_protocol.md)
- **Audio commands** (AudioData with a command byte): 1/2 output start/stop, 3 input config, 4/5 phone call start/stop, 6/7 navi start/stop, 8/9 Siri start/stop, 10/11 media start/stop, 12/13 alert start/stop. — [node-CarPlay readable.ts](https://github.com/rhysmorgan134/node-CarPlay/blob/master/src/modules/messages/readable.ts). The dongle has an internal mixer ("Audio mixer error, Channel:%d, SampleRate:%d"). — [audio_formats.md](https://github.com/lvalen91/CPC200-CCPA-Firmware-Dump/blob/main/documentation/03_Audio_Processing/audio_formats.md)
- When idle, audio 0x07 is "entirely absent (no silence keepalive)". — [video_protocol.md](https://github.com/lvalen91/CPC200-CCPA-Firmware-Dump/blob/main/documentation/02_Protocol_Reference/video_protocol.md)
- Commands 22/23: `UseBluetoothAudio` / `UseBoxTransAudio` ("audioTransferOn: Phone will stream audio directly to car system and not dongle"). — [CPC200 command_ids.md](https://github.com/lvalen91/CPC200-CCPA-Firmware-Dump/blob/main/documentation/02_Protocol_Reference/command_ids.md); [node-CarPlay common.ts](https://github.com/rhysmorgan134/node-CarPlay/blob/master/src/modules/messages/common.ts)

### Inferences
- **Media via the DSP:** this needs a real-time AAC-LC encoder on the SH4 (for example fdk-aac or faac built with gcc 3.3.5) for 48 kHz stereo, which costs CPU on a host that already runs HmiMain. Silent AAC is already generated, so cicaalive's DSP clock logic is unchanged. Alternatively, ask the dongle for 44.1 kHz to cut work slightly. This is the "most integrated" option but CPU cost on the SH4 is unmeasured.
- **Media via Bluetooth (cheapest, mirrors the AA default):** the AA plugin already ships "BT Audio by default" (media over A2DP, ch4 not advertised; FINDINGS §6). With the dongle, `UseBluetoothAudio` (22) should make the iPhone send audio over BT instead of USB. With wireless CarPlay the iPhone is already BT-connected to the dongle, so whether it would also keep A2DP to the CIC, and whether the DSP still needs silent AAC to start its clock, is unknown. The video clock dependence is solved either way by the existing silent-AAC feed or the experimental `nopts` mode.
- **Nav prompts, Siri and calls via FABSDS + connection 0x31:** this is exactly the path proven in FINDINGS §7 for AA voice (16 kHz mono S16LE, 0.35 s prebuffer, hold `0x31` ~4 s). CarPlay nav arrives at 48 kHz stereo by default, so downmix/resample to what FABSDS accepts, or play at 48 kHz if the device allows. `0x31` mutes car media, which is acceptable for ducking-style prompts.
- **Microphone:** reuse the FACBMIC voice-2 capture at 16 kHz. Send it as AudioData decodeType 5 / audioType 3 while Siri or a call is active (dongle commands 8/9 or 4/5), and select `mic` (car mic, command 7) rather than `boxMic` during init.
- **Calls:** with CarPlay over the dongle, call audio comes through the dongle (8/16 kHz PCM) rather than the CIC's own HFP. That changes the "phone calls via the car's Bluetooth" behaviour of the AA plugin and needs the `0x31` path both ways. Running the CIC's HFP at the same time as the dongle's BT link to the same iPhone may cause routing conflicts.

### Gaps
- Not verified: whether `UseBluetoothAudio` works for CarPlay sessions on current dongle firmware and iOS 26, and whether the iPhone keeps an A2DP link to the car while in wireless CarPlay with the dongle.
- Unknown: which sample rates and channel counts `FABSDS` (and any other io-audio playback device on the CIC) accepts, beyond 16 kHz mono, and whether another playback device exists that does not displace `0xC4`.
- No AAC encoder benchmark on the CIC SH4 was found.

---

## Q5. What to reuse from the AA stack vs replace

### Takeaway
On the dongle path, about two-thirds of the stack carries over: the HMI plugin (video route, geometry hold, iDrive capture, focus handling, PTT/skip-key hooks, logging and installer), cicaalive (avcC/AVC1 feed, AAC/silent-AAC, IDR handling, drift watchdog), dspload patches, and the shared-memory ring interface. libcicaa's AOA/TLS/AA-protobuf core is replaced by a much smaller Carlinkit-protocol driver on the same io-usb bulk code.

### Cited Findings
- AA stack pieces (repo docs): libcicaa does io-usb → AOA → AA version → TLS 1.2 (mbed TLS) → service discovery → H.264 into shm `/cicaa_live` (avcC + length-prefixed frames), AAC/PCM into `/cicaa_audio`, and iDrive input via `cicaa_input()`. cicaalive feeds the DM642 over dspipc. The plugin opens the native DVD video route (source 8 → sink 1, layer 26, connection C4) and maps iDrive keys from `terminalUI` page 210. — local `docs/ARCHITECTURE.md`
- The dongle protocol is a raw bulk pipe with no AOA control requests and application framing only. — [CPC200 usb_protocol.md](https://github.com/lvalen91/CPC200-CCPA-Firmware-Dump/blob/main/documentation/02_Protocol_Reference/usb_protocol.md)
- The dongle's H.264 is Annex-B (`00 00 00 01`) with SPS/PPS in-band, which differs from the avcC + 4-byte-length layout cicaalive consumes. — [CPC200 video_protocol.md](https://github.com/lvalen91/CPC200-CCPA-Firmware-Dump/blob/main/documentation/02_Protocol_Reference/video_protocol.md)

### Inferences

**Reused as-is or nearly:**
- HMI plugin: video route, geometry/fade-in hold, Zoom modes, logging UI, HmiMain profiles and signatures, MENU/Back focus behaviour.
- dspload: the 800-width and skip-counter patches; the width patch is not needed if a ≤720-wide CarPlay view is requested.
- cicaalive: dspipc writer, `MPEG` packets, PTS/vlead, `nopts`, ES-ring wrap filler NAL, drift watchdog, DSP error → IDR request.
- The shm ring layout and the `/dev/shmem` stop/seed files.
- FINDINGS §2/§7 hooks: skip keys → commands 204/205; PTT → Siri 5/6; GPS → the dongle accepts GNSS (NMEA `$GPRMC` etc. per the CPC200 docs).

**Rewritten small:**
- libcicaa transport: keep the io-usb device attach and bulk read/write code, but match VID 0x1314 / PID 0x1520/0x1521 instead of the AOA switch.
- Implement the header, Open/BoxSettings/SendFile init, a 2 s heartbeat, and exact-length reads (ZLP).
- Convert Annex-B to avcC (build an avcC from the first SPS/PPS and replace start codes with 4-byte lengths), or teach cicaalive Annex-B.
- Map Command 12 to the existing "request IDR" hook.
- Change the iDrive key table to commands 100-114.
- Route PCM audio by audioType to an AAC encoder or to FABSDS.

**Deleted:** AOA, the AA version exchange, mbed TLS and certificates (no `AAHU.CRT/KEY` needed), protobuf service discovery and AA channel logic. This also removes the "bring your own AA head-unit certificate" requirement.

Effort guess: the dongle driver is a few hundred lines of C (node-carplay's full driver plus messages is ~700 lines of TS). Most risk sits in H.264 profile compatibility and audio, not in USB.

### Gaps
- Whether the CIC's io-usb class-matching or enumeration policy handles a vendor-class 0x1314 device the same way it handled AOA-switched phones (power/hub policy, the "USB-AUX" module's device filtering) is untested.

---

## Q6. Existing CarPlay solutions on BMW CIC / NBT / other legacy QNX head units

### Takeaway
Commercial CIC CarPlay retrofits all **bypass the CIC**. An "MMI box" with its own SoC and MFi chip is inserted in the LVDS link between the CIC and the screen, taps the iDrive controller, and returns audio via AUX. No public project was found that runs CarPlay *inside* a CIC (or another QNX 6.x head unit) by driving a Carlinkit dongle from the head unit's own software. This AA plugin approach would be the first of its kind.

### Cited Findings
- **CIC/NBT retrofit boxes:** the original LVDS cable goes into the box and a second cable from the box goes to the display, so the box's video replaces the CIC picture when active. The iDrive controls the phone UI, with a long MENU press to switch between BMW and CarPlay. CIC uses a 4-pin LVDS connector (NBT 6-pin). Audio does not travel over LVDS: "it is essential to have an Aux-in when using audio from the CarPlay box". — [BimmerPost thread](https://www.bimmerpost.com/forums/showpost.php?p=25544310); [Integrated Automotive](https://integratedautomotive.co.uk/product/retrofit-carplay-android-auto-bmw-1-series-e8x/); [rprojektcar](https://rprojektcar.com/en/products/wireless-carplay-android-auto-bmw-retrofit-cic-nbt-evo); [navinc.nl datasheet](https://www.navinc.nl/pdfviewer/datasheet/index/product_id/2098); [Turner Motorsport/Bremmen CIC module](https://www.turnermotorsport.com/p-8231328-wireless-carplayandroid-auto-retrofit-module-cic/). These are vendor and forum claims.
- **Dongle-plus-OEM-display hacks** exist for other platforms, but they modify the dongle firmware to feed an OEM cluster (Audi/VW MQB virtual cockpit, MHI2Q). They do not run on the head unit's own software. — GitHub: [OMKE/wireless-carplay-virtual-cockpit](https://github.com/OMKE/wireless-carplay-virtual-cockpit), [octacon84/carplay-vc-dongle](https://github.com/octacon84/carplay-vc-dongle), [zakklmv/wireless-carplay-altscreen-dongles](https://github.com/zakklmv/wireless-carplay-altscreen-dongles)
- **A head unit driving a Carlinkit dongle from its own (non-Linux-desktop) software:** `jessycloes-oss/fk2play` describes an app enabling CarPlay "on Honda Connect Android 4.0.4 via dongle carlinkit". That is an old Android head unit, which is what Autokit-style apps target. — [fk2play](https://github.com/jessycloes-oss/fk2play)
- GitHub repository searches for "carplay qnx" and "mmi 3g carplay" returned no repositories (searched 2026-12-13).

### Inferences
- The retrofit-box approach proves the user experience (iDrive-driven CarPlay on a CIC screen) is viable. It does so with dedicated hardware (an ARM SoC with a hardware decoder that handles High profile, LVDS injection, AUX audio). That sidesteps exactly the two weak points of the in-CIC approach: the DSP's H.264 profile support and the AAC-only audio.
- If the DM642 cannot decode CarPlay High profile, the realistic fallback for a CIC owner is such a box, not more software.

### Gaps
- No technical teardown of a CIC LVDS CarPlay box was found (SoC, how it reads iDrive — K-CAN sniffing versus controller pass-through).
- No public attempt at driving a Carlinkit dongle from QNX (CIC, Audi MMI 3G+, Harman) was found. Absence from GitHub search does not rule out private forum work.

---

## Q7. Overall comparison, legal/licensing notes, and recommended path

### Takeaway
Recommended: **the dongle path** (Carlinkit U2W/CPC200-class, wireless CarPlay) driven by a reworked libcicaa. Gate the project on one cheap experiment: replay a captured CarPlay High-profile 800x480 (or 720x480) stream through cicaalive into the patched DM642. Native CarPlay is not realistic: it needs MFi credentials no hobbyist can legitimately get, plus a full AirPlay/iAP2/pairing stack on QNX 6.3.2/SH4. LVDS retrofit boxes are the fallback if the DSP cannot decode High profile.

### Cited Findings
- **Licenses of reusable host code:**
  - Permissive (MIT): node-CarPlay, react-carplay, pycarplay, gocarplay; the CPC200-CCPA docs repo is also MIT.
  - Apache-2.0: carlinkit-cxx.
  - GPL-3.0: LIVI (GPL-3.0-or-later "Additional terms: see NOTICE"), FastCarPlay, ludwig-v RE repo, UxPlay.
  - Sources: GitHub API license metadata for [node-CarPlay](https://github.com/rhysmorgan134/node-CarPlay), [pycarplay](https://github.com/electric-monk/pycarplay), [gocarplay](https://github.com/mzyy94/gocarplay), [CPC200-CCPA-Firmware-Dump](https://github.com/lvalen91/CPC200-CCPA-Firmware-Dump), [carlinkit-cxx](https://github.com/jwinarske/carlinkit-cxx), [LIVI](https://github.com/f-io/LIVI/blob/main/native/crates/iap2-wired/src/lib.rs), [FastCarPlay](https://github.com/niellun/FastCarPlay), [ludwig-v](https://github.com/ludwig-v/wireless-carplay-dongle-reverse-engineering), [UxPlay](https://github.com/FDH2/UxPlay)
- **MFi:** Apple supplies auth ICs only to approved (licensed) manufacturers. — [MFi How the Program Works](https://mfi.apple.com/en/how-it-works). Carlinkit dongle chips appear to be clones with shared leaked credentials. — [CPC200 MFi findings](https://github.com/lvalen91/CPC200-CCPA-Firmware-Dump/blob/main/documentation/_evidence/MFi_research/docs/findings.md). `45clouds/WirelessCarPlay` is described as a mirror of Apple's AccessorySDK. — [external_landscape_survey.md](https://github.com/lvalen91/CPC200-CCPA-Firmware-Dump/blob/main/documentation/06_Reference/external_landscape_survey.md)
- **Dongle firmware risk:** Carlinkit changed firmware packing to block modding and controls activation. — [ludwig-v README](https://github.com/ludwig-v/wireless-carplay-dongle-reverse-engineering/blob/master/README.md)

### Inferences

**Path comparison:**

| Path | Reuse of AA stack | Hard blockers | Effort | Verdict |
|---|---|---|---|---|
| A. Native wired CarPlay in libcicaa | USB layer, DSP route, plugin, iDrive; media AAC-LC could go straight to DSP | MFi credentials (no legitimate hobbyist source); full receiver (usbmux/lockdown, NCM + IPv6 stack, iAP2, pair-verify, ChaCha20, RTSP/plist, AAC-ELD decode) on gcc 3.3.5/SH4; DSP High-profile unknown | Very high | Not recommended |
| B. Carlinkit dongle driven by CIC | Plugin, cicaalive, dspload, shm rings, iDrive capture, voice/mic paths, skip/PTT hooks | DSP High-profile decode (unverified); PCM-only audio (needs SH4 AAC encode, BT A2DP, or FABSDS); dongle power on CIC port; closed dongle firmware | Medium | **Recommended**, gated on the DSP test |
| C. LVDS retrofit box | None (bypasses CIC) | Cost; extra hardware; AUX audio | Install only | Fallback |
| D. Same dongle in AA mode (U2AC/U2AW) | Everything, with Baseline video | Gives AA, not CarPlay; the AA path already works wired without a dongle | Low | Not the goal |

**Suggested order for B:**
1. Bench-capture a dongle CarPlay session at Open 800x480@30 and 720x480@30 from a PC using node-carplay. Save the Annex-B 0x06 payloads and inspect the SPS/PPS: profile, `entropy_coding_mode_flag`, `transform_8x8_mode_flag`, scaling lists.
2. Convert the capture to avcC and replay it through cicaalive on the car or bench CIC. **Go/no-go.**
3. Measure dongle current on the CIC USB port.
4. Write the `libcicaa` dongle backend (exact-length reads, heartbeat, init), the Annex-B→avcC converter, and the iDrive → 111/112/104/105/106/100-103 mapping.
5. Audio: start with BT A2DP for media (command 22) plus FABSDS/`0x31` for nav/Siri/calls; evaluate an SH4 AAC encoder later.

**Licensing for this repo (PolyForm Noncommercial 1.0.0):**
- MIT/Apache-2.0 code (node-carplay, gocarplay, pycarplay, carlinkit-cxx, and the MIT CPC200 docs) can be ported or adapted with attribution and license notices in NOTICE.md.
- GPL-3.0 code (LIVI, FastCarPlay, ludwig-v tools) must not be copied into a PolyForm-licensed project: GPL derivatives must be GPL, and PolyForm NC is not GPL-compatible. Reading them for protocol facts and reimplementing cleanly is the safe approach.
- Never use AccessorySDK-derived (leaked Apple) code.
- "CarPlay" and "Apple" are Apple trademarks: use descriptive wording such as "works with a CarPlay adapter" and no Apple logos.
- The dongle's clone-MFi status is the dongle vendor's issue, but it is worth a disclaimer.
- Distributing anything containing MFi credentials, or helping extract them, should be avoided entirely.

**Stale-info flags:**
- pycarplay was last pushed in 2020.
- The node-carplay `DEFAULT_CONFIG` command numbering predates the CPC200 binary analysis.
- The CPC200 landscape survey (2026-06) statement that no open native receiver works appears superseded by LIVI's Dec-2026 README claims (not independently verified).

### Gaps
- There is no confirmation that any open-source native CarPlay stack (including LIVI) works without MFi hardware or imported credentials. LIVI explicitly says it does not bypass MFi.
- No legal analysis specific to using clone-MFi dongles in a noncommercial project was found. The notes above are a general summary, not legal advice.
