# Simulating, emulating or mocking the BMW CIC DM642 DSP (dvd_dm642.bin) for a desktop test bench

Research date: 2026-12-13. Project context comes from the repo files `docs/ARCHITECTURE.md`, `docs/FINDINGS.md`, `src/cicaalive/cicaalive.c`, `src/cicaalive/live.inc` and `src/dspload/dspload.c`. They are cited below as local sources, as `[repo: path]`.

Summary of the recommended ranking (the reasoning is in the last section):
1. **(c) Behavioural mock.** A fake libdspipc that parses our packets, decodes with libavcodec and models avSync, the ring and the skip logic. It has the best value for testing cicaalive. Effort: about 2–4 person-weeks to a calibrated MVP.
2. **(b) Static analysis plus function-level emulation** to validate the 2–3 patches. New open-source tools from late 2026 make this cheap: about 3 days static, plus 1–2 weeks for an emulation harness.
3. **(a) Full instruction-level emulation of the DM642 running dvd_dm642.bin.** This is a research project of about 3–6+ person-months, high risk. No existing simulator, TI or open source, models the DM642 video port, PCI or HPI.

---

## Q1. TI Code Composer Studio simulators: which versions had C64x/DM642 simulators, are they still available, and what do they model?

### Takeaway
TI did ship a "DM642 Device Cycle Accurate Simulator" and a "DM642 Device Functional Simulator" in the CCS 3.x–5.x era. They model the CPU, caches, EDMA/QDMA, EMIF, McBSP, McASP and timers, but **not the HPI, PCI, GPIO or video port**. Those are exactly the interfaces that dvd_dm642.bin depends on for host IPC and display. Simulators were dropped from CCS v6 (2014), and CCS 5.5 was the last version with them. CCS 5.5 installers still appear in TI's download archive behind an export-control form, but using them in 2026 means a legacy Windows/Linux host and possibly a license.

