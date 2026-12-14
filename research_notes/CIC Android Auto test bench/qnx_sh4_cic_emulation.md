# Emulating the BMW CIC HIGH software environment (QNX Neutrino 6.3.2 on SuperH SH4)

Research date: 2026-12-13. Each source has a date where one was visible. ~25 search/fetch calls were made. Several primary pages did not load: spoolstreet.com threads returned HTTP 403, community.qnx.com wiki pages timed out, and wiki.qemu.org changelogs were behind an anti-bot wall. Some findings for those pages rest on search-result snippets only, and are marked "(snippet)".

Repo context (local, not web): this project's own docs say the CIC is "SuperH SH4, QNX 6.3.2". The toolchain is `ntosh-gcc-3.3.5`. HmiMain is not a plain file: it lives in the second boot image, mounted via `memifs2 -o 0x00740000` in `/etc/starter.cfg`, and can be copied raw with `cp /dev/fs0 /fs/usb0/fs0.img` (`/Users/dom500d/Documents/bmw-cic/docs/FINDINGS.md` section 5, `/Users/dom500d/Documents/bmw-cic/README.md` lines 130 and 232).

## Q1. QEMU SH4 support status (machines, CPU models, SH-4A, user mode, deprecations), as of Dec 2026

### Takeaway
QEMU still has a working `qemu-system-sh4` in Dec 2026, but it offers exactly one machine: `r2d` (Renesas R2D-PLUS, SH7751R, 64 MB RAM by default). `shix` was deprecated in 9.0 and removed in 9.2. You can pick `-cpu sh7785` (SH-4A feature flag) on that board, but nobody emulates the SH7780/SH7785 SoC peripherals. `qemu-sh4` user mode translates Linux syscalls only. No QNX user-mode emulator exists for Neutrino or SH4.

