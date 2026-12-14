import ghidra.app.script.GhidraScript;
import ghidra.program.model.listing.*;
import java.io.*;
public class Dis2 extends GhidraScript {
  public void run() throws Exception {
    String[] a = getScriptArgs();
    PrintWriter out = new PrintWriter(new FileWriter(a[0]));
    int before = Integer.parseInt(a[1]), after = Integer.parseInt(a[2]);
    for (int k = 3; k < a.length; k++) {
      ghidra.program.model.address.Address ad = toAddr(Long.decode(a[k]));
      if (getInstructionAt(ad) == null) disassemble(ad);
      Instruction i = getInstructionAt(ad);
      out.println("== " + a[k]);
      if (i == null) { out.println("  (none)"); continue; }
      Instruction s = i; for (int n = 0; n < before && s.getPrevious() != null; n++) s = s.getPrevious();
      for (int n = 0; n < before + after && s != null; n++, s = s.getNext())
        out.println((s.getAddress().equals(ad) ? ">> " : "   ") + s.getAddress() + "  " + s);
    }
    out.close();
  }
}
