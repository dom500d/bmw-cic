// Headless Ghidra post-script: dump functions for reverse engineering.
// Args: OUT_FILE ADDR [ADDR...]
// For each address: the function containing it (created at the address if none),
// its callers, its callees, and its decompiled C. Run it on an analysed project:
//   analyzeHeadless out/dsp/X/ghidra dm642 -process dm642.elf -noanalysis \
//       -scriptPath tools/dsp/ghidra -postScript FnDump.java OUT 0x8197ca2c ...
// @category BMW-CIC
import java.io.*;
import java.util.*;

import ghidra.app.decompiler.*;
import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.Address;
import ghidra.program.model.listing.*;
import ghidra.program.model.symbol.*;

public class FnDump extends GhidraScript {
    @Override
    public void run() throws Exception {
        String[] args = getScriptArgs();
        PrintWriter out = new PrintWriter(new FileWriter(args[0]));
        DecompInterface dec = new DecompInterface();
        dec.openProgram(currentProgram);
        Set<Address> done = new HashSet<>();
        for (int i = 1; i < args.length; i++) {
            Address a = toAddr(Long.decode(args[i]));
            if (getInstructionAt(a) == null) disassemble(a);
            Function fn = getFunctionContaining(a);
            if (fn == null) fn = createFunction(a, null);
            if (fn == null) {
                out.printf("== %s: no function%n%n", a);
                continue;
            }
            out.printf("== %s in %s @ %s (%d bytes)%n", a, fn.getName(), fn.getEntryPoint(),
                    fn.getBody().getNumAddresses());
            if (!done.add(fn.getEntryPoint())) {
                out.println("   (dumped above)\n");
                continue;
            }
            out.print("   callers:");
            for (Reference r : getReferencesTo(fn.getEntryPoint())) {
                Function c = getFunctionContaining(r.getFromAddress());
                out.printf(" %s(%s)", r.getFromAddress(), c == null ? "?" : c.getName());
            }
            out.println();
            out.print("   callees:");
            for (Function c : fn.getCalledFunctions(monitor)) out.printf(" %s", c.getName());
            out.println();
            DecompileResults r = dec.decompileFunction(fn, 180, monitor);
            if (r != null && r.decompileCompleted())
                out.println(r.getDecompiledFunction().getC());
            else
                out.println("   decompile failed: " + (r == null ? "?" : r.getErrorMessage()));
        }
        out.close();
        dec.dispose();
        println("FnDump written to " + args[0]);
    }
}
