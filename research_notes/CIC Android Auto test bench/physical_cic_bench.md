# Physical desk test bench for a BMW CIC HIGH head unit (E9x/E6x/E8x/F-series, CIC software C1A / C16A)

Research date: 2026-12-13. Many forum sources (e90post, bimmerfest, spoolstreet, bimmerpost) returned HTTP 403/402 to automated fetching, so several claims below come from search-result snippets of those threads, not from reading the full thread. These are marked "(snippet)". The best primary source found is BMW's own training manual ST815 "Car Information Computer" (US, E9x/E8x CIC), which was downloaded and read in full.

Repo context (from /Users/dom500d/Documents/bmw-cic/README.md and docs/): the plugin supports only CIC HIGH with software C1A or C16A (tested build `CIC_L6_1103_Release B1103-500-1048A Build 43` = C16A, E9x LCI). It is installed through `copie_scr.sh` on a FAT32 USB stick read at boot. It needs the USB port (for the phone), the iDrive rotary/push/4 directions/back, the DM642 video path to the CID, the car audio path, and it writes logs to `/mnt/hbdebug/aap/logs/`. The README also uses telnet (for live `geom.txt` tests and `cp /dev/fs0 /fs/usb0/fs0.img`). So the bench must provide: power and wake, a CID screen (or capture), iDrive input (real ZBE or simulated over CAN), the glovebox USB port, speakers or audio monitoring, and a network shell.

## 1. Sourcing: CIC HIGH vs CIC MID, part numbers, matching CID, ZBE and cables; prices

### Takeaway
Used CIC units are cheap (roughly USD 100 to 425 asking on eBay at the time of this search) and 8.8" CIDs about USD 50 to 80. Buy a CIC HIGH (the full-height navigation unit with HDD, 1280x480 output) from the same chassis family as the CID and controller. CIC MID is a different, half-height unit and is not supported by the plugin. Part-number-to-software mapping (which units ship C1A vs C16A) was not found in any accessible source.

