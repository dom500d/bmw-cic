# CarPlay with the Carlinkit CPC200-CCPA dongle

The CIC has no MFi chip, so it cannot speak CarPlay to an iPhone directly. The
CPC200-CCPA dongle ("Autokit", the version made for Android head units) does all of this
itself:
- the MFi authentication;
- iAP2/AirPlay;
- the Wi-Fi/Bluetooth link to the phone.

Over USB it delivers H.264 and PCM with a simple protocol. The
[node-CarPlay](https://github.com/rhysmorgan134/node-CarPlay) project (MIT) documents that
protocol.

"Wired to wireless" adapters do not work: Carlinkit 2Air/3.0/4.0/5.0, Ottocast Mini Cube.
They present themselves as an iPhone and need a car with factory CarPlay.

## How it works in libcicaa

| Part | Where | What it does |
| --- | --- | --- |
| USB | `src/libcicaa/aa_usb_qnx.c` (`aa_usb_open2`) | If it sees `1314:1520/1521`, it opens the bulk pipes and returns 1. An Android phone still goes through AOA as before. The dongle is excluded from the AOA attempt. |
| Protocol | `src/libcicaa/ccpa_core.c` (`ccpa_session`) | Start sequence, a heartbeat every 2 s, reading messages, and a key-frame request every 5 s in CarPlay. |
| Video | `av_push()` | The same path as Android Auto: `/cicaa_live` → `cicaalive` → DM642. |
| Audio | Bluetooth by default | The head unit sends `audioTransferOn`, so the iPhone sends audio over the car's Bluetooth, because the DM642 rejected PCM. With `ccpa_usbaudio.on` the PCM goes to the `/cicaa_audio` ring instead (experimental). |
| Controller | `cicaa_input_pop()` | Rotate → `left/right` (100/101), press → `selectDown/selectUp` (104/105), back → 106, D-pad → 113/114/100/101, home → 200. |
| Microphone | — | Not implemented (no mic for CCPA). |

The backend is chosen automatically when Connect is pressed in the plugin: first the
dongle, and if there is none, an Android phone on the cable. The dongle needs no
`hu.crt`/`hu.key`.

## Optional files in `/mnt/hbdebug/aap/`

| File | Effect |
| --- | --- |
| `ccpa.off` | Do not look for the dongle. |
| `ccpa.txt` | `width height [fps [dpi]]` to ask the dongle for. The default is `800 480 30 140`. |
| `ccpa_usbaudio.on` | Dongle audio over USB instead of Bluetooth. |

## Bench test (no hardware)

`bench/run.sh carplay` runs `ccpa_session` against a fake dongle (`bench/fakes/fake_dongle.c`).

The fake dongle checks:
- the start sequence: `screen_dpi`, Open with the `ccpa.txt` size, box settings, and the
  Wi-Fi, mic and audio commands, with Wi-Fi connect after 1 s;
- Plugged as CarPlay;
- 60 High-profile, CABAC, 8x8, 4-reference frames (`bench/fixtures/carplay_720x480_high.h264`,
  like real CarPlay) passing through the same video queue as Android Auto;
- the USB-audio ring;
- the iDrive → knob/button mapping;
- heartbeats (2 s apart, never a gap over 2.6 s);
- unplug and re-plug;
- Disconnect → DisconnectPhone.

The video that comes out must still decode as High profile. Deliberate bugs (a swapped
knob direction, slow heartbeats, a missing key-frame request) all make it fail.

It cannot show whether the DM642 decodes that video. It does not: see
`reports/DSP decoder swap feasibility.md`.

## Tests on hardware, in order

1. **PC**:
   1. Install WinUSB for `1314:1520` with Zadig, then `pip install pyusb`.
   2. Run `python tools/ccpa_probe.py --seconds 60` and connect the iPhone to the dongle.
   3. You should see `Plugged` with type 3 (CarPlay), then video. Play it with
      `ffplay -f h264 ccpa.h264`.
2. **Car**: create `logs.on`, install, connect the dongle and press Connect. `cicaa.log`
   should show `CCPA dongle present`, `CCPA open sent`, `CCPA plugged phoneType=3` and
   `CCPA video open`.
3. Check rotate, press and back in CarPlay.
4. Audio: pair the iPhone with the car's Bluetooth and check music and navigation.
5. Regression: an Android phone on the cable without the dongle → Android Auto as before.

## Open points and risks

- **Video does not show on the stock decoder.** Upstream's car test got a black screen and
  `ERROR_REFIDX_ORDER_T`: CarPlay is High profile, and the DSP's Ittiam decoder is Main
  profile only. See `reports/DSP decoder swap feasibility.md`.
- The CIC's USB port must power the dongle (5 V 1 A per the spec sheet).
- CarPlay needs at least 800x480, and the DM642 cuts off the right 80 columns, as with
  AA at 800. Upstream reported that the dongle honours 720x480, which avoids the cut.
- If CarPlay does not respond to the controller, try touch emulation with a cursor
  (`Touch` 0x05).
- USB audio to the DSP depends on the DM642 accepting PCM, or on an AAC encoder on the SH4.
- Microphone for Siri and calls.
