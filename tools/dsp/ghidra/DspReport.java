// Headless Ghidra post-script for tools/dsp/analyze.sh.
// Args: TARGETS_FILE REPORT_FILE [XREFS_FILE]
// XREFS_FILE lines: "0xFROM 0xTO" (from dm642img.py xrefs): the code builds data
//   addresses with mvk/mvkh pairs, which Ghidra does not turn into references by
//   itself; each one is added as a DATA reference first.
// TARGETS_FILE lines: "code|data 0xADDR label" (from dm642img.py targets).
//   code: disassemble there, print the instructions around it and decompile the
//         function that contains it (once per function).
//   data: label it, print every reference Ghidra found to it and the functions
//         those references are in.
// @category BMW-CIC
import java.io.*;
import java.nio.file.*;
import java.util.*;

import ghidra.app.decompiler.*;
import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.Address;
import ghidra.program.model.listing.*;
import ghidra.program.model.symbol.*;

public class DspReport extends GhidraScript {
    private PrintWriter out;
    private DecompInterface dec;
    private final Set<Address> decompiled = new HashSet<>();

    @Override
    public void run() throws Exception {
        String[] args = getScriptArgs();
        if (args.length < 2) {
            printerr("usage: DspReport.java TARGETS REPORT [XREFS]");
            return;
        }
        List<String> lines = Files.readAllLines(Paths.get(args[0]));
        out = new PrintWriter(new FileWriter(args[1]));
        dec = new DecompInterface();
        dec.openProgram(currentProgram);
        out.printf("# DSP report: %s, language %s%n%n", currentProgram.getName(),
                currentProgram.getLanguageID());

        if (args.length > 2) {
            ReferenceManager rm = currentProgram.getReferenceManager();
            int n = 0;
            for (String l : Files.readAllLines(Paths.get(args[2]))) {
                String[] f = l.trim().split("\\s+");
                if (f.length != 2) continue;
                rm.addMemoryReference(toAddr(Long.decode(f[0])), toAddr(Long.decode(f[1])),
                        RefType.DATA, SourceType.ANALYSIS, -1);
                n++;
            }
            out.printf("added %d mvk/mvkh address references%n%n", n);
        }

        // pass 1: make sure every code target is disassembled and has a function
        for (String l : lines) {
            String[] f = l.trim().split("\\s+", 3);
            if (f.length < 2 || !f[0].equals("code")) continue;
            Address a = toAddr(Long.decode(f[1]));
            if (getInstructionAt(a) == null) disassemble(a);
        }
        analyzeChanges(currentProgram);

        for (String l : lines) {
            String[] f = l.trim().split("\\s+", 3);
            if (f.length < 2) continue;
            Address a = toAddr(Long.decode(f[1]));
            String label = f.length > 2 ? f[2] : "";
            if (f[0].equals("data")) data(a, label);
            else code(a, label);
        }
        out.close();
        dec.dispose();
        println("report written to " + args[1]);
    }

    private void data(Address a, String label) throws Exception {
        if (!label.isEmpty())
            createLabel(a, label.replaceAll("[^A-Za-z0-9_]", "_"), false, SourceType.ANALYSIS);
        out.printf("== data %s %s%n", a, label);
        int n = 0;
        for (Reference r : getReferencesTo(a)) {
            ghidra.program.model.mem.MemoryBlock b = getMemoryBlock(r.getFromAddress());
            if (b == null || !b.isLoaded()) continue;              // ELF header noise
            Function fn = getFunctionContaining(r.getFromAddress());
            out.printf("   ref from %s (%s) in %s%n", r.getFromAddress(), r.getReferenceType(),
                    fn == null ? "?" : fn.getName() + " @ " + fn.getEntryPoint());
            n++;
        }
        if (n == 0) out.println("   no references found by Ghidra (see the mvk/mvkh refs in h264.txt)");
        out.println();
    }

    private void code(Address a, String label) throws Exception {
        out.printf("== code %s %s%n", a, label);
        Instruction ins = getInstructionAt(a);
        if (ins == null) {
            out.println("   not disassembled\n");
            return;
        }
        Instruction start = ins;
        for (int i = 0; i < 12 && start.getPrevious() != null; i++) start = start.getPrevious();
        Instruction cur = start;
        for (int i = 0; i < 28 && cur != null; i++, cur = cur.getNext())
            out.printf("   %s %s %s%n", cur.getAddress().equals(a) ? ">>" : "  ",
                    cur.getAddress(), cur);
        Function fn = getFunctionContaining(a);
        if (fn == null) {
            Address entry = findStart(a);
            if (entry != null) fn = createFunction(entry, null);
        }
        if (fn == null) {
            out.println("   (no function)\n");
            return;
        }
        out.printf("   in function %s @ %s (%d bytes)%n", fn.getName(), fn.getEntryPoint(),
                fn.getBody().getNumAddresses());
        if (decompiled.add(fn.getEntryPoint())) {
            DecompileResults r = dec.decompileFunction(fn, 120, monitor);
            if (r != null && r.decompileCompleted())
                out.println(r.getDecompiledFunction().getC());
            else
                out.println("   decompile failed: " + (r == null ? "?" : r.getErrorMessage()));
        } else {
            out.println("   (decompiled above)");
        }
        out.println();
    }

    // Walk back to the first instruction after a "B B3" return sequence or a gap.
    private Address findStart(Address a) {
        Instruction cur = getInstructionAt(a);
        Address best = a;
        for (int i = 0; i < 4096 && cur != null; i++) {
            Instruction prev = cur.getPrevious();
            if (prev == null || !prev.getMaxAddress().next().equals(cur.getAddress())) break;
            String m = prev.toString();
            if (m.startsWith("B ") && m.contains("B3")) break;
            best = prev.getAddress();
            cur = prev;
        }
        return best;
    }
}