### Cited Findings
- The CIC (HIGH) has an 80 GB 2.5" HDD (up to 12 GB music, nav, iSpeech, Gracenote, contacts, system), a DVD/CD drive in the top half, and the processors, RAM and HDD in the lower half. — [BMW ST815 Car Information Computer training manual (archive.org)](https://archive.org/download/BMWTechnicalTrainingDocuments/ST815%20Car%20Information%20Computer/Car%2520Information%2520Computer_web.pdf)
- The CID on 1/3 Series with CIC is 8.8", and its resolution doubled from 640x240 (CCC) to 1280x480 (CIC). — [BMW ST815](https://archive.org/download/BMWTechnicalTrainingDocuments/ST815%20Car%20Information%20Computer/Car%2520Information%2520Computer_web.pdf)
- The CIC HIGH is roughly twice the height of the CIC MID, and the labels differ ("HU CIC" vs "HU CIC MID"). (snippet) — [Bimmerfest: CIC replacement part number confusion](https://www.bimmerfest.com/threads/cic-advice-replacement-part-number-vs-supercession-part-number-confusion-e60-lci-2010-528xi.1410744/)
- German forum: CIC High = HDD navigation, 8.8" screen, split screen, 3D maps, satellite imagery; CIC Mid = 6.5" display, navigation with TMC. (snippet) — [bmw-syndikat.de: Funktionsumfänge Navi CIC Mid gegen CIC High](https://www.bmw-syndikat.de/bmwsyndikatforum/topic260933_Fuktionsumfaenge_der_Navi_cic_mid_gegen_cic_high_3er_BMW_-_E90___E91___E92___E93.html)
- One search-summarised source claimed "CIC High is also called NBT". This is wrong: NBT is the 2013+ successor unit. — [autoretrofits.co.uk: iDrive versions CCC, CIC, NBT, EVO](https://www.autoretrofits.co.uk/blog/what-bmw-idrive-system-does-my-vehicle-have/)
- Example part numbers seen: 65129221836 (remanufactured CIC Mid), 65129239155 (used CIC nav). A 2010 F10 CIC failed to code into another car, and Autohex reported it as incompatible. (snippet) — [Microtronik forum: F10 HU CIC HIGH](https://forum.microtronik.com/Posts/t64-F10-HU-CIC-HIGH); [Bimmerfest](https://www.bimmerfest.com/threads/cic-advice-replacement-part-number-vs-supercession-part-number-confusion-e60-lci-2010-528xi.1410744/)
- E90/E92 CIC listings: "09-13 BMW E90 E92 E93 LCI 335 M3 CIC Navigation Headunit 9214934" at USD 125, and 65129257188 E90/E92 CIC listed. — [eBay.de listing 146930933615](https://www.ebay.de/itm/146930933615)
- Asking prices in eBay search results (seen Dec 2026, listing dates not verifiable): E90 CIC nav about USD 99.94 (free shipping), USD 125 (US seller); E60/E63 CIC USD 318.75; E60 535i CIC USD 179.95; 2012 F10 535i CIC USD 100.90 + shipping; 8.8" CIC Pro Nav display (Alpine) USD 80, standalone CIC screens about USD 50–80. — [eBay "cic bmw"](https://www.ebay.com/shop/cic-bmw?_nkw=cic+bmw); [eBay "bmw e60 cic"](https://www.ebay.com/sch/i.html?_frs=1&_nkw=bmw+e60+cic&_sop=12); [eBay UK cic idrive](https://www.ebay.co.uk/b/bn_7024901515)
- F10/F11 "CIC Navigation CID 7" screen 65509266384" is listed, showing F-series CIDs differ from E9x 8.8" CIDs. — [eBay.de 235908023242](https://www.ebay.de/itm/235908023242)
- US CICs have HD Radio and swap two memory buttons for AM/FM and MODE. EU and US units can be coded into either market. (snippet) — [m5board: CIC retrofit part #s](https://www.m5board.com/threads/cic-retrofit-part-s.207631/)
- Commercial bench cable sets exist covering "JB, FRM, CAS2 & CAS3, Dashboard, IDrive, 6HP EGS, CIC, DME" for bench coding. — [UHS Hardware: Full test platform cables for BMW CAS2 & CAS3](https://www.uhs-hardware.com/collections/kelyessfactory-test-platforms/products/full-test-platform-cable-for-bmw-cas2-cas3)

### Inferences
- For this project, the safest buy is an E9x LCI CIC HIGH (the tested C16A platform), plus an E9x 8.8" CID and an E9x CIC-era ZBE (the 7-button controller). Buying all three from one breaker car avoids connector and coding mismatches.
- The software version on a used unit (C1A vs C16A, or a later I-level) is set by its last flash, not by hardware part number alone. Ask the seller for a photo of the "Software/Version" screen, or plan to flash the unit with E-Sys/ISTA-P to a known I-level.
- Budget estimate (inference, not sourced line by line): CIC about USD 100–200, CID about USD 50–80, ZBE and a used harness/quadlock pigtail from a breaker, a 12 V bench supply, a USB-CAN adapter, and an ENET cable. Total likely about USD 300–500.

### Gaps
- No accessible source maps CIC hardware revisions or part numbers to software families C1A vs C16A.
- No 2025–2026 "sold" price data. The prices above are asking prices from search results, and their listing dates could not be confirmed.
- CIC MID resolution and its exact connector differences were not confirmed.

## 2. Power and wake-up: supply, quadlock pins, MOST ring, K-CAN messages

### Takeaway
The CIC is fed by a 40-pin quadlock: +12 V on pin 15, ground on pin 12, "Radio ON" on pin 13, K-CAN on pins 9 (low) and 11 (high). K-CAN wake-up is done over the bus itself. The most-cited keep-alive is the CAS terminal-status frame 0x130 `45 40 21 8F FE`, resent at least every 750 ms. The CIC is the MOST master/gateway. Builders generally close the MOST ring (a loop-back) so the unit does not log a ring break, but there is no confirmed source saying a standalone CIC refuses to boot without it.

### Cited Findings
- Quadlock (40-pin, 16+12+12) pinout: 1–8 speaker outputs (RR+, FR+, FL+, RL+, RR−, FR−, RL−, FL−); 9 CAN Low; 11 CAN High; 12 GND; 13 Radio ON (CIC); 15 +12V Power (20 A); 17/18/19/22 mic; 21/23/24 and 26/27/28 FBAS video in; 29 ETH_A (OBD 8); 31/32 ETH_TX+/− (OBD 12/13); 37/38 ETH_RX+/− (OBD 3/11); 30/35/36/39 AUX in. The site flags the pinout as possibly incorrect (2 positive, 2 negative user reports). — [PinoutGuide: BMW 2007–2016 CIC head unit](https://pinoutguide.com/Car-Stereo-Audi-BMW/BMW_2007-2016_CIC_Head_Un_pinout.shtml)
- BMW's rear view of the CIC: (1) LVDS to CID, violet; (2) USB for glove compartment, beige; (3) Ethernet, pastel orange, "future expansions"; (4) MOST connector; (5) 12-pin right chamber (Ethernet, TEL_AF, AUX_In); (6) 12-pin left chamber (video inputs); (7) 16-pin connector (K-CAN, audio output, power supply, Rad-on signal); (8) GPS antenna, blue; (11) AM/FM, black. — [BMW ST815](https://archive.org/download/BMWTechnicalTrainingDocuments/ST815%20Car%20Information%20Computer/Car%2520Information%2520Computer_web.pdf)
- The CIC contains the MOST-CAN gateway ("converts all relevant data of the K-CAN system into MOST-bus telegrams and vice versa"), which has its own diagnostic address. The power board holds the CIC power supply and the speaker output stages. — [BMW ST815](https://archive.org/download/BMWTechnicalTrainingDocuments/ST815%20Car%20Information%20Computer/Car%2520Information%2520Computer_web.pdf)
- A spoolstreet e9x bench post lists "Radio ON (CIC) Pin 15 +12V Power (20Amp)" and ground pin 12, and says to check pins against newtis.info. It also says the CAS3 apparently keeps the CIC awake when connected directly, and that the wake messages can be sniffed on CAN. (snippet; page 403 to fetch) — [spoolstreet: e9x bench setup](https://spoolstreet.com/threads/e9x-bench-setup.6469/)
- A retrofit guide says the radio_on trigger line carries about 0.5 A and recommends a fast-blow fuse. (snippet) — [Mr12Volt installation guide CIC (PDF)](https://incrementalmotorsports.co.uk/wp-content/uploads/2024/02/Mr12volt_Installation-Guide_CIC_V2.pdf)
- K-CAN from E60 onward wakes over the CAN bus, not a separate line. Slaves use a TJA1054 fault-tolerant transceiver whose wake output drives the inhibit of the regulator. After a wake, the micro waits for a "stay awake" message and sleeps again after about 4 s without it (OP, 2014-06-03). The wake/keep-alive is the terminal 15/R frame: "Sending packet {0x130, 5, 45, 40, 21, 8F, FE} at least every 750mS at the most and it will keep components awake" (radio, Kombi, iDrive) (trevorc2, 2015-01-17). Another poster found one empty message per second enough for the iDrive controller (2014-12-27). — [PistonHeads: BMW K-CAN wakeup protocol](https://www.pistonheads.com/gassing/topic.asp?t=1413214)
- K-CAN ID database (loopybunny, 2012 archive): 0x130 CAS "Ignition and Key status (Term 15 / R ON?)" `45 40 21 8F FE`; 0x26E CAS "Ignition Status" `00 40 7F 50 FF FF FF FF`; 0x202 Kombi "Lights (Dimmer Status)" `54 FF`; 0x273 CIC "CCC / CIC Status" `1D E1 00 F0 FF 7F DE 04`. — [loopybunny K-CAN database](https://www.loopybunny.co.uk/CarPC/k_can.html)
- On a K-CAN2 (500 kbit/s) controller, one user found 0x202 `FD 00` lit the controller briefly, but the 0x273 CIC frame and 0x130 did nothing, and 0x130 + 0x12F together were suggested for some units. (snippet) — [Bimmerfest: K-CAN2 messages to wake a CIC/iDrive controller](https://www.bimmerfest.com/threads/k-can2-messages-to-wake-a-cic-idrive-controller.890419/)
- Bus speeds: K-CAN1 is 100 kbit/s and K-CAN2 is 500 kbit/s (per an iDrive Arduino project header). (snippet) — [thatdamnranga/iDrive](https://github.com/thatdamnranga/iDrive)
- MOST: the ring is a closed loop. An owner who removed the TCU and fitted a fibre loop got sound back immediately. Parts cited: "MOST Termination Loop 61136917541" and "MOST Termination Plug 61136917978". (snippet) — [e90post: MOST Loop](https://www.e90post.com/forums/showthread.php?t=1322653)
- BMW bus diagnosis checks "Is the MOST ring closed? If the MOST ring has been interrupted a fault message is displayed." — [workshop-manuals.com: E90 SBT bus diagnosis](https://workshop-manuals.com/bmw/3_series_e90/m3_s65_sal/6_si_techniques/61__general_electrical_system/12_sbt__bus_diagnosis_all_models_from_e60/page_3717/)
- Reports say clone MOST ports have damaged CICs. (snippet) — [bimmerpost search result](https://g42.bimmerpost.com/forums/showthread.php?p=12976165)

### Inferences
- Minimum wake recipe for an E9x CIC on the bench: 12 V to pin 15 and ground to pin 12 from a 12–13.8 V bench supply that can deliver at least 5–10 A (the CIC power board also drives the speakers; the "20 A" label is a fuse rating, not the draw). Tie Radio ON (pin 13) to +12 V through a fuse, terminate K-CAN, and send 0x130 `45 40 21 8F FE` every 100–500 ms at 100 kbit/s from a CANable/USBtin/Arduino+MCP2515. Adding 0x26E and 0x202 (dimmer, for CID backlight brightness) is low-cost insurance. The exact current draw was not found in a source.
- K-CAN on E9x is a low-speed fault-tolerant CAN (TJA1054-class transceivers). A standard high-speed CAN adapter usually works on a short bench harness. The cleaner option is an adapter with a fault-tolerant/low-speed transceiver.
- MOST: close the CIC's MOST port with a fibre loop-back (BMW 61136917541-style loop, or a short POF jumper between the TX and RX ferrules). This keeps the gateway from flagging a ring break. With no amplifier, the CIC's internal output stage is the audio path anyway (see section 6).
- F-series CIC (F10/F01) is a different car architecture (different K-CAN generation and messages). Stick to E9x for a first bench.

### Gaps
- No primary source gave the exact minimum set of K-CAN frames a CIC needs to stay awake and show its UI, or whether it needs the CAS 0x130 alone or also network-management frames.
- No accessible source confirmed whether a CIC boots and shows its HMI with the MOST port left open.
- CIC idle and peak current draw were not found.

## 3. Display: CID link, driving the screen, capturing video to a PC

### Takeaway
The CIC drives the CID over a 2-wire (single pair) serial LVDS link at 1280x480 on a violet connector. Bench builders simply wire a real CID (LVDS plus its own 12 V, ground and K-CAN). Commercial "BMW CIC LVDS" video interfaces exist for injecting HDMI into the CID, but no off-the-shelf CIC-LVDS to HDMI capture device was found.

### Cited Findings
- "The transmission of picture data from the CCC to the CID was performed by means of an 8-wire LVDS line. With the introduction of the Car Information Computer, the video signal is now transmitted through a 2-wire LVDS line." The CIC rear connector for LVDS to CID is violet. — [BMW ST815](https://archive.org/download/BMWTechnicalTrainingDocuments/ST815%20Car%20Information%20Computer/Car%2520Information%2520Computer_web.pdf)
- CID resolution is 1280x480 (CIC), 8.8" on 1/3 Series. — [BMW ST815](https://archive.org/download/BMWTechnicalTrainingDocuments/ST815%20Car%20Information%20Computer/Car%2520Information%2520Computer_web.pdf)
- Video interfaces for "BMW CIC 4-PIN LVDS" (round connector) are sold. Vendors distinguish the 4-pin round LVDS (after 2009) from 6-pin round LVDS by production year. — [indiworkshop: Car video interface for BMW CIC 4-pin LVDS](https://indiworkshop.com/shop/all-interface/video-interface/car-video-interface-for-bmw-cic-4-pin-lvds/); [Car Solutions: video interface with HDMI for BMW CIC-HIGH/NBT](https://car-solutions.com/en/video-interface-with-hdmi-for-bmw-with-cic-high-nbt-system/)
- HDMI-to-LVDS converters (for example CVP-3000, 5 V micro-USB powered) go from HDMI into the BMW LVDS chain, not the other way. — [indiworkshop: HDMI to LVDS converter CVP-3000](https://indiworkshop.com/shop/device/hdmi-to-lvds-converter-cvp-3000/); [incarsolution HD96S](https://incarsolution.com/en/bmw/912-hd96s-hdmi-to-digital-rgb-lvds-converter.html)
- Analog Devices: no HDMI transmitter accepts that kind of automotive LVDS input directly, and an FPGA route would be costly. — [ADI EngineerZone thread](https://ez.analog.com/video/f/q-a/576492/hi-all-i-have-a-project-were-i-want-my-data-logger-lvds-to-display-on-my-bmw-display-cvbs-does-anyone-know-how-i-can-do-it-and-maby-if-there-is-already-a-solution-for-it-it-s-just-a-converter-from-lvds-to-cvbs)
- The CIC also has FBAS (composite) video inputs on quadlock pins 21–28. — [PinoutGuide](https://pinoutguide.com/Car-Stereo-Audi-BMW/BMW_2007-2016_CIC_Head_Un_pinout.shtml)

### Inferences
- The "2-wire LVDS" is a serialised automotive link (a GVIF/APIX-class SerDes), not panel-level FPD-Link. A generic LVDS-to-HDMI board will not decode it. For automated testing, point a USB/HDMI camera at a real CID, or take screenshots on the CIC itself over telnet if a QNX screenshot tool exists (unverified).
- The CID needs its own power, ground and K-CAN (it is woken and dimmed over K-CAN). Wire it in parallel with the CIC on the same bench K-CAN and 12 V.

### Gaps
- The exact serial link standard (GVIF vs APIX vs a proprietary link) was not confirmed in an accessible source.
- No CID pinout (power/K-CAN connector) was retrieved.
- No source confirmed an LVDS-to-HDMI capture solution for CIC.

## 4. iDrive controller (ZBE): K-CAN messages and simulating input

### Takeaway
The CIC-era ZBE talks K-CAN. The CIC sends 0x273 to initialise it and the controller replies 0x277; rotary is 0x264 and buttons/directions are 0x267. Several open-source Arduino projects decode these, so a CAN adapter can inject rotary, push, directions and buttons for automated tests. The test script must also answer the 0x273/0x277 handshake and keep sending a keep-alive.

### Cited Findings
- loopybunny K-CAN database: 0x264 CON "iDrive Controller (Rotary Control)" `E1 FD 21 A2 7F 1E`; 0x267 CON "iDrive Controller (Direction / Buttons)" `E1 FD CC 01 DE 01`; 0x273 CIC "CCC / CIC Status" `1D E1 00 F0 FF 7F DE 04`; 0x277 CON "iDrive controller reply to 0x273" `E1 9D 04 FF`. — [loopybunny K-CAN database](https://www.loopybunny.co.uk/CarPC/k_can.html)
- IAmOrion BMW-iDrive-HID header: inbound 0x267 input (button byte 0xC0 flags: MENU 0x01, BACK 0x02, OPTION 0x04, RADIO 0x08, CD 0x10, NAV 0x20, TEL 0x40; 0xDE = center/push, 0xDD = stick; stick UP 0x1, RIGHT 0x2, DOWN 0x4, LEFT 0x8; states RELEASED 0x00, PRESSED 0x01, HELD 0x02); 0x264 rotary; 0x277 rotary-init reply ("6 false, 0 or 1 true"); 0x5E7 status with counter; 0x567 timeout; 0x667 error; outbound 0x273 rotary init, 0x202 light, 0x501 poll. — [IAmOrion/BMW-iDrive-HID iDrive.h](https://github.com/IAmOrion/BMW-iDrive-HID/blob/master/BMW_iDrive_v8/iDrive.h)
- Other libraries: thatdamnranga/iDrive (avr_can/due_can), Javalin00/BMW_CAN_iDrive, Autohome2/idrive-controller, and a rusEFI Lua example that also uses 0x264 and 0x267. — [thatdamnranga/iDrive](https://github.com/thatdamnranga/iDrive); [Javalin00/BMW_CAN_iDrive](https://github.com/Javalin00/BMW_CAN_iDrive); [rusEFI forum](https://rusefi.com/forum/viewtopic.php?t=2325)
- A controller keep-alive is needed. One poster says a 0x560-range bus-alive frame is needed (snippet), and another found "one message without data each second is enough". — [PistonHeads](https://www.pistonheads.com/gassing/topic.asp?t=1413214)
- BMW's hidden service menu on CIC is opened by a controller sequence: push up 10 s, 3 notches right, 3 left, 1 right, 1 left, 1 right, press. This makes a good scripted-input smoke test. — [BMW ST815](https://archive.org/download/BMWTechnicalTrainingDocuments/ST815%20Car%20Information%20Computer/Car%2520Information%2520Computer_web.pdf)

### Inferences
- To simulate a ZBE, the test rig must: (1) reply to the CIC's 0x273 with a 0x277 frame (init state OK); (2) send 0x264 with an incrementing rotary position and counter; (3) send 0x267 with the right counter/flags for press, release and directions. Unplug the real ZBE while injecting to avoid counter conflicts. The libraries above were written to read a ZBE from a PC (the reverse direction), so their encodings need checking against a sniff of a real ZBE on the bench before scripting.
- Recording a real ZBE session with candump and replaying it (with counters adjusted) is the fastest path to automated iDrive tests for the plugin's rotary/push/direction/back handling.

### Gaps
- Exact byte layouts (counter positions, checksums) of 0x264/0x267 as sent by a CIC-era ZBE were not fully documented in an accessible source.
- It was not confirmed whether F-series CIC uses the same IDs.

## 5. Access: Ethernet/ENET, telnet, USB-Ethernet adapters, copie_scr.sh, serial, coding on the bench

### Takeaway
The CIC has 100 Mbit Ethernet brought out on the quadlock to the OBD socket pins used by ENET cables (3/11 RX, 12/13 TX, 8 activation). On a bench you can wire an OBD female socket to the quadlock and use a normal ENET cable for E-Sys/Tool32 and telnet. Forum reports also describe telnet/FTP through a USB-Ethernet dongle (D-Link DUB-E100 rev B1) at a fixed 160.48.199.99. The `copie_scr.sh` USB-stick script, which the CIC runs at boot, is the other well-known code-execution path.

### Cited Findings
- Quadlock Ethernet pins: 29 ETH_A (OBD 8), 31/32 ETH_TX+/− (OBD 12/13), 37/38 ETH_RX+/− (OBD 3/11). — [PinoutGuide](https://pinoutguide.com/Car-Stereo-Audi-BMW/BMW_2007-2016_CIC_Head_Un_pinout.shtml)
- spoolstreet bench thread gives quadlock-to-OBD Ethernet mapping for the CIC, for example "12: Ethernet connection to cic quadlock pin 31 (black plug) 13: ... pin 32", and RX on pins 37/38, plus activation on pin 29. (snippet) — [spoolstreet: e9x bench setup](https://spoolstreet.com/threads/e9x-bench-setup.6469/)
- BMW: the OBD interface includes the "Ethernet connection to CIC". Map data can be updated "through the Ethernet connection in the diagnostic connector". Programming uses OPS/ICOM "simultaneously connected to the OBD interface and to the MOST interface". — [BMW ST815](https://archive.org/download/BMWTechnicalTrainingDocuments/ST815%20Car%20Information%20Computer/Car%2520Information%2520Computer_web.pdf)
- 2014 forum post: the CIC gets its Ethernet IP by DHCP and it changes per reboot. Read it with Tool32 + CICR.PRG job `status_get_ipconfig`. A D-Link DUB-E100 (only the older grey Rev. B1, not the black newer one) plugged into the CIC USB gives fixed 160.48.199.99/255.255.255.128, with the PC at 160.48.199.98. Telnet and FTP work there. The post also describes `/mnt/persistency` marker files and `activate_swt.sh` for temporary FSC unlocks, flash partitions (`/mnt/HBpersistence` = fs0p5, `/mnt/EFS_RO`, `/mnt/logistics`), and certificates in `/mnt/HBpersistence`. — [clien.net: "BMW Let's hack the CIC!" (2014-04-15)](https://www.clien.net/service/board/cm_car/5819028)
- Other reported address pairs: CIC 169.254.199.99 / PC .98; CIC 10.250.89.2 / PC 10.250.89.1 (no FTP on port 21 there). Telnet port 23 login reported as root with a password posted in the thread (not verified here). (snippet) — [e90post: Cheap and easy 1b file from CIC](https://www.e90post.com/forums/showthread.php?t=1154524); [bimmerpost p.14](https://bimmerpost.com/forums/showthread.php?t=1154524&page=14)
- `copie_scr.sh` is a file in the root of a FAT32 stick that the CIC runs. It is XOR-obfuscated, and community versions patch binaries and replace the FSC root certificate. Some versions work only on certain software releases and "only E series". (snippet) — [cartechnology.co.uk: bmw cic usb script](https://cartechnology.co.uk/showthread.php?tid=23231); [car1337: BMW CIC patcher v2](https://car1337.com/threads/bmw-cic-patcher-v2-generate-your-own-certificates.274/)
- One poster said BMW locked out ways in on the latest firmware. (snippet) — [spoolstreet: QNX development for CIC](https://spoolstreet.com/threads/qnx-development-for-cic.1821/)
- The QNX `devn-asix.so` driver supports ASIX AX88172/AX88178/AX88772 USB-Ethernet dongles (interfaces `enX`). — [QNX 6.5 docs: devn-asix.so](http://www.qnx.com/developers/docs/6.5.0SP1.update/com.qnx.doc.neutrino_utilities/d/devn-asix.so.html)
- Similar QNX head units (Porsche PCM 3.1, Audi MMI3G) bring up AX88772/A/B adapters as `en5`. AX88772D is not auto-detected without a device-ID override. — [PCM-Forge (GitHub)](https://github.com/dspl1236/PCM-Forge)

### Inferences
- The D-Link DUB-E100 Rev B1 is an ASIX AX88772-based dongle, which fits the QNX `devn-asix` driver. That is likely why only that revision works (inference; chipset-per-revision not confirmed in a source). Buy an AX88772/AX88772A/B dongle, not AX88772D or Realtek.
- Bench ENET wiring: an OBD-II female socket wired to quadlock 37/38 (OBD 3/11), 31/32 (OBD 12/13), 29 (OBD 8), plus +12 V on OBD 16 and ground on OBD 4/5. Standard ENET cables build the activation signal from pin 16 through a resistor bridge to pin 8, so pin 16 must be powered. This lets E-Sys/Tool32/ISTA talk to the CIC directly with no ZGW and no ICOM (E-series CIC answers directly on Ethernet). The USB dongle path is better for the plugin bench, but it uses the CIC's only USB port, which the phone also needs. Use ENET for the shell while the phone is on USB.
- The repo already relies on `copie_scr.sh` (encoded with `tools/encdec_sh.py`). On the bench the same stick mechanism works unchanged, provided the stick is in the glovebox USB socket at boot.

### Gaps
- No accessible source documented a CIC serial/UART console (pads, baud rate).
- Telnet credentials could not be verified from a primary source and are not reproduced here.
- No source confirmed whether ENET on a CIC with no ZGW needs any CAN traffic to bring the Ethernet port up.

## 6. Audio: speaker outputs vs MOST amplifier

### Takeaway
On base and HiFi E9x cars the CIC drives speakers directly from its own power board (quadlock pins 1–8). Only Top-HiFi (Logic7) cars use a MOST amplifier. So on a bench, connecting a pair of 4-ohm speakers to the quadlock gives audio with no amp.

### Cited Findings
- "The power board ... contains both the audio output stages for the speakers of the stereo system as well as the power supply unit for the CIC." The block diagram lists "AF signals to speakers" from the CIC, and a "Top-HiFi amplifier" on MOST as optional. — [BMW ST815](https://archive.org/download/BMWTechnicalTrainingDocuments/ST815%20Car%20Information%20Computer/Car%2520Information%2520Computer_web.pdf)
- Speaker outputs on quadlock pins 1–8 (FL/FR/RL/RR ±). — [PinoutGuide](https://pinoutguide.com/Car-Stereo-Audi-BMW/BMW_2007-2016_CIC_Head_Un_pinout.shtml)
- AUX in on pins 30/35/36/39, and mic inputs on 17/18/19/22 (useful for testing the AA voice/mic path). — [PinoutGuide](https://pinoutguide.com/Car-Stereo-Audi-BMW/BMW_2007-2016_CIC_Head_Un_pinout.shtml)

### Inferences
- If the donor car had Top-HiFi, its coding may route audio to MOST. Recode the CIC (E-Sys/NCS) for the "no amplifier" option, or audio will be silent on the internal outputs.
- The plugin uses "connection C4 (the DM642 audio comes out of the speakers)" and the mic input, so speakers plus a car mic on pins 17/22 cover both directions.

### Gaps
- The CIC's internal amplifier power and speaker impedance were not found.

## 7. USB port: connector on the unit and bench adaptation

### Takeaway
The CIC's own USB port is a beige-coded connector on the rear of the unit. In the car a BMW HSD (high-speed data, Rosenberger-type) cable runs to a USB type-A socket in the glovebox. On a bench, buy an aftermarket "CIC/NBT HSD to USB glovebox cable" (about 90–180 cm) or a genuine 84109237656 socket.

### Cited Findings
- The CIC's rear connector "USB connection for glove compartment" is beige. The glovebox port is a type-A USB 2.0 socket and powers sticks with a maximum of 500 mA. USB hubs and multi-slot card readers are not supported. The SBX-High USB box in the centre console is a separate path that cannot import music. — [BMW ST815](https://archive.org/download/BMWTechnicalTrainingDocuments/ST815%20Car%20Information%20Computer/Car%2520Information%2520Computer_web.pdf)
- Aftermarket "Retrofit glovebox USB cable HSD for BMW CIC NBT EVO E90 E60 E70 F30 F10 F20 F01" and 180 cm variants are on eBay. — [eBay 354074944109](https://www.ebay.com/itm/354074944109); [eBay 167409621756](https://www.ebay.com/itm/167409621756)
- Genuine BMW glovebox USB socket 84109237656 for CIC retrofit (E60/E70/E90/F10/F30/F25). A Bimmerfest list gives 84-10-9-237-656 as the USB plug and 61-11-9-185-171 as a CIC connecting wire. — [emtronika](https://emtronika.com/en/spare-parts/355-Genuine-BMW-glovebox-USB-Socket-84109237656-CIC-retrofit-E60-E70-E90-F10-F30-F25.html); [Bimmerfest archive: CIC Navi Business retrofit](https://www.bimmerfest.com/forums/archive/index.php/t-957384.html)
- Glovebox USB cables break easily and are hard to seat. (snippet) — [6post: CIC retrofit for E63](https://www.6post.com/forums/showthread.php?t=954040)

### Inferences
- The 500 mA limit matters for Android Auto. Some phones charge slowly or warn. On the bench, a powered USB "data-only plus power injector" between the HSD socket and phone could help, but hubs are not supported, so test carefully.
- The README notes a single USB port in the car. On the bench, the same limit applies (install stick vs phone), which is why ENET or ASIX telnet is the better shell path.

### Gaps
- The HSD connector variant (pin count/coding) on the CIC side was not confirmed from a primary source.

## 8. Pitfalls: coding, VIN, FSC, theft protection, virgin units

### Takeaway
A used CIC carries its donor car's VIN and FSC codes. Navigation and other FSC features may show "not enabled" or map errors, and the unit may complain about vehicle order/VIN mismatch, but the HMI and media generally run. Coding (E-Sys/NCS with an FA), FSC import, and sometimes a flash to a known I-level are the usual fixes. Units from other chassis can fail to code.

### Cited Findings
- FSC codes are tied to the VIN and must be bought from BMW. Swapping units generally requires coding. (snippet) — [m5board: CIC retrofit part #s](https://www.m5board.com/threads/cic-retrofit-part-s.207631/)
- A used 2010 F10 CIC failed to code into another car (Autohex: incompatible ECU). (snippet) — [Microtronik forum: F10 HU CIC HIGH](https://forum.microtronik.com/Posts/t64-F10-HU-CIC-HIGH)
- FSC data lives in `/mnt/HBpersistence/normal`, and certificates are in `/mnt/HBpersistence`. Marker files in `/mnt/persistency` unlock FSC features until the next restart. Writing flash partitions badly can brick the unit (bootloader). — [clien.net 2014-04-15](https://www.clien.net/service/board/cm_car/5819028)
- FSC deletion and 1B-file extraction via ENET are common community procedures. — [car-auto-repair.com: delete FSC for BMW CIC by ENET](https://www.car-auto-repair.com/how-to-delete-fsc-for-bmw-cic-unit-by-enet-cable/amp/); [e90post: 1b file from CIC](https://www.e90post.com/forums/showthread.php?t=1154524)
- Resetting the CIC: hold the ON button 25 s. MOST gateway mutes for 2 s on reset. — [BMW ST815](https://archive.org/download/BMWTechnicalTrainingDocuments/ST815%20Car%20Information%20Computer/Car%2520Information%2520Computer_web.pdf)
- Some `copie_scr.sh` scripts work only on specific software versions and E-series. — [cartechnology.co.uk](https://cartechnology.co.uk/showthread.php?tid=23231)
- The repo README warns never to write to `/dev/fs0` (read only). — /Users/dom500d/Documents/bmw-cic/README.md (lines 228–233)

### Inferences
- For plugin testing, nav FSC is irrelevant, so an uncoded or VIN-mismatched CIC is usually acceptable as long as it boots to the HMI and the software is C1A/C16A.
- A CIC in "transport/theft" state or with missing CAS messages may show limited functions or time out. Sending CAS-style 0x130/0x26E frames is the bench stand-in for a real CAS. A real CAS3 plus key on the bench (spoolstreet) is the fallback if the simple frames are not enough.
- Keep a raw flash dump and HBpersistence backup over telnet before experimenting, so a bricked or mis-coded bench unit can be recovered.

### Gaps
- No primary source on the exact CIC behaviour when the VIN in its FA differs from the VIN broadcast on K-CAN (if the CIC checks it at all).
- No source on "virgin" (new, uncoded) CIC behaviour on the bench.
- No YouTube CIC bench video was found in the search results.