### Cited Findings
- The `shix` machine was deprecated in QEMU 9.0. It had been unmaintained since it was added in 2005. It was later removed along with the TC58128 NAND device, and the docs list it as "removed in 9.2". [libvirt list: Deprecate shix](https://lists.libvirt.org/archives/list/devel@lists.libvirt.org/thread/GF5Y3JWWCNPQOWFSEQI4HQBDTUAJOEMM); [commit 0ea0538 remove SHIX](https://qemu.googlesource.com/qemu/+/0ea0538fae516f9b42c10ad604698b4e4985f76b)
- After shix was removed, `r2d` is the only machine for the sh4/sh4eb targets. A 2024 patch removed the `sh4eb` target, then a revert restored it because r2d can run big-endian. [commit 73ceb12 Remove unused sh4eb](https://qemu.googlesource.com/qemu/+/73ceb12960e686b763415f0880cc5171ccce01cf); [revert 51cdb68](https://qemu.googlesource.com/qemu/+/51cdb6806f405062c2bda3f527e98aaf259d6116); [patchew 2024-09](https://patchew.org/QEMU/20240926105843.81385-1-thuth@redhat.com)
- The current QEMU deprecated-features page (master, fetched 2026-12-13) has no SH4, r2d or SuperH entry. The SH4 target is therefore not on a removal track at the moment. [QEMU deprecated features](https://www.qemu.org/docs/master/about/deprecated.html)
- Arch Linux ships `qemu-system-sh4` 11.0.2-3, so the target is still built and packaged in 2026. [Arch package](https://archlinux.org/packages/extra/x86_64/qemu-system-sh4/)
- CPU models: `target/sh4/cpu.c` defines sh7750r, sh7751r and sh7785. The SH7785 model sets `SH_FEATURE_SH4A` (PVR 0x10300700). It was added in 2008 ("target-sh4: add SH7785 as CPU option", patch by Vladimir Prus). [openbmc grok target/sh4/cpu.c](https://grok.openbmc.org/xref/openbmc/qemu/target/sh4/cpu.c?r=04e3aabd)
- The r2d board models an SH7751 SoC with 64 MB RAM. A Debian ports list thread from Nov 2025 complains about this 64 MB limit. [r2d.c (Debian qemu 10.0.3)](https://sources.debian.org/src/qemu/1%3A10.0.3%2Bds-3/hw/sh4/r2d.c); [debian-68k 2025-11](https://lists.debian.org/debian-68k/2025/11/msg00032.html)
- Philippe Mathieu-Daudé posted a 13-patch series "[PATCH-for-11.0] hw/sh4/r2d: Raise amount of RAM from 64 to 192 MB" (Nov 2025). It adds 64 MB SDRAM in CS#2 and a virtual 64 MB SRAM in CS#6. Patchew shows only "applied successfully", so whether it was merged is unconfirmed. [patchew cover](https://patchew.org/QEMU/20251124095109.66091-1-philmd@linaro.org)
- Buildroot's `qemu_sh4_r2d` board boots Linux with `-M r2d` plus a kernel and serial console. Its readme notes a QEMU 9.0.x regression that broke SH4 booting, after which buildroot moved to an initramfs. [buildroot sh4-r2d readme](https://android-kvm.googlesource.com/buildroot/+/c4ea32d0061585a41ef724124b82be337442ce2a/board/qemu/sh4-r2d/readme.txt)
- QEMU user mode supports only Linux and BSD guest ABIs. `linux-user/sh4` exists, so `qemu-sh4` runs SH4 Linux ELF binaries. There is no QNX user-mode personality. [QEMU user-space emulator docs](https://qemu.readthedocs.io/en/master/user/main.html); [linux-user/sh4](https://qemu.googlesource.com/qemu/+/ef56c2425e5f3e5f14ac080b5f037e5c36a0abdc/linux-user/sh4)
- QEMU 11.0.0 was released 2026-04-22 and 11.1.0 on 2026-08-11. Neither release's highlights mention SH4. [QEMU 11.0.0](https://www.qemu.org/2026/04/22/qemu-11-0-0/); [QEMU 11.1.0](https://www.qemu.org/2026/08/11/qemu-11-1-0/)
- Other emulators: GXemul emulates some SuperH machines (Dreamcast "very incomplete"; Landisk good enough for NetBSD/OpenBSD), and its SH work appears dormant since about 2011. [GXemul Dreamcast doc](https://sources.debian.org/data/main/g/gxemul/0.7.0%2Bdfsg-1/doc/machine_dreamcast.html); [gxemul man page](https://manpages.debian.org/testing/gxemul/gxemul.1)
- Renode is said to run "full-fledged operating systems such as Linux or QNX", and Kaspersky ICS-CERT used it for head-unit firmware dynamic analysis (2022). I found no SH4 support claim for Renode. (snippet) [Kaspersky ICS-CERT 2022-07-06](https://ics-cert.kaspersky.com/publications/blog/2022/07/06/dynamic-analysis-of-firmware-components-in-iot-devices)

### Inferences
- QEMU's SH4 instruction set emulation is fine for running SH-4 code. The hard part is the machine: an r2d with SH7751R peripherals (SCIF, TMU, PCI with SM501 display, RTL8139 NIC, IDE/CF) is nothing like the CIC board. Any QNX image must be built for the r2d's peripherals, not the CIC's.
- `-M r2d -cpu sh7785` gives SH-4A instructions (movli/movco, synco and so on). The SoC peripheral map stays SH7751R. That mismatch matters for a QNX startup that probes the CPU version register (PVR/PRR) to choose cache or MMU handling.
- QEMU SH4 is a low-priority, lightly maintained target, but it is not deprecated as of Dec 2026. Expect occasional boot regressions, as with 9.0.x.

### Gaps
- I could not confirm whether the r2d 192 MB RAM series landed in 11.0 or 11.1 (the wiki.qemu.org changelog was blocked).
- I found no QEMU model of SH7780/SH7785 on-chip peripherals (DU display unit, DMAC, SCIF variants at SH7785 addresses).
- The exact CIC HIGH SoC is not confirmed by any source I could load. Renesas positioned the SH7785 (SH-4A, 600 MHz, on-chip display unit) for car navigation [Renesas SH7785](https://www.renesas.com/en/products/sh7785), and an Audi MMI 3G (Harman, QNX 6.3.2) recovery log mentions an SH7785 workaround (snippet, [Scribd](https://www.scribd.com/documents/395071596)), but no source names the CIC's chip. Treat "SH7780 family" as unverified until the CIC's own `pidin info` / startup output is checked.

## Q2. Has anyone booted QNX Neutrino 6.x for SH on QEMU or another emulator?

### Takeaway
I found no public report, blog, repo or forum post of QNX Neutrino (any version) booting on SH4 in QEMU, GXemul, MAME or any other emulator. QNX's own QEMU community project covers x86 guests and QNX-as-host. The building blocks for a custom attempt exist: QNX shipped SH BSPs with startup source under Apache 2.0 for SH7785 SDK and SH7780 EDOSK, for 6.3.2/6.4.

### Cited Findings
- The QNX community "NeutrinoAsGuestInQEMU" wiki documents running Neutrino as a QEMU guest, mainly x86. It has a "Non-x86 targets" section whose content I could not load (site timeout). [QNX wiki NeutrinoAsGuestInQEMU v6](https://community.qnx.com/sf/go/wiki1455?version=6); [QEMUAndNeutrino](https://community.qnx.com/sf/go/wiki1337?nav=1)
- QNX BSP "Renesas SH7785 SDK" covers Neutrino 6.3.2 and 6.4. Release 1.0.0 (6.3.2) was an initial Apache II release with audio, EIDE/SATA, Ethernet, IPL, PCI, serial and startup. (snippet) [QNX wiki RenesasSh7785Sdk](https://community.qnx.com/sf/go/wiki2793?version=12); [6.4.0 release notes](https://community.qnx.com/sf/go/wiki2806?version=2)
- QNX BSP "Renesas SH7780 EDOSK": 6.3.x releases 1.0.0 (2005-10-05) and 1.1.0 (2007-09-11, Apache II), plus a 6.4.0 release. (snippet) [QNX wiki RenesasSh7780Edosk](https://community.qnx.com/sf/go/wiki3120?version=5)
- "Biscayne" in the QNX BSP index refers to the SH7760 (Camelot-Biscayne, 6.3.0 SP2, MEULA licence), not SH7780. I found nothing on a "Hurricane" BSP. (snippet) [QNX BSP index](https://community.qnx.com/sf/wiki/do/viewPage/projects.bsp/wiki/BSPAndDrivers?version=71)
- There is also an "Emtrion hico sh4 bsp" on the QNX community wiki. [Emtrion hico sh4 BSP](https://community.qnx.com/sf/wiki/do/viewHtml/projects.bsp/wiki/Emtrion_hico_sh4_bsp)
- QNX Momentics 6.3.2 "includes everything you need to build for all supported platforms (ARM, MIPS, PowerPC, SH-4, and x86)". [QNX 6.3.2 install guide (Linux hosts)](https://www.qnx.com/developers/docs/6.3.2/momentics/installation_guide/linux_hosts.html)
- SH4 is gone from current QNX. SDP 6.6 targets only ARMv7 and x86, and Qt's 6.6 platform notes likewise list ARMle-v7 and x86. I found no explicit EOL notice for SH. [Qt 5.9 QNX platform notes](https://doc.qt.io/qt-5.9/platform-notes-qnx.html); [QNX 6.5.0 SP1 release notes](https://www.qnx.com/developers/docs/6.5.0SP1/momentics/release_notes/rel_6.5.0_SP1.html)
- `qine` (github.com/rkapl/qine) is a "Wine-like" user-mode runner for **QNX4** binaries (Slib16/Slib32, x86) on Linux. QNX IPC and resource managers are unsupported, and it does nothing for Neutrino or SH4. [rkapl/qine](https://github.com/rkapl/qine)

### Inferences
- A QEMU r2d boot of Neutrino 6.3.2/SH is plausible but undone. It needs (1) a `startup-r2d` adapted from the Apache-licensed SH7785/SH7780 BSP startup sources (SH7751R CPG/BSC, SCIF serial at the SH7751 address, TMU timer, interrupt controller), (2) `procnto` plus `libc.so` for SH, and (3) an IFS built with `mkifs`. procnto and libc for SH can come from a licensed Momentics 6.3.2, or from the CIC's own IFS once extracted (see Q3). Serial console and RAM-only IFS are realistic milestones. PCI/SM501 graphics and IDE would need QNX drivers that may not exist for those chips.
- Effort estimate (inference): a few weeks for an expert to reach a serial shell, longer if procnto's SH-4A vs SH-4 variant or MMU/cache handling clashes with QEMU's model.
- No user-mode shortcut exists. Running a single QNX/SH binary would mean writing a QNX Neutrino kernel-call personality for QEMU linux-user: MsgSend/MsgReceive, ConnectAttach, ChannelCreate, the pathmgr resource-manager protocol, and the `__KER_*` trap ABI. That is a large project, and nobody has published one.

### Gaps
- I could not verify whether QNX's SH BSP source packages (with startup library source) are still downloadable from Foundry27/QNX in 2026, or only from archives.
- I found no evidence about MAME or other emulators running SH4 QNX. MAME emulates SH4 for arcade boards (Sega NAOMI and others), but I found no QNX-related use.
- I found nothing on whether QNX 6.3.2's procnto for SH supports the SH7751R CPU ID, or needs the `procnto-sh4a`-type variant (I do not know whether such a variant exists).

## Q3. Public knowledge of CIC firmware structure and community emulation of CIC/NBT and similar QNX head units (Audi MMI 3G, RNS-850, PCM 3.1)

### Takeaway
The community can extract and patch CIC firmware: telnet/root access, `slay -h HmiMain`, the HBCIFS image extractor, and custom SH4 binaries built with QNX GCC. I found no project that emulates CIC, NBT or MMI 3G firmware. All public homebrew (CIC games, CICPortal, MMI 3G+ "qnx-audi" game) is tested on real units. The closest public dev-loop trick is qnx-audi building the same source for SH little-endian (Audi) and x86 (PC).

### Cited Findings
- `ReverseEngDotDev/dump_hbcifs` is a fork of askac/dumpifs that extracts IFS, ImageFS and **HBCIFS (Harman Becker Compressed IFS)**. It walks multi-section QNX vehicle firmware files with pre-boot, boot and root stored separately. Usage: `./dump_hbcifs FILE.bin -d DIR -x`. The README's example file is `9283251A.0pb`, a BMW-style part-number name. [dump_hbcifs](https://github.com/ReverseEngDotDev/dump_hbcifs)
- The spoolstreet "QNX Development for CIC" thread (multi-page, 2020s) has these points. The CIC runs QNX 6.3.2 on SH4. IDA Pro was the practical disassembler. `slay -h HmiMain` suspends HmiMain so input and redraw stop. A homebrew game only created `/HBpersistence/NO_HMI_WATCHDOG` to avoid a watchdog reboot. (snippet; site returned 403) [spoolstreet QNX Development for CIC](https://www.spoolstreet.com/threads/qnx-development-for-cic.1821)
- There is a spoolstreet thread "CIC HmiMain from F30" about running an alternative HmiMain build, which matches this repo's `/mnt/hbuser/f30` note. (snippet) [spoolstreet CIC HmiMain from F30](https://www.spoolstreet.com/threads/cic-hmimain-from-f30.8355)
- `edent/BMW-OpenSource` contains only the open-source parts BMW used, not proprietary CIC code. A forum user calls it "quite useless" for CIC dev. (snippet) [spoolstreet connected drive thread p.11](https://www.spoolstreet.com/threads/anyone-thought-of-building-a-connected-drive-server.1512/page-11)
- `superwofy/CICPortal` is a homebrew implementation of BMW's Online portal for CIC High (8.8"), a server-side replacement rather than an emulator. [CICPortal](https://github.com/superwofy/CICPortal)
- KeenLab's BMW assessment (2018) and Black Hat USA 2019 paper cover NBT. They describe its QNX side as running on a TI Jacinto ARM SoC (with a separate Intel/Linux part), so NBT is not SH4. (snippet) [KeenLab whitepaper](https://keenlab.tencent.com/en/whitepapers/Experimental_Security_Assessment_of_BMW_Cars_by_KeenLab.pdf); [Black Hat 2019 wp](https://i.blackhat.com/USA-19/Thursday/us-19-Cai-0-Days-And-Mitigations-Roadways-To-Exploit-And-Secure-Connected-BMW-Cars-wp.pdf)
- `evocode` on PyPI targets NBT EVO (ID4/5/6), not CIC. (snippet) [pypi evocode](https://pypi.org/project/evocode/)
- Audi MMI 3G is made by Harman Becker on QNX Neutrino. A 3G recovery guide shows QNX 6.3.2 boot logs, an SH7785 limitation workaround, and the failure mode where a missing "ifs-root and fpga" triggers emergency firmware update. (snippet) [Wikipedia Audi MMI](https://en.wikipedia.com/wiki/Audi_MMI); [Scribd MMI 3G recovery](https://www.scribd.com/documents/395071596)
- `h4570/qnx-audi` is a 2D game for MMI 3G+ "based on reversed libraries from the Audi's MMI". It supports **SHLE (Audi) and x86 (PC)** builds and is unlicensed (no commercial use). [h4570/qnx-audi](https://github.com/h4570/qnx-audi)
- The MMI 3G community decrypts and encrypts Harman's `copie_scr.sh` with C code on GitHub, the standard route for running scripts from SD/USB. (snippet) [Audizine thread](https://www.audizine.com/forum/showthread.php/946917-New-and-Improved-Encoded-copie_scr-sh-Script)
- MIB2 STD (Technisat/Preh): a Hackaday.io RE project and a toolbox use `qemu-img` only for disk-image conversion, not emulation. A Subaru/Harman QNX 6.60 head unit was rooted on hardware (sgayou). [hackaday.io MIB2 STD RE](https://hackaday.io/project/203094-mib2-std-pq-reverse-engineering); [mib-std2-pq-zr-toolbox](https://www.github.com/mattcabb/mib-std2-pq-zr-toolbox); [subaru-starlink-research](https://github.com/sgayou/subaru-starlink-research/blob/master/doc/README.md)
- Academic rehosting work (MetaEmu and others) addresses moving automotive firmware into QEMU in general, without CIC- or QNX/SH4-specific results. [MetaEmu (Birmingham)](https://birmingham.elsevierpure.com/files/176945609/metaemu.pdf)

### Inferences
- Rehosting the full CIC firmware (option b) would mean emulating CIC-specific hardware that HmiMain and its daemons depend on:
  - NOR/NAND flash with Harman's flash driver behind `/dev/fs0` and memifs2
  - the FPGA (the MMI 3G analogue needs "ifs-root and fpga")
  - the graphics/display path
  - the DSP behind `dspipc`, and io-audio
  - MOST/CAN/IOC links
  - a hardware watchdog
  - persistence partitions (`/HBpersistence`)

  None of this is modelled in QEMU or documented publicly. This is research-grade rehosting work, many person-months, with a high risk of never reaching a rendered HMI.
- A narrower path is more realistic. Use dump_hbcifs on `fs0.img` to get CIC's own `procnto`, `libc.so`, `libm`, `libcpp` and shared libs. Boot them on QEMU r2d with a custom startup (Q2). Then run selected CIC processes that do not touch CIC hardware, with stub resource managers (written as small QNX resmgrs) standing in for `/dev/dspipc`, `/dev/snd`, `/dev/io-usb` and so on. HmiMain itself would still need graphics and a large set of services, so expect only a crash-free start-up of non-graphical paths.
- The qnx-audi dual-target (SHLE plus x86) approach is the proven pattern for homebrew dev loops on Harman QNX units.

### Gaps
- I found no detailed public write-up of the CIC flash layout: offsets of the IFS images within `/dev/fs0`, number of partitions, or meaning of `starter.cfg` entries beyond what this repo already found. Spoolstreet was inaccessible (403).
- I could not confirm whether dump_hbcifs has been tested on CIC (as opposed to other Harman) images, though the part-number-style example file suggests a BMW image.
- I found nothing on VW RNS-850 or Porsche PCM 3.1 emulation. Both are reportedly Harman QNX units, but this is unverified here.

## Q4. Alternative: QNX 6.x for x86 in a VM, cross-compiling the same code with ntox86-gcc, and USB passthrough for io-usb

### Takeaway
This is the most practical option for testing QNX-API-dependent code: devctl, resource managers or pathmgr, `/dev/shmem` shm_open/mmap, and io-usb's `usbd_*` client API. QNX 6.3.2/6.4/6.5 x86 runs in VMware/VirtualBox (VT-x required for VirtualBox), and QNX shipped an official 6.5.0 SP1 VMware image. The licensing and availability of the old SDKs is the real blocker: 6.3.2 needs a commercial or eval key, and old non-commercial licences are no longer offered. io-usb inside VMware has historically worked on some VMware products and not others. QEMU `usb-host` passthrough to a QNX 6.x guest has no public success report I could find.

### Cited Findings
- QNX tech article: `650SP1-VM.tar` holds a VMware image of a QNX Neutrino 6.5.0 SP1 runtime system, also on the installation DVD. [QNX inst_5197_1](https://www.qnx.com/developers/articles/inst_5197_1.html)
- QNX also offered an SDP 6.6.0 VM ISO (VM-QNXSDP660) for VMware Workstation/Player/Fusion/VirtualBox via myQNX. (snippet) [QNX inst articles](https://www.qnx.com/developers/articles/inst_5856_3.html)
- QNX 6.3.2 installation requires a licence key from a commercial QNX licence certificate (eval can be upgraded). A non-commercial user reported that the x86 runtime ISO rejected their Momentics key. [QNX 6.3.2 install guide](https://www.qnx.com/developers/docs/6.3.2/momentics/installation_guide/linux_hosts.html); [QNX community forum topc23332](https://community.qnx.com/sf/go/projects.community/discussion.qnx_momentics_getting_started.topc23332)
- VirtualBox needs VT-x for QNX. A user reported 6.4.0 working in VirtualBox 2.0.6 with VT-x on (forum, 2008-2013). [QNX forum: Running Momentics in VirtualBox](https://community.qnx.com/sf/go/projects.community/discussion.qnx_momentics_getting_started.topc1303)
- USB in VMware: io-usb reportedly ran under VMware 6.0 on Windows XP. Another user found USB working under VMware Server but not VMware Player (6.3 image, io-usb plus devb-umass). Standard start: `io-usb -dehci -dohci -duhci`. (old forum posts, roughly 2007-2010) [QNX forum post1559](https://community.qnx.com/sf/go/post1559); [OpenQNX: USB I/O error under VMware Player](https://forums.openqnx.com/t/topic/5619)
- QNX's current free offering, "QNX Everywhere", provides QNX 8.0 target images for QEMU for non-commercial use. It is a far newer OS: QNX 8 has a different USB stack and a different microkernel. [QNX Everywhere QEMU getting started](https://www.qnx.com/developers/docs/qnxeverywhere/com.qnx.doc.target_images/topic/qsti_qemu/getting_started.html)
- The h4570/qnx-audi project shows the same source building for SHLE (head unit) and x86 (PC QNX). [h4570/qnx-audi](https://github.com/h4570/qnx-audi)

### Inferences
- Recommended dev loop:
  1. Get a QNX 6.5.0 SP1 x86 VM (closest API to 6.3.2 that has an official VM image) or a 6.3.2 x86 install if a licence exists.
  2. Build the AA plugin's non-HMI core (AOA handshake, bulk I/O, protobuf/SSL, H.264 demux, shm ring buffers) for both `ntosh` (gcc 3.3.5) and `ntox86`, with `#ifdef` shims for CIC-only APIs: dspipc, HmiMain plugin entry points and CIC io-audio device names.
  3. Run the x86 build in the VM against a real phone via USB passthrough.
- The QNX 6.x USB client API (`usbd_connect`, `usbd_attach`, `usbd_io`) should behave the same on x86 and SH, since both use the same io-usb stack in that era. Bugs in AOA switching, endpoint handling and the AA protocol would reproduce on x86. SH-specific issues would not: alignment, big/little-endian assumptions (CIC is SH little-endian per the "shle" naming), gcc 3.3.5 code generation, and CIC memory pressure.
- USB passthrough options (inference): QEMU guests normally get `-device usb-ehci` or `piix3-usb-uhci` plus `-device usb-host,vendorid=...,productid=...`. QNX 6.x has devu-ehci/uhci/ohci drivers, so it should see the controller. The catch is that AOA re-enumerates the phone with a new VID/PID (Google 0x18D1:0x2D00/0x2D01). The passthrough filter must match both IDs, or pass through a whole host port (`hostbus`/`hostport`). On macOS hosts QEMU usb-host via libusb is often unreliable; VMware Fusion, or a Linux host with QEMU/KVM, is safer. Old QNX does not boot under Apple-silicon virtualisation without full x86 emulation (TCG), which is slow but workable for headless tests.
- HmiMain plugin `.so` code cannot be tested on x86: HmiMain exists only as an SH binary. Only the plugin's logic can be tested, behind a mock host interface.

### Gaps
- I found no public confirmation of QNX 6.x io-usb working with QEMU `usb-host` passthrough, nor of AOA mode switching inside a VM.
- Current (2026) availability of QNX 6.3.2/6.5 media and keys: I found no source. QNX's old non-commercial programme (about 2007-2010) has evidently ended, but I found no dated source to cite.
- I found no source on whether Momentics 6.3.2 or 6.5 host tools still install on modern Windows, Linux or macOS. An older Windows or Linux VM is probably needed (unverified).

## Q5. Feasibility ranking, concrete steps, and legal notes

### Takeaway
Ranked from most to least feasible:

1. **x86 QNX 6.5 SP1 (or 6.3.2) VM plus dual-target build** of our own code. Days to set up; the blockers are licences and media.
2. **Host-side unit tests and mocks** on Linux/macOS for protocol logic. Not QNX, but zero blockers.
3. **QEMU r2d plus custom QNX/SH startup** to run our SH binaries, and selected CIC userland binaries, at a serial shell. Weeks; expert work; nobody has done it publicly.
4. **Full CIC firmware/HmiMain rehosting.** Months or more; unknown hardware; very low probability of a usable HMI.

A QNX user-mode SH4 emulator does not exist and would be a from-scratch project.

### Cited Findings
- Building blocks for option 3: QEMU r2d plus `-cpu sh7785` [QEMU cpu.c](https://grok.openbmc.org/xref/openbmc/qemu/target/sh4/cpu.c?r=04e3aabd); Apache-licensed QNX SH BSP startup sources for 6.3.2 [RenesasSh7785Sdk](https://community.qnx.com/sf/go/wiki2793?version=12); CIC IFS extraction via [dump_hbcifs](https://github.com/ReverseEngDotDev/dump_hbcifs).
- Precedent for option 1: [qnx-audi SHLE plus x86 builds](https://github.com/h4570/qnx-audi); [QNX 6.5.0 SP1 VMware image](https://www.qnx.com/developers/articles/inst_5197_1.html).

### Inferences: concrete steps
**Option 1 (recommended): x86 QNX VM dual-build**
1. Obtain a QNX 6.5.0 SP1 VMware image or SDP, or a 6.3.2 x86 runtime, through a licensed or eval channel.
2. Run it in VMware Fusion/Workstation or QEMU/KVM on a Linux x86 host. Give it an EHCI controller.
3. Pass through the phone. Allow both the normal VID:PID and Google AOA 18D1:2D00/2D01, or pass through the host port.
4. In the guest, run `io-usb -dehci` and check with `usb -v`.
5. Restructure the code into a portable core plus a CIC adapter: HmiMain plugin glue, dspipc, CIC io-audio device names, framebuffer/layer manager. Build the core with ntox86-gcc in the VM SDK, and with ntosh-gcc-3.3.5 for the car.
6. Stub `/dev/dspipc` and other CIC devices with small resource managers on x86, to exercise devctl and pathmgr paths.

**Option 3: QEMU r2d QNX/SH bring-up**
1. Extract the CIC IFS from `fs0.img` with dump_hbcifs. Collect `procnto*`, `libc.so*`, `ldqnx.so`, utilities and `io-usb`.
2. Get SH startup library source from the SH7785 SDK or SH7780 EDOSK BSP (Apache 2.0). Write `startup-r2d`:
   - RAM at 0x0C000000, 64 MB
   - SCIF serial
   - TMU timer
   - SH7751R INTC
3. Build an IFS with mkifs (needs Momentics 6.3.x host tools or a compatible reimplementation).
4. Boot with `qemu-system-sh4 -M r2d [-cpu sh7785] -kernel <ifs or ipl> -serial stdio`. Expect to patch the r2d machine or startup to match where QNX expects the image.
5. Once at a shell, run our SH binaries that do not need CIC hardware, against stub resmgrs. io-usb on r2d would need a USB host controller on r2d's PCI bus (QEMU can add `pci-ohci` / `usb-ehci`) and a matching QNX 6.3.2 SH devu driver. Feasible on paper, untested.

**Legal and licensing notes (not legal advice)**
- QNX 6.3.2 SDK and runtime components are commercially licensed. Running CIC-extracted procnto or libc on an emulator is still running QNX runtime outside the licensed device.
- HmiMain and the CIC firmware are BMW/Harman copyrighted software. Copying or redistributing extracted images (including in this public repo or test fixtures) is likely infringing. Interoperability reverse engineering has some protection in the EU (Software Directive Art. 6) and the US (DMCA §1201(f)), but the scope is narrow.
- Keep extracted firmware and images out of the repo, and document only offsets and procedures. Option 1 avoids most of these issues, because only our own code and a licensed QNX x86 image are used.

### Gaps
- I found no quantitative effort data from anyone who has attempted QNX/SH bring-up on QEMU. The time estimates above are inference.
- I did not check whether QEMU r2d's PCI bus accepts `usb-ehci`/`pci-ohci` devices in practice, or whether QNX 6.3.2/SH had matching devu drivers for PCI OHCI/EHCI.