### Cited Findings
- SPRU600I ("TMS320C6000 Instruction Set Simulator Technical Reference Manual", April 2007) covers C62x, C64x, C64x+, C672x and C67x simulators "available within the Code Composer Studio IDE". It has a dedicated section 3.5 "C6411/C6412/C6414/C6415/C6416/DM642 Device Cycle Accurate Simulators" and a DM642 Device Functional Simulator section 3.2. — [TI SPRU600I](https://www.ti.com/lit/ug/spru600i/spru600i.pdf)
- SPRU600I Table 1-4 (DM642 cycle-accurate and DM642 functional columns): CPU, internal memory/cache, QDMA, EDMA, EMIF, interrupt selector, McBSP and timer are **Yes**. McASP is **Yes** in the cycle-accurate model and **No** in the functional model. GPIO, **HPI, PCI and Videoport are No**. — [TI SPRU600I](https://www.ti.com/lit/ug/spru600i/spru600i.pdf)
- SPRU600I §3.5.1 says that for the C641x/DM642 device CA simulators "The bootload feature is supported", the CPU and Timer are cycle-accurate, and the L1/L2 are modelled accurately. It also says "the EDMA subsystem and the EMIFs, although not accurate, will take cycles proportional to what will be taken on design". RTDX and DSP/BIOS real-time analysis apps can run on them. "Pin Connect and Port Connect" features provide external stimuli from files. — [TI SPRU600I](https://www.ti.com/lit/ug/spru600i/spru600i.pdf)
- SPRU600I §3.5.2 known limitations: "The HPI is not modeled", "GPIO is not modeled", DMA sync events "DSPINT and SDRAM_INT are not supported", and "EMIFB and TCP/VCP support is not available for C6411/DM642 Device Cycle Accurate Simulators". — [TI SPRU600I](https://www.ti.com/lit/ug/spru600i/spru600i.pdf)
- SPRU600I §4.3 covers bootload. In C6x0x simulators the boot mode is set by a `BOOTSRC` entry (ROM_8BIT/16BIT/32BIT) in the simulator base configuration file. There is a separate subsection, §4.3.2 "Bootload in C64x Device Cycle Accurate/Device Functional Simulators". I only saw its heading, not its text. — [TI SPRU600I](https://www.ti.com/lit/ug/spru600i/spru600i.pdf)
- The TI wiki Simulator FAQ (CCSv4-era, last edited June 2009) says cycle-accurate is the default configuration for DM642. You get the functional model by changing "Simulator Type to Functional" in Advanced Setup. Functional models "the programmer view" and cycle-accurate models "the 100% pipeline and latencies". The page also says "Currently AET is not supported on any simulator configuration". — [TI wiki mirror: Simulator FAQ](https://rashkash103.github.io/ti-wiki/processors.wiki.ti.com/index.php/Simulator_FAQ.html)
- A CCS 3.3 user on TI E2E refers to the "DM642 Device Cycle Accurate Simulator", which confirms it was selectable in CCS 3.3. A CCSv5.0.1 user reported not finding a DM642 simulator in the target configuration editor; no confirmed answer was visible. — [TI E2E 606509](https://e2e.ti.com/support/tools/code-composer-studio-group/ccs/f/code-composer-studio-forum/606509/ccs-tms320dm642-ccs-tms320dm642); [TI E2E 131727](https://e2e.ti.com/support/tools/code-composer-studio-group/ccs/f/code-composer-studio-forum/131727/ccs-simulators)
- CCS v6: "default installation will NOT have any simulators", with some available "on a very limited exception basis" through a TI business contact. Other threads say CCSv5.5 was the last version with simulator support. TI's stated rationale was a focus on low-cost real hardware kits. A user reports that CCS 12.8.1 has no simulators. — [TI E2E 343311 "simulators removed in ccsv6"](https://e2e.ti.com/support/tools/code-composer-studio-group/ccs/f/code-composer-studio-forum/343311/simulators-removed-in-ccsv6); [TI E2E 387295](https://e2e.ti.com/support/processors-group/processors/f/processors-forum/387295/keystone-simulator-for-ccs6); [TI E2E 1299035](https://e2e.ti.com/support/processors-group/processors/f/processors-forum/1299035/66ak2g12-c66x-cpu-simulator). These are search snippets; the E2E pages returned HTTP 403 to direct fetch.
- TI's download site still lists CCS 5.5.0.00077 with Windows and Linux offline installers. A forum answer describes reaching it through an export-control form. TI's FAQ says the archive goes back to v3.3, "older releases are not freely available", and older versions "need a license file". — [TI CCSTUDIO 5.5.0.00077 download](https://www.ti.com/tool/download/CCSTUDIO/5.5.0.00077); [TI E2E 815177](https://e2e.ti.com/support/tools/code-composer-studio-group/ccs/f/code-composer-studio-forum/815177/ccs-code-composer-studio-old-version-5-5); [TI CCS FAQ](https://www.ti.com/lsds/ti/tools-software/ccs-faq.page)
- The standalone command-line simulator `load6x.exe` shipped with CCS 3.3 (cgtools 6.0.15) and reported itself as a C6201 simulator. Users say it was not updated and not present in later Linux CCS installs. The current C6000 CGT is v8.5.0.LTS (July 2025). — [TI E2E 32877](https://e2e.ti.com/support/tools/code-composer-studio-group/ccs/f/code-composer-studio-forum/32877/the-status-of-standalone-simulator-load6x); [TI E2E 118290](https://e2e.ti.com/support/tools/code-composer-studio-group/ccs/f/code-composer-studio-forum/118290/stand-alone-simulator-for-c6455); [TI C6000-CGT](https://www.ti.com/tool/C6000-CGT)

### Inferences
- The TI DM642 simulator is the only *device-level* model of this exact chip that ever existed. It still cannot run dvd_dm642.bin end-to-end, for three reasons:
  - No PCI or HPI model, so dev-dspipc's host doorbells and shared-memory windows cannot work.
  - No video port model, so nothing drives the display/field interrupts. `avSyncFieldInterrupt` almost certainly hangs off a VPORT field interrupt.
  - No DSPINT event.

  To get past boot you would need a GEL script or "Port Connect" file injection that fakes the host side. Getting past the first frame needs fake VPORT interrupts.
- Practical availability in 2026: CCS 3.3 is Windows XP/7-era and CCS 5.5 is Eclipse-based (2013). Both need an old OS VM, and possibly a license from TI. Cycle-accurate simulation of an H.264 decoder will be extremely slow; the functional model is faster. This path is high effort for a model that still lacks the key peripherals, so I rank it below a modern open-source core (Q2).
- A boot table could be loaded without the simulator's bootloader. Parse the 69 `{size, address, data}` sections (word-swapped) and write them with a GEL script, or convert them to a COFF/ELF with sections at the right addresses. Then set PC to the entry point 0x819de0a0 [repo: docs/ARCHITECTURE.md].

### Gaps
- I could not read SPRU600I §4.3.2, so it is unconfirmed whether C64x device simulators can bootload a *host-boot* (HPI/PCI) image. It probably cannot, given that HPI and PCI are not modelled.
- I could not confirm whether the DM642 device simulators were still in CCS 4.x/5.x installs. One CCSv5.0.1 user reported not finding one; the CCSv4 wiki FAQ lists DM642 as having a cycle-accurate default.
- The current license status of CCS ≤5.5 is unverified. TI made later CCS versions free, but the FAQ text about license files for old versions may be stale. The E2E pages returned 403, so all E2E claims come from search snippets.

---

## Q2. Open-source C6x/C64x emulators and reverse-engineering tools (QEMU, Linux c6x, MAME, Unicorn, capstone, Ghidra, radare2/rizin, Binary Ninja)

### Takeaway
There is no mainline QEMU, Unicorn or MAME C6x target. The landscape changed in late 2026:
- **tic6x-emu** (Nov 2026) is a GPL-3 cycle-accurate C64x+/C674x/C66x interpreter with a raw-binary loader, PC hooks, MMIO callbacks and Python bindings.
- **geepot/ghidra-c6000** (Sep–Dec 2026) is an Apache-2.0 Ghidra 12 processor extension covering C64x with p-code semantics.

Together with capstone's TMS320C64x disassembler and binutils' tic6x opcodes, they make patch validation (option b) cheap. They also give option (a) a usable CPU core, though peripherals would still have to be written. Both new projects are only weeks or months old and have almost no users, so treat their correctness as unverified.

### Cited Findings
- **QEMU**: Luc Michel wrote an out-of-tree TMS320C6x target. In 2019 Philippe Mathieu-Daudé said the original repo was down and that he had saved a copy at `github.com/philmd/qemu/commit/44a32515d`, last rebased on QEMU 2.8. He later started rebasing it to 4.2. — [qemu-devel 2019-11 msg02816](https://lists.gnu.org/archive/html/qemu-devel/2019-11/msg02816.html)
- In December 2026 the GitHub API returns "No commit found for SHA: 44a32515d" for philmd/qemu, so that saved copy appears to be gone. Upstream QEMU `target/` has no c6x directory (alpha, arm, avr, hexagon, hppa, i386, loongarch, m68k, microblaze, mips, or1k, ppc, riscv, rx, s390x, sh4, sparc, tricore, xtensa). — [GitHub qemu/qemu target/](https://github.com/qemu/qemu/tree/master/target); verified with `gh api` on 2026-12-13.
- **Unicorn** targets: arm, i386, m68k, mips, ppc, riscv, s390x, sparc, tricore. There is no C6x. — [GitHub unicorn-engine/unicorn qemu/target](https://github.com/unicorn-engine/unicorn/tree/master/qemu/target)
- **MAME** CPU cores in the TMS family: tms1000, tms320c1x, tms320c2x, tms320c3x, tms320c5x, tms320c82, tms34010, tms57002, tms7000, tms9900. There is no C6x core. — [GitHub mamedev/mame src/devices/cpu](https://github.com/mamedev/mame/tree/master/src/devices/cpu)
- **Linux c6x**: Arnd Bergmann's "c6x: remove architecture" (commit a579fcfa) was merged in early 2021. It notes c6x was added in 2011 and maintained by Mark Salter. The maintainer no longer had working hardware. I found nothing indicating the port relied on a public emulator. — [linux-arm-kernel 2021-02 "c6x: remove architecture"](https://lists.infradead.org/pipermail/linux-arm-kernel/2021-February/636567.html); [lore.kernel.org Jacquiot reply](https://lore.kernel.org/soc/CAC_vE7y40xd7AZoYggBxjxG546mgD9xtuGRrJBcXyZjp0j52KA@mail.gmail.com/)
- **tic6x-emu** (jason-liu-4980): a "Standalone cycle-accurate emulator for TI C6000 DSPs (TMS320C66x, TMS320C674x, and TMS320C64x+)", GPL-3.0, written in C.
  - It models pipeline write latencies (5-cycle loads, multiplies), a "5-slot branch delay queue", cross-path stalls, SPLOOP, and AMR circular addressing.
  - It has an optional profile-guided C-JIT, and a "Python ELF32 and raw binary loader … PC hooks, write watchpoints, execution trace, MMIO bus callbacks, and CPU+RAM snapshots".
  - It ships a `c64x+` profile (`c64xp`, `c6455`) and a raw disassembler `c6xdis --isa c64x+`. It embeds binutils' tic6x opcode tables.
  - Repo created 2026-11-28 with a single commit, 0 stars and 0 forks; about 224 KB. — [GitHub jason-liu-4980/tic6x-emu](https://github.com/jason-liu-4980/tic6x-emu)
- **tic6x-tool** (same author, MIT): static analysis for C6000 *ELF* binaries. It covers fetch-packet/parallel-bit audit, delayed-branch call recovery, switch tables and SPLOOP schedules, and exports to IDA or Ghidra. "Upstream Ghidra does not ship an official C66x SLEIGH processor module." — [GitHub jason-liu-4980/tic6x-tool](https://github.com/jason-liu-4980/tic6x-tool)
- **geepot/ghidra-c6000**: a Ghidra 12.x processor extension for C64x/C64x+/C67x/C67x+/C674x, Apache-2.0. Created 2026-09-25, last pushed 2026-12-10, 11 stars.
  - It provides LE and BE languages, raw-image import with a "Set Entry Point Here" action, and "p-code … no unimplemented-instruction placeholders remain".
  - Limitation: "Default instruction lifting handles each instruction separately; packet parallelism and result latency require a supported, explicitly enabled exact packet schedule".
  - Limitation: "Ghidra's stock instruction-step emulator can fail on mixed-width delay windows".
  - The time-stamp counter is not modelled, and IDLE "does not suspend until an interrupt". — [GitHub geepot/ghidra-c6000](https://github.com/geepot/ghidra-c6000), [docs/limitations.md](https://github.com/geepot/ghidra-c6000/blob/main/docs/limitations.md)
- **capstone**: the `next` branch (v6.0.0-Alpha11, released 2026-09-21) still contains `arch/TMS320C64x`, alongside AArch64, ARM, Mips, SH, TriCore and others. — [GitHub capstone-engine/capstone arch/ (next)](https://github.com/capstone-engine/capstone/tree/next/arch); [Fuchsia mirror of arch/TMS320C64x](https://fuchsia.googlesource.com/third_party/capstone/+/2fc852dcbd96a3e80b2d2b660980b263759c9f16/arch/TMS320C64x/). The project already uses `CS_ARCH_TMS320C64X` on the word-swapped image [repo: docs/ARCHITECTURE.md].
- **GNU binutils** has tic6x opcode tables (C62x/C64x/C64x+/C67x/C674x), a disassembler (`opcodes/tic6x-dis.c`) and an assembler (`gas/config/tc-tic6x.c`). — [binutils tic6x-opcode-table.h](https://gnu.googlesource.com/binutils-gdb/+/gdb-8.0.1-release/include/opcode/tic6x-opcode-table.h); [tic6x-dis.c](https://gnu.googlesource.com/binutils-gdb/+/46b6ba96d0b071e1616710c4d3463ea6d8a60ea7/opcodes/tic6x-dis.c)
- **radare2** has a `libr/arch/p/tms320` plugin that bundles GNU tic6x headers. **rizin** has `librz/arch/isa/tms320` and bundles capstone 4/5/6. — GitHub code search on [radareorg/radare2](https://github.com/radareorg/radare2/tree/master/libr/arch/p/tms320) and [rizinorg/rizin](https://github.com/rizinorg/rizin/tree/dev/librz/arch/isa/tms320)
- **Binary Ninja**: Vector35's binaryninja-api has commits "Apply symbols and types to TMS320C6x ELFs" (2026-05-27) and "…add tms320c6x and ticoff" (2026-08-15). There is also a community plugin, Alkalem/binja-tms320c6x, described as for "TMS320C67X" and updated 2026-10-19. — [Vector35/binaryninja-api](https://github.com/Vector35/binaryninja-api); [Alkalem/binja-tms320c6x](https://github.com/Alkalem/binja-tms320c6x)
- **fotisl/tms320c64x-fwtools** (BSD-3, 2017) contains reverse-engineering tools for C64x firmware (Utimaco HSM), presented at Recon Brussels 2017. — [GitHub fotisl/tms320c64x-fwtools](https://github.com/fotisl/tms320c64x-fwtools)
- ISA compatibility: TI says C64x+ is upward code-compatible with earlier C6000 devices. The DM642 datasheet says the device is "Fully Software-Compatible With C64x". — [TI SPRU732 (C64x/C64x+ CPU & ISA guide)](https://ti.com/lit/pdf/spru732); [TI DM642 datasheet SPRS200N](https://www.ti.com/lit/gpn/tms320dm642)
- No public C64x/C6000 Ghidra module existed in GitHub code search until geepot/ghidra-c6000. GitHub search for "c64x"/"C6000" `.slaspec` files on 2026-12-13 returned only geepot/ghidra-c6000 and a vendored copy in coleleavitt/unlace. — [GitHub code search](https://github.com/search?q=C6000+extension%3Aslaspec&type=code)

### Inferences
- **The best CPU core for (a) or (b) is tic6x-emu in `C6X_ISA_C64XP` mode.**
  - C64x code should run on a C64x+ model, but the C64x+ interrupt/exception model and control registers (TSR/ITSR, exception registers) differ. DM642 DSP/BIOS interrupt dispatch may touch C64x-only behaviour, so expect small fixes.
  - Its raw-binary loader, MMIO callbacks and PC hooks are exactly what is needed: map all 69 boot-table sections, trap peripheral accesses, and stub DSP/BIOS calls.
  - Because it is one week old with a single commit, validate it first against known C64x code. Possible checks: binutils-assembled tests, and comparing decode coverage with capstone over the whole image using `c6xdis --stats`.
- **The best static tool for (b) is Ghidra 12.2 with geepot/ghidra-c6000.**
  - Use the LE language on the word-swapped image. The file is big-endian words of little-endian memory [repo: docs/ARCHITECTURE.md], so swapping each 32-bit word gives the LE memory image.
  - Load each boot-table section at its address; a small Ghidra script does this, and the TMS320C54x extension by gabtremblay has a similar "boot-table import" script.
  - Use decompilation and cross-references to check every consumer of the patched constants.
  - Do not rely on Ghidra's step emulator across parallel packets or delay windows.
- radare2/rizin and Binary Ninja are useful as secondary disassemblers. I found no evidence that any of them can *emulate* C6x (ESIL or LLIL lifting quality is unknown).
- Writing a minimal C64x interpreter from scratch (decoder from the binutils tables, about 250 integer opcodes, delay slots, predication, register-file latency) would take about 3–6 person-weeks to reach "runs compiled C correctly". With tic6x-emu available (GPL-3), starting from scratch only makes sense if its licence is unacceptable. Your bench tooling is internal, so GPL-3 is probably fine.

### Gaps
- I did not build or run tic6x-emu or ghidra-c6000. Their accuracy on real C64x (non-plus) DSP/BIOS code is unverified.
- I could not locate the current Luc Michel QEMU c6x code (the original repo is down and the philmd commit is not found). Its CPU coverage (C62x/C64x?) and peripherals are unknown.
- I found no information on whether radare2 ESIL supports TMS320 emulation.

---

## Q3. How the DM642 talks to a host CPU (HPI/PCI), what TI DSP/BIOS Link looked like, and what that implies about BMW's dspipc

### Takeaway
The DM642's host interfaces are a 16/32-bit HPI and a 32-bit PCI (33/66 MHz). They share pins with the EMAC and GPIO, and one of them is chosen by strap pins at reset. Host boot works like this: the host writes the whole program into DSP memory through HPI or PCI, then sets DSPINT in HPIC, and the CPU leaves the stall and starts at address 0. TI's own IPC stack, DSP/BIOS Link, is built from shared memory plus interrupts. It offers PROC (load/start), MSGQ (messages), CHNL (streamed buffers issued and reclaimed), NOTIFY and POOL. BMW's dspipc API (create/alloc shared memory, command channels with message callbacks, stream channels with a "buffer returned" callback, drain, and a reboot devctl) maps closely onto this pattern.

### Cited Findings
- DM642: C64x core at 500/600/720 MHz (4000/4800/5760 MIPS) and "Eight 32-Bit Instructions/Cycle". Memory: L1P 16 KB direct-mapped, L1D 16 KB 2-way, L2 256 KB unified RAM/cache. Peripherals include EDMA with 64 channels, 3 configurable video ports (VP0–VP2, each with a 5120-byte buffer split between channels A and B), McASP0, two McBSPs, three timers, "a user-configurable 16-bit or 32-bit host-port interface (HPI16/HPI32); a peripheral component interconnect (PCI)", EMAC and EMIFA (64-bit). PCI runs at 33 MHz on the 500-MHz part and 66 MHz on the 600/720-MHz parts. The device is selectable as little- or big-endian. — [TI DM642 datasheet SPRS200N](https://www.ti.com/lit/gpn/tms320dm642)
- Boot mode straps AEA[22:21]: "00 - No boot", "01 - HPI/PCI boot (based on PCI_EN pin)", "11 - EMIFA boot". HPI, GP0[15:9], PCI (and its EEPROM), EMAC and MDIO "share the same pins … and are mutually exclusive", selected by PCI_EN/MAC_EN/HD5 latched at reset. — [TI DM642 datasheet SPRS200N](https://www.ti.com/lit/gpn/tms320dm642)
- Host boot: "the HPI peripheral is used for host boot if PCI_EN = 0, and the PCI peripheral is used if PCI_EN = 1. Once the host is finished with all necessary initialization, it must set the DSPINT bit in the HPIC register to complete the boot process … The CPU then begins execution from address 0 … All memory may be written to and read by the host." The PCI block has HSR (host status, 0x01C1FFF0), HDCR (host-to-DSP control, 0x01C1FFF4) and DSPP (DSP page, 0x01C1FFF8) registers, plus DMA registers (CDSPA/CPCIA/CCNT) and PCI_TRCTL. — [TI DM642 datasheet SPRS200N](https://www.ti.com/lit/gpn/tms320dm642)
- HPI reference: SPRU578C "TMS320C6000 DSP Host Port Interface (HPI) Reference Guide" (Jan 2006). — [TI SPRU578](https://ti.com/lit/pdf/spru578)
- Open-source DM642 PCI Linux driver (SourceForge `dm642-pci`, built on kernel 2.6.15):
  - host-side driver plus a "DSP/BIOS PCI IOM mini-driver" on the DSP;
  - the host loads COFF apps from user space (`dspload`);
  - "Linux applications communicate with DSP tasks through device files" and "data transfer use DMA", with mmap for throughput;
  - DSP tasks can print debug messages to the host. — [dm642-pci.sourceforge.net](https://dm642-pci.sourceforge.net/)
- DSP/BIOS Link: "foundation software for communication across the GPP-DSP boundary". It has modules PROC (setup/attach/load/start, plus PROC_read/PROC_write of DSP memory), MSGQ, CHNL (streaming), NOTIFY and POOL. It uses shared memory plus interrupts, large buffers are passed by pointer, and it includes a COFF loader. SysLink later replaced it and dropped CHNL. — [TI wiki mirror: DSPLink Overview](https://rashkash103.github.io/ti-wiki/processors.wiki.ti.com/index.php/DSPLink_Overview.html); [Category DSPLink](https://rashkash103.github.io/ti-wiki/processors.wiki.ti.com/index.php/Category_DSPLink.html); [Wikipedia: DSP/BIOS Link](https://en.wikipedia.org/wiki/DSP/BIOS_Link); [TI SPRT268](https://www.ti.com/lit/pdf/sprt268); [SysLink Migration Guide](https://software-dl.ti.com/dsps/dsps_public_sw/SysLink/02_00_00_68_beta1/exports/SysLink_MigrationGuide.pdf)
- DSPLink 1.65 release notes list PCI configurations for a Linux PC host with DM648 and DM6437 targets. The search snippets did not confirm DM642. — [DSPLink 1.65.00.03 release notes](https://software-dl-1.ti.com/dsps/dsps_public_sw/sdo_sb/targetcontent/DSPLink/1_65_00_03/ReleaseNotes.pdf)
- Our side of dspipc [repo: src/cicaalive/cicaalive.c, src/dspload/dspload.c]:
  - The API is `dspipc_create("/dev/dspipc/dm642.0/")`, `dspipc_alloc(0x840c)` (returns a pointer and an id), `dspipc_opencommandchannel_prio(0x15 debug, 0x14 command, cb)` and `dspipc_openstreamchannel_prio(0x20, msg_cb, buf_cb)`, plus `dspipc_sendmessage`, `dspipc_senddata(desc{n, flags, {size, off, mem_id}[8]})`, `dspipc_drain` and `dspipc_closechannel`.
  - Commands are 128-byte blocks: `ff ff ad` header, 16-bit id at offset 6, `2` at 8, length at 10, payload at 12, and a word checksum after the payload. Examples are SetDbgLvl 0x82 and Stop 0xe2.
  - DSP messages are in the 0xe7 family, with type at 0x0c and code at 0x10: type 1 is a time update with the on-screen PTS at offset 20 in 45 kHz ticks, 3 is AVP_EVENT_ERROR, 4 is STARTED and 5 is STOPPED.
  - Stream packets are 0x8400 bytes: 'MPEG' magic, data length at +4, data from +8, max entries at 0x800c, entry count at 0x8010, a sequence number ("mra") at 0x8014, and 8-byte entries from 0x8024. An entry is either data `{offset, length}` or a property `{value, 0x80000000 | type<<24 | sub}`.
  - One packet is in flight at a time, and cicaalive waits up to 10 s for the buffer-return callback.
  - The DSP reboots with devctl 0x8004050c on `/dev/dspipc/dm642.0/ctrl`, and dev-dspipc reloads the firmware from its stored filename.

### Inferences
- dev-dspipc almost certainly performs host boot. It writes the 69 boot-table sections into DSP memory over the host bus, then sets DSPINT; the "reboot" devctl re-runs that. The entry 0x819de0a0 and the code addresses 0x819…/0x81f… sit in the EMIFA CE0 external-SDRAM range (0x8000_0000+), so the image lives mostly in SDRAM. That is consistent with "All memory may be written … by the host".
- Whether the CIC uses PCI or HPI is not public. The SH4 SoCs used in head units of that era (e.g. SH7785) have PCI controllers, and the 33/66 MHz PCI with DMA suits 0x8400-byte packets. That is a guess. Either way, the mock does not need to care, because it can replace libdspipc entirely.
- dspipc's design looks like DSPLink-style CHNL plus MSGQ. `senddata` plus the buffer-return callback is "issue/reclaim" on a stream channel, and command channels are message queues with callbacks. That suggests mocking at the libdspipc API boundary. It is cleaner and more stable than emulating the dev-dspipc resource manager or the PCI doorbell protocol.
- To build a full emulator for (a) you would *also* have to reverse-engineer dev-dspipc's shared-memory layout on the DSP side: mailbox addresses, interrupt numbers, and how the host maps 0x840c-byte buffers into DSP address space. That is a large, unknown extra cost.

### Gaps
- No public source documents BMW's dspipc, the CIC's SH4–DM642 bus (PCI vs HPI), or dev-dspipc internals. A web search for "BMW CIC SH4 DM642 dspipc" returned nothing relevant.
- I could not confirm DM642 support in any DSPLink release.

---

## Q4. A behavioural mock of the DSP: which behaviours matter for testing cicaalive, and how to reproduce them

### Takeaway
Replace libdspipc with a desktop shim that keeps the exact API and wire formats cicaalive uses. Run a "fake DSP" thread behind it that:
1. validates commands and packets;
2. reassembles the AVC1 and M4AC elementary streams through a modelled 1 MiB ring;
3. decodes them with libavcodec (H.264, AAC) and displays them on a virtual 25 fps (50 fields/s) PAL clock;
4. reproduces the DVD firmware's avSync state machine: wait for audio, "Audio Pipe ES buffer is Full" → AVPipeReady → StartRefClk, show/skip by PTS, the skip-counter bug, and "no pts" immediate show;
5. emits 0xe7 type 1/3/4/5 messages and the debug text messages on 0x15.

Every behaviour below is already characterised in the repo docs, so the mock can be checked against car logs.

### Cited Findings (behaviours documented from car testing)
- The clock starts only on "Audio Pipe ES buffer is Full" → "AVPipeReady" → "StartRefClk". Without audio the DSP stays in `waitForAudioData`, so cicaalive injects silent AAC and keeps a ~0.35 s cushion against USB bursts. — [repo: docs/ARCHITECTURE.md; src/cicaalive/cicaalive.c comments v48f/v52]
- Debug messages arrive on command channel 0x15. Debug level 10 (SetDbgLvl 0x82) gives about 11 msgs/s and costs DSP cycles. Since 1.0.1 cicaalive drops to level 1 one second after clock start, which is untested in the car. Whether type 1 messages still arrive at level 1 is unverified. — [repo: docs/ARCHITECTURE.md; src/cicaalive/cicaalive.c]
- Late frames: "avSync: skip frame at output, id=%d (%d frames to skip)" (around 0x81f205cc). After one late frame the firmware drops N following frames (39 was seen). Patch 3 at 0x81f1bd34 NOPs the counter store. Frames with PTS == -1 go through "Show Vid no pts" and are shown immediately (`avSyncShowFrame` around 0x81f19ad0). — [repo: docs/ARCHITECTURE.md; docs/FINDINGS.md §3; src/dspload/dspload.c]
- 1 MiB ES ring: a NAL that straddles the wrap is decoded badly, giving AVP_EVENT_ERROR every 1–2 min with static content. The fix pads with filler NAL type 12 when a frame ends within 60 KB of the wrap, running 4 KB past it; "Padding exactly to the limit was NOT enough". — [repo: docs/FINDINGS.md §3; src/cicaalive/cicaalive.c `video_data`]
- Clock drift: the DSP displays on its own clock while the phone delivers faster, adding about +1 ms/s of delay. The workarounds are vlead 50 ms, a fresh start at 2.5 s, and a watchdog on the 0xe7 type 1 on-screen PTS (>350 ms for 2 s → resync, at most every 30 s). — [repo: docs/FINDINGS.md §3; src/cicaalive/cicaalive.c]
- Every AVP_EVENT_ERROR ends the session and cicaalive opens a new DSP session. Stream 0x20 may still be held by the previous session, so it retries up to 20 times. — [repo: src/cicaalive/cicaalive.c]
- DSP limits: width ≤ 720 (patched to 800), `pic_width_in_mbs` < 46 (patched to 51), total MBs ≤ 1620, and a frame-pool stride of 720. The PAL output is 720 px wide, so anything right of 720 is invisible. DSP load is 60–100% with AA running. — [repo: docs/ARCHITECTURE.md]
- Formats the DSP accepts: audio `M4AC` works, while PCM (`PCMA`/`DVDA`) was rejected in the car. Video `AVC1` header properties are 0x79/3, 0x79/0x20=0x80000002, 0x21='AVC1', 0x24=0x1f and 30/0=2, followed by a 92-byte blob (width/height at 0x1c/0x1e) and avcC. — [repo: docs/ARCHITECTURE.md; src/cicaalive/cicaalive.c `send_header`, live.inc]

### Inferences (mock design)
- **Seam:** build cicaalive for the desktop against a `libdspipc_mock` that implements exactly the eleven prototypes declared at the top of cicaalive.c. Callbacks must fire from a separate thread, as on QNX, with signatures `cb(ch, size, data, user)` and `buf_cb(ch, x, user)`. Also stub `devctl`/`pathmgr_symlink` for dspload. This tests the real cicaalive code unchanged.
- **Mock layers and what each checks:**
  1. **Protocol validator.** Check the 128-byte command header, the checksum, and known ids (0x82, 0xe2, …). Check the packet magic, `dlen`, entry count ≤ ENT_MAX, that data entries stay within `[8, 8+dlen)`, that the mra is monotonic, and that only one packet is in flight. Fail loudly on anything else; this alone catches most regressions.
  2. **ES demux.** Interpret property entries (type 121/sub 3,4 selects video or audio; 0x20/0x21 sets codec and fourcc; 0x0f is the audio PTS in µs; the video PTS uses the MPEG-2 PES-style `put_ts` in live.inc) and route data bytes per stream. Reject unsupported fourccs the way the firmware does: accept AVC1/M4AC and reject PCMA/DVDA.
  3. **1 MiB ring model.** Count stored video bytes exactly as `g_vpos` does (avcC plus NAL bytes, reset at the first packet of a session). If a NAL spans a multiple of 0x100000, raise AVP_EVENT_ERROR (0xe7 type 3) with some probability or after N occurrences, or deliberately corrupt that NAL before decoding. This turns the padding logic into a testable invariant.
  4. **Decoder.** Use libavcodec h264 with `err_detect=explode` and aac. Enforce the DSP limits as configurable rules: width ≤ 720 or 800 when "patched", `pic_width_in_mbs` < 46 or 51, total MBs ≤ 1620, and optionally width > 720 crops the output to 720 to mimic the stride/PAL limit. Violations produce the DSP's error event.
  5. **avSync model.**
     - States: `waitForAudioData` → audio ES fill threshold → emit debug text "Audio Pipe ES buffer is Full", "AVPipeReady", "StartRefClk" → clock running.
     - Use a virtual reference clock with a configurable rate error, so cicaalive's watchdog can be tested.
     - On each PAL field/frame tick, show the newest frame whose PTS ≤ clock. A frame with PTS == -1 is shown immediately. A frame later than the threshold is skipped and computes `skip = frames behind`. In "unpatched" mode, drop the next `skip` frames, which reproduces the freeze; in "patched" mode, show them.
     - Emit 0xe7 type 1 with the on-screen PTS (45 kHz) at offset 20, at the rate seen in car logs.
     - Emit 0xe7 type 4 on start and type 5 after Stop (0xe2).
  6. **Back-pressure and load.** Delay the buffer-return callback according to a decode-cost model, for example proportional to MB count × bitrate, so that "DSP load 100%" scenarios and the 10 s buffer-return timeout can be reproduced. Add fault injection: dropped callbacks, delayed messages, stream channel busy on reopen.
  7. **Output.** Write decoded frames as a 720×576 PAL canvas with the geometry crop, as PNG or Y4M, or show them in an SDL window. Write audio as WAV. Record a per-frame trace (arrival, PTS, shown/skipped, delay) to compare against `cicaalive.log` from the car.
- **Calibration:** the exact 0x15 debug message format and the 0xe7 layout beyond offsets 6/0x0c/0x10/20 should be copied byte-for-byte from car captures. cicaalive already queues the raw messages (`mq`), so add a hexdump-to-file option in the car build and replay those bytes in the mock. A "replay mode" that plays back recorded DSP message timelines against a fresh cicaalive is a cheap second mock.
- **Scope note:** the mock cannot tell you *why* the real DSP misbehaves, for example the exact skip-count formula or the fill threshold for "ES buffer is Full". Those come from Q2-style static analysis of `avSync*` in Ghidra. The two efforts complement each other: read the decompiled avSync functions, then encode the formulas in the mock.

### Gaps
- The exact audio ES "Full" threshold, the skip-count formula, the late threshold and the display tick source (VPORT field interrupt vs timer) are not documented. They need decompiling `avSyncStartClock`, `avSyncShowFrame`, `avSyncFieldInterrupt` and `avSyncUpdateClocks`.
- The 0x15 debug text message structure was not available to me; it is in car logs or not captured.
- Whether the DVD decoder supports Main/High profile features (CABAC, B-frames, interlace) is unknown. AA streams are typically Baseline or Constrained Baseline, but I did not verify that from this repo.

---

## Q5. Measuring decode compatibility of the H.264 stream (Baseline, 800x480, 1620-MB limit) with ffmpeg/JM

### Takeaway
800×480 is 50×30 = 1500 MBs, which fits the DSP's 1620-MB limit (= H.264 Level 3 MaxFS). At 30 fps, though, it needs 45,000 MB/s, about 11% above Level 3's 40,500 MB/s. The DVD decoder was dimensioned for 720×576@25 = exactly 40,500 MB/s. That fits the observed 60–100% DSP load. Compatibility checks should parse every SPS/PPS/slice header the phone sends and compare them to the DSP limits, rather than only checking that "ffmpeg decodes it".

### Cited Findings
- H.264 levels: Level 3 has MaxMBPS 40,500 and MaxFS 1,620 (e.g. 720×576@25, 720×480@30). Level 3.1 has 108,000 and 3,600 (1280×720@30). Level 2.2 has 20,250 and 1,620. — [Wikipedia: Advanced Video Coding, Levels](https://en.wikipedia.org/wiki/Advanced_Video_Coding)
- Baseline profile (profile_idc 66) has no B slices, no CABAC and no interlace, but allows FMO, ASO and redundant slices. Constrained Baseline (66 plus constraint_set1) excludes FMO, ASO and redundant slices. — [Wikipedia: Advanced Video Coding, Profiles](https://en.wikipedia.org/wiki/Advanced_Video_Coding)
- DSP checks in dvd_dm642.bin: total MBs ≤ 1620 (`mvk 0x654` at 0x81952814) and `pic_width_in_mbs` < 46 (patched to 51). The project advertises 800×480 at 30 fps with AA drawing in a 640×320 area. — [repo: docs/ARCHITECTURE.md]

### Inferences
- A stream checker on the bench (or offline over `/cicaa_live` dumps) should do the following:
  - Use `ffmpeg -bsf:v trace_headers` or `h264_metadata` to log `profile_idc`, `constraint_set*`, `level_idc`, `pic_width_in_mbs_minus1`, `pic_height_in_map_units_minus1`, `frame_mbs_only_flag`, cropping, `num_ref_frames`, VUI `max_dec_frame_buffering`, `entropy_coding_mode_flag` (PPS), `num_slice_groups`, and slice types.
  - Assert them against the DSP rules (W ≤ 800 and 51 MBs, W×H ≤ 1620 MBs, Baseline-only features, ref frames within the 9-frame pool noted in ARCHITECTURE.md).
  - Decode with `ffmpeg -err_detect explode -xerror -f null` to catch bitstream errors.
  - Cross-check with the ITU-T/JVET JM reference decoder (`ldecod`) for strict conformance on suspicious captures. ffmpeg is lenient; JM is the reference.
- Compare the phone's `level_idc` with what the DSP accepts. If the phone signals 3.1 for 800×480@30, check whether the firmware gates on level_idc. Search the SPS parser near 0x819527ec for comparisons with 30/31.
- Put the 1 MiB-wrap and filler-NAL logic under the same checker, so frames ending within 60 KB of a wrap always get padding of `rem + 4096`.

### Gaps
- I did not inspect real AA SPS captures from this project, so the actual profile and level the phones send is unknown to me.
- Whether the DM642 firmware checks `level_idc`, `num_ref_frames` or VUI fields is unverified.

---

## Q6. Ranking of options (a) full emulation, (b) partial emulation and static analysis, (c) behavioural mock, with effort estimates and concrete tools

### Takeaway
Build **(c)** first, because it tests our host code, and use **(b)** to validate the patches and to extract the avSync formulas that make (c) faithful. Treat **(a)** as optional research. A CPU core now exists (tic6x-emu), but no tool models the DM642's PCI/HPI host link, video port or McASP. The dspipc DSP-side protocol is undocumented, and H.264 decoding on an interpreter would run far slower than real time.

### Cited Findings
- TI's DM642 simulators lack the HPI, PCI and video port models (Q1). — [TI SPRU600I](https://www.ti.com/lit/ug/spru600i/spru600i.pdf)
- tic6x-emu offers a raw-binary loader, MMIO callbacks, PC hooks, snapshots and an optional C-JIT for C64x+. — [GitHub jason-liu-4980/tic6x-emu](https://github.com/jason-liu-4980/tic6x-emu)
- ghidra-c6000 offers C64x decode and p-code for Ghidra 12.1.4/12.2. Packet parallelism and latency in emulation are limited unless exact schedules are enabled. — [GitHub geepot/ghidra-c6000](https://github.com/geepot/ghidra-c6000)
- capstone v6 next keeps TMS320C64x, and binutils has tic6x tables. — [capstone arch/](https://github.com/capstone-engine/capstone/tree/next/arch); [binutils tic6x](https://gnu.googlesource.com/binutils-gdb/+/gdb-8.0.1-release/include/opcode/tic6x-opcode-table.h)

### Inferences (the effort figures are my estimates, not sourced)

**(c) Behavioural mock: rank 1.**
- Tools: C plus libavcodec/libavutil (FFmpeg 7.x), SDL2 or PNG/Y4M output, a pthreads shim that implements the libdspipc API, and pytest/CTest scenarios.
- Effort:
  - 1 week for the protocol validator, ES demux and decode to images;
  - +1 week for the avSync/ring/skip state machine and the 0xe7/0x15 message emission;
  - +1–2 weeks to calibrate against car log captures and add fault injection.
  - About **2–4 person-weeks** in total.
- Value: CI-runnable regression tests for cicaalive's session logic (clock start, watchdog/resync, ring padding, error → new session, IDR requests) without a car.

**(b) Static analysis plus function-level emulation: rank 2.**
- Step 1, about **2–3 days**:
  - Ghidra 12.2 with geepot/ghidra-c6000 on the word-swapped, section-placed image.
  - Cross-check with capstone and `tic6x-elf-objdump -D -b binary -m tic6x` (or tic6x-emu's `c6xdis --isa c64x+`).
  - Enumerate every `mvk`/`mvkl` of 0x2d0, 0x2e/0x2d, 0x654, 0x240 (576) and so on, plus their consumers, to prove the patched constants only feed the intended compares. Check for other 720-dependent sizes such as the known stride at 0x81f148ac.
  - Confirm that patch 3's NOP keeps the execute-packet structure and that nothing else writes the skip counter.
- Step 2, about **1–2 weeks**:
  - A tic6x-emu Python harness that maps the 69 sections and calls `vddSetupDecoder` and the SPS parser directly, with crafted SPS/parameter structs (720/800/816 widths, 1500/1620/1621 MBs).
  - Stub callees and DSP/BIOS via PC hooks, and trap MMIO.
  - Compare unpatched and patched return codes. Run the avSync functions with synthetic PTS and clock values to extract the skip formula and thresholds for the mock.
- Risk: tic6x-emu targets C64x+, so validate it on a few known C64x idioms first.

**(a) Full-system emulation of dvd_dm642.bin: rank 3.**
- Requirements:
  - a C64x core (tic6x-emu, about 1–2 weeks to adapt to C64x and the boot-table loader);
  - DM642 peripheral models: EDMA (64 channels plus QDMA, PaRAM, chaining; codecs rely heavily on it), timers, interrupt selector, cache control registers (as no-ops), McASP (audio clock), video port display with field interrupts (drives avSync), and the PCI/HPI host side;
  - DSP/BIOS bring-up;
  - reverse engineering dev-dspipc's shared-memory/doorbell protocol so that a host-side shim can feed packets.
- Effort: about **3–6+ person-months**. Speed would be far below real time for H.264 at 800×480@30. The DSP needs up to 4.8 G instr/s at 600 MHz (the datasheet's peak MIPS), which an interpreter cannot match, so time must be virtualised. That makes the A/V-clock behaviour harder, not easier, to study.
- Payoff: bit-exact reproduction of DSP bugs (wrap corruption, skip counter) and the ability to test new patches (e.g. stride/1280) before going to the car.
- Alternative "(a-lite)": the CCS 3.3/5.5 DM642 functional simulator in a legacy VM, with GEL-scripted section loading. It is useful only for stepping isolated routines with TI's own pipeline model; it gives no I/O path. About 1–2 weeks of setup, and license or availability is uncertain.

### Gaps
- No public benchmark data exists for tic6x-emu speed or correctness. All effort and speed figures above are engineering estimates.
- The firmware's DSP/BIOS version and how much it relies on EDMA/VPORT interrupts is unknown until the boot path is decompiled.
