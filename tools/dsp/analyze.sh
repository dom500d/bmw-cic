#!/usr/bin/env bash
# Look at the CIC's DM642 DSP image (dvd_dm642.bin) with Ghidra, headless.
#
#   tools/dsp/analyze.sh path/to/dvd_dm642.bin [OUT]      (OUT default out/dsp)
#
# Writes to OUT:
#   info.txt      boot-table sections + check of the three dspload patch sites
#   h264.txt      which H.264 tables (CABAC, 8x8/High, controls) are in the image
#   strings.txt   every string with its DSP address
#   dm642.elf     the image as an ELF (open it in the Ghidra GUI: C6000:LE:32:default)
#   ghidra/       Ghidra project with the auto-analysis done
#   report.txt    disassembly + decompiled C around the patch sites, the H.264
#                 tables and the code that uses them, and interesting strings
#
# Needs Ghidra 12.2 with the geepot/ghidra-c6000 extension and a JDK 25:
#   GHIDRA_HOME (default ~/tools/ghidra_12.2_PUBLIC)
#   JAVA_HOME   (default ~/tools/jdk25/Contents/Home)
# The image is BMW's firmware: keep it and everything in OUT out of git.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
img=${1:?usage: analyze.sh dvd_dm642.bin [OUT]}
out=${2:-$here/../../out/dsp}
GHIDRA_HOME=${GHIDRA_HOME:-$HOME/tools/ghidra_12.2_PUBLIC}
export JAVA_HOME=${JAVA_HOME:-$HOME/tools/jdk25/Contents/Home}
py() { python3 "$here/dm642img.py" "$@"; }

mkdir -p "$out"
out=$(cd "$out" && pwd)
if ! py info "$img" > "$out/info.txt"; then
    cat "$out/info.txt"
    echo "WARNING: the dspload patch sites do not match: this is not the image the docs describe." >&2
fi
py h264 "$img" > "$out/h264.txt"
py strings "$img" > "$out/strings.txt"
py targets "$img" > "$out/targets.txt"
py xrefs "$img" > "$out/xrefs.txt"
py elf "$img" "$out/dm642.elf" > /dev/null
echo "== h264 tables"; cat "$out/h264.txt"

[ -x "$GHIDRA_HOME/support/analyzeHeadless" ] || { echo "no Ghidra at $GHIDRA_HOME: stopping before the Ghidra step" >&2; exit 1; }
[ -d "$GHIDRA_HOME/Ghidra/Extensions/C6000" ] || { echo "the C6000 extension is not installed in $GHIDRA_HOME" >&2; exit 1; }
rm -rf "$out/ghidra"; mkdir -p "$out/ghidra"
echo "== Ghidra import + analysis (several minutes) -> $out/ghidra.log"
"$GHIDRA_HOME/support/analyzeHeadless" "$out/ghidra" dm642 \
    -import "$out/dm642.elf" -loader ElfLoader -processor C6000:LE:32:default \
    -analysisTimeoutPerFile 3600 \
    -scriptPath "$here/ghidra" -postScript DspReport.java "$out/targets.txt" "$out/report.txt" "$out/xrefs.txt" \
    > "$out/ghidra.log" 2>&1 || { tail -20 "$out/ghidra.log"; exit 1; }
grep -q "report written" "$out/ghidra.log" || { grep -E "ERROR|Exception" "$out/ghidra.log" | head; exit 1; }
echo "done: $out/report.txt"
