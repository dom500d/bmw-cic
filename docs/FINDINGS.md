# Contributor findings

Data gathered in the car and from the firmware by people who have contributed to
the project (Z4 E89 tester, Cars Done with the E60 LCI, F30 port, E9x LCI with C16A).
The commit is given in brackets. Sections marked *(PR #4)* are on the
`contrib-z4-patches` branch, not yet merged into `main`.

## 1. GPS / CIC position → phone  [96327af] *(PR #4)*
- The CIC computes its position by dead reckoning (wheel speed + gyroscope):
  stable in tunnels/car parks where the phone's GPS fails.
- Obtained via RHMI: in `AAPlugin.xml` → `<raDataRequestModel id="230" modelType="vehicle.location"/>`
  (provider `CLocationProvider` in HmiMain 9283417A).
- Other models available in the same list: `vehicle.speed`, `vehicle.acceleration`,
  `vehicle.mileage_in_km`, `vehicle.tankrange`, `mmi.units`.
- Handler registered in create; `activateDataUpdate` in Connect (like the Today/PIM apps).
- Value: wide string `"lat,lon"` in CIC units (2^32 = 360°), ~1 Hz. `"0,0"` after boot = ignore.
- Symbols via dlsym: `PluginApp::addDataUpdateHandler/activateDataUpdate`, `Parcel::readWString`,
  `BasicString<unsigned short>`; if one is missing, only this feature is disabled.
- libcicaa: advertises the LOCATION sensor (1); input `CICAA_IN_LOCATION (9)` → SensorEvent LocationData
  {ts, lat_e7, lon_e7, accuracy 10 m}, only while video is active. Conversion: `e7 = (raw * 1.8e9) >> 31`.

## 2. Steering-wheel / panel skip keys → phone  [80580c9] *(PR #4)*
- HmiMain exports key proxy classes by name. Vtable entry 8 (handler) is patched in
  `CPxyControlElementsMFL::CSearchSwitch1` (steering wheel) and `CPxyCECenterStack::CPushButtonSkip` (|<< >>| panel).
- Only one word of the writable vtable changes (no code). It calls the original first.
- State via getter: 1/2 pressed, 0 released, each state arrives twice. Steering wheel 1 = next, panel 1 = previous.
- Sends KEYCODE_MEDIA_NEXT (87)/PREVIOUS (88). Hook installed at Connect (not create → no boot loop),
  verified against 12 bytes of the getter; `aap_destroy()` restores it.

## 3. DM642 DSP (dvd_dm642.bin) *(PR #4)*
- Background: see [ARCHITECTURE.md](ARCHITECTURE.md#dsp-reverse-engineering-notes).
- **1 MiB elementary-stream ring** [7124786]: a NAL that crosses the wrap is decoded badly
  (freeze/artefacts, AVP_EVENT_ERROR every 1-2 min). Fix: if a frame ends in the last 60 KB,
  add a filler NAL (type 12) that goes 4 KB past the limit. Padding exactly to the limit was NOT enough.
- **Skip counter after a late frame** [5820c50]: third patch at file 0x09ba68 / DSP 0x81f1bd34:
  `stw A0,*A3` (0x000c0275) → NOP with the parallel bit (0x00000001). AA only sends frames when the
  picture changes → before, it froze (logs "skip frame" with 39).
- **Clock drift** [55e0b25]: the DSP displays at its own clock, the phone delivers faster → +~1 ms/s of
  delay (≈1 s, freeze at ~20 min). Shifting PTS does not help. Solution: vlead 50 ms (150/300 worse),
  a single "fresh start" at 2.5 s, a watchdog using DSP message 0xe7 type 1 (on-screen PTS at offset 20,
  45 kHz): if >350 ms for 2 s → resync (at most every 30 s); the IDR is requested once the DSP has emptied its queue.
  Result ~190 ms, never >~350 ms.
- After a DSP error: new DSP session [07f8f04].

## 4. Geometry / resolution
- 720 px = maximum width output by the DM642 DVD decoder (800 → 80 columns missing; full 800
  needs more DSP patches → line noise) [b1ecf77].
- Z4 *(PR #4)*: 800x480 stream, margins w80/h120 → 720x360 AA area at top-left; geometry (0,0,720,360) →
  (256,0,960,480) (4:3 scaling for the 1280x480 screen).
- **Geometry hold**: after StartVideo the DVD service resets the rects to its PAL window (several times);
  the plugin reapplies them every tick (~250 ms). Fade-in: alpha 0 until 4 stable ticks (max 12 / ~3 s).
- E60 LCI [a4543f8]: the scaler accepts up to ~600 px of width. Full screen without distortion:
  `video.txt` = `200 256 96` (600x224 area), `geom.txt` = `100 128 600 224 0 0 1280 480`.
  `video.txt` = `margin_w margin_h [dpi]` (default 160 160 140). `driver.txt` = `right` for RHD.

## 5. Supported HmiMain firmware (profiles)
- 9283417A (C1A, E9x) – base addresses of the code.
- Rev 58135 `B1107-501-1121A Build 11` (E60, CI63F1 9273157A / ZB 9273159): text −0x120..−0xfe4 per
  region, data/vtables −0x116c [3e34983].
- Rev 76617 `CIC_L6_1107 B1107-501-1123S Build 46` (F30): text +0xa0/+0xbc/+0x3fc/+0x408 per region,
  data/vtables +0x7dc; 54 addresses, 2 SigFix [ef34a1b, d210413].
- C16A `CIC_L6_1103_Release B1103-500-1048A Build 43`, Rev 50823 (E9x LCI, SHA256 `0195a336…`): a different
  software version, not a simple shift: text −0x6d64..−0x295d8 in blocks, data/vtables
  −0x406dc..−0x40c70; 58 addresses, 3 SigFix (2 because of literals, 1 because of the role function `0x08d6ebbc`,
  whose code is different). Mapped by hand: `hmi_profile.py` does not find the changed function.
  Tested in the car with the 1.0 binary patched with these addresses; the skip-key addresses
  and the build from source are untested.
- Unknown firmware → nothing is touched ("Different HmiMain").
- **How to get HmiMain**: it is not a file on the CIC; it is in the 2nd boot image
  (`memifs2 -o 0x00740000` in `/etc/starter.cfg`). Read-only raw copy: `cp /dev/fs0 /fs/usb0/fs0.img`
  (NEVER write to /dev/fs0*). Then `tools/hmi_profile.py --extract fs0.img HmiMain` and
  `tools/hmi_profile.py HmiMain --name ...` (47 fingerprints, checks vtables by C++ type name).
- Alternative HmiMain builds run from `/mnt/hbuser` (`-ro=/mnt/hbuser/f30/ro`) and only read manifests from
  their own `ro/Plugins` → the installer also copies there [85c39d2].

## 6. Audio / session *(PR #4)*
- **BT Audio** by default: media channel ch4 is not advertised → music over A2DP; connection C4 is released
  after the video is shown. AA Audio uses 0xC4 (IBA audio) outside source management, with a narrow volume
  window; there is no other connection label for DSP audio without a disc [bafabeb].
- No NIGHT_DATA sensor (it forced "day"); phone wait is 30 s (not 120) [c7706d3].
- Focus loss (MENU, PDC, OPTION) → video resumes by itself; `live_video_ready()` only waits for SPS/PPS;
  cicaalive's IDR request answered in `input_drain()` (<100 ms) [c922f44].

## 7. Microphone, AA voice and voice key (E9x LCI, software C16A)
None of this section is implemented in the code of this repo. These are data from an E9x LCI with
C16A software, tested in the car with a separate module loaded into HmiMain (built outside
this repo with GCC for SH4). Addresses marked *C16A* are from that HmiMain
(`B1103-500-1048A Build 43`); the others are the 9283417A addresses the plugin already uses.

### io-audio devices
- Capture 0 `FACBMIC` (`/dev/snd/FACBMIC`): the car microphone, 4 voices; the speech is on **voice 2**
  (BMW speech recognition config: `Inp_1 = PAL,FACBMIC,2,…`). Without an active voice audio connection
  it only delivers zeros.
- Playback 1 `FABSDS`: output of the BMW voice dialogue prompts (`AmxPrompting_1`).

### Audio connection 0x31
- The same call the plugin uses to request `0xC4` (`0x08b9d308` on `cm+0x6c8`; release:
  `0x08b9d460` on `cm+0x760`) with id **`0x31`** connects the microphone to FACBMIC and makes FABSDS
  audible. It is the connection BMW voice control requests (`CSpeechActivationFilter::onISpeechDialogStatus`,
  together with `0x2C`, which was not investigated).
- `0x31` displaces `0xC4`: the music goes quiet, just as with BMW voice control.
- Requested right after `0xC4` when the picture starts → `0xC4` is rejected and there is no picture. It must
  only be requested when the phone opens the microphone.
- When `0x31` is released, `0xC4` does **not** come back by itself: it has to be requested again.
- With `0x31` active, the BMW voice service (`scp`) opens FACBMIC; whoever opens it first gets the
  audio. Solution: open the capture when the AA picture is shown and keep it open.
- The calls go only on the HMI thread, through the ProcUnit executor (like the IBA steps).
  `PluginApp::post()` from the AA session thread hung the HMI.

### Microphone: AA protocol channel 7
1. The Assistant opens → channel 0 `VOICE_SESSION_REQUEST` (0x0011).
2. Channel 7 `0x8005` with open = 1 (field 1) and max_unacked = 2 (field 4) → reply `0x8006` with
   `08 00 10 00` (session 0, status 0 = OK; status 1 = rejected).
3. Send a `0x0000` every 32 ms: 8 bytes of timestamp (µs, big endian) + 1024 bytes of PCM
   (16 kHz, mono, S16LE). The phone acknowledges each packet with `0x8004`.
4. Channel 7 `0x8005` with open = 0 → end. The Assistant's answer arrives on channel 5.
- Capture used: `snd_pcm_open(card 0, dev 0, capture)`, 16 kHz, 4 voices, S16LE, fragment 2048;
  only voice 2 of each frame is sent.

### AA voice (channel 5): Assistant answers
- With the DSP in AAC mode, `cicaalive` only passes it channel 4, so channel 5 is never heard
  (issue #12, point 2).
- Playing it on FABSDS while `0x31` is active works: `snd_pcm_open(card 0, dev 1, playback)`,
  16 kHz mono S16LE, fragment 1024, max. 12 fragments, reading channel 1 of `/cicaa_audio`.
- Channel 5 arrives faster than real time and with an AV start/stop per sentence. What was needed:
  a 0.35 s prebuffer; stopping not on the AV stop but once everything has been played (and
  `playback_drain` before closing); keeping `0x31` for about 4 s after the microphone closes, so the
  answer does not wait for the connection change; keeping the read position between sentences, so old
  speech is not repeated.
- Navigation prompts use the same channel; they were not specifically tested.

### Steering-wheel voice key (PTT) → Assistant
- Proxy `CPxyControlElementsMFL::CPTTButton1` (symbol `_ZTVN22CPxyControlElementsMFL11CPTTButton1E`);
  the handler is at symbol + 32, the same entry as for the skip keys in section 2.
  *C16A*: vtable `0x091cc9c8`, handler `0x08b7b4e8`.
- Calling the original first does not work here: it would start BMW voice control. For a status
  message (`*(u8*)(msg+8) == 12`) the same thing as the handler is done, `valid(this,0)` →
  `decode(msg, this+124, 3)` → `valid(this,1)`, but **without** notifying the listeners
  (`notify(this+80, this)` and `notify(this+112, this)`). Value at `this+124`: 1 = pressed, 0 = released.
  *C16A*: valid `0x08cf17c0`, notify `0x08b2e528`, decode `0x08b7ba78`.
- Each press reaches **3 instances** of the proxy: send the key only on the first change of value.
- KEYCODE_SEARCH (84), down and up back to back, opens the Assistant. Only while the AA picture is visible;
  outside it the original handler is called and BMW voice control works as usual.

### No solution
- Volume knob (push): it does not reach any HMI proxy (24 proxies probed with the AA picture
  visible), so it cannot be used as play/pause. Muting is done by the audio system without going through the HMI.
- PDC: `sensors.PDCStatus` and `driving.gear` as `raDataRequestModel` get registered, but no data
  ever arrives; via CDS (`cdsAddPropertyChangedEventHandler`, `cdsGetPropertyAsync`) nothing
  answers a local plugin either.
